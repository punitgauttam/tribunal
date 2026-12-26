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

### D-008 · 2026-12-21 · What "90 s per call" means (resolved: spec changed)
**Finding:** The client passes `timeout_seconds: 90` to httpx, which limits each network wait (connect, and each wait between bytes), not the total time of a call. OpenRouter keeps the connection alive while a model works, so a call can take longer than 90 s in total. In R-01, Judge C took 130 s and returned a valid ruling.
**Status:** Not changed. A hard 90 s total limit would have failed Judge C in R-01; with free models it would make FAILED runs frequent. Proposed spec change for the team: "90 s without any response from the provider", or a larger total limit. Until then this is a known difference from spec §5.
**Update (same day):** A split-arrangement run on `recursive/flint-v1.1:free` showed the risk: the provider kept the connection open and the first advocate call produced nothing for 9 minutes, after which the process was stopped by hand (`run-20261221-091208-TRB-JS-001`, no call record because no call ended). Without a total limit, a deployed run could hang forever and block the one-run-at-a-time button. The client now reads the response as a stream and also enforces `call_deadline_seconds: 240` (config) per HTTP attempt: past it, the call ends as a `timeout` error, is retried once, and is then FAILED like any other error. `timeout_seconds: 90` still bounds every wait for bytes. 240 s is above the slowest valid call seen so far (130 s). Spec §5 still said "90 s per call" at that point.

### D-009 · 2026-12-21 · Step 2 arrangement and comparison with step 1
**Decision:** `arrangement: split` = advocates on `nvidia/nemotron-3.5-lightning:free`, judges on `nvidia/nemotron-3.5-super-vl:free`. Select it with the `arrangement` key in `config/models.yaml` or `python -m tribunal run TRB-JS-001 --arrangement split`. The deployed default stays `single-model`.
**Why these models:** First choice was judges on `prime-intellect/intellect-4:free`: two runs ended PARTIAL and FAILED on upstream 429s (kept in `docs/runs/`). Second choice, advocates on `recursive/flint-v1.1:free`: the provider held the connection without answering (9 min, then 240 s cut-off; see D-008). At that time Gemma 4, GLM 5.3 and Intellect 4 were all rate-limited upstream; Nemotron Lightning answered. The judges stay on the model that ruled validly in step 1. Limitation: both models are from one family (NVIDIA Nemotron 3.5), so this compares a fast tier against the large tier, not two vendors.
**Comparison (one run each, TRB-JS-001, both COMPLETE):**

| | Step 1 `run-20261221-084810` | Step 2 `run-20261221-092813` |
|---|---|---|
| Models | all Super | advocates Lightning, judges Super |
| Calls | 8 (one format retry) | 7 |
| Tokens (prompt + completion) | 27 055 + 28 161 = 55 216 | 23 265 + 32 535 = 55 800 |
| Advocate completion tokens | 17 674 (5 calls) | 20 948 (4 calls) |
| Cost | $0.00 (free models) | $0.00 (free models) |
| Model time (sum of calls) | 572.0 s | 497.8 s |
| Wall time | 461 s | 383 s |
| Slowest call | 130.5 s (Judge C) | 98.6 s (an advocate) |
| Format failures | Daenerys: 4 points instead of 3, fixed by the retry | none |
| Advocate closings (words) | 96 / 105 / 84 / 99 | 70 / 60 / 80 / 97 |
| Verdicts A / B / C | NOT JUSTIFIED / JUSTIFIED / NOT JUSTIFIED | NOT JUSTIFIED / JUSTIFIED / NOT JUSTIFIED |

Notes: cost is zero for both, so the free-model trade-off is about reliability and time, not price. Step 2 was about 17 % faster in wall time and had no format retry. Lightning wrote shorter closings but used more completion tokens per call, probably reasoning tokens counted as completion. The judges gave the same verdicts in both runs; one run each is too few to say whether the advocates' model changes rulings. Reliability of the free pools (429s, a hanging provider) mattered far more than any difference between the models.

