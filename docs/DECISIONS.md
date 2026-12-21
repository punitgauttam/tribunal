# Decisions

Each decision: date, what was decided, why, and what else was considered. Newest at the bottom.

---

### D-001 · 2026-12-21 · The case pack is stored as Markdown files, one per role
**Decision:** The official asset pack (TRB-JS-001) is transcribed into `case/TRB-JS-001/`: charge sheet, rules, output formats, 4 advocate files, 3 judge files.
**Why:** Each role's prompt is built from exactly one profile file, so isolation can be checked by reading the prompt builder. Plain text diffs well in git.
**Considered:** one JSON file for the whole case (harder to read and review).

### D-002 · 2026-12-21 · Python + FastAPI, server-rendered pages
**Decision:** FastAPI back end, Jinja2 pages, a little vanilla JS for live progress (SSE).
**Why:** Small surface, one language, easy to test, runs on a free Render web service. A run of 7 calls can take minutes; a long-lived server process avoids serverless time limits.
**Considered:** Next.js on Vercel (function time limits are a risk for a multi-minute run).

### D-003 · 2026-12-21 · OpenRouter free models, one model to start
**Decision:** Step 1 of the arrangement: all 7 roles on one free OpenRouter model, set in `config/models.yaml`.
**Why:** Lowest cost, simplest baseline; later steps (advocates vs judges, then up to 7 models) compare against it.
**Considered:** paid models from the start (cost).

### D-004 · 2026-12-21 · Structured JSON output, validated, one retry
**Decision:** Each role answers in JSON matching its format. Invalid output gets one retry with the validation error; then it is FAILED.
**Why:** The definition of done requires every output to follow the format and failures to be visible.

### D-005 · 2026-12-21 · A judge needs all four arguments
**Decision:** If any advocate fails, the run stops before the judges.
**Why:** The pack says each judge gets all four arguments. Ruling on three would be a different trial.

### D-006 · 2026-12-21 · Default model: `z-ai/glm-5.3:free`
**Decision:** Step 1 arrangement uses `z-ai/glm-5.3:free` for all 7 roles (`config/models.yaml`, `default_model`).
**Why:** Taken from the live list at `https://openrouter.ai/api/v1/models` on 2026-12-21. Among the `:free` models it is a large general instruct model with a 1M-token context, and it supports `response_format` / `structured_outputs`, which suits long rule-heavy prompts that must answer in strict JSON.
**Considered:** `nvidia/nemotron-3-ultra-550b-a55b:free` (large, but no `response_format` support listed); `google/gemma-4-31b-it:free` (smaller; kept as the second model for the step-2 arrangement); small models such as `liquid/lfm-3-1.7b:free` (too small for this instruction load).

### D-007 · 2026-12-21 · Default model changed to `nvidia/nemotron-3.5-super-vl:free`; arrangements in config
**Decision:** `default_model` is now `nvidia/nemotron-3.5-super-vl:free`. `config/models.yaml` gains `models` (aliases) and `arrangements` (`single-model`, `split`); the `arrangement` key selects one. Per-role entries other than `default` override it (step 3).
**Why:** `z-ai/glm-5.3:free` (D-006) answered HTTP 429 "temporarily rate-limited upstream" (shared free pool) on a smoke test and on two real runs about 15 minutes apart: `run-20261221-084144-TRB-JS-001` (3 of 4 advocates failed) and `run-20261221-084642-TRB-JS-001` (4 of 4 failed; kept in `docs/runs/` as evidence of a real FAILED run). In the same smoke test, Nemotron 3.5 Super (large, 1M context, supports `response_format`) and `prime-intellect/intellect-4:free` answered valid JSON. The next real run on Nemotron was COMPLETE.
**Considered:** waiting longer for GLM (no guarantee for the graders' runs); `google/gemma-4-31b-it:free` (also rate-limited at the time).

### D-008 · 2026-12-21 · Open: what "90 s per call" means
**Finding:** The client passes `timeout_seconds: 90` to httpx, which limits each network wait (connect, and each wait between bytes), not the total time of a call. OpenRouter keeps the connection alive while a model works, so a call can take longer than 90 s in total. In R-01, Judge C took 130 s and returned a valid ruling.
**Status:** Not changed. A hard 90 s total limit would have failed Judge C in R-01; with free models it would make FAILED runs frequent. Proposed spec change for the team: "90 s without any response from the provider", or a larger total limit. Until then this is a known difference from spec §5.
**Update (same day):** A split-arrangement run on `recursive/flint-v1.1:free` showed the risk: the provider kept the connection open and the first advocate call produced nothing for 9 minutes, after which the process was stopped by hand (`run-20261221-091208-TRB-JS-001`, no call record because no call ended). Without a total limit, a deployed run could hang forever and block the one-run-at-a-time button. The client now reads the response as a stream and also enforces `call_deadline_seconds: 240` (config) per HTTP attempt: past it, the call ends as a `timeout` error, is retried once, and is then FAILED like any other error. `timeout_seconds: 90` still bounds every wait for bytes. 240 s is above the slowest valid call seen so far (130 s). Spec §5 still says "90 s per call"; the team should confirm or change it.
