import json
import re
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.fakes import FakeModelClient, app_client_factory, default_responder
from tests.samples import NEW_SHEET, V2_TEST_MODELS, judge_output, models_yaml
from tribunal.web.app import create_app

CASE = "TRB-JS-001"
COMBINING = re.compile(r"majority|tally|unanim|consensus|combined verdict|overall verdict|score|"
                       r"\b[0-3] of 3\b|[0-3]\s*[-–]\s*[0-3] (split|ruling|decision)", re.IGNORECASE)


def write_config(tmp_path: Path, text: str | None = None) -> Path:
    path = tmp_path / "config" / "models.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text if text is not None else models_yaml(), encoding="utf-8")
    return path


def make(tmp_path: Path, responder=default_responder, key=True, config_text: str | None = None):
    app = create_app(client_factory=app_client_factory(responder), runs_base=tmp_path,
                     key_check=lambda: key, config_path=write_config(tmp_path, config_text))
    return app, TestClient(app)


def wait_done(app, run_id: str, timeout: float = 10.0):
    live = app.state.manager.get(run_id)
    end = time.time() + timeout
    while not live.done and time.time() < end:
        time.sleep(0.02)
    assert live.done


def start_run(app, client, version: str = "v1-single") -> str:
    resp = client.post("/run", data={"case_id": CASE, "version": version}, follow_redirects=False)
    assert resp.status_code == 303, resp.text
    match = re.match(r"^/runs/(run-[^/]+)/live$", resp.headers["location"])
    assert match
    return match.group(1)


def visible_text(html: str) -> str:
    html = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.DOTALL)
    return re.sub(r"<[^>]+>", " ", html)


def test_home(tmp_path):
    _, client = make(tmp_path)
    html = client.get("/").text
    assert "Four advocates argue. Three judges rule alone. You decide." in html
    assert f'<option value="{CASE}" selected>' in html
    assert "Run tribunal" in html and "disabled" not in html.split("Run tribunal")[0].split("<button")[-1]


def test_case_view_shows_everything_sent(tmp_path):
    _, client = make(tmp_path)
    html = client.get(f"/case/{CASE}").text
    for name in ("Jon Snow", "Tyrion Lannister", "Daenerys Targaryen", "Grey Worm", "Judge A", "Judge B",
                 "Judge C", "Duty and Right", "Harm and Liberty", "Power and Responsibility"):
        assert name in html
    assert "Agreed factual record" in html and "What counts as evidence" in html


def test_unknown_case(tmp_path):
    _, client = make(tmp_path)
    assert client.get("/case/NOPE-1").status_code == 404


def test_no_key_error_page_and_no_run(tmp_path):
    _, client = make(tmp_path, key=False)
    home = client.get("/").text
    assert "No API key configured" in home
    resp = client.post("/run", data={"case_id": CASE, "version": "v1-single"}, follow_redirects=False)
    assert resp.status_code == 503 and "No API key configured" in resp.text
    assert not any(p.name.startswith("run-") for p in tmp_path.iterdir())


def test_complete_run_flow(tmp_path):
    app, client = make(tmp_path)
    run_id = start_run(app, client)
    live_html = client.get(f"/runs/{run_id}/live").text
    assert live_html.count('class="role-row"') == 7 and "/static/live.js" in live_html
    wait_done(app, run_id)

    stream = client.get(f"/runs/{run_id}/events").text
    events = [json.loads(line[6:]) for line in stream.splitlines() if line.startswith("data: ")]
    roles_done = {e["role"] for e in events if e["type"] == "role" and e["status"] == "done"}
    assert len(roles_done) == 7 and events[-1]["type"] == "done" and events[-1]["status"] == "COMPLETE"

    html = client.get(f"/runs/{run_id}").text
    assert "banner-complete" in html
    assert html.count('class="card ruling"') == 3
    assert html.count('class="verdict"') == 3
    order = [html.index(f'data-judge="{j}"') for j in ("judge_a", "judge_b", "judge_c")]
    assert order == sorted(order)
    assert html.index("Defence") < html.index("Prosecution")
    assert "The judges have ruled. The judgment is yours." in html
    assert not COMBINING.search(visible_text(html))
    for name in ("protocol.md", "budget.json"):
        assert f"/runs/{run_id}/{name}" in html
        assert client.get(f"/runs/{run_id}/{name}").status_code == 200


def test_failed_run_is_shown_as_failure(tmp_path):
    app, client = make(tmp_path, responder=lambda r, m, n: "no json here")
    run_id = start_run(app, client)
    wait_done(app, run_id)
    html = client.get(f"/runs/{run_id}").text
    assert "banner-failed" in html and "It produced no verdict" in html
    assert 'class="verdict"' not in html
    assert html.count('class="failure-card"') == 7  # 4 advocates + 3 judges not run
    assert "The judges have ruled" not in html
    text = visible_text(html).replace("JUSTIFIED or NOT JUSTIFIED", "")
    assert "JUSTIFIED" not in text