**Resolution (approved by the team, 2026-12-21):** Spec §5 now reads "90 s with no response from the provider, and a hard cap of 240 s per call" (specification v0.2). The spec changed because of real evidence, not taste: a valid 130 s ruling in R-01 showed that a total 90 s limit would fail good calls, and the 9-minute Flint call showed that per-wait timeouts alone can let a run hang forever. The code (`timeout_seconds: 90`, `call_deadline_seconds: 240`) was written first as a flagged deviation, then the spec caught up: the spec and the code changed together, each change recorded here and in the audit trail (T-09).

### D-010 · 2026-12-21 · Step 3 arrangement (`per-role`) and comparison of steps 1–3
**Decision:** `arrangements.per-role.roles` gives each role its own model. The models are those that answered a full-size judge prompt in a probe that day: Nemotron 3.5 Super, Nemotron 3.5 Lightning, Nemotron 3 Nano Omni 30B and LFM-3 1.7B. Intellect 4 is added for Judge C because it answered small prompts. Select with `--arrangement per-role`.
**What did not answer (honestly):** `z-ai/glm-5.3:free`, both Gemma 4 models: upstream 429. `~z-ai/glm-latest:free`: connection error. `nvidia/nemotron-3-ultra-550b-a55b:free`: HTTP 400 "DEGRADED function". `recursive/flint-v1.1:free` and `~recursive/flint-latest:free`: answered a tiny prompt but timed out at the 240 s cap on the full prompt. `prime-intellect/intellect-4:free`: 429 again during the step-3 run, so Judge C failed and the run is PARTIAL. A second try with Judge C on LFM (`run-20261221-101243`) failed at Grey Worm with `429 free-models-per-day`: the account's daily free-request quota was used up. No further run was possible that day without buying credits.
**Comparison (TRB-JS-001, one run per step):**

