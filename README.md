# Tribunal

[![merge-gate](https://github.com/punitgauttam/tribunal/actions/workflows/merge-gate.yml/badge.svg)](https://github.com/punitgauttam/tribunal/actions/workflows/merge-gate.yml)

Four advocates argue. Three judges rule alone. You decide.

**For the grader: [`docs/EVIDENCE.md`](docs/EVIDENCE.md) maps every requirement, definition-of-done point and §9 check to the file, test or run that proves it.**

The Tribunal is a web app that examines a hard decision from the past with language-model agents. Two advocates defend, two prosecute, and three judges, each working from a different moral and political tradition, give separate rulings with their reasons. The rulings are shown side by side and are never merged into one answer: the final judgment stays with the user.

The first case is **TRB-JS-001**: was Jon Snow justified in killing Daenerys Targaryen? (HBO's *Game of Thrones*, up to Season 8, Episode 6.)

**Deployed app: https://tribunal-qf0m.onrender.com** (free Render service: the first request after a quiet spell can take about a minute while it wakes). Pick TRB-JS-001, read the case, choose **Version 1** or **Version 2**, press **Run tribunal**, and watch the seven roles live; a run takes about 3–7 minutes. **Compare versions** shows the latest run of each version side by side. Below the case picker you can paste a new charge sheet: it is checked against the agreed format, and since this release runs only cases with their own advocate and judge profiles, it is never run.

| Advocates | Judges |
|---|---|
| Jon Snow — defence, *the reluctant protector* | Judge A — Duty and Right (based on Kant) |
| Tyrion Lannister — defence, *the strategist who weighs outcomes* | Judge B — Harm and Liberty (based on Mill) |
| Daenerys Targaryen — prosecution, *the betrayed queen* | Judge C — Power and Responsibility (based on Arendt) |
| Grey Worm — prosecution, *the soldier who demands justice* | |

## Two versions

The Tribunal is built in two versions (spec v0.4 §5, [D-014](docs/DECISIONS.md)). They differ only in which model plays which role. The charge sheet, profiles, sequence and output formats are the same.

| Version | ID | Models | Cost per run |
|---|---|---|---|
| **Version 1** | `v1-single` | One model plays all 7 roles: `nvidia/nemotron-3.5-super-vl:free` | $0 (free model) |
| **Version 2** | `v2-seven` | 7 distinct models from 7 families, one per role (below) | about $0.004–$0.005 |

| Role | Version 2 model | Price in / out, USD per M tokens |
|---|---|---|
| Jon Snow | `mistralai/mistral-5-flash` | 0.084 / 0.24 |
| Tyrion Lannister | `qwen/qwen3.7-flash` | 0.03 / 0.13 |
| Daenerys Targaryen | `liquid/lfm-3-1.7b:free` | free |
| Grey Worm | `google/gemini-2.5-flash-lite` | 0.10 / 0.40 |
| Judge A | `openai/gpt-6-luna` | 0.10 / 0.50 |
| Judge B | `deepseek/deepseek-v4-flash` | 0.09 / 0.18 |
| Judge C | `nvidia/nemotron-3.5-super-vl:free` | free |

How the models were chosen, with the probe results and prices: [D-015](docs/DECISIONS.md) (only 4 free models worked) and [D-017](docs/DECISIONS.md) (5 cheap paid models closed the gap).

**How to choose a version.** In the app, the case page and the home page ask for Version 1 or Version 2 before **Run tribunal**; nothing is preselected. On the command line: `python -m tribunal run TRB-JS-001 --version v1-single` or `--version v2-seven`. A Version 2 configuration in which two roles share a model is refused before any run starts. Every run records its version and every role's model in all its files, the history list and the protocol page.

**Cost cap.** The model client stops a run with a visible FAILED reason ("stopped by the budget cap") once the run has cost more than $0.25 (`settings.max_run_cost_usd`, [D-016](docs/DECISIONS.md)). The key in use has a $5 spending limit.

| Proof run (deployed app) | Version | Status | Calls | Tokens | Cost | Wall time | Judge A / B / C |
|---|---|---|---|---|---|---|---|
| [`run-20261224-073758`](docs/runs/run-20261224-073758-TRB-JS-001/protocol.md) | Version 1 | COMPLETE | 8 | 53 540 | $0 | 368 s | NOT JUSTIFIED / JUSTIFIED / NOT JUSTIFIED |
| [`run-20261224-074417`](docs/runs/run-20261224-074417-TRB-JS-001/protocol.md) | Version 2 | COMPLETE | 7 | 47 104 | $0.0048 | 200 s | NOT JUSTIFIED / JUSTIFIED / NOT JUSTIFIED |
| [`run-20261225-174558`](docs/runs/run-20261225-174558-TRB-JS-001/protocol.md) (25 Dec, `41419b4`) | Version 2 | COMPLETE | 8 (one 429 retry) | 43 347 | $0.0038 | 171 s | NOT JUSTIFIED / JUSTIFIED / NOT JUSTIFIED |
| [`run-20261226-155900`](docs/runs/run-20261226-155900-TRB-JS-001/protocol.md) (26 Dec, `061d932`, data blocks) | Version 2 | COMPLETE | 7 | 47 900 | $0.0039 | 313 s | NOT JUSTIFIED / JUSTIFIED / NOT JUSTIFIED |

Each run's three rulings are listed separately and are never combined, within a run or across the two versions. The first two ran on 24 Dec on commit `f4f3630`; the third is the final proof on 25 Dec on commit `41419b4`, after the second quality pass; the fourth, on 26 Dec on commit `061d932`, proves the data-block change (every logged request holds the marked blocks; T-22). All four were started on the deployed app, and all four files of each were downloaded from it. [`verify_run.py`](docs/runs/verify_run.py) confirmed the version rule (1 model or 7 distinct), isolation, budget totals and no secrets for all four. The same models also completed a local run each ([`run-20261224-063202`](docs/runs/run-20261224-063202-TRB-JS-001/protocol.md), $0; [`run-20261224-063817`](docs/runs/run-20261224-063817-TRB-JS-001/protocol.md), $0.0037). The deployed compare page, as served, is saved in [`docs/runs/compare-TRB-JS-001-20261224.html`](docs/runs/compare-TRB-JS-001-20261224.html).

## How a run works

1. Each advocate argues alone from the same charge sheet.
2. Each judge reads the charge sheet and all four arguments, and rules alone.
3. No judge ever sees another judge's ruling.
4. The run produces a **protocol** (arguments and three separate rulings) and a **budget** (every model call with tokens, cost and latency).

A run that fails is shown as a failure, never as a verdict.

## How to read this repository (for graders)

Start here, in this order:

1. **[`docs/SPECIFICATION.md`](docs/SPECIFICATION.md)**: what the system must do (§4 the run, §7 the interface) and how each part is checked (§9). It is the source of truth. It changed four times: to v0.2 because of real-run evidence (D-008); to v0.3 for the paste box, the call-log download and two new checks (D-011 – D-013); to v0.4 for the two versions (D-014); and to v0.4.1 for paid models and the per-run cost cap (D-016).
2. **[`AGENTS.md`](AGENTS.md)**: the context file the coding agent read before every turn: fixed points (one model client, every call logged, isolation, no merging, loud failures, secrets) and the workflow.
3. **[`docs/BUILD_PLAN.md`](docs/BUILD_PLAN.md)**: the eight planned agent turns. **[`docs/VISION.md`](docs/VISION.md)**: who the Tribunal is for, its one primary usefulness, what it settled, and what real use should test next. **[`docs/DESIGN_REVIEW.md`](docs/DESIGN_REVIEW.md)**: the interface checked against spec §7, with the before and after of each fix. **[`docs/SECURITY.md`](docs/SECURITY.md)**: where outside text enters, the four bounding moves against prompt injection, least privilege, secrets, dependencies, and what is still not solved. **[`docs/LESSONS.md`](docs/LESSONS.md)**: the rules learned from corrections in this project, which every coding agent reads first ([`AGENTS.md`](AGENTS.md)). **[`docs/COORDINATION.md`](docs/COORDINATION.md)**: how the seven roles are coordinated: patterns, sealed context per role, the JSON handoff contracts, progress, the failure plan, and the real cost of each version.
4. **[`docs/AUDIT_TRAIL.md`](docs/AUDIT_TRAIL.md)**: one entry per turn (T-01 to T-17, R-01, T-FINAL, T-FINAL-2, T-FINAL-3, T-FINAL-4; T-15 to T-17 by OpenCode, logs in [`docs/agent-logs/`](docs/agent-logs/)): spec section, what was asked, what was done, how it was checked (real `pytest` results), and the commit hash.
5. **[`docs/DECISIONS.md`](docs/DECISIONS.md)**: every decision with its reason (D-001 to D-017), including model changes forced by rate limits, the old three-step arrangement (history), the two versions and how their models were chosen.
6. **[`docs/runs/`](docs/runs/)**: real runs (protocol.md, protocol.json, budget.json; runs from 23 Dec on also calls.jsonl), model probes in `probes/`, COMPLETE, PARTIAL and FAILED, indexed in [`docs/runs/README.md`](docs/runs/README.md). [`docs/runs/verify_run.py`](docs/runs/verify_run.py) re-checks a run's formats, isolation, budget totals and secrets from its saved files.
7. **Code**: [`src/tribunal/`](src/tribunal/). [`model_client.py`](src/tribunal/model_client.py) is the only module that reaches a model. [`prompts.py`](src/tribunal/prompts.py) is the only module that builds prompts. [`runner.py`](src/tribunal/runner.py) runs the fixed sequence; [`protocol.py`](src/tribunal/protocol.py) writes the outputs; [`web/`](src/tribunal/web/) holds the interface. Tests are in [`tests/`](tests/) and never touch the network.

### Definition of done → evidence

| # | Definition of done (spec §11) | Proof |
|---|---|---|
| 1 | The user submits a charge sheet in the agreed format | Case folder format and validation: [`case/TRB-JS-001/`](case/TRB-JS-001/), [`case_loader.py`](src/tribunal/case_loader.py), [`tests/test_case_loader.py`](tests/test_case_loader.py). The home page case picker and case view: [`tests/test_web.py`](tests/test_web.py) (`test_home`, `test_case_view_shows_everything_sent`). A pasted new charge sheet is checked against the same format by `parse_charge_sheet()`; an invalid one lists what is missing, and a valid one without its own profiles says "profiles needed for this case". Neither starts a run (spec §3): `test_invalid_charge_sheet_lists_problems_and_starts_no_run`, `test_valid_charge_sheet_without_profiles_says_profiles_needed`; both checked on the deployed app on 23 Dec (T-FINAL-2) |
| 2 | 4 advocates and 3 judges run separately; no judge sees another's ruling | [`prompts.py`](src/tribunal/prompts.py) (builders take no other output); [`tests/test_runner.py`](tests/test_runner.py) (`test_no_advocate_sees_another_argument`, `test_no_judge_sees_another_ruling`); the downloaded [`calls.jsonl`](docs/runs/run-20261223-121410-TRB-JS-001/calls.jsonl) of the final deployed run, checked by [`verify_run.py`](docs/runs/verify_run.py): isolation OK over all 7 requests, no key or Authorization value; `test_calls_jsonl_download_lets_isolation_be_checked`; earlier hand checks (R-01, T-08, T-10) |
| 3 | Each output follows the required format | [`formats.py`](src/tribunal/formats.py), [`tests/test_formats.py`](tests/test_formats.py), the format retry in [`tests/test_runner.py`](tests/test_runner.py) (`test_format_retry_recovers`); a real format retry in [`docs/runs/run-20261221-084810-TRB-JS-001/budget.json`](docs/runs/run-20261221-084810-TRB-JS-001/budget.json) (`invalid_format` → `ok`) |
| 4 | The 3 verdicts side by side, never combined | [`protocol.html`](src/tribunal/web/templates/protocol.html) (three equal columns), [`tests/test_protocol.py`](tests/test_protocol.py) and [`tests/test_web.py`](tests/test_web.py) (no majority/tally/score text, exactly 3 ruling cards); every `protocol.md` in [`docs/runs/`](docs/runs/) |
| 5 | A failed run is shown as a failure, never as a verdict | `test_failed_run_is_shown_as_failure` and `test_partial_run_shows_failure_card_in_place` in [`tests/test_web.py`](tests/test_web.py); real FAILED/PARTIAL runs in [`docs/runs/`](docs/runs/) (provider 429s, and the first deployed run's 401) |
| 6 | Deployed; public repository with audit trail | Deployed app (below); one deployed run per version on 24 Dec, all four files downloaded: [`run-20261224-073758`](docs/runs/run-20261224-073758-TRB-JS-001/protocol.md) (Version 1) and [`run-20261224-074417`](docs/runs/run-20261224-074417-TRB-JS-001/protocol.md) (Version 2), both COMPLETE (T-14); the final Version 2 proof on 25 Dec [`run-20261225-174558`](docs/runs/run-20261225-174558-TRB-JS-001/protocol.md) (COMPLETE, commit `41419b4`, T-FINAL-5); the data-block proof on 26 Dec [`run-20261226-155900`](docs/runs/run-20261226-155900-TRB-JS-001/protocol.md) (COMPLETE, commit `061d932`, T-22); the earlier end-to-end run on the deployed app [`run-20261223-121410-TRB-JS-001`](docs/runs/run-20261223-121410-TRB-JS-001/protocol.md) (COMPLETE, 23 Dec; all four files, including `calls.jsonl`, downloaded from the app; T-FINAL-2); the earlier deployed run [`run-20261222-081120`](docs/runs/run-20261222-081120-TRB-JS-001/protocol.md) (COMPLETE); the first deployed run [`run-20261221-095828`](docs/runs/run-20261221-095828-TRB-JS-001/protocol.md) (FAILED: provider 401, shown as a failure); this public repository with [`docs/AUDIT_TRAIL.md`](docs/AUDIT_TRAIL.md) |
| 7 | Both versions in the same repository and deployed app: one model for all 7 roles, or 7 distinct models | [`config/models.yaml`](config/models.yaml) (`versions:`), `check_version()` in [`model_client.py`](src/tribunal/model_client.py), the version tests in [`tests/test_model_client.py`](tests/test_model_client.py), [`tests/test_protocol.py`](tests/test_protocol.py) and [`tests/test_web.py`](tests/test_web.py); the two deployed proof runs above; the deployed compare page ([saved copy](docs/runs/compare-TRB-JS-001-20261224.html)) |

## Repository

| Path | What it holds |
|---|---|
| `docs/SPECIFICATION.md` | What the system must do, and how it is checked |
| `AGENTS.md` | Context file for the coding agent |
| `docs/DECISIONS.md` | Decisions and their reasons |
| `docs/AUDIT_TRAIL.md` | Each agent turn: what was asked, done and checked |
| `docs/BUILD_PLAN.md` | The planned build turns |
| `docs/EVIDENCE.md` | Every requirement mapped to the file, test or run that proves it |
| `docs/VISION.md` | Product vision: user, primary usefulness, scope, next tests |
| `docs/COORDINATION.md` | Coordination design: patterns, sealed context, JSON contracts, progress, failure plan, cost per version |
| `docs/SECURITY.md` | Entry points for outside text, data blocks in prompts, no tools, output checks, secrets, open risks |
| `docs/LESSONS.md` | Rules learned from corrections in this project, each with its source entry and what enforces it; read by agents before every task |
| `docs/DESIGN_REVIEW.md` | Interface review against spec §7, before and after per issue |
| `docs/agent-logs/` | Console logs of the OpenCode turns |
| `scripts/merge_gate.py` | The checks a change must pass before merge or deploy |
| `.github/workflows/merge-gate.yml` | Runs the merge gate on every push and pull request, with no secrets (D-018) |
| `docs/merge-gate-proof/` | Proof that `main` refuses a failing change: PR #1, a deliberately failing test, refused and closed unmerged |
| `case/TRB-JS-001/` | Charge sheet, rules, output formats, advocate and judge profiles |
| `config/models.yaml` | The two versions: which model each role uses, and the per-run cost cap |
| `src/tribunal/` | Application code |
| `tests/` | Tests (no network; a fake model client) |

## Running locally

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # then put your OpenRouter key in .env
pytest -q                          # no network: tests use a fake model client
python scripts/merge_gate.py        # pytest + verify every saved run + links + hygiene (also run by CI on every push and PR)
# Changes to main: branch -> gh pr create -> the 'gate' check passes -> merge (main is protected, D-018)

# one run from the command line (writes runs/<run_id>/)
PYTHONPATH=src python -m tribunal run TRB-JS-001 --version v1-single   # or v2-seven
PYTHONPATH=src python -m tribunal list
PYTHONPATH=src python -m tribunal models --paid --max-output 1   # current models and prices (no quota)

# the web app at http://127.0.0.1:8000
uvicorn tribunal.web.app:app --app-dir src --reload
```

(On Windows PowerShell: `$env:PYTHONPATH="src"` before the `python -m tribunal` commands, or `pip install -e .` once.)

Each run writes four files to `runs/<run_id>/`: `protocol.json`, `protocol.md`, `budget.json` and `calls.jsonl` (every model call with tokens, cost, latency, outcome, raw request and response). Example runs are committed under [`docs/runs/`](docs/runs/).

Models per role are set in [`config/models.yaml`](config/models.yaml) under `versions:` (`v1-single`: one `model`; `v2-seven`: seven distinct `roles`). `default_version` is used when `--version` is not given; the app always asks. The old `arrangement` setting (single-model, split, per-role) was removed in v0.4; its runs are still in `docs/runs/`.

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
