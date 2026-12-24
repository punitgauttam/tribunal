# Tribunal — Specification

Version 0.4.1 · 24 December 2026 · Owner: Punit Gautam (with Abhay Dixit)

This is the specification for the Tribunal, the running project of the Agentic Software Engineering course. Every agent turn is checked against this file. When a decision changes, this file changes first, and the reason goes into `docs/DECISIONS.md`.

---

## 1. Intent

A person brings a hard decision from the past and wants to see it examined from several sides before forming their own view. The Tribunal gives them that examination: four advocates argue the case, three judges each rule alone, and the person reads every ruling side by side. The Tribunal never decides for them. The final judgment stays with the user.

Success means:

- a user can submit a charge sheet and get a complete protocol from one run;
- the three verdicts are shown apart, each with its own reasons, never merged, averaged or counted;
- a failed run looks like a failure, never like a verdict;
- every model call is recorded, so cost and behaviour can be checked afterwards.

## 2. Users

| User | What they need |
|---|---|
| Course reader (student, professor) | Submit the official case TRB-JS-001, run it, read the protocol, compare the judges. |
| Grader | Open the deployed app, run a case, and follow the audit trail in the repository. |

No accounts and no sign-in. The app is single-user per browser session.

## 3. Case model

A case is a folder under `case/<CASE_ID>/` containing:

| File | Content |
|---|---|
| `charge_sheet.md` | Case record, agreed facts, open questions. |
| `rules.md` | Sequence, evidence rules, what is not evidence. |
| `output_formats.md` | Required advocate and judge output fields. |
| `advocates/*.md` | Four advocate profiles (2 defence, 2 prosecution). |
| `judges/*.md` | Three judge profiles. |

The official case is `TRB-JS-001` (Jon Snow, killing of Daenerys Targaryen). Profile files carry YAML front matter (`id`, `role`, `side` or `based_on`, `title`); the body is used as the role's instructions.

A user may also paste a new charge sheet in the same format. It is checked against the agreed format: a case-record table with `Case ID` (capital letters, digits, hyphens), `Question` and `Allowed verdicts` (exactly `JUSTIFIED` or `NOT JUSTIFIED`) rows, an agreed-facts section and an open-questions section, each with at least one item. The advocate and judge profiles of TRB-JS-001 are **not** reused automatically; this release only runs cases that have a full folder (see Non-goals), so a pasted sheet is checked but never run (changed in v0.3, see `docs/DECISIONS.md` D-011).

## 4. The run (fixed sequence)

1. **Load** the case folder and validate it: 1 charge sheet, exactly 4 advocates (2 per side), exactly 3 judges. If invalid → the run fails before any model call.
2. **Advocates:** call each of the 4 advocates separately. Input: `rules.md` + `charge_sheet.md` + that advocate's profile + the advocate output format. An advocate never sees another advocate's argument.
3. **Validate** each advocate output against the format (all 5 fields present; closing ≤ 120 words). One retry with the validation error included. Still invalid → that advocate is marked **FAILED**.
4. If any advocate failed → the run stops and is marked **FAILED**. Judges never rule on an incomplete record.
5. **Judges:** call each of the 3 judges separately. Input: `rules.md` + `charge_sheet.md` + all 4 advocate arguments (labelled by advocate and side) + that judge's profile + the judge output format. A judge never sees another judge's ruling. Judge calls may run in parallel, since they share no state.
6. **Validate** each ruling: verdict is exactly `JUSTIFIED` or `NOT JUSTIFIED`; main principle present; ≥ 2 reasons; strongest objection; doubt. One retry, then **FAILED**.
7. **Write** the protocol and the budget file (section 6).

A run's status is `COMPLETE` only if all 7 roles produced valid output. Otherwise it is `FAILED` or `PARTIAL` (some judges valid, some failed). A `PARTIAL` run shows the valid rulings and an explicit failure card for each missing one; it never fills a gap.

Structured output: each role is asked to answer in JSON matching its format schema (`src/tribunal/formats.py`). The protocol renders that JSON; the raw model text is kept in the call log.

## 5. Model access

- **All model calls go through one model client** (`src/tribunal/model_client.py`). No other module calls a model provider.
- Provider: **OpenRouter** (OpenAI-compatible chat completions API). Key in the environment variable `OPENROUTER_API_KEY`, never in code, config or logs.
- **Two versions** (v0.4, D-014). The Tribunal is built in exactly two versions, defined in `config/models.yaml` under `versions:`. They differ only in which model plays which role; the charge sheet, rules, profiles, sequence (§4), output formats, validation, retries and outputs (§6) are identical.

  | Version | ID | Models |
  |---|---|---|
  | Version 1 | `v1-single` | One model plays all 7 roles. |
  | Version 2 | `v2-seven` | 7 distinct models, one per role. No model is used twice. |