| | Step 1 single-model `084810` | Step 2 split `092813` | Step 3 per-role `100551` | Step 3 re-run `20261222-082008` |
|---|---|---|---|---|
| Distinct models | 1 | 2 | 5 | 5 |
| Status | COMPLETE | COMPLETE | PARTIAL (Judge C: provider 429) | COMPLETE |
| Calls | 8 | 7 | 8 (2 of them Judge C's failed attempts) | 8 (Judge C: one 90 s timeout, then ok) |
| Tokens (prompt + completion) | 27 055 + 28 161 = 55 216 | 23 265 + 32 535 = 55 800 | 18 663 + 27 464 = 46 127 | 22 997 + 26 195 = 49 192 |
| Cost | $0.00 | $0.00 | $0.00 | $0.00 |
| Model time (sum) | 572.0 s | 497.8 s | 374.1 s | 411.0 s |
| Wall time | 461 s | 383 s | 332 s | 358 s |
| Slowest call | 130.5 s (Judge C, Super) | 98.6 s (advocate, Lightning) | 159.7 s (Jon Snow, Lightning, 10 697 completion tokens) | 90.2 s (Judge C, Super, timed out); slowest valid 77.3 s (Jon Snow, Lightning) |
| Format failures | 1 (Daenerys, 4 points; fixed by retry) | 0 | 0 | 0 |
| Provider failures | 0 | 0 | 2 attempts (Judge C, 429), so Judge C is FAILED | 1 attempt (Judge C, no response for 90 s), recovered by the retry |
| Advocate closings (words) | 96 / 105 / 84 / 99 | 70 / 60 / 80 / 97 | 72 / 38 / 63 / 94 | 85 / 87 / 51 / 84 |
| Judge A | NOT JUSTIFIED (Super) | NOT JUSTIFIED (Super) | NOT JUSTIFIED (Super) | NOT JUSTIFIED (Ultra 550B) |
| Judge B | JUSTIFIED (Super) | JUSTIFIED (Super) | JUSTIFIED (Nano Omni 30B) | JUSTIFIED (Nano Omni 30B) |
| Judge C | NOT JUSTIFIED (Super) | NOT JUSTIFIED (Super) | — no ruling (FAILED) | NOT JUSTIFIED (Super) |

**Did verdicts change?** No, for every ruling that exists. Judge A said NOT JUSTIFIED in all three steps. Judge B said JUSTIFIED in all three, including step 3 on a different model (Nano Omni instead of Super) with arguments from four different models. Judge C has no step-3 ruling to compare: the protocol shows a failure card, not a guess. With one run per step this suggests the judge profiles (Kant / Mill / Arendt) drive the verdicts more than the model does; it does not prove it.
**Other observations:** cost was $0 throughout, so the real costs were time and reliability. More models meant more exposure to free-pool rate limits: step 3 is the only arrangement without a COMPLETE run. Small models (LFM 1.7B) produced valid output; the 1.7B Daenerys argument passed every format check. Tyrion's closing on Nano Omni was the shortest (38 words). The deployed app uses `single-model`, the only arrangement with a clean run on every attempt after the D-007 switch.
**Update (2026-12-22): step 3 re-run, COMPLETE.** The daily free quota had reset. A probe of 11 free models (one small call each, through the model client, no retry) found 5 that answered: Nemotron 3.5 Super, Nemotron 3.5 Lightning, Nemotron 3 Nano Omni 30B, LFM-3 1.7B, and `nvidia/nemotron-3-ultra-550b-a55b:free` (HTTP 400 the day before). Still HTTP 429 upstream: Intellect 4, GLM 5.3, GLM latest, Gemma 4 31B, Gemma 4 26B. `scaledown/toolcall:free` returned HTTP 400 (it does not support `response_format`); Flint was not probed (240 s timeouts on full prompts on 2026-12-21). New `per-role` map: Jon Lightning, Tyrion Nano Omni, Daenerys LFM, Grey Worm Super, **Judge A Ultra**, Judge B Nano Omni, **Judge C Super**. Judge C went on Super because it is the one model that has ruled validly as Judge C every time (steps 1 and 2, and the deployed run `run-20261222-081120`), and only one run was left in the day's budget. Ultra went on Judge A, where a failure would cost one ruling, not the whole run. Run `run-20261222-082008-TRB-JS-001` → COMPLETE, 5 distinct models (the probe found no sixth that answered), the first step-3 run with all seven roles valid. **The verdicts did not change:** A NOT JUSTIFIED (now on a different, 550B model), B JUSTIFIED, C NOT JUSTIFIED, the same as in every earlier run. In every evidence run in `docs/runs/` that produced a ruling, each judge gave the same verdict: Judge A NOT JUSTIFIED in 6 rulings on 3 models (Super, Intellect 4, Ultra), Judge B JUSTIFIED in 5 rulings on 2 models (Super, Nano Omni), Judge C NOT JUSTIFIED in 4 rulings, all on Super. This is still a handful of runs, but it supports the earlier reading that the judge profiles drive the verdicts more than the model does.

### D-011 · 2026-12-23 · Pasted charge sheets are checked, never run (spec v0.3 §3, §7.1, §7.3, §9, §10)
**Decision:** The home page has a second form where a user pastes a charge sheet. `case_loader.parse_charge_sheet()` checks it against the format of the TRB-JS-001 sheet: Case ID, Question, Allowed verdicts (exactly `JUSTIFIED` / `NOT JUSTIFIED`, taken from `formats.VERDICTS`), agreed facts, open questions. An invalid sheet gets an error page listing every gap (HTTP 400). A valid sheet gets "Profiles needed for this case" (HTTP 422), naming the folder and files needed. Neither starts a run or builds a model client.
**Why:** Spec §3 always allowed pasting a sheet, and definition of done point 1 says "the user submits a charge sheet in the agreed format", but v1 runs only full case folders. Running a pasted sheet with the TRB-JS-001 profiles would put the wrong advocates and judges on a different case; generating new profiles is a non-goal. Checking without running gives the user a clear answer and never a fake run. The code came first (T-12, commit `08e4128`), and the spec followed in v0.3. Earlier notes (README row 1, T-FINAL) wrongly called pasting a non-goal.
**Considered:** reusing the TRB-JS-001 profiles for any pasted sheet (rejected, spec §3); hiding the feature until v2 (it would leave §3 and done point 1 unmet); a separate page for pasting (two forms on the home page keep one button per form, so §7.3 was reworded instead).

### D-012 · 2026-12-23 · `calls.jsonl` can be downloaded from the protocol page, with secrets redacted (spec v0.3 §6, §7.2, §9)
**Decision:** The protocol page links `/runs/<id>/calls.jsonl` next to `protocol.md` and `budget.json` (only when the run has a call log). `model_client.redact_secrets()` replaces any `Authorization` / API-key field, the current `OPENROUTER_API_KEY`, `sk-or-…` keys and bearer tokens with `[REDACTED]`. The client applies it before writing each line, and `public_calls_jsonl()` applies it again when the file is served.
**Why:** In T-11 the deployed run's isolation could not be checked from raw requests, because `calls.jsonl` stayed on Render's temporary disk. Spec §9 asks for isolation to be checkable, and the call log holds exactly the requests the models saw. Headers were never logged. Redacting twice also covers a provider that echoes a key in an error body, and any log written by older code.
**Considered:** a separate isolation report computed on the server (the raw requests are the stronger evidence); serving the file unchanged (the defence in depth costs nothing).

### D-013 · 2026-12-23 · Other spec v0.3 changes from the last turns
**Decision:** §9 gains two checks, "Pasted charge sheet" and "No secrets in logs". The "Isolation" check now also covers the downloaded `calls.jsonl` of a real run. The "End-to-end" check now requires all four files (`protocol.md`, `protocol.json`, `budget.json`, `calls.jsonl`) to be downloaded from the deployed app. §10 says a pasted sheet is checked only, never run.
**Why:** T-11 showed that the end-to-end evidence lacked the call log, so isolation on the deployed app rested on tests alone. T-09 and T-12 showed that Render's auto-deploy does not always fire after a push (`autoDeploy: true` in `render.yaml`), so a deployed check must first confirm that the app runs the latest code. That is recorded here as a deployment fact, not a spec rule, because it is a property of the host, not of the Tribunal.

### D-014 · 2026-12-23 · Two versions replace the three-step arrangement (spec v0.4)
**Requirement (professor, asset pack update "Two versions"), as passed on by the team:** "build the Tribunal in 2 versions. Version 1: the same LLM plays all 7 participants. Version 2: each of the 7 participants is played by a different LLM, so 7 distinct LLMs. Everything else is identical in both: the charge sheet, the profiles, the sequence, the output formats. Both versions live in the same repository and the same deployed app. Deadline: Tue 29 Dec 23:55 IST."
**Decision:** Spec v0.4 §5 defines exactly two named versions, `v1-single` (one model for all 7 roles) and `v2-seven` (7 distinct models, one per role, no model used twice). They are defined in `config/models.yaml` under `versions:`, and the user picks one for each run, in the app (case page and home page) or with the CLI (`--version`). A `v2-seven` configuration that reuses a model or misses a role is refused before any run starts. Each run records its version and every role's model in all output files, the history list and the protocol page. A new compare page shows the latest v1 and v2 runs of a case next to each other, with no combined verdict.
**What happens to the old arrangement:** the three-step arrangement (spec v0.1–v0.3 §5: single model → split → per-role up to 7 models) is history. `single-model`, `split` and `per-role` are removed from the config and the code. Their runs stay in `docs/runs/`, and D-007, D-009 and D-010 keep their results and comparison. Old `protocol.json` files keep their `arrangement` field, and the app still opens them, showing "arrangement …" where a new run shows its version. The step-3 runs are not v2 evidence: they used 5 distinct models, not 7.
**Wording:** the spec used "v1" for the product release ("no editing of profiles in v1"). That now reads "this release", so "Version 1" means only the single-model version.
**Considered:** keeping `split` and `per-role` as extra options (rejected: the requirement names exactly two versions, and extra options would blur what the deployed app demonstrates); v2 as "up to 7" models (rejected: the requirement says 7 distinct models).

### D-015 · 2026-12-23 · Probe for seven v2 models: only 4 work (v2 not ready)
**Method:** `python -m tribunal models` read OpenRouter's public list (no key, no quota) at 21:03 IST: 14 `:free` models from 8 families (google, liquid, nvidia, particle-ai, prime-intellect, recursive, scaledown, z-ai). Three were left out before any call: `~z-ai/glm-latest:free` and `~recursive/flint-latest:free` are moving aliases that may point at the same model as `z-ai/glm-5.3:free` and `recursive/flint-v1.1:free`, so using one next to its target could secretly put one model in two roles; `scaledown/toolcall:free` does not support `response_format` (HTTP 400 on 2026-12-22, D-010). That left 11 distinct candidates from 7 families. Each got **one short call** (`{"ok": true}` JSON, no retry) through `ModelClient`. The best 9 then got **one full-size advocate prompt** (Grey Worm's real prompt for TRB-JS-001, about 2 300 prompt tokens, no retry), validated with the advocate format. Logs: `docs/runs/probes/probe-20261223-153352-short/` and `docs/runs/probes/probe-20261223-153500-advocate/` (`calls.jsonl` + `probe.json`).

