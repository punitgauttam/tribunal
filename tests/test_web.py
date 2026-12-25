import json
import re
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.fakes import FakeModelClient, app_client_factory, default_responder, fake_config
from tests.samples import NEW_SHEET, V2_TEST_MODELS, judge_output, models_yaml
from tribunal.model_client import ModelsConfig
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


# --- two versions (spec v0.4 §5, §7; D-014) --------------------------------------------------------

def test_case_page_asks_for_a_version_and_preselects_none(tmp_path):
    _, client = make(tmp_path)
    html = client.get(f"/case/{CASE}").text
    radios = re.findall(r'<input type="radio" name="version" value="([^"]+)"([^>]*)>', html)
    assert [v for v, _ in radios] == ["v1-single", "v2-seven"]
    assert all("checked" not in attrs and "required" in attrs and "disabled" not in attrs for _, attrs in radios)
    text = visible_text(html)
    assert "Version 1" in text and "One model plays all seven roles." in text
    assert "Version 2" in text and "Seven different models, one per role." in text
    for model in V2_TEST_MODELS.values():
        assert model in html
    assert html.index('name="version"') < html.index("Run tribunal")


def test_home_run_form_also_asks_for_a_version(tmp_path):
    _, client = make(tmp_path)
    html = client.get("/").text
    form = html.split('action="/run"')[1].split("</form>")[0]
    assert 'value="v1-single"' in form and 'value="v2-seven"' in form


@pytest.mark.parametrize("data", [{"case_id": CASE}, {"case_id": CASE, "version": "split"},
                                  {"case_id": CASE, "version": "v3"}])
def test_run_without_a_valid_version_is_refused(tmp_path, data):
    app, client, built = make_no_model(tmp_path)
    resp = client.post("/run", data=data, follow_redirects=False)
    assert resp.status_code == 400 and "Choose a version" in resp.text and "No run was started" in resp.text
    assert_no_run(app, tmp_path, built)


def test_v2_with_a_shared_model_starts_no_run(tmp_path):
    built = []
    shared = dict(V2_TEST_MODELS, judge_b="fake/alpha:free")  # Jon Snow and Judge B share a model
    app = create_app(client_factory=lambda d, cfg: built.append(d), runs_base=tmp_path, key_check=lambda: True,
                     config_path=write_config(tmp_path, models_yaml(v2=shared)))
    client = TestClient(app)
    resp = client.post("/run", data={"case_id": CASE, "version": "v2-seven"}, follow_redirects=False)
    assert resp.status_code == 400
    text = visible_text(resp.text)
    assert "This version cannot run" in text and "jon_snow and judge_b share fake/alpha:free" in text
    assert "No run was started" in text
    assert_no_run(app, tmp_path, built)
    # the case page shows Version 2 as not runnable, and Version 1 still works
    html = client.get(f"/case/{CASE}").text
    assert re.search(r'value="v2-seven"[^>]*disabled', html) and "Cannot run:" in html
    assert not re.search(r'value="v1-single"[^>]*disabled', html)


def _run_and_open(app, client, version):
    run_id = start_run(app, client, version)
    wait_done(app, run_id)
    return run_id, client.get(f"/runs/{run_id}").text


def test_v1_run_uses_one_model_everywhere_and_says_so(tmp_path):
    app, client = make(tmp_path)
    run_id, html = _run_and_open(app, client, "v1-single")
    protocol = client.get(f"/runs/{run_id}/protocol.json").json()
    budget = client.get(f"/runs/{run_id}/budget.json").json()
    md = client.get(f"/runs/{run_id}/protocol.md").text
    calls = [json.loads(line) for line in client.get(f"/runs/{run_id}/calls.jsonl").text.splitlines()]
    assert protocol["status"] == "COMPLETE" and protocol["version"] == budget["version"] == "v1-single"
    assert set(protocol["models"].values()) == {"fake/single:free"} and budget["models"] == protocol["models"]
    assert {c["model"] for c in calls} == {"fake/single:free"}
    assert "Version: Version 1 (v1-single" in md and "| Jon Snow | fake/single:free |" in md
    assert 'data-version="v1-single"' in html and "Version 1 (v1-single" in visible_text(html)
    assert html.count('<tr data-role="') == 7


