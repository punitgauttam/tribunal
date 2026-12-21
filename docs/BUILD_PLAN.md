# Build plan

Each turn is one agent task. Before each turn: `git add -A && git commit -m "..."`. After each turn: run the checks, add an entry to `docs/AUDIT_TRAIL.md`, commit.

Paste the **Prompt** text to the coding agent as written. Each one is small enough to check in a few minutes.

---

## Turn 1 — Case loader (spec §3, §4 step 1)

**Prompt:**
> Read AGENTS.md and docs/SPECIFICATION.md. Implement `src/tribunal/case_loader.py`: load a case folder from `case/<CASE_ID>/`, parse YAML front matter of advocate and judge files, and validate: one charge sheet, rules, output formats, exactly 4 advocates (2 defence, 2 prosecution), exactly 3 judges. Raise a clear `CaseError` on any problem. Add `tests/test_case_loader.py` covering the real TRB-JS-001 folder and at least three invalid folders built in a temp dir. Add `pyproject.toml` so `src/` is importable in tests. Run `pytest -q` and report.

**Check:** tests pass; loading TRB-JS-001 returns 4 advocates and 3 judges with the right sides.

## Turn 2 — Output formats (spec §4 steps 3 and 6)

**Prompt:**
> Implement `src/tribunal/formats.py` with JSON schemas and validators for advocate output (position, argument with exactly 3 points, strongest_point_against, doubt, closing ≤ 120 words) and judge output (verdict exactly "JUSTIFIED" or "NOT JUSTIFIED", main_principle, reasons ≥ 2, strongest_objection, doubt). Validators return a list of human-readable errors. Add `tests/test_formats.py` with valid and invalid examples. Run `pytest -q`.

## Turn 3 — The one model client (spec §5, §6)

**Prompt:**
> Implement `src/tribunal/model_client.py`: one class `ModelClient` that calls OpenRouter chat completions with httpx, reading `OPENROUTER_API_KEY` from the environment. Each call takes role, model and messages, asks for JSON output, has a 90 s timeout and one retry on network error/429/5xx, and appends one line to `runs/<run_id>/calls.jsonl` with model, role, prompt and completion tokens, cost, latency in ms, outcome, raw messages and raw response. Never log the key. Read model per role from `config/models.yaml`. Add `tests/fakes.py` with a `FakeModelClient` with the same interface, and a test that no file outside model_client.py references openrouter.ai or imports httpx. Run `pytest -q`.

## Turn 4 — Prompts and runner (spec §4)

**Prompt:**
> Implement `src/tribunal/prompts.py` (builds messages for each advocate and judge exactly as in spec §4) and `src/tribunal/runner.py` (the fixed sequence: 4 advocates separately, validate with one retry, stop if any fail, then 3 judges separately with all 4 arguments, validate with one retry, set status COMPLETE/PARTIAL/FAILED). Add tests with the fake client proving: no advocate prompt contains another advocate's output; no judge prompt contains another judge's output; a garbage response leads to FAILED, never a verdict. Run `pytest -q`.

## Turn 5 — Protocol and budget files (spec §6)

**Prompt:**
> Implement `src/tribunal/protocol.py`: write `protocol.json`, `protocol.md` and `budget.json` into `runs/<run_id>/`. The protocol shows the three rulings separately; there is no field or sentence combining verdicts. Budget totals must equal the sum of calls in calls.jsonl. Add a CLI `python -m tribunal run TRB-JS-001`. Add tests. Run `pytest -q`.

**Check:** one real run from the command line with a free model; commit its protocol and budget under `docs/runs/` as evidence.

## Turn 6 — Web app (spec §7)

**Prompt:**
> Implement the web interface in `src/tribunal/web/` exactly as spec §7: home, case view, live progress with SSE, protocol page with the three rulings side by side in equal columns, arguments grouped by side, budget, history from `runs/index.db`, and the error states in §7.1 and §7.4. No combined verdict anywhere. Add route tests with the fake client. Run `pytest -q`.

## Turn 7 — Deploy (spec §8)

**Prompt:**
> Add `render.yaml` and a start command for Uvicorn so the app runs on Render's free web service, reading `OPENROUTER_API_KEY` from the environment. Update README with deploy steps. Do not add secrets.

**Check:** deployed URL runs TRB-JS-001 end to end; add the URL to README.

## Turn 8 — Model arrangements (spec §5)

Step 2 (advocates vs judges on different models) and step 3 (up to 7 models). Run each once, commit protocols and budgets under `docs/runs/`, and record what changed in `docs/DECISIONS.md`.
