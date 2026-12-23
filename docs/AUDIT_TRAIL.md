# Audit trail

> Most of the build was done on 21 December 2026 on a compressed schedule, with the Dean's approval (placement preparation). Later commits add deployment evidence, arrangement comparisons and refinements.

One entry per agent turn. Each links the specification section it serves, what the agent was asked, what it did, and how the result was checked. The matching commit hash goes in the entry.

Format:

```
### T-NN · YYYY-MM-DD · <short title>
Spec: §x.y
Agent: <OpenCode + model>
Asked: <the instruction, or a link to it under docs/prompts/>
Did: <files changed, in 2–4 lines>
Checked: <tests run and result; manual checks>
Result: accepted | changed | rejected (why)
Commit: <hash>
```

---

### T-00 · 2026-12-21 · Specification, context file and case pack
Spec: all
Agent: none (written by the team)
Asked: —
Did: Added `docs/SPECIFICATION.md`, `AGENTS.md`, `docs/DECISIONS.md`, `docs/BUILD_PLAN.md`, the TRB-JS-001 case files, `.gitignore`, `.env.example`, `requirements.txt`.
Checked: Case files compared line by line with the course asset pack (version 1.0).
Result: accepted
Commit: e850c42

### T-01 · 2026-12-21 · Case loader
Spec: §3, §4 step 1
Agent: Claude Code (Claude Opus 5.5)
Asked: Turn 1 of `docs/BUILD_PLAN.md` — implement `src/tribunal/case_loader.py` (load `case/<CASE_ID>/`, parse front matter, validate 1 charge sheet, rules, output formats, 4 advocates (2+2), 3 judges, raise `CaseError`), add `tests/test_case_loader.py` with the real folder and ≥3 invalid temp folders, add `pyproject.toml`.
Did: Added `case_loader.py` (`Case`/`Profile` dataclasses, `load_case`, `list_cases`, case-ID pattern check against path traversal, fixed role order defence→prosecution and judges A→C), `pyproject.toml` (src layout, pytest pythonpath), project paths in `tribunal/__init__.py`. Before the first commit `.gitignore` was changed from `runs/` to `/runs/`, because the old pattern also hid `docs/runs/`, which spec §6 says must be committed.
Checked: `python -m pytest -q` → 16 passed (real case, copy, missing folder, bad IDs, missing rules, 3 advocates, unbalanced sides, 4 judges, no front matter, bad side, duplicate IDs, CRLF files).
Result: accepted
Commit: 097cc59

