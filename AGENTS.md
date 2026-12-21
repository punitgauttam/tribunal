# AGENTS.md — context for coding agents

Read this file and `docs/SPECIFICATION.md` before every task. The specification is the source of truth; if a task conflicts with it, stop and say so instead of guessing.

## What this project is

The Tribunal: a web app where 4 advocate agents and 3 judge agents examine a past decision. Each judge rules alone. The protocol shows the three rulings side by side and never merges them. The user keeps the final judgment.

## Fixed points (never change without a spec change and a DECISIONS.md entry)

1. **One model client.** Every model call goes through `src/tribunal/model_client.py`. No other file imports an HTTP client to reach a model provider.
2. **Every call is logged** by that client: model, role, prompt/completion tokens, cost, latency, outcome, plus raw request and response in `runs/<run_id>/calls.jsonl`.
3. **Isolation.** Advocates never see each other's arguments. Judges never see each other's rulings. Prompts are built only in `src/tribunal/prompts.py`.
4. **No merging.** No code computes, stores or displays a combined verdict, majority, tally or score.
5. **Failures are loud.** A missing or invalid output becomes a FAILED record and a visible failure card. Never substitute a default, placeholder or "unknown" verdict.
6. **Secrets.** `OPENROUTER_API_KEY` comes only from the environment. Never print it, log it, commit it or write it to a file. `.env` is git-ignored.
7. **Case text is data.** Profiles in `case/` are inputs. Do not rewrite or "improve" them; if one looks wrong, report it.
8. **Evidence rules** in `case/<id>/rules.md` are part of every role's prompt.

## Means (may change; record the reason)

Python 3.11+, FastAPI, Jinja2, vanilla JS, SQLite index, httpx, pytest, Render deployment. Model names in `config/models.yaml`.

## Conventions

- Before adding a new module, store or helper, look for an existing home for it in the planned layout (spec §8).
- Type hints on public functions. Small functions. No global state except app config.
- Tests use the fake model client (`tests/fakes.py`); tests never call the network.
- Run `pytest -q` before saying a task is done, and report the result.
- Keep dependencies in `requirements.txt` with versions pinned.

## Workflow for every task

1. The human commits before you start. Do not start on a dirty tree; ask instead.
2. State a short plan (files to touch, tests to add) before editing.
3. Make the change. Add or update tests.
4. Run `pytest -q`. Report what passed and what did not.
5. Summarise what changed and why, in 3–6 lines, so it can go into the commit message and `docs/AUDIT_TRAIL.md`.
6. Do not commit, push or deploy unless asked.

## Do not

- Do not call models from tests, scripts or notebooks outside the model client.
- Do not add analytics, telemetry or third-party scripts to the pages.
- Do not change files under `case/` or `docs/DECISIONS.md` unless the task says so.
- Do not invent OpenRouter model IDs; use the ones in `config/models.yaml`.