def test_partial_run_shows_failure_card_in_place(tmp_path):
    def responder(role, messages, n):
        return json.dumps(judge_output(verdict="BOTH")) if role == "judge_b" else default_responder(role, messages, n)

    app, client = make(tmp_path, responder=responder)
    run_id = start_run(app, client)
    wait_done(app, run_id)
    html = client.get(f"/runs/{run_id}").text
    assert "banner-partial" in html
    assert html.count('class="verdict"') == 2 and html.count('class="failure-card"') == 1
    b = html.split('data-judge="judge_b"')[1].split("</article>")[0]
    assert "FAILED — Judge B" in b and "invalid format" in b


def test_second_run_is_refused_while_running(tmp_path):
    gate = threading.Event()

    def slow(role, messages, n):
        gate.wait(5)
        return default_responder(role, messages, n)

    app, client = make(tmp_path, responder=slow)
    run_id = start_run(app, client)
    assert "disabled" in client.get("/").text.split("Run tribunal")[0].split("<button")[-1]
    second = client.post("/run", data={"case_id": CASE, "version": "v1-single"}, follow_redirects=False)
    assert second.status_code == 409 and "already in progress" in second.text
    assert client.get(f"/runs/{run_id}", follow_redirects=False).status_code == 303
    gate.set()
    wait_done(app, run_id)
    assert len([p for p in tmp_path.iterdir() if p.name.startswith("run-")]) == 1


def test_history(tmp_path):
    app, client = make(tmp_path)
    assert "No runs yet." in client.get("/history").text
    run_id = start_run(app, client)
    wait_done(app, run_id)
    html = client.get("/history").text
    assert run_id in html and "COMPLETE" in html and "$" in html


@pytest.mark.parametrize("path", ["/runs/nope", "/runs/../../etc/live", "/runs/run-20261221-000000-X/secret.txt",
                                  "/runs/run-20261221-000000-X/protocol.md"])
def test_bad_paths_are_404(tmp_path, path):
    _, client = make(tmp_path)
    assert client.get(path).status_code == 404


