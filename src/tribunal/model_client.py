"""THE only way to reach a model (spec §5, §6; AGENTS.md fixed points 1, 2, 6).

`ModelClient.complete()` sends one chat-completions request to OpenRouter,
retries once on a network error / HTTP 429 / 5xx, and appends one line per
HTTP attempt to `runs/<run_id>/calls.jsonl` with model, role, tokens, cost,
latency, outcome, the raw request messages and the raw response text.

The API key is read from the environment, sent only in the Authorization
header, and never logged, printed or stored.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import httpx
import yaml

from tribunal import CONFIG_PATH

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
API_KEY_ENV = "OPENROUTER_API_KEY"
CALLS_FILE = "calls.jsonl"

# Outcomes written to calls.jsonl / budget.json (spec §6).
OK, INVALID_FORMAT, RETRY, ERROR = "ok", "invalid_format", "retry", "error"
BUDGET_STOP = "budget_stop"  # CallResult outcome when the run's cost cap stopped a call before it was sent (D-016)
DEFAULT_MAX_RUN_COST_USD = 0.25

Validator = Callable[[str | None], list[str]]


class MissingKeyError(RuntimeError):
    """OPENROUTER_API_KEY is not set."""


class ConfigError(RuntimeError):
    """config/models.yaml is missing or malformed."""


# --------------------------------------------------------------------------- config


V1_SINGLE, V2_SEVEN = "v1-single", "v2-seven"
VERSION_IDS = (V1_SINGLE, V2_SEVEN)  # spec v0.4 §5: exactly two versions (D-014)
ROLE_IDS = ("jon_snow", "tyrion_lannister", "daenerys_targaryen", "grey_worm", "judge_a", "judge_b", "judge_c")


@dataclass(frozen=True)
class VersionInfo:
    """One version as the interface shows it: ID, label, one-line explanation, role -> model."""
    id: str
    label: str
    description: str
    roles: dict[str, str]
    error: str | None = None  # set when this version's configuration is not runnable


@dataclass(frozen=True)
class ModelsConfig:
    version: str  # "v1-single" or "v2-seven"
    roles: dict[str, str]  # role -> model id (already resolved)
    label: str = ""
    description: str = ""
    temperature: float = 0.4
    timeout_seconds: float = 90.0
    call_deadline_seconds: float = 240.0
    max_retries: int = 1
    retry_backoff_seconds: float = 5.0
    max_tokens: int | None = None
    max_run_cost_usd: float | None = DEFAULT_MAX_RUN_COST_USD  # per-run cost cap (D-016); None = no cap

    def model_for(self, role: str) -> str:
        if role not in self.roles:
            raise ConfigError(f"no model configured for role '{role}'")
        return self.roles[role]

    def models_used(self) -> list[str]:
        return sorted(set(self.roles.values()))


def check_version(version: str, roles: dict[str, str], role_ids: tuple[str, ...] | list[str] = ROLE_IDS) -> None:
    """Raise ConfigError unless `roles` is a valid model map for `version` over `role_ids`.

    v1-single: every role on the same one model. v2-seven: one model per role, all distinct.
    """
    if version not in VERSION_IDS:
        raise ConfigError(f"unknown version {version!r}; choose one of {', '.join(VERSION_IDS)}")
    missing = [r for r in role_ids if not roles.get(r)]
    if missing:
        raise ConfigError(f"{version}: no model for role(s) {', '.join(missing)}")
    for role in role_ids:
        if "/" not in roles[role]:
            raise ConfigError(f"{version}: model for {role} must be an OpenRouter ID such as 'vendor/model:free', "
                              f"got {roles[role]!r}")
    used = [roles[r] for r in role_ids]
    if version == V1_SINGLE and len(set(used)) != 1:
        raise ConfigError(f"{V1_SINGLE} must use one model for all roles, got {len(set(used))}: "
                          f"{', '.join(sorted(set(used)))}")
    if version == V2_SEVEN:
        shared: dict[str, list[str]] = {}
        for r in role_ids:
            shared.setdefault(roles[r], []).append(r)
        dupes = {m: rs for m, rs in shared.items() if len(rs) > 1}
        if dupes:
            detail = "; ".join(f"{' and '.join(rs)} share {m}" for m, rs in dupes.items())
            raise ConfigError(f"{V2_SEVEN} needs {len(role_ids)} distinct models, one per role: {detail}. "
                              "No run was started.")


def _read_config(path: Path | None) -> dict:
    path = path or CONFIG_PATH
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:
        raise ConfigError(f"cannot read {path.name}: {exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError(f"{path.name} must be a mapping")
    versions = raw.get("versions")
    if not isinstance(versions, dict) or sorted(versions) != sorted(VERSION_IDS):
        raise ConfigError(f"{path.name}: 'versions' must define exactly {', '.join(VERSION_IDS)}")
    return raw


def _version_roles(version: str, entry: dict) -> dict[str, str]:
    if version == V1_SINGLE:
        if entry.get("roles"):
            raise ConfigError(f"{V1_SINGLE} takes one 'model', not a 'roles' map")
        model = str(entry.get("model") or "")
        return {r: model for r in ROLE_IDS}
    if entry.get("model"):
        raise ConfigError(f"{V2_SEVEN} takes a 'roles' map of 7 role -> model pairs, not one 'model'")
    roles = entry.get("roles") or {}
    if not isinstance(roles, dict):
        raise ConfigError(f"{V2_SEVEN}: 'roles' must map role -> model")
    extra = sorted(set(map(str, roles)) - set(ROLE_IDS))
    if extra:
        raise ConfigError(f"{V2_SEVEN}: unknown role(s) {', '.join(extra)}")
    return {str(k): str(v or "") for k, v in roles.items()}


def list_versions(path: Path | None = None) -> list[VersionInfo]:
    """Both versions, each with its role -> model map and, if it cannot run, the reason."""
    raw = _read_config(path)
    out = []
    for vid in VERSION_IDS:
        entry = raw["versions"][vid] or {}
        try:
            roles = _version_roles(vid, entry)
            error = None
            check_version(vid, roles)
        except ConfigError as exc:
            roles, error = {}, str(exc)
        out.append(VersionInfo(id=vid, label=str(entry.get("label") or vid),
                               description=str(entry.get("description") or ""), roles=roles, error=error))
    return out


def load_models_config(path: Path | None = None, version: str | None = None) -> ModelsConfig:
    """Read config/models.yaml and resolve the model of every role for one version (spec v0.4 §5).

    `version` is "v1-single" or "v2-seven"; omitted, the file's `default_version` is used.
    Raises ConfigError if the version is unknown or its models break the version's rule
    (v1: one model; v2: seven distinct models), so no run can start on a bad configuration.
    """
    raw = _read_config(path)
    version = str(version or raw.get("default_version") or V1_SINGLE)
    if version not in VERSION_IDS:
        raise ConfigError(f"unknown version {version!r}; choose one of {', '.join(VERSION_IDS)}")
    entry = raw["versions"][version] or {}
    roles = _version_roles(version, entry)
    check_version(version, roles)
    s = raw.get("settings") or {}
    return ModelsConfig(
        version=version,
        roles=roles,
        label=str(entry.get("label") or version),
        description=str(entry.get("description") or ""),
        temperature=float(s.get("temperature", 0.4)),
        timeout_seconds=float(s.get("timeout_seconds", 90)),
        call_deadline_seconds=float(s.get("call_deadline_seconds", 240)),
        max_retries=int(s.get("max_retries", 1)),
        retry_backoff_seconds=float(s.get("retry_backoff_seconds", 5)),
        max_tokens=int(s["max_tokens"]) if s.get("max_tokens") else None,
        max_run_cost_usd=_cost_cap(s),
    )


def _cost_cap(settings: dict) -> float | None:
    """settings.max_run_cost_usd: a positive dollar amount, or null for no cap (D-016)."""
    if "max_run_cost_usd" not in settings:
        return DEFAULT_MAX_RUN_COST_USD
    value = settings["max_run_cost_usd"]
    if value is None:
        return None
    try:
        cap = float(value)
    except (TypeError, ValueError):
        raise ConfigError(f"settings.max_run_cost_usd must be a dollar amount, got {value!r}") from None
    if cap <= 0:
        raise ConfigError(f"settings.max_run_cost_usd must be above 0, got {value!r}")
    return cap


def clean_key(raw: str | None) -> str:
    """Undo common paste mistakes: whitespace, quotes, a `Bearer ` or `OPENROUTER_API_KEY=` prefix."""
    key = (raw or "").strip()
    for prefix in (f"{API_KEY_ENV}=", "Bearer ", "bearer "):
        if key.startswith(prefix):
            key = key[len(prefix):].strip()
    if len(key) >= 2 and key[0] == key[-1] and key[0] in "\"'":
        key = key[1:-1].strip()
    return key


def api_key_present() -> bool:
    return bool(clean_key(os.environ.get(API_KEY_ENV)))


def api_key_shape_ok() -> bool:
    """True if the key looks like an OpenRouter key (prefix and characters only; reveals nothing else)."""
    return bool(re.fullmatch(r"sk-or-v1-[A-Za-z0-9]{20,}", clean_key(os.environ.get(API_KEY_ENV))))


# --------------------------------------------------------------------------- results


@dataclass
class CallResult:
    """What one logical call returned (after any network retry)."""

    role: str
    model: str
    text: str | None
    outcome: str  # final outcome: ok | invalid_format | error
    errors: list[str] = field(default_factory=list)  # validation or provider errors
    call_ids: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.outcome == OK


@dataclass
class _Attempt:
    status: int | None
    body: dict | None
    error: str | None


class _Retryable(Exception):
    pass


# --------------------------------------------------------------------------- client


class ModelClient:
    """Calls OpenRouter; logs every attempt to `<run_dir>/calls.jsonl`."""

    def __init__(self, run_dir: Path, config: ModelsConfig | None = None, api_key: str | None = None,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        self.config = config or load_models_config()
        self.run_dir = Path(run_dir)
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.run_id = self.run_dir.name
        self._api_key = self._get_key(api_key)
        self._sleep = sleep
        self._lock = threading.Lock()
        self._http: httpx.Client | None = None
        self.spent_usd = 0.0  # sum of cost_usd over every logged attempt of this run

    # -- key handling (overridden by the fake client, which needs no key)
    def _get_key(self, api_key: str | None) -> str:
        key = clean_key(api_key or os.environ.get(API_KEY_ENV))
        if not key:
            raise MissingKeyError(f"{API_KEY_ENV} is not set")
        return key

    @property
    def calls_path(self) -> Path:
        return self.run_dir / CALLS_FILE

    def model_for(self, role: str) -> str:
        return self.config.model_for(role)

    @property
    def over_budget(self) -> bool:
        cap = self.config.max_run_cost_usd
        return cap is not None and self.spent_usd > cap

    def budget_message(self) -> str:
        return (f"budget cap: this run has cost ${self.spent_usd:.4f}, over the "
                f"${self.config.max_run_cost_usd:.2f} per-run cap; no further calls were sent")

    def close(self) -> None:
        if self._http is not None:
            self._http.close()
            self._http = None

    # -- public API
    def complete(self, role: str, messages: list[dict[str, str]], *, validator: Validator | None = None,
                 purpose: str = "first") -> CallResult:
        """One logical call: send, retry once on network/429/5xx, validate, log every attempt."""
        model = self.model_for(role)
        payload = self._payload(model, messages)
        result = CallResult(role=role, model=model, text=None, outcome=ERROR)
        attempts = 1 + max(0, self.config.max_retries)
        for attempt in range(1, attempts + 1):
            if self.over_budget:  # the cap stops the run: nothing is sent, nothing is invented
                result.outcome, result.errors = BUDGET_STOP, [self.budget_message()]
                break
            started = time.perf_counter()
            sent = self._send(payload, role=role)
            latency_ms = int((time.perf_counter() - started) * 1000)
            text, error, retryable = self._interpret(sent)
            last = attempt == attempts
            if error is not None:
                outcome = RETRY if retryable and not last else ERROR
                result.errors = [error]
            else:
                errors = validator(text) if validator else []
                outcome = INVALID_FORMAT if errors else OK
                result.text, result.errors = text, errors
            call_id = self._log(role=role, model=model, attempt=attempt, purpose=purpose, payload=payload,
                                sent=sent, text=text, outcome=outcome, error=error, latency_ms=latency_ms,
                                validation_errors=result.errors if error is None else [])
            result.call_ids.append(call_id)
            result.outcome = outcome
            if outcome != RETRY:
                break
            self._sleep(self._backoff(sent, attempt))
        return result

    # -- internals
    def _payload(self, model: str, messages: list[dict[str, str]]) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": self.config.temperature,
            "response_format": {"type": "json_object"},
            "usage": {"include": True},
        }
        if self.config.max_tokens:
            payload["max_tokens"] = self.config.max_tokens
        return payload

    def _send(self, payload: dict[str, Any], *, role: str) -> _Attempt:
        """POST to OpenRouter. The fake client overrides this method only.

        `timeout_seconds` bounds every network wait (no byte for that long -> timeout);
        `call_deadline_seconds` bounds the whole call, because a provider can keep a
        connection alive with keep-alive bytes and never answer (see DECISIONS D-008).
        """
        if self._http is None:
            self._http = httpx.Client(timeout=self.config.timeout_seconds)
        deadline = time.monotonic() + self.config.call_deadline_seconds
        try:
            with self._http.stream(
                "POST",
                OPENROUTER_URL,
                json=payload,
                headers={
                    "Authorization": f"Bearer {self._api_key}",
                    "X-Title": "Tribunal",
                },
            ) as resp:
                chunks: list[bytes] = []
                for chunk in resp.iter_bytes():
                    chunks.append(chunk)
                    if time.monotonic() > deadline:
                        return _Attempt(None, None, f"timeout: no complete answer within "
                                                    f"{self.config.call_deadline_seconds:.0f} s")
                status = resp.status_code
        except httpx.TimeoutException:
            return _Attempt(None, None, f"timeout: no response for {self.config.timeout_seconds:.0f} s")
        except httpx.HTTPError as exc:
            return _Attempt(None, None, f"network error: {type(exc).__name__}")
        raw = b"".join(chunks).decode("utf-8", errors="replace")
        try:
            body = json.loads(raw)
        except ValueError:
            body = {"_non_json_body": raw[:2000]}
        return _Attempt(status, body, None)

    @staticmethod
    def _interpret(sent: _Attempt) -> tuple[str | None, str | None, bool]:
        """-> (text, error, retryable)."""
        if sent.error is not None:
            return None, sent.error, True
        status, body = sent.status, sent.body or {}
        err = body.get("error") if isinstance(body, dict) else None
        if status is not None and status >= 400 or err:
            code = status
            message = ""
            if isinstance(err, dict):
                meta = err.get("metadata") if isinstance(err.get("metadata"), dict) else {}
                message = str(meta.get("raw") or err.get("message", ""))[:300]
                if isinstance(err.get("code"), int) and (status is None or status < 400):
                    code = err["code"]
            retryable = code == 429 or (code is not None and code >= 500)
            return None, f"provider error HTTP {code}: {message}".strip().rstrip(":"), retryable
        try:
            text = body["choices"][0]["message"].get("content")
        except (KeyError, IndexError, TypeError, AttributeError):
            return None, "provider response has no choices", False
        return text, None, False

    def _backoff(self, sent: _Attempt, attempt: int) -> float:
        base = self.config.retry_backoff_seconds * attempt
        if sent.status == 429 and isinstance(sent.body, dict):
            try:
                reset = sent.body["error"]["metadata"]["headers"]["Retry-After"]
                return min(60.0, max(base, float(reset)))
            except (KeyError, TypeError, ValueError):
                pass
        return base

    def _log(self, *, role: str, model: str, attempt: int, purpose: str, payload: dict, sent: _Attempt,
             text: str | None, outcome: str, error: str | None, latency_ms: int,
             validation_errors: list[str]) -> str:
        body = sent.body if isinstance(sent.body, dict) else {}
        usage = body.get("usage") or {}
        record = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "run_id": self.run_id,
            "call_id": uuid.uuid4().hex[:12],
            "role": role,
            "model": model,
            "provider_model": body.get("model"),
            "purpose": purpose,
            "attempt": attempt,
            "prompt_tokens": int(usage.get("prompt_tokens") or 0),
            "completion_tokens": int(usage.get("completion_tokens") or 0),
            "cost_usd": float(usage.get("cost") or 0.0),
            "latency_ms": latency_ms,
            "outcome": outcome,
            "http_status": sent.status,
            "error": error,
            "validation_errors": validation_errors,
            "request": dict(payload),  # model, messages, params — never headers
            "response_text": text,
            "raw_response": sent.body,
        }
        record = redact_secrets(record, (self._api_key,))  # defence in depth: headers are never logged
        line = json.dumps(record, ensure_ascii=False)
        with self._lock:
            self.spent_usd += record["cost_usd"]
            with self.calls_path.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        return record["call_id"]


MODELS_URL = "https://openrouter.ai/api/v1/models"


def list_models(free_only: bool = True, max_output_per_m: float | None = None,
                timeout: float = 30.0) -> list[dict[str, Any]]:
    """OpenRouter's public model list (no key, no quota): id, family, context, params, price.

    `free_only` keeps the `:free` models; otherwise paid models whose output price is at most
    `max_output_per_m` USD per million tokens are listed too (D-016). Prices are per million tokens.
    Lives here because this module is the only one that reaches the provider (spec §5).
    """
    resp = httpx.get(MODELS_URL, timeout=timeout)
    resp.raise_for_status()
    out = []
    for m in resp.json().get("data", []):
        mid = str(m.get("id", ""))
        pricing = m.get("pricing") or {}
        try:
            prompt_m = float(pricing.get("prompt") or 0) * 1e6
            output_m = float(pricing.get("completion") or 0) * 1e6
        except (TypeError, ValueError):
            continue
        free = mid.endswith(":free")
        if free_only and not free:
            continue
        if not free and max_output_per_m is not None and output_m > max_output_per_m:
            continue
        out.append({
            "id": mid,
            "family": mid.split("/")[0],
            "name": m.get("name"),
            "context_length": m.get("context_length"),
            "supported_parameters": m.get("supported_parameters") or [],
            "prompt_usd_per_m": round(prompt_m, 4),
            "output_usd_per_m": round(output_m, 4),
        })
    return sorted(out, key=lambda m: m["id"])


def list_free_models(timeout: float = 30.0) -> list[dict[str, Any]]:
    """OpenRouter's current `:free` models (see list_models)."""
    return list_models(free_only=True, timeout=timeout)