def test_v2_run_uses_seven_distinct_models_role_by_role(tmp_path):
    app, client = make(tmp_path)
    run_id, html = _run_and_open(app, client, "v2-seven")
    protocol = client.get(f"/runs/{run_id}/protocol.json").json()
    budget = client.get(f"/runs/{run_id}/budget.json").json()
    md = client.get(f"/runs/{run_id}/protocol.md").text
    calls = [json.loads(line) for line in client.get(f"/runs/{run_id}/calls.jsonl").text.splitlines()]
    assert protocol["status"] == "COMPLETE" and protocol["version"] == budget["version"] == "v2-seven"
    assert protocol["models"] == budget["models"] == V2_TEST_MODELS
    assert len(set(protocol["models"].values())) == 7 and len(budget["models_used"]) == 7
    for c in calls:  # every call went to its own role's model
        assert c["model"] == V2_TEST_MODELS[c["role"]]
    for rec in protocol["arguments"]:
        assert rec["model"] == V2_TEST_MODELS[rec["advocate"]]
    for rec in protocol["rulings"]:
        assert rec["model"] == V2_TEST_MODELS[rec["judge"]]
    assert "Version: Version 2 (v2-seven" in md
    for model in V2_TEST_MODELS.values():
        assert f"| {model} |" in md
    for role, model in V2_TEST_MODELS.items():
        assert re.search(rf'<tr data-role="{role}">.*?{re.escape(model)}', html, re.DOTALL)
    # the three rulings stay side by side and uncombined in both versions
    assert html.count('class="card ruling"') == 3 and not COMBINING.search(visible_text(html))


def test_history_labels_each_run_with_its_version(tmp_path):
    app, client = make(tmp_path)
    v1_id, _ = _run_and_open(app, client, "v1-single")
    time.sleep(1.1)  # run IDs are per second
    v2_id, _ = _run_and_open(app, client, "v2-seven")
    html = client.get("/history").text
    assert "<th>Version</th>" in html
    rows = {m.group(1): m.group(2) for m in re.finditer(
        r'<a href="/runs/(run-[^"]+)">.*?class="version-cell" data-version="([^"]*)"', html, re.DOTALL)}
    assert rows == {v1_id: "v1-single", v2_id: "v2-seven"}
    text = visible_text(html)
    assert "Version 1 (v1-single" in text and "Version 2 (v2-seven" in text


def test_compare_page_shows_latest_v1_and_v2_side_by_side_without_combining(tmp_path):
    app, client = make(tmp_path)
    html = client.get(f"/compare/{CASE}").text
    text = visible_text(html)
    assert "No runs of this case yet." in text
    assert f'href="/case/{CASE}"' in html
    assert '<table class="compare">' not in html
    v1_id, _ = _run_and_open(app, client, "v1-single")
    time.sleep(1.1)
    v2_id, _ = _run_and_open(app, client, "v2-seven")
    html = client.get(f"/compare/{CASE}").text
    text = visible_text(html)
    assert f"/runs/{v1_id}" in html and f"/runs/{v2_id}" in html
    assert html.index('data-version="v1-single"') < html.index('data-version="v2-seven"')
    assert html.count('class="judge-row"') == 3
    for judge in ("judge_a", "judge_b", "judge_c"):
        row = html.split(f'data-judge="{judge}"')[1].split("</tr>")[0]
        assert row.count('class="verdict"') == 2  # one verdict per version, each in its own cell
    for model in ["fake/single:free"] + list(V2_TEST_MODELS.values()):
        assert model in html
    assert "Tokens" in text and "Cost" in text and "Time" in text
    assert not COMBINING.search(text.replace("does not count, combine or score", ""))
    assert not re.search(r"agree|same verdict|differ", text, re.IGNORECASE)


COMPARE_VERDICTS = {
    "v1-single": {"judge_a": "JUSTIFIED", "judge_b": "NOT JUSTIFIED", "judge_c": "JUSTIFIED"},
    "v2-seven": {"judge_a": "NOT JUSTIFIED", "judge_b": "NOT JUSTIFIED", "judge_c": "JUSTIFIED"},
}