### T-02 · 2026-12-21 · Output formats
Spec: §4 steps 3 and 6
Agent: Claude Code (Claude Opus 5.5)
Asked: Turn 2 of `docs/BUILD_PLAN.md` — implement `src/tribunal/formats.py` with JSON schemas and validators for advocate output (position, argument with exactly 3 points, strongest_point_against, doubt, closing ≤ 120 words) and judge output (verdict exactly "JUSTIFIED"/"NOT JUSTIFIED", main_principle, reasons ≥ 2, strongest_objection, doubt), returning human-readable errors; add `tests/test_formats.py`.
Did: Added `formats.py` (`ADVOCATE_SCHEMA`, `JUDGE_SCHEMA`, `parse_json_output` that only tolerates a ```json fence, `validate_advocate`, `validate_judge`, `clean_*` that keep only the format's fields so no extra field such as a tally can leak into the protocol). Each argument point and each reason carries its own `facts`; objections carry `objection` + `answer`. Added `tests/samples.py` and `tests/test_formats.py`.
Checked: `python -m pytest -q` → 53 passed (missing fields, closing 121 vs 120 words, 0/2/4 points, 9 near-miss verdicts such as "justified", " JUSTIFIED", "PARTLY JUSTIFIED", 1 reason, garbage JSON).
Result: accepted
Commit: 38c739e

### T-03 · 2026-12-21 · The one model client
Spec: §5, §6
Agent: Claude Code (Claude Opus 5.5)
Asked: Turn 3 of `docs/BUILD_PLAN.md` — implement `src/tribunal/model_client.py` (one `ModelClient`, OpenRouter chat completions via httpx, key from the environment, JSON output, 90 s timeout, one retry on network error/429/5xx, one line per call in `runs/<run_id>/calls.jsonl` with model, role, tokens, cost, latency, outcome, raw messages and response, never log the key, model per role from `config/models.yaml`); add `tests/fakes.py` (`FakeModelClient`) and a test that no other file references openrouter.ai or imports httpx.
Did: Added `model_client.py`: `load_models_config` (resolves a model for every role), `ModelClient.complete(role, messages, validator=)` which logs every HTTP attempt (outcome `ok` / `invalid_format` / `retry` / `error`), keeps the provider's reason for errors, sends the key only in the Authorization header. `tests/fakes.py` subclasses the client and replaces only `_send`, so tests run the real retry/validation/logging code with no network.
Checked: `python -m pytest -q` → 66 passed (logging fields, 429 retry then ok, two failures → error, 400 not retried, invalid format, missing key, key absent from request body and calls.jsonl, real config resolves 7 roles, single-client grep check). Live smoke test of one call through the client: `z-ai/glm-5.3:free` and `google/gemma-4-31b-it:free` returned HTTP 429 "temporarily rate-limited upstream"; `nvidia/nemotron-3.5-super-vl:free` and `prime-intellect/intellect-4:free` answered valid JSON.
Result: accepted
Commit: 3d12c6c

### T-04 · 2026-12-21 · Prompts and runner
Spec: §4
Agent: Claude Code (Claude Opus 5.5)
Asked: Turn 4 of `docs/BUILD_PLAN.md` — implement `src/tribunal/prompts.py` (messages for each advocate and judge exactly as spec §4) and `src/tribunal/runner.py` (4 advocates separately, validate with one retry, stop if any fail, then 3 judges separately with all 4 arguments, validate with one retry, status COMPLETE/PARTIAL/FAILED); tests with the fake client for advocate isolation, judge isolation, and garbage → FAILED.
Did: `prompts.py`: advocate prompt = rules + own profile + advocate format (+ JSON schema) + charge sheet; judge prompt = rules + own profile + judge format + charge sheet + all four validated arguments labelled by name and side; format-retry prompt adds only the role's own bad reply and the errors. Isolation is structural (builders take no other output / no rulings). `runner.py`: `Runner` runs advocates one by one, judges in parallel threads, records a `Failure` (invalid_format / provider_error / timeout / not_run / internal_error) instead of any output when a role fails, emits progress events for the live page, and turns any unexpected exception into a FAILED run.
Checked: `python -m pytest -q` → 78 passed. New tests: complete run (7 calls logged), no advocate prompt contains any tagged output, no judge prompt contains another judge's tagged ruling while each contains all four arguments, rules in every prompt, garbage → FAILED with judges never called, format retry recovers, one bad judge → PARTIAL, all judges 503 → FAILED, one advocate 429 → FAILED before judges, invalid case / path-traversal ID → FAILED with no client created.
Result: accepted
Commit: e6acbaa

### T-05 · 2026-12-21 · Protocol and budget files, CLI
Spec: §6
Agent: Claude Code (Claude Opus 5.5)
Asked: Turn 5 of `docs/BUILD_PLAN.md` — implement `src/tribunal/protocol.py` writing `protocol.json`, `protocol.md` and `budget.json` into `runs/<run_id>/`, rulings shown separately with no field or sentence combining verdicts, budget totals equal to the sum of calls in calls.jsonl; add the CLI `python -m tribunal run TRB-JS-001`; add tests.
Did: `protocol.py` builds protocol.json (status, arrangement, models, charge sheet, 4 arguments, 3 rulings each with `ruling` or `failure`), protocol.md (charge sheet → arguments by side → the three rulings as three equal columns → budget table → closing line), budget.json built only from calls.jsonl, and the SQLite history index `runs/index.db`. The runner writes them at the end of every run, including failed ones. `__main__.py` adds `run <CASE_ID>` and `list`; it loads `.env` with python-dotenv and refuses to start without a key.
Checked: `python -m pytest -q` → 87 passed. New tests: four files written; protocol keys fixed and no key/line matches majority/tally/consensus/score/"2 of 3"/"2-1"; verdicts appear once per column; budget totals equal the sums over calls.jsonl with a 429 retry and a format retry in the mix (9 calls); FAILED run shows failure cards and no verdict; history index; CLI without key exits 2. The real run is recorded under Step 3 (R-01) after T-07.
Result: accepted
Commit: ec0929d

### T-06 · 2026-12-21 · Web app
Spec: §7, §8
Agent: Claude Code (Claude Opus 5.5)
Asked: Turn 6 of `docs/BUILD_PLAN.md` — implement the web interface in `src/tribunal/web/` exactly as spec §7: home, case view, live progress with SSE, protocol page with the three rulings side by side in equal columns, arguments grouped by side, budget, history from `runs/index.db`, and the error states of §7.1 and §7.4; no combined verdict anywhere; route tests with the fake client. Also asked (session brief): download links for protocol.md and budget.json, judge columns stacked on mobile, a red FAILED banner.
Did: `web/app.py` (`create_app` factory; `RunManager` runs one case at a time in a background thread; routes `/`, `/case/{id}`, `POST /run`, `/runs/{id}/live`, `/runs/{id}/events` (SSE), `/runs/{id}`, downloads, `/history`, `/healthz`; run IDs checked against a pattern). Templates: home, case view (all text sent to models), live progress (7 rows waiting/running/done/failed + elapsed time, `static/live.js`), protocol (status banner — FAILED is solid red; three equal `.ruling` cards A, B, C with failure cards in place; Defence | Prosecution; collapsed charge sheet; budget + downloads; closing line), history ("No runs yet."), error page. CSS grid `repeat(3, minmax(0,1fr))`, stacked below 860 px. Added `python-multipart==0.0.20` (needed for form posts).
Checked: `python -m pytest -q` → 101 passed. New route tests: home/case view, missing key → 503 page and no run folder, full run flow over SSE (7 roles done + done event), protocol has exactly 3 ruling cards in order A-B-C, no majority/tally/score/"2 of 3" text, downloads 200; garbage run → red banner, 7 failure cards, no verdict text; one bad judge → PARTIAL with the failure card in Judge B's column; second run refused with 409 while one runs; history; bad paths 404; module app starts with no key. Side note: a first real CLI run (`run-20261221-084144-TRB-JS-001`) hit HTTP 429 "rate-limited upstream" on `z-ai/glm-5.3:free` for 3 of 4 advocates, and was correctly recorded as FAILED with the judges not run.
Result: accepted
Commit: e090698

### T-07 · 2026-12-21 · Deploy configuration
Spec: §8
Agent: Claude Code (Claude Opus 5.5)
Asked: Turn 7 of `docs/BUILD_PLAN.md` — add `render.yaml` and a Uvicorn start command so the app runs on Render's free web service, reading `OPENROUTER_API_KEY` from the environment; update README with deploy steps; no secrets.
Did: Added `render.yaml` (free Python web service, build `pip install -r requirements.txt`, start `uvicorn tribunal.web.app:app --host 0.0.0.0 --port $PORT --app-dir src`, health check `/healthz`, `OPENROUTER_API_KEY` with `sync: false`, Python 3.11.9). README: local run commands, CLI, deploy steps. `tests/test_deploy.py`: blueprint shape, key has no value, requirements pinned, no `.env` / `CLAUDE.md` / `.claude/` / real-looking OpenRouter key tracked by git.
Checked: `python -m pytest -q` → first 103 passed, 1 failed: the secret scan matched the bare key prefix written in this audit entry (false positive), and commit 6a2b27e went in before the result was read. Fixed by matching only the shape of a real key (`sk-or-v1-` + 32+ hex chars) → 104 passed. Manual: fresh `git clone` (no `.env`) started with the exact start command and the key unset → `/healthz` `{"ok":true,"api_key_configured":false}`, home shows "No API key configured", `POST /run` → 503 and no run, `/history` "No runs yet.", case view and CSS 200.
Deployed URL: **https://tribunal-qf0m.onrender.com** (Render Blueprint applied by the team, 2026-12-21). Live check with curl: `/healthz` 200 `{"ok":true,"api_key_configured":true}`, `/` 200 with the tagline, `/case/TRB-JS-001` 200, `/history` 200 "No runs yet.". First real run on the deployed app, `run-20261221-095828-TRB-JS-001`: FAILED, every call HTTP 401 "Missing Authentication header" from OpenRouter, so the key value set on Render was not accepted (the same code authenticates locally). The protocol page showed the red FAILED banner and 7 failure cards, no verdict. Evidence: `docs/runs/run-20261221-095828-TRB-JS-001/`. Follow-up in T-09.
Result: accepted
Commit: 6a2b27e

### R-01 · 2026-12-21 · First real run (step 1: one model for all roles)
Spec: §4, §6, §9 (end-to-end, budget complete)
Agent: Claude Code (Claude Opus 5.5)
Asked: Step 3 of the session brief — run `python -m tribunal run TRB-JS-001` for real, check the output by hand against the spec, commit protocol and budget under `docs/runs/`.
Did: Two runs on `z-ai/glm-5.3:free` failed with upstream HTTP 429 (shown as FAILED, judges not run, reasons kept). Switched the default to `nvidia/nemotron-3.5-super-vl:free` (D-007) and restructured `config/models.yaml` around the `arrangement` key (tests added for the switch). Run `run-20261221-084810-TRB-JS-001` → COMPLETE. Evidence: `docs/runs/run-20261221-084810-TRB-JS-001/` (COMPLETE) and `docs/runs/run-20261221-084642-TRB-JS-001/` (FAILED, real provider errors).
Checked (by hand, script over the run files): 4 arguments valid (3 points each; closings 96/105/84/99 words); verdicts exactly `NOT JUSTIFIED` (A), `JUSTIFIED` (B), `NOT JUSTIFIED` (C); in the logged requests, no judge prompt contains another judge's principle or doubt, every judge prompt contains all four closings, and no advocate prompt contains another closing; budget totals equal the sums over calls.jsonl (8 calls; 27 055 prompt + 28 161 completion tokens; cost $0.00; model time 572.0 s; wall time 461 s); Daenerys's first reply had 4 points → `invalid_format`, format retry → `ok`; protocol.md has no majority/tally/consensus/"n of 3" text. Judge C took 130 s (see D-008). `python -m pytest -q` → 106 passed.
Result: accepted
Commit: e9fcfb3

### T-08 · 2026-12-21 · Model arrangements (step 2)
Spec: §5
Agent: Claude Code (Claude Opus 5.5)
Asked: Turn 8 of `docs/BUILD_PLAN.md` (step 2 part) and Step 4 of the session brief — advocates on one free model, judges on another, switchable through the `arrangement` key in `config/models.yaml`; run it once, commit the evidence under `docs/runs/`, compare steps 1 and 2 in `docs/DECISIONS.md`.
Did: `config/models.yaml`: `models` aliases + `arrangements` (`single-model`, `split`), per-role override kept for step 3. `load_models_config(arrangement=)` and CLI `--arrangement`. `ModelClient` now streams the response and enforces `call_deadline_seconds` (240 s) per attempt, after a free provider held a call open for 9 minutes (D-008). Final split: advocates `nvidia/nemotron-3.5-lightning:free`, judges `nvidia/nemotron-3.5-super-vl:free` (D-009). Evidence in `docs/runs/` with an index (`docs/runs/README.md`). Step 3 (up to 7 models) is supported by config but not run: no third free model stayed reliable today.
Checked: `python -m pytest -q` → 109 passed (new: arrangement switch, unknown arrangement, override, real config split uses two models, deadline cuts off a keep-alive-only provider). Real runs: split with Intellect judges → PARTIAL then FAILED (429s, shown as such); split with Flint advocates → hung, cut off at 241 s by the new deadline, stopped by hand; split with Lightning/Super → `run-20261221-092813-TRB-JS-001` COMPLETE, checked by hand the same way as R-01 (valid formats, exact verdicts, no cross-judge text in judge requests, budget totals = calls.jsonl sums). Comparison table in D-009.
Result: accepted
Commit: aab6bae

### T-09 · 2026-12-21 · Spec v0.2 (call timeout) and deployed-key diagnosis
Spec: §5
Agent: Claude Code (Claude Opus 5.5)
Asked: (team) "D-008 approved: update docs/SPECIFICATION.md §5 to '90 s with no response, hard cap 240 s per call', and record that the spec changed because of real evidence." Also: verify the deployed site and run TRB-JS-001 on it.
Did: Spec §5 now reads "90 s with no response from the provider, and a hard cap of 240 s per call", version 0.2. D-008 is marked resolved, with the evidence (valid 130 s ruling; a provider holding a call for 9 minutes) and a note that the code came first as a flagged deviation and the spec followed. For the deployed 401: `model_client.clean_key()` undoes common paste mistakes (quotes, `Bearer `, `OPENROUTER_API_KEY=` prefix, whitespace); `/healthz` adds `api_key_shape_ok` (boolean only, never any part of the key). Note: the spec and DECISIONS edits were committed inside `6ff3e32` ("pre-T-10 …") by `git add -A`, not in a commit of their own.
Checked: `python -m pytest -q` → 115 passed (new: five paste-mistake cases, shape check). The deployed service had not picked up commit `cec4079` about 25 minutes after the push (`/healthz` still without `api_key_shape_ok`), so auto-deploy did not fire. A manual deploy on Render is needed; see T-FINAL.
Result: accepted (spec change); deployed fix pending redeploy
Commit: 90b2371

### T-10 · 2026-12-21 · Model arrangement step 3 (per-role)
Spec: §5 step 3
Agent: Claude Code (Claude Opus 5.5)
Asked: (team) "Run arrangement step 3: as many different free models as currently answer, up to one per role. Run it once, save the evidence under docs/runs/, and extend the comparison table in DECISIONS.md to steps 1, 2 and 3 … If some models are rate-limited, use the ones that answer and say so honestly."
Did: Arrangements may carry their own `roles` map; added `per-role` to `config/models.yaml`. Probed all 12 listed free models with a tiny prompt (7 answered), then the uncertain ones with a full judge prompt (Flint latest and v1.1 timed out at 240 s; LFM 1.7B and Nano Omni valid; Intellect 429). Ran `run-20261221-100551-TRB-JS-001` with 5 models → PARTIAL (Judge C on Intellect: 429). A second try with Judge C on LFM, `run-20261221-101243-TRB-JS-001`, → FAILED at Grey Worm: `429 free-models-per-day`, the account's daily free quota. No more runs were possible. Evidence for both in `docs/runs/`; comparison of steps 1–3 in D-010.
Checked: `python -m pytest -q` → 116 passed (new: real per-role config gives 3 different judge models). By hand on `100551`: 4 arguments valid (closings 72/38/63/94 words); Judge A `NOT JUSTIFIED`, Judge B `JUSTIFIED`, Judge C FAILED card (provider_error); no judge request contains another ruling's doubt; all judge requests contain all four closings; budget totals = calls.jsonl sums (8 calls, 46 127 tokens, $0, 374.1 s model time).
Result: accepted (step 3 PARTIAL, reported as such)
Commit: 90b2371

### T-FINAL · 2026-12-21 · Verification against the definition of done
Spec: §9, §11
Agent: Claude Code (Claude Opus 5.5)
Asked: (team) "Check every definition-of-done point and every spec §9 check. Confirm git ls-files contains no CLAUDE.md, .claude/ or .env, and that git history never contained the API key."

**Definition of done (§11)**

| # | Point | Result | Evidence |
|---|---|---|---|
| 1 | User submits a charge sheet in the agreed format | Met | Case picker + case view (`test_home`, `test_case_view_shows_everything_sent`); `case_loader.py` validates the folder format (16 tests). Pasting a *new* charge sheet is a v1 non-goal (spec §3, §10). |
| 2 | 4 advocates and 3 judges run separately; no judge sees another's ruling | Met | Structural in `prompts.py`; `test_no_advocate_sees_another_argument`, `test_no_judge_sees_another_ruling`; checked by hand in the logged requests of runs `084810`, `092813`, `100551`. |
| 3 | Each output follows the required format | Met | `formats.py` (37 tests); one retry then FAILED (`test_format_retry_recovers`, `test_garbage_everywhere_is_failed`); real retry in `084810` (4 points → retry → valid). Every saved argument and ruling passes the validators. |
| 4 | The 3 verdicts side by side, never combined | Met | Three equal columns, stacked on mobile; no majority/tally/score field or text (`test_protocol_keeps_three_rulings_apart`, `test_markdown_has_no_combined_verdict`, `test_complete_run_flow`); every `protocol.md` in `docs/runs/`. |
| 5 | A failed run is shown as a failure, never as a verdict | Met | `test_failed_run_is_shown_as_failure`, `test_partial_run_shows_failure_card_in_place`; real FAILED/PARTIAL runs in `docs/runs/`, including the deployed one (red banner, 7 failure cards, no verdict). |
| 6 | Deployed; public repository with audit trail | Met (gap closed 2026-12-22, see T-11) | https://tribunal-qf0m.onrender.com is live (home, case view, history 200) and the repository is public with this audit trail. **Gap (closed 2026-12-22):** no COMPLETE run on the deployed app yet (see §9 end-to-end below). Closed by `run-20261222-081120-TRB-JS-001`, COMPLETE on the deployed app. |

**Spec §9 checks**

| Check | Result |
|---|---|
| Case loads and validates | `tests/test_case_loader.py`: 16 passed |
| Formats reject bad output | `tests/test_formats.py`: 37 passed (missing field, closing > 120 words, 9 near-miss verdicts) |
| Isolation | `tests/test_runner.py`: advocate and judge isolation tests pass; hand check of real requests |
| No merging | `tests/test_protocol.py` + `tests/test_web.py`: no combining field or text; exactly 3 ruling cards |
| Failure is visible | garbage → FAILED, bad judge → PARTIAL with failure card (fake client); real 429/401/quota failures shown as such |
| Single model client | `test_single_model_client` passes; grep of `src/` for `openrouter.ai` / `import httpx` finds only `model_client.py` |
| Budget complete | `test_budget_totals_equal_sum_of_calls` passes; hand check on the real runs: totals = calls.jsonl sums |
| End-to-end on the deployed app | **Not yet COMPLETE.** The one deployed run (`run-20261221-095828`) got HTTP 401 from OpenRouter for every call (key value on Render not accepted) and was correctly shown as FAILED. A fix for common key-paste mistakes (T-09) is pushed, but Render had not redeployed it. In addition, the account's free-model daily quota was used up (`429 free-models-per-day`, T-10), so no free-model run can succeed with this key until the quota resets or credits are added. Locally the same code produced COMPLETE runs (`084810`, `092813`). **Closed 2026-12-22:** `run-20261222-081120-TRB-JS-001`, started through `POST /run` on https://tribunal-qf0m.onrender.com, COMPLETE; protocol and budget downloaded from the app into `docs/runs/run-20261222-081120-TRB-JS-001/` (T-11). |

**Repository hygiene:** `git ls-files | grep -iE "claude|\.env$"` → nothing. `git log -p --all` searched for `sk-or`: only the bare prefix `sk-or-v1-` (docs, regex), and the fake test keys `sk-or-v1-THIS-IS-A-TEST-SECRET` and `sk-or-v1-abc123`. A script compared the real key from `.env` against the full history without printing it → not present.
Checked: `python -m pytest -q` → 116 passed (case_loader 16, formats 37, model_client 25, runner 12, protocol 9, web 14, deploy 3).
Result: accepted, with the deployed end-to-end run open (needs a manual redeploy on Render, a correct key value, and free quota or credits). Update 2026-12-22: closed by a COMPLETE deployed run (T-11).
Commit: c09ecf3

### T-11 · 2026-12-22 · Deployed end-to-end run and step-3 re-run
Spec: §9 (end-to-end), §5 step 3
Agent: Claude Code (Claude Opus 5.5)
Asked: (team) Untrack local agent settings if tracked and add a note on the compressed schedule; run TRB-JS-001 once on the deployed app through its own routes and commit its protocol and budget; re-run arrangement step 3 with as many free models as answer, Judge C on a model that works; at most 2 real runs in the day. (The brief called this entry T-09; that ID was already used on 2026-12-21, so this is T-11.)
Did: `CLAUDE.md` and `.claude/` were already untracked and git-ignored (`git ls-files` showed nothing), so no untrack commit was needed. Added the schedule note at the top of this file. **Deployed run** `run-20261222-081120-TRB-JS-001`: `/healthz` answered at once with `api_key_shape_ok: true` (the T-09 fix is live); `POST /run` → 303 to the live page; followed over SSE → COMPLETE in 322 s; `protocol.md`, `protocol.json` and `budget.json` downloaded from `/runs/<id>/<file>` into `docs/runs/`. Closed the T-FINAL end-to-end gap and updated the README proof table. **Step 3**: probed 11 free models with one small call each through `ModelClient` (5 answered; details in D-010), set `per-role` to Judge A Ultra 550B and Judge C Super, and ran `run-20261222-082008-TRB-JS-001` locally → COMPLETE with 5 models. Updated the D-010 table and `docs/runs/README.md`. Real runs today: 2 (plus 11 one-call probes).
Checked: By hand on both runs (script over the files): 4 arguments, each valid against `formats.py` (3 points; closings 109/117/96/112 and 85/87/51/84 words); 3 separate rulings with exact verdict strings, `NOT JUSTIFIED` (A) / `JUSTIFIED` (B) / `NOT JUSTIFIED` (C) in both runs; budget totals equal the per-call sums (deployed: 7 calls, 24 633 + 29 474 tokens, $0, 425.7 s model time; step 3: 8 calls, 22 997 + 26 195 tokens, $0, 411.0 s); no majority/tally/consensus/"n of 3" text in either `protocol.md` (one "score" match was the word "underscore" in an argument). In the step-3 `calls.jsonl`: no advocate request contains another closing; every judge request contains all four closings and no other judge's doubt; Judge C's first attempt timed out after 90 s with no response, and its one retry was valid. The deployed run's `calls.jsonl` stays on the server (it is not a download route), so its isolation was not checked from raw requests; the code path is the same one the tests cover. No `sk-or-` string in any saved file. Tests: `python -m pytest -q` with the system Python → 1 error (collection of `tests/test_web.py`: `ModuleNotFoundError: No module named 'fastapi'`, since the system interpreter lacks the project's dependencies); `.venv\Scripts\python.exe -m pytest -q` → 116 passed, 1 warning (a Starlette/anyio deprecation warning).
Result: accepted (both runs COMPLETE)
Commit: 23b93ae (note), eaf8f3f (deployed run), da2477e (step-3 config), 2808498 (step-3 evidence)

### T-12 · 2026-12-23 · Pasted charge sheets and call-log download
Spec: §3, §6, §7, §9
Agent: Claude Code (Claude Opus 5.5). OpenCode 1.19.6 was installed, but this turn was run in Claude Code.
Asked: (team) Review commit `08e4128` and record its origin; finish pasted charge sheets (spec §3); add a `calls.jsonl` download to the protocol page with no API key or Authorization header in it; tests with the fake client; check the deployed app without a real model run; this entry.

**Review of `08e4128` ("pre-T-12: before OpenCode turn").** The commit holds 350 lines that were uncommitted in the working tree before this turn (`case_loader.py`, `web/app.py`, `charge_sheet.html`, `home.html`, `style.css`, `test_case_loader.py`, `test_web.py`). The team found the code uncommitted and committed it before the turn. Its origin is not a mystery: Claude Code (Claude Opus 5.5) wrote it in an earlier turn of this same session, for the request "add support for a user pasting a new charge sheet on the home page …". That turn did not commit it, because AGENTS.md says not to commit unless asked, and it was never logged in this file. Its `pytest -q` result at the time was 132 passed. What it implements: `parse_charge_sheet()` / `ChargeSheetError` in `case_loader.py` (Case ID present and valid, Question, Allowed verdicts exactly `JUSTIFIED` / `NOT JUSTIFIED` from `formats.VERDICTS`, agreed-facts and open-questions sections each with ≥ 1 item, every problem listed at once); `POST /charge-sheet`, which never builds a model client or starts a run (invalid → 400 with the list of problems; valid → 422 "Profiles needed"); a paste form on the home page; 20 tests. Against the spec: it matches §3 (pasting allowed; only full case folders run) and fixed point 5 (no default, no fake run). Gaps found: the message did not say "for this case"; the tests imported a sample sheet from another test module; §7.1 and §7.2 do not yet mention the paste box (see below); README row 1 and T-FINAL still called pasting "a v1 non-goal", which misreads §3.
Did: **Pasted charge sheets** (finishing `08e4128`): the message now reads "Profiles needed for this case. No run was started."; the sample sheet moved to `tests/samples.py`; a new test shows a pasted sheet is checked even with no API key and still builds no model client. Nothing else in `08e4128` needed fixing. **Call log download**: the protocol page links `/runs/<id>/calls.jsonl` next to `protocol.md` and `budget.json` (only when the run has a call log). The route serves the file through `model_client.public_calls_jsonl()`, which passes every line through the new `redact_secrets()`. That function replaces the value of any `Authorization` / `api_key`-like field, the current `OPENROUTER_API_KEY`, `sk-or-…` keys and bearer tokens with `[REDACTED]`. `ModelClient._log` applies the same redaction before writing. Headers were never logged, so this guards against a provider echoing the key. Redaction never touches ordinary case text ("bearer of bad news" stays). README proof rows 1 and 2 updated; row 1 no longer calls pasting a non-goal.
Checked: `.venv/Scripts/python -m pytest -q` → 139 passed, 1 warning (Starlette/anyio deprecation). New since `08e4128`'s 132: paste without key; `redact_secrets` on nested headers, keys and bearer tokens; a key echoed by the provider is not logged; old leaky log lines are redacted when served; on a fake-client run the protocol page links `calls.jsonl`, the download has 7 lines matching `budget.json`, contains no key and no "authorization", and shows that no judge request holds another judge's output; no link and 404 when a run has no call log. **Deployed app**: polled https://tribunal-qf0m.onrender.com for about 20 minutes after pushing `d5310ed` (17:09–17:29 IST). `POST /charge-sheet` returned 404 every time, `/healthz` answered `ok` with a key configured, and the home page had no paste form, so Render had not redeployed: auto-deploy did not fire, as in T-09. Neither the paste error nor the download link could be confirmed on the deployed app in this turn. Also, the deployed history is empty (Render's free disk is temporary), so confirming the `calls.jsonl` link there needs a run, and this turn was not allowed to start a real model run.
Open: (1) A manual deploy on Render, then: paste free text on the home page → red "Charge sheet is invalid" page listing the five missing parts; the next deployed run's protocol page → "Download calls.jsonl". (2) Spec §7.1 (home) and §7.2 item 5 (downloads) do not yet mention the paste box or the `calls.jsonl` link, and §7.3 says "one action per page" while the home page now has two forms. The spec should change and a DECISIONS.md entry should be added; that is the team's call, so this turn changed neither.
Result: accepted in tests; deployed check pending a manual Render deploy
Commit: 08e4128 (code found uncommitted), 3ef6027 (review), 4ee1fd3 (paste fixes), d5310ed (calls.jsonl download), this entry

### T-FINAL-2 · 2026-12-23 · Final verification (requested as "verification on 24 Dec")
Spec: v0.3, §9, §11
Agent: Claude Code (Claude Opus 5.5)
Asked: (team) "Final pass": one real TRB-JS-001 run on the deployed app with all four files downloaded and isolation and secrets checked from `calls.jsonl`; spec v0.3 for §7 and lessons of the last turns, each change in DECISIONS.md; re-run every §9 check and `pytest`; confirm no CLAUDE.md, `.claude/` or `.env` is tracked and no real key is in history; polish the README; confirm the deployed app runs the latest commit. The brief titled this entry "verification on 24 Dec". The work was done on **23 Dec 2026, 17:35–18:10 IST**, so this entry carries the real date.
Did: **Deploy.** At 17:35 the deployed app still ran pre-T-12 code (`POST /charge-sheet` → 404), although `render.yaml` has `autoDeploy: true` and five commits had been pushed that day. The team started a manual deploy on Render, and the new code was live at 17:43:49. **Spec v0.3** (`dc3c5c1`): §3 lists the checked charge-sheet fields; §6 says `calls.jsonl` never holds the key or an Authorization value; §7.1 adds the paste box and its two wrong paths; §7.2 adds the `calls.jsonl` download; §7.3 allows two forms on the home page; §9 adds "Pasted charge sheet" and "No secrets in logs", and extends "Isolation" and "End-to-end" to the downloaded call log; §10 says a pasted sheet is checked only. Recorded as D-011, D-012 and D-013. **Deployed run** `run-20261223-121410-TRB-JS-001` (`dad2eab`): `POST /run` → 303 to the live page; followed over SSE → COMPLETE at 17:49:57 (345 s wall time); `protocol.md`, `protocol.json`, `budget.json` and `calls.jsonl` downloaded from `/runs/<id>/<file>` (all HTTP 200; the protocol page links all three downloads and shows 3 ruling cards). No rate limit, so no retry run was needed. Added [`docs/runs/verify_run.py`](runs/verify_run.py), which re-checks a run from its saved files. **`/healthz`** now also reports `commit` (Render's `RENDER_GIT_COMMIT`, short hash; never any part of the key), so a deploy can be confirmed exactly. Its commit `fa9f08a` has a mangled message: Git Bash turned the leading `/healthz` into `C:/Program Files/Git/healthz`. History was not rewritten. **README**: deployed URL and how to use it at the top, the reading guide updated to spec v0.3, T-12 and D-013, and the proof table pointing to today's run.

**Spec §9 checks (v0.3)**

| Check | Result |
|---|---|
| Case loads and validates | `tests/test_case_loader.py`: 26 passed (16 folder checks + 10 pasted-sheet checks) |
| Formats reject bad output | `tests/test_formats.py`: 37 passed; `verify_run.py` on today's run: 4 arguments and 3 rulings pass the validators (closings 74 / 96 / 97 / 90 words) |
| Isolation | `tests/test_runner.py`: 12 passed. On the **downloaded** `calls.jsonl` of today's deployed run: no advocate request contains text of another argument; every judge request contains all four closings and no text of another ruling → OK over 7 requests. A planted control (another judge's doubt copied into a judge request) is caught. On the first pass the script flagged 4 judge requests; each match was a sentence that the ruling quoted word for word from an advocate argument, which every judge receives by design. The script now treats the arguments as shared text for judges. The same check on `run-20261222-082008` is OK over 8 requests. |
| No merging | `tests/test_protocol.py` 9 passed, `tests/test_web.py` 25 passed; today's `protocol.md` has no majority / tally / unanimity / consensus / score / "n of 3" text; the deployed page shows exactly 3 ruling cards |
| Failure is visible | `test_garbage_everywhere_is_failed`, `test_failed_run_is_shown_as_failure`, `test_partial_run_shows_failure_card_in_place` pass; real FAILED and PARTIAL runs remain in `docs/runs/` |
| Single model client | `test_single_model_client` passes; `grep -rlE "openrouter\.ai\|import httpx\|from httpx" src/` → only `src/tribunal/model_client.py` |
| Budget complete | Today's run: `budget.json` totals equal the `calls.jsonl` sums (7 calls, 24 294 prompt + 24 490 completion = 48 784 tokens, $0.00, 489.2 s model time, 345 s wall time; every call `ok` on its first attempt) |
| Pasted charge sheet | Tests pass. **Deployed** (17:44): free text → HTTP 400 "Charge sheet is invalid. No run was started." listing all five gaps (Case ID, Question, Allowed verdicts, Agreed facts, Open questions); the valid sample sheet `TRB-XY-002` → HTTP 422 "Profiles needed for this case. No run was started." naming `case/TRB-XY-002/`. This closes T-12 open item (1). |
| No secrets in logs | Tests pass (`redact_secrets`, provider echo, old log lines, download). Today's four files: no `sk-or` string, no `"authorization":` field, no `Bearer` token, and 0 `[REDACTED]` markers, so redaction changed no content. A planted Authorization line is caught by the same search. |
| End-to-end on the deployed app | **Met.** `run-20261223-121410-TRB-JS-001`, COMPLETE, all four files downloaded from the app into `docs/runs/`. Verdicts: Judge A NOT JUSTIFIED, Judge B JUSTIFIED, Judge C NOT JUSTIFIED, the same as in every earlier run with a ruling (D-010). |

**Definition of done (§11):** 1 met (case picker for full folders; pasted sheets checked against the format, tested and confirmed on the deployed app); 2 met (tests and today's downloaded call log); 3 met (validators on every saved output); 4 met (three equal columns, no combining field or text); 5 met (tests and real FAILED/PARTIAL runs); 6 met (deployed app, public repository, this audit trail).
**Repository hygiene:** `git ls-files | grep -iE "(^\|/)CLAUDE\.md$\|^\.claude/\|(^\|/)\.env$"` → nothing; `.env`, `.claude/` and `CLAUDE.md` are git-ignored. A script read the real key from the local `.env` and searched `git log -p --all` for the whole key and for its last 12 characters, printing only true/false: both absent. The only `sk-or-v1-` strings in history are the bare prefix and the fake test keys `sk-or-v1-THIS-IS-A-TEST-SECRET` and `sk-or-v1-abc123`. Limit: the key set on Render cannot be read from here; if it differs from the local one, the history check covers it only through the `sk-or-v1-` search.
Checked: `.venv/Scripts/python -m pytest -q` → 140 passed, 1 warning (Starlette/anyio deprecation). Per file: case_loader 26, deploy 3, formats 37, model_client 28, protocol 9, runner 12, web 25.
Result: accepted. Real runs today: 1 (deployed).
Commit: dc3c5c1 (spec v0.3), dad2eab (deployed run), fa9f08a (`/healthz` commit), this entry and the README
Deployed commit: auto-deploy did not fire after `ab54f65` was pushed (polled `/healthz` 17:52–18:01, no `commit` field). The team ran a second manual deploy on Render. At 20:36 IST `/healthz` answered `{"ok":true,"api_key_configured":true,"api_key_shape_ok":true,"commit":"ab54f65"}`, equal to `git rev-parse --short HEAD` and `origin/main`, and `POST /charge-sheet` with free text answered 400. The only commit after `ab54f65` is the one that adds this paragraph, which changes `docs/AUDIT_TRAIL.md` only. The redeploy cleared Render's temporary disk, so the deployed history no longer lists `run-20261223-121410`; its files are kept in `docs/runs/`.

### T-13 · 2026-12-23 · Two versions (v1-single, v2-seven): spec, code, interface, model probe
Spec: v0.4 §5, §6, §7, §9, §11
Agent: Claude Code (Claude Opus 5.5)
Asked: (team) The professor's new requirement (asset pack update "Two versions", quoted in D-014): Version 1, one LLM plays all 7 participants; Version 2, 7 distinct LLMs; everything else identical; both in the same repository and deployed app; deadline Tue 29 Dec 23:55 IST. Steps: spec v0.4 and D-014; config and code with a distinct-model check and the version shown everywhere; version choice, history label and a compare page; tests; probe for 7 v2 models (D-015), stopping if fewer than 7 work; real runs; deploy; records.
Did: **Spec v0.4** (`204c1db`): §5 now defines exactly two versions; the three-step arrangement is history; §6, §7.1 (version choice, compare page, two new wrong paths), §7.2, §9 (checks "Two versions" and "Seven distinct models"; end-to-end per version) and §11 (point 7) updated. "v1" meaning the product release became "this release". **Code** (`1ade57f`): `config/models.yaml` has `versions: v1-single` (one `model`) and `v2-seven` (7 role → model pairs). `model_client.check_version()` refuses a v2 map with a shared model or a missing role; `load_models_config(version=…)` and `list_versions()` use it. `POST /run` needs a version and checks it against the case's roles before anything starts (an error page, no run folder, no client built). The runner checks again before the first call. `protocol.json`, `budget.json`, `protocol.md`, the history index (a new `version` column, migrated for old indexes), the protocol page (version line + role → model table), the live page and the history list all show the version and every role's model. A version picker with one line per version (no default choice) is on the case page and the home run form, and a new `/compare/<case>` page shows the latest v1 and v2 runs next to each other, judge by judge, with no combined verdict. The CLI flag `--arrangement` became `--version`. Old protocols still open ("none (before v0.4; arrangement …)"). **Tests** (`55dae86`). **Probe tooling** (`16dd6c2`): `python -m tribunal models` (public list, no quota) and `python -m tribunal probe short|advocate MODEL…` (one call per model, no retry, through `ModelClient`, logged under `runs/probe-*`). **Probe** (D-015): 11 distinct free models from 7 families got one short call → 6 answered (5 × HTTP 429 upstream). The best 9 got one full advocate prompt → **4 valid** (LFM-3 1.7B, Nemotron 3 Nano Omni 30B, Nemotron 3.5 Lightning, Nemotron 3.5 Super); Ultra 550B and Flint v1.1 timed out at 240 s; GLM 5.3, Gemma 4 31B and Intellect 4 hit 429 again. Logs are in `docs/runs/probes/`.
Checked: `.venv/Scripts/python -m pytest -q` → 168 passed, 1 warning (Starlette/anyio deprecation). New tests: v1 and v2 resolve to the right models; unknown or old version names, a v2 with a shared model, a missing role or an unknown role, and malformed `versions` blocks are refused; `list_versions` marks a broken v2 without hiding v1; the case page and home form offer both versions with none preselected; `POST /run` without a valid version, or with a shared-model v2, starts no run and builds no client; a v1 run puts one model in every file and call; a v2 run puts each role's own model in `protocol.json`, `budget.json`, `protocol.md`, the page and every call, with 7 distinct models; history labels each run's version; the compare page shows both runs with one verdict per judge per version and no combining or agreement words; the runner refuses a shared-model v2 before any call; an old protocol without a version still opens. The probe logs contain no key or Authorization value (searched) and no retries.
Result: **stopped at step 5 as instructed**: only 4 of the 7 needed models work. Steps 6–8 (real v1 and v2 runs, deploy and deployed runs, README) were not started. The v2 config is marked NOT READY. Calls used today: 27 of the free daily quota.
Commit: 204c1db (spec), 1ade57f (code), 55dae86 (tests), 16dd6c2 (probe tool), this entry with D-015 and the probe logs
