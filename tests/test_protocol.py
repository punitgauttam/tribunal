import json
import re
from pathlib import Path

from tests.fakes import FakeModelClient, HTTPFailure, default_responder
from tribunal.model_client import read_calls
from tribunal.protocol import CLOSING_LINE, list_runs, load_protocol
from tribunal.runner import Runner

CASE = "TRB-JS-001"
COMBINING = re.compile(r"majority|tally|unanim|consensus|overall|combined|average|score|\b[0-3] of 3\b|"
                       r"\b[0-3]\s*[-–/]\s*[0-3]\b|split decision|final verdict", re.IGNORECASE)


def run(tmp_path: Path, responder=default_responder):
    return Runner(CASE, runs_base=tmp_path,
                  client_factory=lambda d: FakeModelClient(d, responder=responder)).run()


def _keys(obj, out=None):
    out = set() if out is None else out
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.add(k)
            _keys(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _keys(v, out)
    return out


def test_files_written(tmp_path: Path):
    result = run(tmp_path)
    for name in ("protocol.json", "protocol.md", "budget.json", "calls.jsonl"):
        assert (result.run_dir / name).is_file(), name


def test_protocol_keeps_three_rulings_apart(tmp_path: Path):
    result = run(tmp_path)
    protocol, _ = load_protocol(result.run_dir)
    assert protocol["status"] == "COMPLETE"
    assert [r["judge"] for r in protocol["rulings"]] == ["judge_a", "judge_b", "judge_c"]
    assert all(r["ruling"]["verdict"] in ("JUSTIFIED", "NOT JUSTIFIED") for r in protocol["rulings"])
    assert len(protocol["arguments"]) == 4
    top_level = set(protocol)
    assert top_level == {"run_id", "case_id", "status", "error", "arrangement", "models", "started_at",
                         "finished_at", "charge_sheet", "arguments", "rulings"}
    assert not any(COMBINING.search(k) for k in _keys(protocol))


def test_markdown_has_no_combined_verdict(tmp_path: Path):
    result = run(tmp_path)
    md = (result.run_dir / "protocol.md").read_text(encoding="utf-8")
    assert "side by side" in md and CLOSING_LINE in md
    # The fake judges rule NOT/JUST/NOT: each verdict appears in its own column, nothing counts them.
    assert md.count("**NOT JUSTIFIED**") == 2 and md.count("**JUSTIFIED**") == 1
    for line in md.splitlines():
        if "model" in line.lower() or line.startswith("|") and "fake/model" in line:
            continue
        assert not COMBINING.search(line.replace("Facts", "")), line
    assert md.index("Arguments — Defence") < md.index("Arguments — Prosecution") < md.index("three rulings")


def test_budget_totals_equal_sum_of_calls(tmp_path: Path):
    def responder(role, messages, n):  # include a retry and a format retry
        if role == "tyrion_lannister" and n == 1:
            return HTTPFailure(429)
        if role == "judge_c" and n == 1:
            return "not json"
        return default_responder(role, messages, n)

    result = run(tmp_path, responder)
    _, budget = load_protocol(result.run_dir)
    calls = read_calls(result.run_dir)
    assert len(calls) == 9 == budget["totals"]["calls"]
    assert {c["call_id"] for c in calls} == {c["call_id"] for c in budget["calls"]}
    assert budget["totals"]["prompt_tokens"] == sum(c["prompt_tokens"] for c in calls)
    assert budget["totals"]["completion_tokens"] == sum(c["completion_tokens"] for c in calls)
    assert abs(budget["totals"]["cost_usd"] - sum(c["cost_usd"] for c in calls)) < 1e-9
    assert budget["totals"]["latency_ms"] == sum(c["latency_ms"] for c in calls)
    assert {"retry", "invalid_format", "ok"} <= {c["outcome"] for c in budget["calls"]}


def test_failed_run_protocol_shows_failure(tmp_path: Path):
    result = run(tmp_path, responder=lambda r, m, n: "garbage")
    protocol, _ = load_protocol(result.run_dir)
    assert protocol["status"] == "FAILED"
    assert all(r["ruling"] is None and r["failure"] for r in protocol["rulings"])
    md = (result.run_dir / "protocol.md").read_text(encoding="utf-8")
    assert "**Run status: FAILED**" in md and "**FAILED** — Judge A" in md
    assert "JUSTIFIED" not in md.replace("Allowed verdicts | JUSTIFIED or NOT JUSTIFIED", "")


def test_history_index(tmp_path: Path):
    a = run(tmp_path)
    b = run(tmp_path, responder=lambda r, m, n: "garbage")
    rows = list_runs(tmp_path)
    assert {r["run_id"] for r in rows} == {a.run_id, b.run_id}
    assert {r["status"] for r in rows} == {"COMPLETE", "FAILED"}


def test_cli_refuses_without_key(monkeypatch, capsys):
    from tribunal import __main__ as cli
    monkeypatch.setattr(cli, "load_dotenv", lambda *a, **k: None)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    assert cli.main(["run", CASE]) == 2
    assert "OPENROUTER_API_KEY is not set" in capsys.readouterr().err


def test_cli_list(tmp_path, monkeypatch, capsys):
    from tribunal import __main__ as cli
    monkeypatch.setenv("TRIBUNAL_RUNS_DIR", str(tmp_path))
    assert cli.main(["list"]) == 0
    out = capsys.readouterr().out
    assert CASE in out and "No runs yet." in out


def test_protocol_json_is_valid_json(tmp_path: Path):
    result = run(tmp_path)
    json.loads((result.run_dir / "budget.json").read_text(encoding="utf-8"))