| Model | Family | Short call | Full advocate prompt |
|---|---|---|---|
| `liquid/lfm-3-1.7b:free` | liquid | ok, 1.6 s | **valid**, 35.5 s, 6 352 completion tokens |
| `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free` | nvidia | ok, 1.6 s | **valid**, 38.2 s, 2 720 |
| `nvidia/nemotron-3.5-lightning:free` | nvidia | ok, 4.5 s | **valid**, 157.9 s, 8 463 |
| `nvidia/nemotron-3.5-super-vl:free` | nvidia | ok, 1.7 s | **valid**, 57.7 s, 3 370 |
| `nvidia/nemotron-3-ultra-550b-a55b:free` | nvidia | ok, 21.9 s | timeout: no complete answer within 240 s |
| `recursive/flint-v1.1:free` | recursive | ok, 18.5 s | timeout at 240 s (as on 2026-12-21) |
| `z-ai/glm-5.3:free` | z-ai | HTTP 429 upstream | HTTP 429 upstream |
| `google/gemma-4-31b-it:free` | google | HTTP 429 upstream | HTTP 429 upstream |
| `prime-intellect/intellect-4:free` | prime-intellect | HTTP 429 upstream | HTTP 429 upstream |
| `google/gemma-4-26b-a4b-it:free` | google | HTTP 429 upstream | not probed (not in the best 9) |
| `particle-ai/particle-1:free` | particle-ai | HTTP 429 upstream | not probed (not in the best 9) |