def read_calls(run_dir: Path) -> list[dict]:
    """All records of `<run_dir>/calls.jsonl` (empty list if none)."""
    path = Path(run_dir) / CALLS_FILE
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


REDACTED = "[REDACTED]"
_SECRET_KEYS = {"authorization", "api_key", "apikey", "x-api-key", "openrouter_api_key"}
_SECRET_PATTERNS = (
    re.compile(r"sk-or-[A-Za-z0-9_\-]{6,}"),  # OpenRouter keys
    re.compile(r"(?i)\bbearer\s+(?=[A-Za-z0-9._~+/=\-]*[0-9_\-])[A-Za-z0-9._~+/=\-]{12,}"),  # bearer tokens
)


def _redact_text(text: str, secrets: tuple[str, ...]) -> str:
    for secret in secrets:
        if secret and len(secret) >= 8:
            text = text.replace(secret, REDACTED)
    for pattern in _SECRET_PATTERNS:
        text = pattern.sub(REDACTED, text)
    return text


def redact_secrets(obj: Any, secrets: tuple[str, ...] = ()) -> Any:
    """Copy of `obj` with API keys and Authorization values replaced by "[REDACTED]".

    Drops the value of any key named like a credential, and replaces the given secrets,
    OpenRouter key patterns and bearer tokens in every string, at any depth.
    """
    if isinstance(obj, dict):
        return {k: REDACTED if str(k).lower() in _SECRET_KEYS else redact_secrets(v, secrets)
                for k, v in obj.items()}
    if isinstance(obj, list):
        return [redact_secrets(v, secrets) for v in obj]
    if isinstance(obj, str):
        return _redact_text(obj, secrets)
    return obj


def public_calls_jsonl(run_dir: Path) -> str:
    """`calls.jsonl` as served for download: every line passed through `redact_secrets`,
    including the key currently in the environment (never returned or printed)."""
    path = Path(run_dir) / CALLS_FILE
    if not path.exists():
        return ""
    secrets = (clean_key(os.environ.get(API_KEY_ENV)),)
    lines = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            lines.append(json.dumps(redact_secrets(json.loads(line), secrets), ensure_ascii=False))
        except ValueError:
            lines.append(_redact_text(line, secrets))
    return "".join(l + "\n" for l in lines)


__all__ = [
    "CallResult", "ModelClient", "ModelsConfig", "MissingKeyError", "ConfigError", "load_models_config",
    "list_versions", "check_version", "list_free_models", "list_models", "VersionInfo", "VERSION_IDS", "V1_SINGLE", "V2_SEVEN", "ROLE_IDS",
    "api_key_present", "read_calls", "redact_secrets", "public_calls_jsonl", "OK", "INVALID_FORMAT", "RETRY", "ERROR",
    "BUDGET_STOP", "DEFAULT_MAX_RUN_COST_USD",
]