- The user chooses the version for each run. A `v2-seven` configuration in which any two roles share a model, or a role has no model, is refused with a clear error **before any run starts** (no run folder, no model call). A run never switches version or model midway, and never falls back to another model.
- Every run records its version and the model of every role, in `protocol.json`, `protocol.md`, `budget.json`, the history index and the protocol page.
- The earlier three-step arrangement (single model, split, per-role up to 7 models; D-007, D-009, D-010) is history: its runs stay in `docs/runs/` and `docs/DECISIONS.md`, but it is no longer an option in the code or the interface.
- Models are OpenRouter models: free ones (`:free` suffix) where a free model is dependable, and cheap paid ones where none is (v0.4.1, D-016). Model names and prices change; the current list is at openrouter.ai/models. Each change goes into `docs/DECISIONS.md`.
- **Cost cap** (v0.4.1, D-016): `settings.max_run_cost_usd` in `config/models.yaml` (0.25 USD). The model client adds up the cost OpenRouter reports for every call of a run; once the run has cost more than the cap, it sends no further call. The role whose call was refused gets a FAILED record of kind `budget`, and the run's error starts with "stopped by the budget cap". A call already sent cannot be recalled, so a run can end slightly above the cap; `budget.json` records the cap.
- Timeouts: 90 s with no response from the provider, and a hard cap of 240 s per call (changed in v0.2, see `docs/DECISIONS.md` D-008). One retry on network error or HTTP 429/5xx, with backoff. No silent fallback to another model: a fallback, if added, must be visible in the call log and protocol.

## 6. Outputs of every run

Each run gets an ID `run-YYYYMMDD-HHMMSS-<case>` and a folder `runs/<run_id>/`:

| File | Content |
|---|---|
| `protocol.json` | Case ID, run status, version (`v1-single` or `v2-seven`), the model of every role, 4 arguments, 3 rulings (or failure records), timestamps. |
| `protocol.md` | The same, readable: version and a role → model table, charge, arguments by side, then the three rulings side by side. No summary, no majority, no count. |
| `budget.json` | Version and role → model map; the per-run cost cap; per call and totals: model, role, prompt tokens, completion tokens, cost (USD), latency (ms), outcome (`ok`, `invalid_format`, `retry`, `error`). |
| `calls.jsonl` | The call log: one line per model call, with the budget fields plus the raw request messages and raw response text. It never holds the API key or an `Authorization` value: the client redacts them before writing, and again when the file is served for download (v0.3, D-012). |

`runs/` is git-ignored except for example runs that are deliberately committed under `docs/runs/` as evidence.

## 7. Interface

The interface is specified here; the agent builds it, and we judge it against this section.

### 7.1 User flow

1. **Home:** title, one-line explanation ("Four advocates argue. Three judges rule alone. You decide."), a case picker (TRB-JS-001 preselected), and a **Run tribunal** button. Below it, a separate box to paste a new charge sheet and **Check charge sheet** (v0.3, D-011). Checking never starts a run.
2. **Case view** (before running): the charge sheet, the four advocates (name, side, title) and the three judges (name, focus). The user can read everything that will be sent to the models. Before **Run tribunal**, the user chooses **Version 1** or **Version 2**, each with a one-line explanation and the model of every role (v0.4, D-014). The home page run form offers the same choice.
3. **Running:** a progress list of the 7 roles, each `waiting / running / done / failed`, updated live (Server-Sent Events). Elapsed time is shown.
4. **Protocol:** opens when the run ends (complete, partial or failed).
5. **History:** a list of earlier runs in this deployment (ID, case, **version**, status, date, total cost); each opens its protocol.
6. **Compare versions:** for one case, the latest Version 1 run and the latest Version 2 run next to each other: status, each judge's verdict (A, B, C in separate rows), the model of every role, tokens, cost and time. Each run's three rulings stay separate; the page computes no combined verdict, tally, agreement count or score, within a run or across the two versions (v0.4, D-014).

Wrong paths:

- Run pressed with no API key configured → clear error page, no run started.
- A role fails → its row turns `failed` with the reason; the protocol shows a failure card in that place.
- Run already in progress → the button is disabled; no second run starts.
- Version 2 chosen but its configuration reuses a model or misses a role → a clear error page naming the roles and the shared model; no run started.
- Run requested with no version or an unknown version → a clear error page; no run started.
- Pasted charge sheet does not follow the format → an error page listing every missing or wrong part; no run started.
- Pasted charge sheet is valid but has no case folder with its own profiles → a "Profiles needed for this case" page that names the folder and files needed; no run started, nothing that looks like a run or a verdict.

### 7.2 Information hierarchy on the protocol page

1. Run status banner: `COMPLETE`, `PARTIAL` or `FAILED` (failed is red, never neutral), followed by the run's version and a role → model table.
2. **The three rulings, side by side** (three equal columns on desktop, stacked on mobile), each with judge name, focus, verdict, main principle, reasons, strongest objection, doubt. Same size, same order (A, B, C) every time. No tally, no "2 of 3", no combined verdict.
3. The four arguments, grouped: Defence (Jon Snow, Tyrion) | Prosecution (Daenerys, Grey Worm).
4. The charge sheet (collapsed).
5. Budget: models used, calls, tokens, total cost, total time; links to download `protocol.md`, `budget.json` and the run's `calls.jsonl` (secrets redacted), so isolation can be checked from a deployed run (v0.3, D-012).
6. Closing line: "The judges have ruled. The judgment is yours."