The best 9 were the 6 models that answered the short call, plus the three strongest of the rate-limited ones (GLM 5.3, Gemma 4 31B, Intellect 4), each still allowed its one full call.
**Result:** 4 models returned valid JSON on the full prompt, all from two families (liquid, nvidia). Version 2 needs 7, so **v2 is not ready**, and no 7th model was faked by reusing one. "HTTP 429 temporarily rate-limited upstream" means the shared free pool of that model was busy, not that the account's daily quota was used up. Calls used today (UTC day): 7 (deployed run) + 11 + 9 = 27.
**What would close the gap (3 models):** (a) re-probe the five rate-limited models (GLM 5.3, Gemma 4 31B, Gemma 4 26B, Intellect 4, Particle 1) at a quieter hour, one short call each, then the full prompt for those that answer; Intellect 4 and Gemma answered on 2026-12-21/22 at times. (b) Re-probe Ultra 550B, which ruled validly as Judge A in 28.9 s on 2026-12-22 (D-010) and timed out today, so its failure looks intermittent. (c) Buying OpenRouter credits (at least $10) raises the free-model limit from 50 to 1 000 requests a day, which makes repeated probing affordable but does not cure upstream 429s. (d) A paid model, or the team's own provider key ("add your own provider key" in the 429 message), would almost surely work, but spec §5 says the models are free, so that needs a spec change and a decision by the team.
**Status:** `config/models.yaml` keeps 7 distinct IDs in `v2-seven` so the distinct-model check and the tests have a real map, and each line carries its probe result. The config's own comment says v2 must not be run until 7 pass. Not decided: which models fill the gap (team).

