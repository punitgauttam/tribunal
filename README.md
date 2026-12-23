# Tribunal

Four advocates argue. Three judges rule alone. You decide.

The Tribunal is a web app that examines a hard decision from the past with language-model agents. Two advocates defend, two prosecute, and three judges, each working from a different moral and political tradition, give separate rulings with their reasons. The rulings are shown side by side and are never merged into one answer: the final judgment stays with the user.

The first case is **TRB-JS-001**: was Jon Snow justified in killing Daenerys Targaryen? (HBO's *Game of Thrones*, up to Season 8, Episode 6.)

**Deployed app: https://tribunal-qf0m.onrender.com** (free Render service: the first request after a quiet spell can take about a minute while it wakes). Pick TRB-JS-001, read the case, press **Run tribunal**, and watch the seven roles live; a run takes about 5–8 minutes on free models. Below the case picker you can paste a new charge sheet: it is checked against the agreed format, and since v1 runs only cases with their own advocate and judge profiles, it is never run.

| Advocates | Judges |
|---|---|
| Jon Snow — defence, *the reluctant protector* | Judge A — Duty and Right (based on Kant) |
| Tyrion Lannister — defence, *the strategist who weighs outcomes* | Judge B — Harm and Liberty (based on Mill) |
| Daenerys Targaryen — prosecution, *the betrayed queen* | Judge C — Power and Responsibility (based on Arendt) |
| Grey Worm — prosecution, *the soldier who demands justice* | |

## How a run works

1. Each advocate argues alone from the same charge sheet.
2. Each judge reads the charge sheet and all four arguments, and rules alone.
3. No judge ever sees another judge's ruling.
4. The run produces a **protocol** (arguments and three separate rulings) and a **budget** (every model call with tokens, cost and latency).

A run that fails is shown as a failure, never as a verdict.

## How to read this repository (for graders)

Start here, in this order:

1. **[`docs/SPECIFICATION.md`](docs/SPECIFICATION.md)**: what the system must do (§4 the run, §7 the interface) and how each part is checked (§9). It is the source of truth. It changed twice: to v0.2 because of real-run evidence (D-008), and to v0.3 for the paste box, the call-log download and two new checks (D-011 – D-013).
2. **[`AGENTS.md`](AGENTS.md)**: the context file the coding agent read before every turn: fixed points (one model client, every call logged, isolation, no merging, loud failures, secrets) and the workflow.
3. **[`docs/BUILD_PLAN.md`](docs/BUILD_PLAN.md)**: the eight planned agent turns.
4. **[`docs/AUDIT_TRAIL.md`](docs/AUDIT_TRAIL.md)**: one entry per turn (T-01 to T-12, R-01, T-FINAL, T-FINAL-2): spec section, what was asked, what was done, how it was checked (real `pytest` results), and the commit hash.
5. **[`docs/DECISIONS.md`](docs/DECISIONS.md)**: every decision with its reason (D-001 to D-013), including model changes forced by rate limits and the comparison of model arrangements steps 1–3.
6. **[`docs/runs/`](docs/runs/)**: real runs (protocol.md, protocol.json, budget.json; the final deployed run also calls.jsonl), COMPLETE, PARTIAL and FAILED, indexed in [`docs/runs/README.md`](docs/runs/README.md). [`docs/runs/verify_run.py`](docs/runs/verify_run.py) re-checks a run's formats, isolation, budget totals and secrets from its saved files.
7. **Code**: [`src/tribunal/`](src/tribunal/). [`model_client.py`](src/tribunal/model_client.py) is the only module that reaches a model. [`prompts.py`](src/tribunal/prompts.py) is the only module that builds prompts. [`runner.py`](src/tribunal/runner.py) runs the fixed sequence; [`protocol.py`](src/tribunal/protocol.py) writes the outputs; [`web/`](src/tribunal/web/) holds the interface. Tests are in [`tests/`](tests/) and never touch the network.

### Definition of done → evidence

| # | Definition of done (spec §11) | Proof |
|---|---|---|
| 1 | The user submits a charge sheet in the agreed format | Case folder format and validation: [`case/TRB-JS-001/`](case/TRB-JS-001/), [`case_loader.py`](src/tribunal/case_loader.py), [`tests/test_case_loader.py`](tests/test_case_loader.py). The home page case picker and case view: [`tests/test_web.py`](tests/test_web.py) (`test_home`, `test_case_view_shows_everything_sent`). A pasted new charge sheet is checked against the same format by `parse_charge_sheet()`; an invalid one lists what is missing, and a valid one without its own profiles says "profiles needed for this case". Neither starts a run (spec §3): `test_invalid_charge_sheet_lists_problems_and_starts_no_run`, `test_valid_charge_sheet_without_profiles_says_profiles_needed`; both checked on the deployed app on 23 Dec (T-FINAL-2) |
| 2 | 4 advocates and 3 judges run separately; no judge sees another's ruling | [`prompts.py`](src/tribunal/prompts.py) (builders take no other output); [`tests/test_runner.py`](tests/test_runner.py) (`test_no_advocate_sees_another_argument`, `test_no_judge_sees_another_ruling`); the downloaded [`calls.jsonl`](docs/runs/run-20261223-121410-TRB-JS-001/calls.jsonl) of the final deployed run, checked by [`verify_run.py`](docs/runs/verify_run.py): isolation OK over all 7 requests, no key or Authorization value; `test_calls_jsonl_download_lets_isolation_be_checked`; earlier hand checks (R-01, T-08, T-10) |
| 3 | Each output follows the required format | [`formats.py`](src/tribunal/formats.py), [`tests/test_formats.py`](tests/test_formats.py), the format retry in [`tests/test_runner.py`](tests/test_runner.py) (`test_format_retry_recovers`); a real format retry in [`docs/runs/run-20261221-084810-TRB-JS-001/budget.json`](docs/runs/run-20261221-084810-TRB-JS-001/budget.json) (`invalid_format` → `ok`) |
| 4 | The 3 verdicts side by side, never combined | [`protocol.html`](src/tribunal/web/templates/protocol.html) (three equal columns), [`tests/test_protocol.py`](tests/test_protocol.py) and [`tests/test_web.py`](tests/test_web.py) (no majority/tally/score text, exactly 3 ruling cards); every `protocol.md` in [`docs/runs/`](docs/runs/) |
| 5 | A failed run is shown as a failure, never as a verdict | `test_failed_run_is_shown_as_failure` and `test_partial_run_shows_failure_card_in_place` in [`tests/test_web.py`](tests/test_web.py); real FAILED/PARTIAL runs in [`docs/runs/`](docs/runs/) (provider 429s, and the first deployed run's 401) |
| 6 | Deployed; public repository with audit trail | Deployed app (below); final end-to-end run on the deployed app [`run-20261223-121410-TRB-JS-001`](docs/runs/run-20261223-121410-TRB-JS-001/protocol.md) (COMPLETE, 23 Dec; all four files, including `calls.jsonl`, downloaded from the app; T-FINAL-2); the earlier deployed run [`run-20261222-081120`](docs/runs/run-20261222-081120-TRB-JS-001/protocol.md) (COMPLETE); the first deployed run [`run-20261221-095828`](docs/runs/run-20261221-095828-TRB-JS-001/protocol.md) (FAILED: provider 401, shown as a failure); this public repository with [`docs/AUDIT_TRAIL.md`](docs/AUDIT_TRAIL.md) |

## Repository

| Path | What it holds |
|---|---|
| `docs/SPECIFICATION.md` | What the system must do, and how it is checked |
| `AGENTS.md` | Context file for the coding agent |
| `docs/DECISIONS.md` | Decisions and their reasons |
| `docs/AUDIT_TRAIL.md` | Each agent turn: what was asked, done and checked |
| `docs/BUILD_PLAN.md` | The planned build turns |
| `case/TRB-JS-001/` | Charge sheet, rules, output formats, advocate and judge profiles |
| `config/models.yaml` | Which model each role uses |
| `src/tribunal/` | Application code |
| `tests/` | Tests (no network; a fake model client) |

## Running locally

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # then put your OpenRouter key in .env
pytest -q                          # no network: tests use a fake model client

# one run from the command line (writes runs/<run_id>/)
PYTHONPATH=src python -m tribunal run TRB-JS-001
PYTHONPATH=src python -m tribunal list

# the web app at http://127.0.0.1:8000
uvicorn tribunal.web.app:app --app-dir src --reload
```

(On Windows PowerShell: `$env:PYTHONPATH="src"` before the `python -m tribunal` commands, or `pip install -e .` once.)

Each run writes four files to `runs/<run_id>/`: `protocol.json`, `protocol.md`, `budget.json` and `calls.jsonl` (every model call with tokens, cost, latency, outcome, raw request and response). Example runs are committed under [`docs/runs/`](docs/runs/).

Models per role are set in [`config/models.yaml`](config/models.yaml). The `arrangement` key switches between `single-model` (step 1), `split` (step 2: advocates and judges on different models) and `per-role` (step 3: up to one model per role). For one run, use `python -m tribunal run TRB-JS-001 --arrangement split`.

## Deployment

Deployed app: **https://tribunal-qf0m.onrender.com**

The app runs as a free Render web service defined in [`render.yaml`](render.yaml):

1. Open `https://dashboard.render.com/blueprint/new?repo=https://github.com/punitgauttam/tribunal`.
2. Paste an OpenRouter key into the `OPENROUTER_API_KEY` field (it is never stored in the repository) and click **Apply**.
3. Render runs `pip install -r requirements.txt`, then `uvicorn tribunal.web.app:app --host 0.0.0.0 --port $PORT --app-dir src`. Health check: `/healthz`.

Without a key the app still starts, shows a red "No API key configured" banner, and refuses to start a run. `/healthz` reports whether a key is set and whether it has the shape of an OpenRouter key (booleans only), and the short git commit Render deployed. Render's auto-deploy did not always fire after a push (T-09, T-12): compare `/healthz` `commit` with `git log -1`, and use **Manual Deploy → Deploy latest commit** if they differ. Render's free disk is temporary: run history lasts until the service restarts.

## Team

Punit Gautam and Abhay Dixit · Agentic Software Engineering, Plaksha University, December 2026.

## Sources

Case material from the course's Jon Snow Case Asset Pack (version 1.0). Judge profiles draw on Kant (*Groundwork*, *The Metaphysics of Morals*, *Perpetual Peace*), Mill (*Utilitarianism*, *On Liberty*, *Considerations on Representative Government*) and Arendt (*The Human Condition*, *On Violence*, *Eichmann in Jerusalem*). The judges do not claim to give these thinkers' own verdicts.
