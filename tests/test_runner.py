import json
from pathlib import Path

import pytest

from tests.fakes import ROLES, FakeModelClient, HTTPFailure, default_responder
from tests.samples import judge_output
from tribunal.case_loader import load_case
from tribunal.model_client import read_calls
from tribunal.prompts import advocate_messages, judge_messages
from tribunal.runner import COMPLETE, FAILED, PARTIAL, Runner

CASE = "TRB-JS-001"
ADVOCATES = ROLES[:4]
JUDGES = ROLES[4:]


def run(tmp_path: Path, responder=default_responder, case_id=CASE, events=None):
    clients: list[FakeModelClient] = []

    def factory(run_dir):
        client = FakeModelClient(run_dir, responder=responder)
        clients.append(client)
        return client

    result = Runner(case_id, client_factory=factory, runs_base=tmp_path,
                    on_event=(events.append if events is not None else None)).run()
    return result, (clients[0] if clients else None)


def _text(messages) -> str:
    return "\n".join(m["content"] for m in messages)


def test_complete_run(tmp_path: Path):
    events: list[dict] = []
    result, client = run(tmp_path, events=events)
    assert result.status == COMPLETE
    assert [r.id for r in result.advocates] == list(ADVOCATES)
    assert [r.id for r in result.judges] == list(JUDGES)
    assert all(r.output and r.status == "done" for r in result.advocates + result.judges)
    assert result.run_id.startswith("run-") and result.run_id.endswith(CASE)
    assert len(read_calls(result.run_dir)) == 7
    assert events[0]["type"] == "run" and events[-1] == {"type": "done", "run_id": result.run_id,
                                                         "status": COMPLETE, "error": None}


def test_no_advocate_sees_another_argument(tmp_path: Path):
    _, client = run(tmp_path)
    for role, messages in client.sent:
        if role in ADVOCATES:
            text = _text(messages)
            assert "[[OUTPUT-OF-" not in text, f"{role} saw another output"


def test_no_judge_sees_another_ruling(tmp_path: Path):
    _, client = run(tmp_path)
    judge_prompts = [(role, _text(m)) for role, m in client.sent if role in JUDGES]
    assert len(judge_prompts) == 3
    for role, text in judge_prompts:
        for other in JUDGES:
            assert f"[[OUTPUT-OF-{other}]]" not in text, f"{role} saw {other}'s ruling"
        # ...but every judge sees all four arguments
        for adv in ADVOCATES:
            assert f"[[OUTPUT-OF-{adv}]]" in text


def test_rules_in_every_prompt(tmp_path: Path):
    case = load_case(CASE)
    _, client = run(tmp_path)
    marker = "What counts as evidence"
    assert all(marker in _text(m) for _, m in client.sent)
    assert marker in case.rules


def test_prompt_builders_take_no_rulings():
    case = load_case(CASE)
    msgs = advocate_messages(case, case.advocates[0])
    assert "Jon Snow" in _text(msgs) and "Grey Worm" not in msgs[0]["content"].split("# Your advocate profile")[1]
    with pytest.raises(ValueError, match="all four arguments"):
        judge_messages(case, case.judges[0], {})


def test_garbage_everywhere_is_failed(tmp_path: Path):
    result, client = run(tmp_path, responder=lambda r, m, n: "Lol. I refuse to use JSON.")
    assert result.status == FAILED
    assert all(r.output is None for r in result.advocates + result.judges)
    assert all(r.failure is not None for r in result.advocates + result.judges)
    # judges were never called
    assert not any(role in JUDGES for role, _ in client.sent)
    assert result.judges[0].failure.kind == "not_run"
    assert result.advocates[0].failure.kind == "invalid_format"
    # each advocate: first attempt + one format retry
    outcomes = [c["outcome"] for c in read_calls(result.run_dir) if c["role"] == "jon_snow"]
    assert outcomes == ["invalid_format", "invalid_format"]


def test_format_retry_recovers(tmp_path: Path):
    def responder(role, messages, n):
        if role == "judge_a" and n == 1:
            return json.dumps(judge_output(verdict="MAYBE"))
        return default_responder(role, messages, n)

    result, client = run(tmp_path, responder=responder)
    assert result.status == COMPLETE
    retry_prompt = [m for r, m in client.sent if r == "judge_a"][1]
    assert "verdict" in retry_prompt[-1]["content"] and "MAYBE" in retry_prompt[-2]["content"]


def test_one_judge_failing_is_partial(tmp_path: Path):
    def responder(role, messages, n):
        if role == "judge_b":
            return json.dumps(judge_output(verdict="PARTLY"))
        return default_responder(role, messages, n)

    result, _ = run(tmp_path, responder=responder)
    assert result.status == PARTIAL
    b = result.judges[1]
    assert b.output is None and b.failure.kind == "invalid_format" and b.status == "failed"
    assert result.judges[0].output and result.judges[2].output


def test_all_judges_failing_is_failed(tmp_path: Path):
    def responder(role, messages, n):
        return HTTPFailure(503) if role in JUDGES else default_responder(role, messages, n)

    result, _ = run(tmp_path, responder=responder)
    assert result.status == FAILED
    assert all(j.failure.kind == "provider_error" for j in result.judges)


def test_one_advocate_failing_stops_judges(tmp_path: Path):
    def responder(role, messages, n):
        return HTTPFailure(429) if role == "grey_worm" else default_responder(role, messages, n)

    result, client = run(tmp_path, responder=responder)
    assert result.status == FAILED
    assert "Grey Worm" in result.error
    assert not any(role in JUDGES for role, _ in client.sent)


def test_invalid_case_fails_before_any_call(tmp_path: Path):
    result, client = run(tmp_path, case_id="NO-SUCH-CASE")
    assert result.status == FAILED and "case invalid" in result.error
    assert client is None  # no client, no model call


def test_bad_case_id_fails(tmp_path: Path):
    result, client = run(tmp_path, case_id="../../etc")
    assert result.status == FAILED and client is None
    assert result.run_dir.parent == tmp_path
