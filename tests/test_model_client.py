import json
import re
from pathlib import Path

import pytest

from tests.fakes import FakeModelClient, HTTPFailure, NetworkFailure, fake_config
from tribunal import PROJECT_ROOT
from tribunal.formats import parse_json_output, validate_judge
from tribunal.model_client import (
    ConfigError,
    MissingKeyError,
    ModelClient,
    load_models_config,
    public_calls_jsonl,
    read_calls,
    redact_secrets,
)

MSGS = [{"role": "system", "content": "sys"}, {"role": "user", "content": "hello"}]
BUDGET_FIELDS = {"model", "role", "prompt_tokens", "completion_tokens", "cost_usd", "latency_ms", "outcome"}


def judge_validator(text):
    data, errors = parse_json_output(text)
    return errors or validate_judge(data)


def test_ok_call_is_logged(tmp_path: Path):
    client = FakeModelClient(tmp_path / "run-x")
    result = client.complete("judge_a", MSGS, validator=judge_validator)
    assert result.ok and result.text
    calls = read_calls(tmp_path / "run-x")
    assert len(calls) == 1
    rec = calls[0]
    assert BUDGET_FIELDS <= rec.keys()
    assert rec["role"] == "judge_a" and rec["model"] == "fake/model:free" and rec["outcome"] == "ok"
    assert rec["request"]["messages"] == MSGS
    assert rec["response_text"] == result.text
    assert rec["run_id"] == "run-x"
    assert rec["request"]["response_format"] == {"type": "json_object"}


def test_retry_once_on_429_then_ok(tmp_path: Path):
    client = FakeModelClient(tmp_path, responder=lambda r, m, n: HTTPFailure(429) if n == 1 else '{"a": 1}')
    result = client.complete("jon_snow", MSGS)
    assert result.ok
    assert [c["outcome"] for c in read_calls(tmp_path)] == ["retry", "ok"]


@pytest.mark.parametrize("failure", [HTTPFailure(503), HTTPFailure(429), NetworkFailure()])
def test_two_failures_is_error(tmp_path: Path, failure):
    client = FakeModelClient(tmp_path, responder=lambda r, m, n: failure)
    result = client.complete("jon_snow", MSGS)
    assert result.outcome == "error" and result.text is None and result.errors
    assert [c["outcome"] for c in read_calls(tmp_path)] == ["retry", "error"]


def test_provider_reason_is_kept(tmp_path: Path):
    client = FakeModelClient(tmp_path, responder=lambda r, m, n: HTTPFailure(429))
    client._send_orig = client._send

    def send(payload, *, role):
        sent = client._send_orig(payload, role=role)
        sent.body["error"]["metadata"] = {"raw": "model is temporarily rate-limited upstream"}
        return sent

    client._send = send
    result = client.complete("jon_snow", MSGS)
    assert "rate-limited upstream" in result.errors[0]


def test_400_is_not_retried(tmp_path: Path):
    client = FakeModelClient(tmp_path, responder=lambda r, m, n: HTTPFailure(400, "bad model"))
    result = client.complete("jon_snow", MSGS)
    assert result.outcome == "error" and "400" in result.errors[0]
    assert len(read_calls(tmp_path)) == 1


def test_invalid_format_outcome(tmp_path: Path):
    client = FakeModelClient(tmp_path, responder=lambda r, m, n: "I think he was right.")
    result = client.complete("judge_a", MSGS, validator=judge_validator)
    assert result.outcome == "invalid_format" and result.errors
    rec = read_calls(tmp_path)[0]
    assert rec["outcome"] == "invalid_format" and rec["validation_errors"]