def make_versioned(tmp_path: Path):
    """Fake client whose judge verdicts depend on the version, so the two columns can be told apart."""
    def factory(run_dir: Path, config: ModelsConfig) -> FakeModelClient:
        def responder(role: str, messages: list[dict], n: int) -> str:
            if role.startswith("judge"):
                return json.dumps(judge_output(verdict=COMPARE_VERDICTS[config.version][role],
                                               tag=f"[[OUTPUT-OF-{role}]]"))
            return default_responder(role, messages, n)
        return FakeModelClient(run_dir, responder=responder,
                               config=fake_config(config.version, roles=dict(config.roles)))
    app = create_app(client_factory=factory, runs_base=tmp_path,
                     key_check=lambda: True, config_path=write_config(tmp_path))
    return app, TestClient(app)


def test_compare_page_shows_each_judges_ruling_for_both_versions_separately(tmp_path):
    app, client = make_versioned(tmp_path)
    v1_id, _ = _run_and_open(app, client, "v1-single")
    time.sleep(1.1)
    v2_id, _ = _run_and_open(app, client, "v2-seven")

    html = client.get(f"/compare/{CASE}").text
    header = html.split("<thead>")[1].split("</thead>")[0]
    assert re.findall(r'data-version="([^"]+)"', header) == ["v1-single", "v2-seven"]
    assert f'href="/runs/{v1_id}"' in html and f'href="/runs/{v2_id}"' in html

    rows = re.findall(r'<tr class="judge-row" data-judge="([^"]+)">(.*?)</tr>', html, re.DOTALL)
    assert [judge for judge, _ in rows] == ["judge_a", "judge_b", "judge_c"]
    for judge, row in rows:
        cells = re.findall(r"<td>(.*?)</td>", row, re.DOTALL)
        assert len(cells) == 2
        expected = [("v1-single", "fake/single:free"), ("v2-seven", V2_TEST_MODELS[judge])]
        for (version, model), cell in zip(expected, cells):
            assert re.findall(r'class="verdict">([^<]+)<', cell) == [COMPARE_VERDICTS[version][judge]]
            assert f'<span class="model">{model}</span>' in cell
    assert html.count('class="verdict"') == 6


def test_compare_page_contains_no_combined_verdict_majority_tally_or_score(tmp_path):
    app, client = make_versioned(tmp_path)
    _run_and_open(app, client, "v1-single")
    time.sleep(1.1)
    _run_and_open(app, client, "v2-seven")

    html = client.get(f"/compare/{CASE}").text
    raw = html.replace("does not count, combine or score", "")
    text = visible_text(raw)
    assert not COMBINING.search(text)
    assert not re.search(r"(class|id)=\"[^\"]*(majority|tally|score|combined|agreement|consensus)",
                         raw, re.IGNORECASE)
    rows = re.findall(r'<tr class="judge-row"[^>]*>(.*?)</tr>', html, re.DOTALL)
    assert len(rows) == 3
    assert html.split("<tbody>")[1].split("</tbody>")[0].count('class="verdict"') == sum(
        row.count('class="verdict"') for row in rows) == 6


def test_compare_page_unknown_case_is_404(tmp_path):
    _, client = make(tmp_path)
    assert client.get("/compare/NOPE-1").status_code == 404


def test_compare_page_with_only_one_version_keeps_table_and_per_cell_message(tmp_path):
    app, client = make(tmp_path)
    v1_id, _ = _run_and_open(app, client, "v1-single")
    html = client.get(f"/compare/{CASE}").text
    text = visible_text(html)
    assert '<table class="compare">' in html
    assert f"/runs/{v1_id}" in html
    assert "No Version 2 run of this case yet." in text
    assert "No runs of this case yet." not in text
    # the missing version's cells keep the per-cell placeholder
    assert html.count("No Version 2 run of this case yet.") == 1


def test_compare_page_no_runs_links_to_case(tmp_path):
    _, client = make(tmp_path)
    html = client.get(f"/compare/{CASE}").text
    text = visible_text(html)
    assert "No runs of this case yet." in text
    assert "no Version 1 or Version 2 runs" in text
    assert f'href="/case/{CASE}"' in html
    assert "Run this case" in text
    assert '<table class="compare">' not in html