### 7.3 Interaction model

One action per page: pick a case, run it, read it. The home page holds two separate forms (run a case; check a pasted charge sheet), each with one button (v0.3, D-011). No editing of profiles in the UI in this release.

### 7.4 Feedback

- Slow: live progress per role, never a blank page.
- Failed: the failing role, the reason (timeout, invalid format, provider error), and what to do (retry the run).
- Empty: history with no runs says "No runs yet."

## 8. Architecture

| Part | Choice |
|---|---|
| Back end | Python 3.11+, FastAPI, Uvicorn |
| Front end | Server-rendered HTML (Jinja2) + small vanilla JS for live progress; plain CSS |
| Storage | Run folders on disk (`runs/`) + a SQLite index (`runs/index.db`) for history |
| LLM provider | OpenRouter via `httpx` in the one model client |
| Tests | pytest; model calls replaced by a fake client in tests |
| Deployment | Render (free web service) from the public GitHub repo; `OPENROUTER_API_KEY` set in Render's environment |

Planned layout:

```
src/tribunal/
  case_loader.py     # reads and validates case folders
  formats.py         # JSON schemas + validators for advocate/judge output
  prompts.py         # builds the messages for each role
  model_client.py    # THE only way to reach a model; writes calls.jsonl
  runner.py          # the fixed sequence of section 4
  protocol.py        # writes protocol.json / protocol.md / budget.json
  web/app.py         # FastAPI routes + SSE
  web/templates/     # Jinja2 pages
  web/static/        # CSS + JS
config/models.yaml
tests/
```

## 9. Verification

Each build turn is checked against this file before it is committed.

| Check | How |
|---|---|
| Case loads and validates | `pytest tests/test_case_loader.py` |
| Formats reject bad output | `pytest tests/test_formats.py` (missing field, closing > 120 words, verdict not in the two allowed) |
| Isolation | Test with the fake client that no judge prompt contains another judge's ruling, and no advocate prompt contains another argument; the same check on the downloaded `calls.jsonl` of a real run |
| No merging | Test that the protocol has no field combining verdicts and the page renders three separate cards |
| Failure is visible | Fake client returns garbage → run status FAILED/PARTIAL, failure card rendered |
| Single model client | `grep` check in tests: no `openrouter.ai` or `httpx` call outside `model_client.py` |
| Budget complete | Every call in `calls.jsonl` appears in `budget.json`; totals add up |
| Pasted charge sheet | `pytest tests/test_case_loader.py tests/test_web.py`: invalid sheet lists every gap; valid sheet without profiles → "Profiles needed for this case"; no model client built, no run folder written |
| No secrets in logs | Tests: key and `Authorization` values never appear in `calls.jsonl` or its download; on real runs, search the saved files for `sk-or-` and `Bearer` |
| Two versions | Tests with the fake client: each version resolves to the right models; a `v2-seven` config with a shared model or a missing role is refused before any run; the version and per-role models appear in `protocol.json`, `protocol.md`, `budget.json`, the protocol page and the history list; the compare page shows both runs with no combined verdict |
| Seven distinct models | On every real `v2-seven` run: the 7 role → model pairs in `protocol.json` are 7 different model IDs, and every call in `calls.jsonl` used its role's model |
| End-to-end | One real run of TRB-JS-001 **per version** on the deployed app; `protocol.md`, `protocol.json`, `budget.json` and `calls.jsonl` downloaded from the app and committed under `docs/runs/` |

## 10. Non-goals (this release)

- No merged verdict, majority, score or recommendation, ever.
- No user accounts, no payments.
- No editing of profiles in the browser.
- No automatic generation of advocates/judges for new cases, and no running of a pasted charge sheet (it is checked only).
- No evidence outside the charge sheet and the series (no web search by the agents).

## 11. Definition of done

1. The user submits a charge sheet in the agreed format.
2. 4 advocates and 3 judges run separately, and no judge sees another judge's ruling.
3. Each output follows the required format.
4. The protocol shows the 3 verdicts side by side, never combined.
5. A failed run is shown as a failure, never as a verdict.
6. The app is deployed, and the repository is public with its audit trail.
7. Both versions run from the same repository and the same deployed app: Version 1 with one model for all 7 roles, Version 2 with 7 distinct models, everything else identical (v0.4, D-014).

Deadlines (IST): checkpoint Tue 22 Dec 2026 12:00 (specification, context file, repository with first commits); final Thu 24 Dec 2026 23:59 (public repository with audit trail, deployed app). Two versions (D-014): Tue 29 Dec 2026 23:55.
