# Evidence runs

Real runs of TRB-JS-001, copied from `runs/<run_id>/` (protocol.json, protocol.md, budget.json). See `docs/AUDIT_TRAIL.md` (R-01, T-08) and `docs/DECISIONS.md` (D-007 – D-009).

| Run | Arrangement | Models | Status | Why it is here |
|---|---|---|---|---|
| `run-20261221-084810-TRB-JS-001` | single-model (step 1) | all roles `nvidia/nemotron-3.5-super-vl:free` | COMPLETE | Step 1 evidence |
| `run-20261221-092813-TRB-JS-001` | split (step 2) | advocates `nvidia/nemotron-3.5-lightning:free`, judges `nvidia/nemotron-3.5-super-vl:free` | COMPLETE | Step 2 evidence |
| `run-20261221-084642-TRB-JS-001` | single-model | all roles `z-ai/glm-5.3:free` | FAILED | Real provider 429 on every advocate: judges not run, no verdict shown |
| `run-20261221-085721-TRB-JS-001` | split (first try) | advocates Nemotron Super, judges `prime-intellect/intellect-4:free` | PARTIAL | Real 429 on Judges B and C: Judge A's ruling plus two failure cards, no gap filled |
| `run-20261221-090533-TRB-JS-001` | split (second try) | as above | FAILED | All three judges failed (429 / network error) |