def test_missing_key_raises(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    with pytest.raises(MissingKeyError):
        ModelClient(tmp_path, config=fake_config())


class _StubResponse:
    status_code = 200

    def __init__(self, chunks=None, delay=0.0):
        body = json.dumps({"model": "fake/model:free", "choices": [{"message": {"content": "{}"}}],
                           "usage": {"prompt_tokens": 3, "completion_tokens": 2, "cost": 0}}).encode()
        self.chunks = chunks if chunks is not None else [body[:10], body[10:]]
        self.delay = delay

    def iter_bytes(self):
        import time
        for c in self.chunks:
            time.sleep(self.delay)
            yield c

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _StubHTTP:
    def __init__(self, response=None):
        self.calls = []
        self.response = response or _StubResponse()

    def stream(self, method, url, json, headers):
        self.calls.append((url, json, headers))
        return self.response

    def close(self):
        pass


def test_real_send_uses_header_and_never_logs_key(tmp_path: Path):
    secret = "sk-or-v1-THIS-IS-A-TEST-SECRET"
    client = ModelClient(tmp_path, config=fake_config(), api_key=secret)
    stub = _StubHTTP()
    client._http = stub
    assert client.complete("judge_c", MSGS).ok
    url, body, headers = stub.calls[0]
    assert url == "https://openrouter.ai/api/v1/chat/completions"
    assert headers["Authorization"] == f"Bearer {secret}"
    assert secret not in json.dumps(body)
    assert secret not in (tmp_path / "calls.jsonl").read_text(encoding="utf-8")


def test_real_config_resolves_every_role():
    cfg = load_models_config()
    assert set(cfg.roles) == {"jon_snow", "tyrion_lannister", "daenerys_targaryen", "grey_worm",
                              "judge_a", "judge_b", "judge_c"}
    for model in cfg.roles.values():
        assert model.endswith(":free")


def test_bad_config(tmp_path: Path):
    path = tmp_path / "models.yaml"
    path.write_text("default_model: REPLACE_ME\n", encoding="utf-8")
    with pytest.raises(ConfigError):
        load_models_config(path)


def _python_files():
    for base in ("src", "tests"):
        for path in (PROJECT_ROOT / base).rglob("*.py"):
            yield path


def test_single_model_client():
    """No file other than model_client.py references openrouter.ai or imports httpx (spec §9)."""
    offenders = []
    this_file = Path(__file__).resolve()
    for path in _python_files():
        if path.name == "model_client.py" or path.resolve() == this_file:
            continue
        text = path.read_text(encoding="utf-8")
        if "openrouter.ai" in text or re.search(r"^\s*(import|from)\s+(httpx|requests|openai|aiohttp)\b",
                                                 text, re.MULTILINE):
            offenders.append(str(path.relative_to(PROJECT_ROOT)))
    assert offenders == []


ARRANGED = """
arrangement: {which}
default_model: "vendor/one:free"
models:
  judge_model: "vendor/two:free"
arrangements:
  single-model:
    advocates: default
    judges: default
  split:
    advocates: default
    judges: judge_model
roles:
  jon_snow: default
  tyrion_lannister: default
  daenerys_targaryen: default
  grey_worm: {grey}
  judge_a: default
  judge_b: default
  judge_c: default
"""


def test_arrangement_switch(tmp_path: Path):
    path = tmp_path / "models.yaml"
    path.write_text(ARRANGED.format(which="single-model", grey="default"), encoding="utf-8")
    assert set(load_models_config(path).roles.values()) == {"vendor/one:free"}
    path.write_text(ARRANGED.format(which="split", grey="default"), encoding="utf-8")
    cfg = load_models_config(path)
    assert cfg.arrangement == "split"
    assert {cfg.roles[r] for r in ("jon_snow", "tyrion_lannister", "daenerys_targaryen", "grey_worm")} == {"vendor/one:free"}
    assert {cfg.roles[r] for r in ("judge_a", "judge_b", "judge_c")} == {"vendor/two:free"}
    # step 3: a per-role entry overrides the arrangement
    path.write_text(ARRANGED.format(which="split", grey='"vendor/three:free"'), encoding="utf-8")
    assert load_models_config(path).roles["grey_worm"] == "vendor/three:free"


def test_unknown_arrangement(tmp_path: Path):
    path = tmp_path / "models.yaml"
    path.write_text(ARRANGED.format(which="nope", grey="default"), encoding="utf-8")
    with pytest.raises(ConfigError, match="arrangement"):
        load_models_config(path)


def test_arrangement_override(tmp_path: Path):
    path = tmp_path / "models.yaml"
    path.write_text(ARRANGED.format(which="single-model", grey="default"), encoding="utf-8")
    cfg = load_models_config(path, arrangement="split")
    assert cfg.arrangement == "split" and cfg.roles["judge_b"] == "vendor/two:free"


def test_real_config_split_uses_two_models():
    cfg = load_models_config(arrangement="split")
    advocates = {cfg.roles[r] for r in ("jon_snow", "tyrion_lannister", "daenerys_targaryen", "grey_worm")}
    judges = {cfg.roles[r] for r in ("judge_a", "judge_b", "judge_c")}
    assert len(advocates) == 1 and len(judges) == 1 and advocates != judges


def test_call_deadline_stops_a_hanging_provider(tmp_path: Path):
    """A provider that keeps sending keep-alive bytes but never answers is cut off (D-008)."""
    client = ModelClient(tmp_path, config=fake_config(call_deadline_seconds=0.2, max_retries=0), api_key="k")
    client._http = _StubHTTP(_StubResponse(chunks=[b" "] * 50, delay=0.02))
    result = client.complete("judge_a", MSGS)
    assert result.outcome == "error" and "timeout" in result.errors[0]
    assert read_calls(tmp_path)[0]["outcome"] == "error"


@pytest.mark.parametrize("raw", ['"sk-or-v1-abc123"', "'sk-or-v1-abc123'", "Bearer sk-or-v1-abc123",
                                 "OPENROUTER_API_KEY=sk-or-v1-abc123", "  sk-or-v1-abc123\n"])
def test_clean_key_undoes_paste_mistakes(raw):
    from tribunal.model_client import clean_key
    assert clean_key(raw) == "sk-or-v1-abc123"


def test_key_shape_check(monkeypatch):
    from tribunal.model_client import api_key_shape_ok
    monkeypatch.setenv("OPENROUTER_API_KEY", '"sk-or-v1-' + "a1" * 20 + '"')
    assert api_key_shape_ok()
    monkeypatch.setenv("OPENROUTER_API_KEY", "my-key")
    assert not api_key_shape_ok()


def test_real_config_per_role_arrangement():
    cfg = load_models_config(arrangement="per-role")
    assert cfg.arrangement == "per-role"
    assert len(set(cfg.roles.values())) >= 4
    judges = [cfg.roles[j] for j in ("judge_a", "judge_b", "judge_c")]
    assert len(set(judges)) == 3
    assert all(m.endswith(":free") for m in cfg.roles.values())


SECRET = "sk-or-v1-THIS-IS-A-TEST-SECRET"


def test_redact_secrets_removes_keys_and_authorization():
    record = {
        "headers": {"Authorization": f"Bearer {SECRET}", "X-Title": "Tribunal"},
        "raw_response": {"error": {"message": f"bad key {SECRET}", "metadata": {"raw": "Bearer abc123def456ghi"}}},
        "list": [{"api_key": "anything"}, "plain sk-or-v1-abc123 text"],
        "messages": [{"role": "user", "content": "Jon was the bearer of bad news and of responsibility."}],
        "custom": "my-own-secret-value",
    }
    out = json.dumps(redact_secrets(record, ("my-own-secret-value",)))
    for leaked in (SECRET, "sk-or-v1-abc123", "abc123def456ghi", "my-own-secret-value", "anything"):
        assert leaked not in out
    assert '"Authorization": "[REDACTED]"' in out and '"X-Title": "Tribunal"' in out
    assert "the bearer of bad news and of responsibility" in out  # case text is not touched


def test_key_echoed_by_provider_is_not_logged(tmp_path: Path):
    """Even if a provider echoes the key or an Authorization header, calls.jsonl never holds it."""
    class EchoClient(FakeModelClient):
        def _get_key(self, api_key):
            return SECRET

    client = EchoClient(tmp_path, responder=lambda r, m, n: f"echo Authorization: Bearer {SECRET}")
    client.complete("judge_a", MSGS)
    text = (tmp_path / "calls.jsonl").read_text(encoding="utf-8")
    assert SECRET not in text and "Bearer sk-" not in text and "[REDACTED]" in text


def test_public_calls_jsonl_redacts_old_logs_too(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", SECRET)
    FakeModelClient(tmp_path).complete("judge_a", MSGS)
    with (tmp_path / "calls.jsonl").open("a", encoding="utf-8") as fh:  # a log written by older code
        fh.write(json.dumps({"request": {"headers": {"authorization": f"Bearer {SECRET}"}}, "raw": SECRET}) + "\n")
        fh.write(f"not json {SECRET}\n")
    served = public_calls_jsonl(tmp_path)
    assert SECRET not in served and "Bearer" not in served
    lines = served.splitlines()
    assert len(lines) == 3 and json.loads(lines[0])["role"] == "judge_a"
    assert public_calls_jsonl(tmp_path / "nowhere") == ""
