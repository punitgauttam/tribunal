# Coordination design

How the seven roles of a run are coordinated: the patterns, what each role may see, the contracts between them, how a run is watched, what happens when something fails, and what a run costs. Written in session 8 (T-21). The sequence itself is spec §4; the code is [`../src/tribunal/runner.py`](../src/tribunal/runner.py).

## Patterns

```
load + validate case ──► advocate 1 ─► advocate 2 ─► advocate 3 ─► advocate 4 ──► [all 4 valid?] ──► judge A ┐
   (no model call      (each sealed, validated by the format gate,               no → run FAILED       judge B ├─► protocol
    if invalid)         one format retry; independent of each other)              judges not run        judge C ┘   (3 rulings,
                                                                                                    (parallel)    never merged)
```

1. **Independent advocates (fan-out without shared state).** The four advocates are independent: each prompt is built from the case alone, and no advocate's output feeds another. **They are called one after another, not in parallel** (`runner.py`, "Steps 2–3: advocates, one at a time"). Spec §4 permits parallel calls only for judges. Because the advocates share nothing, running them in parallel would change only the wall time, not what any role sees. That would be a spec change, and has not been made.
2. **Parallel judges.** After all four arguments are valid, the three judges run at the same time in a `ThreadPoolExecutor` with 3 workers. They share no state: each gets the same four arguments and nothing from another judge.
3. **A format gate on every output.** No output moves on until it has been validated against its JSON schema ([`../src/tribunal/formats.py`](../src/tribunal/formats.py)). An invalid output gets one retry, with its own errors attached; then it is FAILED. The gate sits between every producer and every consumer: advocate → judges, judge → protocol.
4. **No aggregator.** The pattern ends in three parallel outputs that are shown side by side. There is no step that combines, counts or ranks them (AGENTS.md fixed point 4).

## Roles, boundaries and sealed context

Every prompt is built only in [`../src/tribunal/prompts.py`](../src/tribunal/prompts.py) (fixed point 3). A role sees exactly what is listed below and nothing else. Outside text sits inside data blocks ([`SECURITY.md`](SECURITY.md)).

| Role | May see | Never sees | May do |
|---|---|---|---|
| Advocate (×4: Jon Snow and Tyrion for the defence, Daenerys and Grey Worm for the prosecution) | `rules.md`; its own profile; the advocate output format; the charge sheet (data block) | any other advocate's argument; any ruling | return one JSON argument; no tools |
| Judge (×3: A, B, C) | `rules.md`; its own profile; the judge output format; the charge sheet (data block); the four validated arguments, labelled by advocate and side (data block) | any other judge's ruling or reasoning; the raw (unvalidated) advocate text | return one JSON ruling; no tools |
| Runner (code, not a model) | everything | — | order the calls, apply the format gate, set statuses, write files |
| User | everything, after the run | — | the final judgment |

The seal is structural, not a matter of trust. `advocate_messages()` takes no other role's output as a parameter. `judge_messages()` takes the four arguments and no ruling, and refuses to build if one argument is missing. Checks: `tests/test_runner.py` (no advocate prompt contains another argument; no judge prompt contains another ruling), and `docs/runs/verify_run.py` on the saved `calls.jsonl` of every real run ("isolation over N requests: OK").

## Handoff contracts (JSON)

