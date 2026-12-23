# Evidence runs

Real runs of TRB-JS-001, copied from `runs/<run_id>/` (protocol.json, protocol.md, budget.json; from 23 Dec also calls.jsonl, downloaded from the app). Check any run that has a calls.jsonl with `.venv/Scripts/python docs/runs/verify_run.py docs/runs/<run_id>`. See `docs/AUDIT_TRAIL.md` (R-01, T-08) and `docs/DECISIONS.md` (D-007 – D-009).

| Run | Arrangement | Models | Status | Why it is here |
|---|---|---|---|---|
| `run-20261221-084810-TRB-JS-001` | single-model (step 1) | all roles `nvidia/nemotron-3.5-super-vl:free` | COMPLETE | Step 1 evidence |
| `run-20261221-092813-TRB-JS-001` | split (step 2) | advocates `nvidia/nemotron-3.5-lightning:free`, judges `nvidia/nemotron-3.5-super-vl:free` | COMPLETE | Step 2 evidence |
| `run-20261221-084642-TRB-JS-001` | single-model | all roles `z-ai/glm-5.3:free` | FAILED | Real provider 429 on every advocate: judges not run, no verdict shown |
| `run-20261221-085721-TRB-JS-001` | split (first try) | advocates Nemotron Super, judges `prime-intellect/intellect-4:free` | PARTIAL | Real 429 on Judges B and C: Judge A's ruling plus two failure cards, no gap filled |
| `run-20261221-090533-TRB-JS-001` | split (second try) | as above | FAILED | All three judges failed (429 / network error) |
| `run-20261221-100551-TRB-JS-001` | per-role (step 3) | Jon `nemotron-3.5-lightning`, Tyrion `nemotron-3-nano-omni-30b`, Daenerys `liquid/lfm-3-1.7b`, Grey Worm + Judge A `nemotron-3.5-super-vl`, Judge B `nemotron-3-nano-omni-30b`, Judge C `prime-intellect/intellect-4` (all `:free`) | PARTIAL | Step 3 evidence: 5 models, 6 of 7 roles valid; Judge C hit an upstream 429 and is shown as a failure card |
| `run-20261221-101243-TRB-JS-001` | per-role (2nd try, Judge C on LFM) | as above, Judge C `liquid/lfm-3-1.7b:free` | FAILED | The account's daily free-model quota ran out (`free-models-per-day`) at Grey Worm; judges not run |
| `run-20261221-095828-TRB-JS-001` | single-model, **deployed app** | `nvidia/nemotron-3.5-super-vl:free` | FAILED | First run on Render: every call got HTTP 401 "Missing Authentication header" (the key value set on Render was not accepted); shown as FAILED, no verdict |
| `run-20261222-081120-TRB-JS-001` | single-model, **deployed app** | `nvidia/nemotron-3.5-super-vl:free` | COMPLETE | Spec §9 end-to-end: started with `POST /run` on the deployed app; protocol.md, protocol.json and budget.json downloaded from its routes (calls.jsonl stays on the server by design) |
| `run-20261222-082008-TRB-JS-001` | per-role (step 3 re-run) | Jon `nemotron-3.5-lightning`, Tyrion + Judge B `nemotron-3-nano-omni-30b`, Daenerys `liquid/lfm-3-1.7b`, Grey Worm + Judge C `nemotron-3.5-super-vl`, Judge A `nemotron-3-ultra-550b-a55b` (all `:free`) | COMPLETE | Step 3 evidence: 5 models, all 7 roles valid; Judge C's first attempt timed out at 90 s and the one retry succeeded (D-010 update) |
| `run-20261223-121410-TRB-JS-001` | single-model, **deployed app** | `nvidia/nemotron-3.5-super-vl:free` | COMPLETE | Final end-to-end run (spec v0.3 §9): started with `POST /run` on the deployed app; all four files, **including calls.jsonl**, downloaded from its routes. `verify_run.py`: isolation OK over 7 requests, budget totals equal the call sums, no key or Authorization value |

**Probes** (`docs/runs/probes/`): one call per model, no retry, through `ModelClient`, to find seven distinct models for Version 2 (D-015). `probe-20261223-153352-short`: 11 models, a tiny JSON prompt, 6 answered. `probe-20261223-153500-advocate`: 9 models, the full Grey Worm advocate prompt, 4 valid.