def test_module_app_starts_without_key(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    import tribunal.web.app as web
    monkeypatch.setattr(web, "load_dotenv", lambda *a, **k: None)
    app = web.create_app()
    client = TestClient(app)
    assert client.get("/healthz").json()["api_key_configured"] is False
    assert "No API key configured" in client.get("/").text


# --- pasted charge sheets (spec §3): checked, never run -------------------------------------------


def make_no_model(tmp_path: Path):
    """App whose fake client factory fails the test if any model client is ever built."""
    built = []

    def factory(d):
        built.append(d)
        return FakeModelClient(d)

    app = create_app(client_factory=lambda d, cfg: factory(d), runs_base=tmp_path, key_check=lambda: True)
    return app, TestClient(app), built


def assert_no_run(app, tmp_path: Path, built: list):
    assert app.state.manager.active is None and not app.state.manager.recent
    assert built == []
    assert not any(p.name.startswith("run-") for p in tmp_path.iterdir())


def test_home_has_paste_form(tmp_path):
    _, client = make(tmp_path)
    html = client.get("/").text
    assert 'action="/charge-sheet"' in html and 'name="charge_sheet"' in html


def test_invalid_charge_sheet_lists_problems_and_starts_no_run(tmp_path):
    app, client, built = make_no_model(tmp_path)
    resp = client.post("/charge-sheet", data={"charge_sheet": "Jon did a bad thing. Was he right?"})
    assert resp.status_code == 400
    text = visible_text(resp.text)
    assert "Charge sheet is invalid" in text and "No run was started" in text
    for label in ("Case ID: missing", "Question: missing", "Allowed verdicts: missing",
                  "Agreed facts: missing", "Open questions: missing"):
        assert label in text
    assert "Profiles needed" not in text
    assert_no_run(app, tmp_path, built)


def test_empty_charge_sheet_is_refused(tmp_path):
    app, client, built = make_no_model(tmp_path)
    resp = client.post("/charge-sheet", data={"charge_sheet": ""})
    assert resp.status_code == 400 and "the charge sheet is empty" in resp.text
    assert_no_run(app, tmp_path, built)


def test_valid_charge_sheet_without_profiles_says_profiles_needed(tmp_path):
    app, client, built = make_no_model(tmp_path)
    resp = client.post("/charge-sheet", data={"charge_sheet": NEW_SHEET})
    assert resp.status_code == 422
    text = visible_text(resp.text)
    assert "Profiles needed for this case" in text and "No run was started" in text
    assert "TRB-XY-002" in text and "case/TRB-XY-002/" in text
    assert "four advocate profiles" in text and "three judge profiles" in text
    assert "already exists" not in text
    # never anything that looks like a run or a verdict
    for word in ("COMPLETE", "PARTIAL", "/runs/", "Verdict", "The judges have ruled"):
        assert word not in resp.text
    assert not COMBINING.search(text)
    assert_no_run(app, tmp_path, built)


def test_pasted_official_sheet_is_not_run_from_paste(tmp_path):
    app, client, built = make_no_model(tmp_path)
    sheet = (Path(__file__).resolve().parents[1] / "case" / CASE / "charge_sheet.md").read_text(encoding="utf-8")
    resp = client.post("/charge-sheet", data={"charge_sheet": sheet})
    assert resp.status_code == 422
    text = visible_text(resp.text)
    assert "Profiles needed" in text and "already exists" in text and "pick it on the home page" in text
    assert_no_run(app, tmp_path, built)


def test_pasted_text_is_escaped(tmp_path):
    _, client, _ = make_no_model(tmp_path)
    resp = client.post("/charge-sheet", data={"charge_sheet": "<script>alert(1)</script>"})
    assert resp.status_code == 400
    assert "<script>alert(1)</script>" not in resp.text and "&lt;script&gt;" in resp.text


def test_paste_works_without_key_and_still_starts_no_run(tmp_path):
    app = create_app(client_factory=lambda d, cfg: pytest.fail("no model client may be built"), runs_base=tmp_path,
                     key_check=lambda: False)
    resp = TestClient(app).post("/charge-sheet", data={"charge_sheet": NEW_SHEET})
    assert resp.status_code == 422 and "Profiles needed for this case" in resp.text
    assert app.state.manager.active is None and list(tmp_path.iterdir()) == []



# --- call-log download (spec §6, §9) ---------------------------------------------------------------

SECRET = "sk-or-v1-THIS-IS-A-TEST-SECRET"


def test_calls_jsonl_download_lets_isolation_be_checked(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", SECRET)
    app, client = make(tmp_path)
    run_id = start_run(app, client)
    wait_done(app, run_id)
    html = client.get(f"/runs/{run_id}").text
    assert f'href="/runs/{run_id}/calls.jsonl"' in html and "Download calls.jsonl" in html

    resp = client.get(f"/runs/{run_id}/calls.jsonl")
    assert resp.status_code == 200 and resp.headers["content-type"].startswith("application/x-ndjson")
    assert f'filename="{run_id}-calls.jsonl"' in resp.headers["content-disposition"]
    calls = [json.loads(line) for line in resp.text.splitlines()]
    budget = client.get(f"/runs/{run_id}/budget.json").json()
    assert len(calls) == len(budget["calls"]) == 7
    assert SECRET not in resp.text and "authorization" not in resp.text.lower()
    # isolation can be checked from the download: no judge request holds another judge's output
    for c in calls:
        sent = json.dumps(c["request"]["messages"])
        if c["role"].startswith("judge"):
            others = {"judge_a", "judge_b", "judge_c"} - {c["role"]}
            assert not any(f"[[OUTPUT-OF-{o}]]" in sent for o in others)


def test_calls_jsonl_download_never_contains_key_or_authorization(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", SECRET)
    app, client = make(tmp_path)
    run_id = start_run(app, client)
    wait_done(app, run_id)
    with (tmp_path / run_id / "calls.jsonl").open("a", encoding="utf-8") as fh:  # simulate a leaky log line
        fh.write(json.dumps({"role": "judge_a", "request": {"headers": {"Authorization": f"Bearer {SECRET}"}},
                             "raw_response": {"error": {"message": f"invalid key {SECRET}"}}}) + "\n")
    text = client.get(f"/runs/{run_id}/calls.jsonl").text
    assert SECRET not in text and "Bearer" not in text and "[REDACTED]" in text


def test_no_calls_link_when_run_has_no_call_log(tmp_path):
    app, client = make(tmp_path)
    run_id = start_run(app, client)
    wait_done(app, run_id)
    (tmp_path / run_id / "calls.jsonl").unlink()
    assert "calls.jsonl" not in client.get(f"/runs/{run_id}").text
    assert client.get(f"/runs/{run_id}/calls.jsonl").status_code == 404


def test_healthz_reports_deployed_commit_and_never_the_key(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-v1-THIS-IS-A-TEST-SECRET")
    monkeypatch.setenv("RENDER_GIT_COMMIT", "dad2eab0123456789abcdef0123456789abcdef0")
    _, client = make(tmp_path)
    resp = client.get("/healthz")
    assert resp.json()["commit"] == "dad2eab" and "sk-or" not in resp.text
    monkeypatch.delenv("RENDER_GIT_COMMIT")
    assert client.get("/healthz").json()["commit"] is None