### D-016 · 2026-12-24 · Personal key with a $5 limit; paid models allowed; a per-run cost cap (spec v0.4.1 §5, §6)
**Decision:** The OpenRouter key in `.env` and on Render is now a personal key from the professor with a **$5 spending limit**. With it, **paid models are allowed** (spec §5 said "free"; v0.4.1 changes that line): a free model is used where one is dependable, a cheap paid one where none is. The model client enforces a **per-run cost cap** of $0.25 (`settings.max_run_cost_usd`). It adds up the `usage.cost` OpenRouter reports for each logged call; once the run's total exceeds the cap, it sends no further call, the refused role gets a FAILED record of kind `budget`, and the run's error starts with "stopped by the budget cap". The cap is recorded in `budget.json` and `protocol.md`. **Target:** under $1.50 in total for all remaining runs and probes, so most of the $5 stays as a margin.
**Why:** D-015 found only 4 of the 7 free models needed for Version 2 working, all from two families. Paid models close the gap and widen the families, but a real spending limit needs a hard stop in code: a run whose models loop or ramble must fail loudly, not drain the key. The cap sits in the one model client (AGENTS.md fixed point 1), so no path can bypass it.
**Limits:** a call already in flight cannot be recalled, and the three judges run in parallel, so a run can end a little above $0.25. A call refused by the cap is not sent and so is not in `calls.jsonl`. It shows on the role's failure card instead. The key's own $5 limit stays the last guard. The key is read only from the environment and is never printed, logged or committed (fixed point 6).
**Considered:** a cap per call (it does not bound a run of seven calls plus retries); a cap checked before each call from a token estimate (prices differ per model and the estimate could be wrong; the reported cost is exact); keeping free models only (D-015 shows v2 cannot be built that way today).

### D-017 · 2026-12-24 · Models for both versions: 7 families for v2, one free model for v1 (closes D-015)
**Method:** `python -m tribunal models --paid --max-output 1` read OpenRouter's public list with prices (no key, no quota) on 2026-12-24 at 11:55 IST. From the families named in the brief, one current, non-batch model each that supports `response_format` and costs under $1 per million output tokens was picked. Each got **one full-size advocate prompt** (Grey Worm's real prompt for TRB-JS-001, about 2 300–3 400 prompt tokens, no retry, validated with the advocate format) through `ModelClient`. Log: `docs/runs/probes/probe-20261224-062805-advocate/` (`calls.jsonl` + `probe.json`). Probe cost: **$0.0043** in total.

| Model | Family | Price in / out (USD per M tokens) | Full advocate prompt | Cost |
|---|---|---|---|---|
| `openai/gpt-6-luna` | openai | 0.10 / 0.50 | **valid**, 7.8 s, 858 completion tokens | $0.00071 |
| `google/gemini-2.5-flash-lite` | google | 0.10 / 0.40 | **valid**, 4.3 s, 532 | $0.00045 |
| `deepseek/deepseek-v4-flash` | deepseek | 0.09 / 0.18 | **valid**, 17.2 s, 1 144 | $0.00032 |
| `mistralai/mistral-5-flash` | mistral | 0.084 / 0.24 | **valid**, 22.8 s, 3 473 | $0.00129 |
| `qwen/qwen3.7-flash` | qwen | 0.03 / 0.13 | **valid**, 30.0 s, 3 209 | $0.00049 |
| `anthropic/claude-haiku-5.5` | anthropic | 0.10 / 0.50 | invalid: `closing` had 128 words (limit 120) | $0.00101 |
| `meta-llama/llama-4-scout` | meta | 0.10 / 0.30 | HTTP 404: no endpoint available to this key | $0 |

