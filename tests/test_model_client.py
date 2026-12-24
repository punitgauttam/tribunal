import json
import re
from pathlib import Path

import pytest

from tests.fakes import FakeModelClient, HTTPFailure, NetworkFailure, fake_config
from tests.samples import V2_TEST_MODELS, models_yaml
from tribunal import PROJECT_ROOT
from tribunal.formats import parse_json_output, validate_judge
from tribunal.model_client import (
    ConfigError,
    MissingKeyError,
    ModelClient,
    ROLE_IDS,
    check_version,
    list_versions,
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
    assert all("/" in model for model in cfg.roles.values())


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


# --- the two versions (spec v0.4 §5, D-014) --------------------------------------------------------


def _cfg(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "models.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_version_1_puts_one_model_on_all_seven_roles(tmp_path: Path):
    cfg = load_models_config(_cfg(tmp_path, models_yaml()), version="v1-single")
    assert cfg.version == "v1-single" and cfg.label == "Version 1"
    assert set(cfg.roles) == set(ROLE_IDS) and set(cfg.roles.values()) == {"fake/single:free"}


def test_version_2_puts_seven_distinct_models_on_seven_roles(tmp_path: Path):
    cfg = load_models_config(_cfg(tmp_path, models_yaml()), version="v2-seven")
    assert cfg.version == "v2-seven" and cfg.roles == V2_TEST_MODELS
    assert len(set(cfg.roles.values())) == 7


def test_default_version_is_used_when_none_is_given(tmp_path: Path):
    assert load_models_config(_cfg(tmp_path, models_yaml())).version == "v1-single"


@pytest.mark.parametrize("version", ["v3", "single-model", "split", "per-role", "V1-SINGLE"])
def test_unknown_or_old_version_is_refused(tmp_path: Path, version):
    with pytest.raises(ConfigError, match="unknown version"):
        load_models_config(_cfg(tmp_path, models_yaml()), version=version)


def test_v2_with_a_shared_model_is_refused(tmp_path: Path):
    shared = dict(V2_TEST_MODELS, judge_c="fake/echo:free")  # judge_a and judge_c share fake/echo
    with pytest.raises(ConfigError) as exc:
        load_models_config(_cfg(tmp_path, models_yaml(v2=shared)), version="v2-seven")
    msg = str(exc.value)
    assert "7 distinct models" in msg and "judge_a and judge_c share fake/echo:free" in msg
    assert "No run was started" in msg
    # v1 on the same file still loads: the check is per version
    assert load_models_config(_cfg(tmp_path, models_yaml(v2=shared)), version="v1-single").version == "v1-single"


def test_v2_missing_a_role_is_refused(tmp_path: Path):
    six = {k: v for k, v in V2_TEST_MODELS.items() if k != "grey_worm"}
    with pytest.raises(ConfigError, match="no model for role.*grey_worm"):
        load_models_config(_cfg(tmp_path, models_yaml(v2=six)), version="v2-seven")


def test_v2_unknown_role_is_refused(tmp_path: Path):
    with pytest.raises(ConfigError, match="unknown role"):
        load_models_config(_cfg(tmp_path, models_yaml(v2=dict(V2_TEST_MODELS, judge_d="fake/hotel:free"))),
                           version="v2-seven")


@pytest.mark.parametrize("text, match", [
    ("versions:\n  v1-single:\n    model: a/b\n", "exactly v1-single, v2-seven"),
    ("default_model: vendor/x:free\narrangement: single-model\n", "exactly v1-single, v2-seven"),
    (models_yaml().replace("model: \"fake/single:free\"", "model: \"\""), "no model for role"),
])
def test_malformed_versions_block_is_refused(tmp_path: Path, text, match):
    with pytest.raises(ConfigError, match=match):
        load_models_config(_cfg(tmp_path, text), version="v1-single")


def test_check_version_rules():
    check_version("v1-single", {r: "a/one:free" for r in ROLE_IDS})
    with pytest.raises(ConfigError, match="one model for all roles"):
        check_version("v1-single", dict({r: "a/one:free" for r in ROLE_IDS}, judge_c="a/two:free"))
    check_version("v2-seven", V2_TEST_MODELS)
    with pytest.raises(ConfigError, match="share"):
        check_version("v2-seven", {r: "a/one:free" for r in ROLE_IDS})


def test_list_versions_reports_a_broken_v2_without_hiding_v1(tmp_path: Path):
    shared = dict(V2_TEST_MODELS, tyrion_lannister="fake/alpha:free")
    v1, v2 = list_versions(_cfg(tmp_path, models_yaml(v2=shared)))
    assert (v1.id, v1.error) == ("v1-single", None) and v2.id == "v2-seven"
    assert "jon_snow and tyrion_lannister share fake/alpha:free" in v2.error


def test_real_config_defines_both_versions():
    v1 = load_models_config(version="v1-single")
    v2 = load_models_config(version="v2-seven")
    assert len(set(v1.roles.values())) == 1 and len(set(v2.roles.values())) == 7
    assert set(v1.roles) == set(v2.roles) == set(ROLE_IDS)
    # D-017: v2's seven models come from seven different families (the vendor part of the ID).
    assert len({m.split("/")[0] for m in v2.roles.values()}) == 7


def test_real_models_yaml_version_model_rules():
    """config/models.yaml: v2-seven lists 7 roles with 7 distinct IDs; v1-single uses one model for all 7."""
    import yaml

    from tribunal.model_client import CONFIG_PATH

    raw = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    v2_roles = raw["versions"]["v2-seven"]["roles"]
    assert len(v2_roles) == 7 and set(v2_roles) == set(ROLE_IDS)
    assert len(set(v2_roles.values())) == 7
    assert all(isinstance(m, str) and "/" in m for m in v2_roles.values())

    v1_model = raw["versions"]["v1-single"]["model"]
    assert isinstance(v1_model, str) and "/" in v1_model
    v1 = load_models_config(version="v1-single")
    assert v1.roles == {role: v1_model for role in ROLE_IDS}


def test_probe_short_check():
    from tribunal.__main__ import _short_check
    assert _short_check('{"ok": true}') == []
    assert _short_check('{"ok": "yes"}') == ['expected {"ok": true}']
    assert _short_check('{"ok": false}') == ['expected {"ok": true}']
    assert _short_check("no json") != []


# --------------------------------------------------------------------------- per-run cost cap (D-016)


def test_cost_cap_stops_calls_once_the_run_costs_more_than_the_cap(tmp_path: Path):
    # The fake reports $0.0001 a call; a $0.00025 cap lets 3 calls through, then refuses.
    client = FakeModelClient(tmp_path, config=fake_config(max_run_cost_usd=0.00025))
    outcomes = [client.complete("jon_snow", MSGS).outcome for _ in range(4)]
    assert outcomes == ["ok", "ok", "ok", "budget_stop"]
    assert len(client.sent) == 3  # the refused call was never sent
    assert len(read_calls(tmp_path)) == 3  # and so not logged as a call
    assert client.over_budget and abs(client.spent_usd - 0.0003) < 1e-12
    refused = client.complete("judge_a", MSGS)
    assert refused.text is None and not refused.ok
    assert refused.errors == [client.budget_message()]
    assert "$0.0003" in refused.errors[0] and "per-run cap" in refused.errors[0]


def test_no_cap_when_configured_null(tmp_path: Path):
    client = FakeModelClient(tmp_path, config=fake_config(max_run_cost_usd=None))
    assert all(client.complete("jon_snow", MSGS).ok for _ in range(5))
    assert not client.over_budget


def test_cost_cap_is_read_from_config(tmp_path: Path):
    path = tmp_path / "models.yaml"
    base = models_yaml("vendor/one:free", V2_TEST_MODELS)
    path.write_text(base, encoding="utf-8")
    assert load_models_config(path).max_run_cost_usd == 0.25  # default when the setting is absent
    for value, expected in (("0.10", 0.10), ("null", None)):
        path.write_text(base.replace("settings:\n", f"settings:\n  max_run_cost_usd: {value}\n"), encoding="utf-8")
        assert load_models_config(path).max_run_cost_usd == expected
    for bad in ("0", "-1", "lots"):
        path.write_text(base.replace("settings:\n", f"settings:\n  max_run_cost_usd: {bad}\n"), encoding="utf-8")
        with pytest.raises(ConfigError, match="max_run_cost_usd"):
            load_models_config(path)


def test_real_config_caps_each_run_at_25_cents():
    assert load_models_config().max_run_cost_usd == 0.25