def test_live_page_shows_the_version(tmp_path):
    started = threading.Event()

    def slow(role, messages, n):  # hold the first call so the live page is read while the run is active
        started.wait(5)
        return default_responder(role, messages, n)

    app, client = make(tmp_path, responder=slow)
    run_id = start_run(app, client, "v2-seven")
    html = client.get(f"/runs/{run_id}/live").text
    started.set()
    assert "Version 2 (v2-seven" in html and html.count('class="role-row"') == 7
    wait_done(app, run_id)


def test_live_page_shows_per_role_timer_and_four_minute_note(tmp_path):
    started = threading.Event()

    def slow(role, messages, n):
        started.wait(5)
        return default_responder(role, messages, n)

    app, client = make(tmp_path, responder=slow)
    run_id = start_run(app, client, "v1-single")
    html = client.get(f"/runs/{run_id}/live").text
    started.set()
    assert "A single call can take up to 4 minutes." in visible_text(html)
    assert html.count("A single call can take up to 4 minutes.") == 1
    assert html.count('class="role-time"') == 7
    assert 'data-status="waiting"' in html
    wait_done(app, run_id)


# --------------------------------------------------------------------------- design review fixes (DESIGN_REVIEW.md)


def test_budget_stop_card_explains_itself_and_does_not_just_say_run_again(tmp_path):
    # $0.0001 a fake call: a $0.00025 cap stops the fourth advocate (D-016).
    text = models_yaml().replace("settings:\n", "settings:\n  max_run_cost_usd: 0.00025\n")
    app, client = make(tmp_path, config_text=text)
    run_id, html = _run_and_open(app, client, "v1-single")
    page = visible_text(html)
    assert "FAILED" in page and "stopped by the budget cap" in page
    card = html.split('FAILED — Grey Worm')[1].split("</div>")[0]
    assert "not sent" in card and "per-run cost cap" in card
    assert "What to do:" in card and "config/models.yaml" in card and "Run the case again." not in card


def test_other_failures_still_say_run_again(tmp_path):
    app, client = make(tmp_path, responder=lambda r, m, n: "garbage")
    _, html = _run_and_open(app, client, "v1-single")
    assert "What to do:</strong> Run the case again." in html


def test_no_ambiguous_v1_wording_and_honest_time_and_cost_on_home(tmp_path):
    _, client = make(tmp_path)
    home = visible_text(client.get("/").text)
    assert "In v1" not in home and "In this release" in home
    assert "few minutes on free models" not in home and "$0.25" in home
    sheet = client.post("/charge-sheet", data={"charge_sheet": NEW_SHEET}).text
    assert "In v1" not in sheet and "In this release" in sheet


def test_history_admits_it_is_lost_on_restart(tmp_path):
    _, client = make(tmp_path)
    html = client.get("/history").text
    assert "No runs yet." in html and "until the server restarts" in html and "docs/runs/" in html


def test_live_page_says_when_updates_are_interrupted(tmp_path):
    js = (Path(__file__).resolve().parents[1] / "src/tribunal/web/static/live.js").read_text(encoding="utf-8")
    assert "source.onerror" in js and "readyState === EventSource.CLOSED" not in js  # shown while reconnecting too
    assert "fallback.hidden = true" in js  # and hidden again once events flow


def test_every_page_starts_with_the_doctype(tmp_path):
    # Review of T-17: a byte-order mark before {% extends %} was sent ahead of <!DOCTYPE html>.
    app, client = make(tmp_path)
    run_id, _ = _run_and_open(app, client, "v1-single")
    for url in ("/", f"/case/{CASE}", "/history", f"/compare/{CASE}", f"/runs/{run_id}", "/runs/nope"):
        assert client.get(url).text.startswith("<!DOCTYPE html>"), url
    for path in (Path(__file__).resolve().parents[1] / "src/tribunal/web").rglob("*.*"):
        if path.suffix in (".html", ".js", ".css"):
            assert not path.read_bytes().startswith(b"\xef\xbb\xbf"), path.name


def test_role_events_carry_the_server_start_time_for_the_live_timer(tmp_path):
    app, client = make(tmp_path)
    run_id = start_run(app, client, "v1-single")
    wait_done(app, run_id)
    running = [e for e in app.state.manager.get(run_id).events if e["type"] == "role" and e["status"] == "running"]
    assert len(running) == 7 and all(e["started_at"] for e in running)