**Decision, v2-seven:** 7 distinct models from **7 families**, every one of which returned a valid full advocate prompt in a probe: two of the four free models that passed in D-015 and five paid models from this probe.

| Role | Model | Why here |
|---|---|---|
| Jon Snow | `mistralai/mistral-5-flash` | valid; longest argument of the paid probes |
| Tyrion Lannister | `qwen/qwen3.7-flash` | valid |
| Daenerys Targaryen | `liquid/lfm-3-1.7b:free` | free; valid in D-015 and as Daenerys in D-010 |
| Grey Worm | `google/gemini-2.5-flash-lite` | valid, fastest |
| Judge A | `openai/gpt-6-luna` | valid; a general model of a family that has not judged here before |
| Judge B | `deepseek/deepseek-v4-flash` | valid |
| Judge C | `nvidia/nemotron-3.5-super-vl:free` | free; has ruled validly as Judge C in every earlier run |

Nemotron 3.5 Lightning and Nemotron 3 Nano Omni, the other two free models that passed in D-015, are not used: both are nvidia, and a third and fourth nvidia model would cost two families. Claude Haiku 5.5 is not used: in a real run it would get one format retry, but in the probe it broke the 120-word limit, and five others passed cleanly. Llama 4 Scout had no endpoint for this key. So v2 has no Anthropic or Meta model.
**Decision, v1-single:** stays on `nvidia/nemotron-3.5-super-vl:free`. It is free, the deployed run `run-20261223-121410-TRB-JS-001` was COMPLETE on it, and it was valid in the D-015 probe. If it fails on rate limits, the fallback is a cheap paid model from the table above, recorded here first (never a silent switch).
**Expected cost:** a v2 run is 7 calls at about $0.0005–$0.002 each on the paid roles, so about $0.01; a v1 run is $0. Both are far below the $0.25 per-run cap and the $1.50 target (D-016).
**Not tested by the probe:** the judge format. Each judge model was probed with an advocate prompt only, as the brief asked; the real runs (step 3) test the judges.

