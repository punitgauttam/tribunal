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

Validator = Callable[[str | None], list[str]]


class MissingKeyError(RuntimeError):
    """OPENROUTER_API_KEY is not set."""


class ConfigError(RuntimeError):
    """config/models.yaml is missing or malformed."""


# --------------------------------------------------------------------------- config


@dataclass(frozen=True)
class ModelsConfig:
    arrangement: str
    default_model: str
    roles: dict[str, str]  # role -> model id (already resolved)
    temperature: float = 0.4
    timeout_seconds: float = 90.0
    call_deadline_seconds: float = 240.0
    max_retries: int = 1
    retry_backoff_seconds: float = 5.0
    max_tokens: int | None = None

    def model_for(self, role: str) -> str:
        if role not in self.roles:
            raise ConfigError(f"no model configured for role '{role}'")
        return self.roles[role]

    def models_used(self) -> list[str]:
        return sorted(set(self.roles.values()))


def _resolve(value: Any, default_model: str, aliases: dict[str, str]) -> str:
    if value in (None, "", "default"):
        return default_model
    value = str(value)
    return aliases.get(value, value)


def load_models_config(path: Path | None = None, arrangement: str | None = None) -> ModelsConfig:
    """Read config/models.yaml and resolve the model for every role.

    `arrangement` names an entry under `arrangements:`; each arrangement gives a
    model for `advocates` and `judges` (spec §5 steps 1–2) and may add its own
    `roles:` map, one model per role (step 3). Top-level `roles:` entries that are
    not "default" override everything.
    `arrangement`, if given, overrides the file's `arrangement` key (CLI `--arrangement`).
    """
    path = path or CONFIG_PATH
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:
        raise ConfigError(f"cannot read {path.name}: {exc}") from exc

    default_model = str(raw.get("default_model") or "")
    if "/" not in default_model:
        raise ConfigError("default_model must be an OpenRouter model ID such as 'vendor/model:free'")
    aliases = {str(k): str(v) for k, v in (raw.get("models") or {}).items()}
    arrangement = str(arrangement or raw.get("arrangement") or "single-model")
    arrangements = raw.get("arrangements") or {}
    if arrangements and arrangement not in arrangements:
        raise ConfigError(f"arrangement '{arrangement}' is not defined under 'arrangements'")
    groups = arrangements.get(arrangement) or {}

    roles: dict[str, str] = {}
    for role, value in (raw.get("roles") or {}).items():
        group = "judges" if str(role).startswith("judge") else "advocates"
        base = _resolve(groups.get(group), default_model, aliases)
        per_role = (groups.get("roles") or {}).get(role)
        if per_role not in (None, "", "default"):
            base = _resolve(per_role, default_model, aliases)
        roles[str(role)] = base if value in (None, "", "default") else _resolve(value, default_model, aliases)

    s = raw.get("settings") or {}
    return ModelsConfig(
        arrangement=arrangement,
        default_model=default_model,
        roles=roles,
        temperature=float(s.get("temperature", 0.4)),
        timeout_seconds=float(s.get("timeout_seconds", 90)),
        call_deadline_seconds=float(s.get("call_deadline_seconds", 240)),
        max_retries=int(s.get("max_retries", 1)),
        retry_backoff_seconds=float(s.get("retry_backoff_seconds", 5)),
        max_tokens=int(s["max_tokens"]) if s.get("max_tokens") else None,
    )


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
            with self.calls_path.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        return record["call_id"]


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
    "api_key_present", "read_calls", "redact_secrets", "public_calls_jsonl", "OK", "INVALID_FORMAT", "RETRY", "ERROR",
]
