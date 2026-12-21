# Tribunal

Four advocates argue. Three judges rule alone. You decide.

The Tribunal is a web app that examines a hard decision from the past with language-model agents. Two advocates defend, two prosecute, and three judges, each working from a different moral and political tradition, give separate rulings with their reasons. The rulings are shown side by side and are never merged into one answer: the final judgment stays with the user.

The first case is **TRB-JS-001**: was Jon Snow justified in killing Daenerys Targaryen? (HBO's *Game of Thrones*, up to Season 8, Episode 6.)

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

Models per role are set in [`config/models.yaml`](config/models.yaml); the `arrangement` key switches between one model for all roles and separate models for advocates and judges.

## Deployment

Deployed app: _to be added_

The app runs as a free Render web service defined in [`render.yaml`](render.yaml):

1. Open `https://dashboard.render.com/blueprint/new?repo=https://github.com/punitgauttam/tribunal`.
2. Paste an OpenRouter key into the `OPENROUTER_API_KEY` field (it is never stored in the repository) and click **Apply**.
3. Render runs `pip install -r requirements.txt`, then `uvicorn tribunal.web.app:app --host 0.0.0.0 --port $PORT --app-dir src`. Health check: `/healthz`.

Without a key the app still starts, shows a red "No API key configured" banner, and refuses to start a run. Render's free disk is temporary: run history lasts until the service restarts.

## Team

Punit Gautam and Abhay Dixit · Agentic Software Engineering, Plaksha University, December 2026.

## Sources

Case material from the course's Jon Snow Case Asset Pack (version 1.0). Judge profiles draw on Kant (*Groundwork*, *The Metaphysics of Morals*, *Perpetual Peace*), Mill (*Utilitarianism*, *On Liberty*, *Considerations on Representative Government*) and Arendt (*The Human Condition*, *On Violence*, *Eichmann in Jerusalem*). The judges do not claim to give these thinkers' own verdicts.