### D-018 · 2026-12-25 · The merge gate runs on every push and pull request (GitHub Actions)
**Decision:** The merge gate is a check defined in advance and applied to every change before it enters `main`: cheap automated checks first, human review last. The automated part is [`scripts/merge_gate.py`](../scripts/merge_gate.py), in this order: (1) `pytest -q` with the fake model client; (2) `docs/runs/verify_run.py` on every saved run that has a `calls.jsonl` (version rule, isolation, budget totals, no secrets, no combining words); (3) every relative link in the README and `docs/*.md` points at a tracked file; (4) hygiene: no `.env`, `CLAUDE.md` or `.claude/` tracked, and no tracked file holds a string shaped like a real OpenRouter key. It exits 1 on any failure. [`.github/workflows/merge-gate.yml`](../.github/workflows/merge-gate.yml) runs the same command on **every push and every pull request**, on Python 3.11 with the pinned `requirements.txt`, so a failing change fails the job and shows red on GitHub; the README carries the workflow's badge. The human review comes last: a person reads the diff and the gate's result before the change is kept (for agent work, the review in the audit entry, e.g. T-17).
**No secrets in CI:** the workflow has no secrets and `permissions: contents: read`; `OPENROUTER_API_KEY` is set to an empty string there. No step calls a model: tests use `tests/fakes.py`, and `verify_run.py` reads saved files only. Without the key, the exact-key check reports "not checked"; the key-shape check (added for this) still runs everywhere. Locally, with the key loaded, both run.
**Why:** a gate that runs only when someone remembers to run it is not a gate. Running it in CI on every push and pull request makes the check the same for every change, whoever or whatever made it (Claude Code, OpenCode or a person), and makes a failure visible on the commit itself.
**Branch protection (added 2026-12-25, T-FINAL-6, at the team's request):** `main` is protected, so GitHub now *refuses* a failing change, not just shows it. The rule: changes come only through pull requests; the `gate` check from GitHub Actions (`app_id` 15368) must pass; the branch must be up to date with `main`; administrators are bound too; force pushes and deleting `main` are not allowed. The PR needs 0 approvals, because GitHub does not let an author approve their own PR; the human review is the person who reads the diff and the gate's result and then merges. **Workflow from now on:** every change goes on a branch → `gh pr create` → wait for `gate` to pass → merge. Nothing is pushed to `main` directly. The rule lives in the repository's settings, not in git; a copy read back from the API is in [`merge-gate-proof/protection-main-20261225.json`](merge-gate-proof/protection-main-20261225.json). **Proved once** with PR #1, a deliberately failing test: the gate failed, and GitHub refused a normal merge, an admin merge and a direct push to `main`. The PR was closed without merging ([`merge-gate-proof/`](merge-gate-proof/README.md)).
**Limits:** the rule is a repository setting, so an owner could switch it off in the settings; that would show in the repository's audit log, not in git. The gate checks what can be checked without a model; whether the rulings are good arguments stays with the human review.
**Considered:** calling real models in CI (needs the key as a secret and costs money on every push; refused by AGENTS.md fixed point 6 and the D-016 budget); a pre-commit hook only (runs on one machine and can be skipped); separate CI steps per check (the same command locally and in CI is simpler to trust).

### D-019 · 2026-12-26 · The context file is reviewed: AGENTS.md matches the real workflow; LESSONS.md holds only rules from corrections (session 6)
**Decision:** `AGENTS.md` is the context every coding agent reads first, so it must say what is actually done here. Reviewed against the spec, D-014 to D-018 and the audit trail, it changes as follows (the fixed points are unchanged: they need a spec change):
| Kind | Before | After |
|---|---|---|
| Stale (fixed in T-18) | "Do not commit, push or deploy unless asked." | The PR workflow: branch → `gh pr create` → `gate` passes → merge; never push to `main`, bypass the gate or rewrite history (D-018). |
| Missing (fixed in T-18) | no pointer to the lessons | Read `docs/LESSONS.md` before every task (first line and workflow step 7). |
| Contradictory | "The human commits before you start." | Start from an up-to-date `main` with a clean tree; the agent commits on its own branch. |
| Stale | "Summarise … so it can go into … `docs/AUDIT_TRAIL.md`." | Write the audit entry yourself; add a DECISIONS entry when the task asks for one (consistent with the "Do not" rule on DECISIONS.md). |
| Missing | nothing on deploys | If `src/` or templates changed, say a manual Render deploy is needed, then check that `/healthz` reports the new commit (LESSONS 6). |
| Missing | nothing on the two versions | Version 2 uses 7 distinct models; never reuse one or fall back silently (spec §5, D-015). |
| Missing | nothing on spending | The per-run cost cap stays in the model client; do not bypass or raise it without a decision (D-016). |
| Missing | nothing on outside text | Outside text enters a prompt only inside `data_block()`; agents get no tools (T-19, `docs/SECURITY.md`). |
| Incomplete | "Do not invent OpenRouter model IDs; use the ones in config/models.yaml." | Adds how a new model is added: from the live list, probed with a real prompt, recorded first (D-017). |

`docs/LESSONS.md` now holds **only rules learned from corrections**, each naming the correction and what enforces it: 13 rules. The T-18 draft had a precaution among them (the cost cap, which was set before anything went wrong), now removed and left to D-016. Two corrections that were in the record but not in the file were added: a wrong citation caught before commit (T-18), and an audit ID already in use (T-11).
**Why:** an agent follows its context file literally. A stale rule ("do not commit") contradicted the protected-branch workflow, and missing rules (seven distinct models, the cost cap, data blocks) were enforced only by tests or by a reviewer remembering them. A lessons file mixing corrections with precautions blurs which rules were paid for by a real mistake.
**Considered:** adding the new rules as fixed points (they would need a spec change, and the spec already states the version rule and the cap); putting the lessons inside `AGENTS.md` (it would grow with every correction; a one-line pointer keeps it short).