| From → to | Contract | Checked by |
|---|---|---|
| Advocate → runner | `ADVOCATE_SCHEMA`: `position` (string), `argument` (exactly 3 items of `point` + `facts`), `strongest_point_against` (`objection` + `answer`), `doubt`, `closing` (≤ 120 words) | `validate_advocate` |
| Runner → judge | each validated argument rendered as text by `render_argument()` (name, side, title, then the five fields), all four in one data block | the judge prompt builder needs all four |
| Judge → runner | `JUDGE_SCHEMA`: `verdict` (exactly `JUSTIFIED` or `NOT JUSTIFIED`), `main_principle`, `reasons` (≥ 2 items of `reason` + `facts`), `strongest_objection` (`objection` + `answer`), `doubt` | `validate_judge` |
| Runner → files | `protocol.json` (status, version, every role's model, 4 arguments, 3 rulings or failure records, timestamps), `protocol.md`, `budget.json`, `calls.jsonl` (spec §6) | `tests/test_protocol.py`, `verify_run.py` |
| Runner → web | events: `run` (started), `roles` (the 7 roles), `role` (one role's `status`: waiting / running / done / failed, with `started_at` and a failure `reason`), `done` (final status and error) | `tests/test_web.py` |

Each schema is included in the role's prompt, and the request asks for `response_format: json_object`. A role's raw text is kept in the call log; only the validated, cleaned object moves on.

## How progress is watched

- **Live:** the runner emits an event at every status change. The web app keeps them per run and streams them as Server-Sent Events (`/runs/<id>/events`). The live page shows each role's status, how long each running role has taken (counted from the server's `started_at`), the elapsed time of the run, and a note that one call can take up to 4 minutes. If the connection drops, the page says so and reconnects (DESIGN_REVIEW D-5, D-7).
- **Afterwards:** every model call, retries included, is one line in `calls.jsonl` (model, role, attempt, purpose `first` or `format_retry`, tokens, cost, latency, outcome, raw request and response). `budget.json` holds the per-call table and the totals, and must add up (spec §9). `verify_run.py` re-checks a run from its files alone.
- **Across runs:** the history page and the compare page (latest Version 1 next to latest Version 2, nothing combined).

## Failure plan

| What fails | What happens | Visible as |
|---|---|---|
| Case folder invalid | the run fails before any model call | FAILED, with the reason |
| Version 2 config reuses a model or misses a role | refused before any run starts (no run folder, no call) | error page naming the roles and the model |
| Network error, HTTP 429 or 5xx | **one retry** after a backoff (10 s × attempt; on a 429, the provider's `Retry-After` if longer, at most 60 s), then the call is an error | `retry` then `ok` or `error` in the call log; a failure card |
| No byte from the provider for 90 s, or a call over 240 s | the attempt ends as a timeout (counts as a network error: one retry) | failure card "timeout" |
| Output does not match the format | **one format retry** with the errors attached, then FAILED | failure card "invalid format" with the errors |
| Any advocate FAILED | **the run stops**: judges are not called ("judges never rule on an incomplete record") | run FAILED; each judge's card says "Not run: advocate(s) failed" |
| One or two judges FAILED | the valid rulings are shown; each missing one gets a failure card in its place, never a filled-in verdict | run **PARTIAL** |
| All three judges FAILED | no verdict at all | run FAILED |
| Run cost passes the cap ($0.25, D-016) | the model client sends no further call; the refused role gets a FAILED record of kind `budget` | run error starts with "stopped by the budget cap"; the card explains why running again will not help |

The most a role can cost is 4 attempts: a first call and a format retry, each with one network retry. That makes 28 for a run. No step ever falls back to another model (spec §5).

## Cost per version (real runs)

From the `budget.json` of every saved run of the two versions (all COMPLETE, case TRB-JS-001):

| Run | Version | Where | Calls | Tokens | Cost (USD) | Wall time |
|---|---|---|---|---|---|---|
| `run-20261224-063202` | Version 1 | local | 8 | 54 593 | 0 | 364 s |
| `run-20261224-073758` | Version 1 | deployed | 8 | 53 540 | 0 | 368 s |
| `run-20261224-063817` | Version 2 | local | 7 | 45 272 | 0.00374 | 225 s |
| `run-20261224-074417` | Version 2 | deployed | 7 | 47 104 | 0.00480 | 200 s |
| `run-20261225-174558` | Version 2 | deployed | 8 | 43 347 | 0.00376 | 171 s |
| `run-20261226-155900` | Version 2 | deployed | 7 | 47 900 | 0.00389 | 313 s |

- **Version 1** costs nothing: one free model (`nvidia/nemotron-3.5-super-vl:free`) plays all seven roles. It takes about 6 minutes, because every call goes to the same free model.
- **Version 2** costs **$0.0040 on average** (range $0.0037–$0.0048) and takes about 3.8 minutes (171–313 s; the two free models are the slowest calls). By role over the four runs, the costs were:
  - Jon Snow (`mistralai/mistral-5-flash`): $0.0010–$0.0019;
  - Judge A (`openai/gpt-6-luna`): $0.0010–$0.0012;
  - Tyrion: about $0.0006;
  - Judge B: about $0.0005–$0.0007;
  - Grey Worm: about $0.0005;
  - Daenerys and Judge C, on free models: $0.
- The per-run cap of $0.25 is about 60 times the cost of a Version 2 run. The whole project, probes included, cost $0.0205 (T-22).
