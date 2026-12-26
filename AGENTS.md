# AGENTS.md — context for coding agents

Read this file, `docs/SPECIFICATION.md` and `docs/LESSONS.md` before every task. The specification is the source of truth; if a task conflicts with it, stop and say so instead of guessing.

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
- Version 2 uses 7 distinct models, one per role: never reuse a model to fill a gap, and never fall back to another model silently (spec §5, D-015).
- The per-run cost cap stays in the model client (`settings.max_run_cost_usd`, D-016); do not bypass or raise it without a decision.
- Outside text (a charge sheet, another model's output) enters a prompt only inside a `data_block()` in `prompts.py`, and agents get no tools (`docs/SECURITY.md`, T-19).

## Workflow for every task

1. Start from an up-to-date `main` with a clean tree (`git pull --ff-only`). If the tree is dirty, ask instead.
2. State a short plan (files to touch, tests to add) before editing.
3. Make the change. Add or update tests.
4. Run `pytest -q`. Report what passed and what did not.
5. Write the audit entry in `docs/AUDIT_TRAIL.md` (Asked / Did / Checked / Commit) and a 3–6 line summary for the commit message. When the task asks for a decision to be recorded, add a new `docs/DECISIONS.md` entry (see Do not).
6. Every change goes through a pull request; `main` is protected and refuses anything else (D-018). Work on a branch (`git switch -c <branch>`), commit there, and run `python scripts/merge_gate.py` locally. Then `git push -u origin <branch>`, open a PR with `gh pr create`, and wait for the `gate` check (`gh pr checks <n> --watch`). Merge only when it passes (`gh pr merge <n> --merge --delete-branch`). Never push to `main` directly, never bypass or weaken the gate, and never rewrite history. Deploying to Render stays a manual step for the team: if `src/` or the templates changed, say so, and after the team deploys, check that `/healthz` reports the new commit.
7. Read `docs/LESSONS.md` before starting: it lists the rules learned from corrections in this project and what enforces each. When a task's audit entry records a new correction, add its rule there.

## Do not

- Do not call models from tests, scripts or notebooks outside the model client.
- Do not add analytics, telemetry or third-party scripts to the pages.
- Do not change files under `case/` or `docs/DECISIONS.md` unless the task says so.
- Do not invent OpenRouter model IDs; use the ones in `config/models.yaml`. A new model comes from OpenRouter's live list, is probed with a real prompt, and is recorded in `docs/DECISIONS.md` before it is used (D-017).
