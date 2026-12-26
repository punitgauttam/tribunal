# Evidence: where each requirement is proved

One page for the grader. Each row names the file, test or run that proves a requirement. Links are relative to this folder. Every linked file is in git (checked with `git ls-files` by the merge gate, T-FINAL-4). Last checked on **25 Dec 2026**.

- **Repository:** https://github.com/punitgauttam/tribunal
- **Deployed app:** https://tribunal-qf0m.onrender.com

## 1. Process files

| Requirement | Proof |
|---|---|
| Specification, with its version history | [`SPECIFICATION.md`](SPECIFICATION.md), now v0.4.1. The history is in git: v0.1 in `e850c42` (21 Dec), v0.2 in `6ff3e32` (21 Dec, real-run timeout, D-008), v0.3 in `dc3c5c1` (23 Dec, paste box and call-log download, D-011–D-013), v0.4 in `204c1db` (23 Dec, two versions, D-014), v0.4.1 in `9388fbd` (24 Dec, paid models and cost cap, D-016). See `git log -- docs/SPECIFICATION.md`. |
| Context file, kept from day one | [`../AGENTS.md`](../AGENTS.md), first committed in `e850c42` "T-00: specification, context file, case pack, build plan" (21 Dec 2026), before any code. Every audit entry starts from it. |
| Audit trail | [`AUDIT_TRAIL.md`](AUDIT_TRAIL.md): one entry per agent turn (T-00 to T-17, R-01, T-FINAL, T-FINAL-2, T-FINAL-3, T-FINAL-4). Each gives the spec section, what was asked, what was done, the real `pytest` result and the commit hash. |
| Decisions | [`DECISIONS.md`](DECISIONS.md): D-001 to D-017, each with its reason and the options considered. |
| Build plan | [`BUILD_PLAN.md`](BUILD_PLAN.md) |
| Product vision (session 10) | [`VISION.md`](VISION.md): the user (a student or teacher examining a hard decision), the one primary usefulness (one decision judged from separate traditions, the judgment kept by the user), the decisions it settled (no combined verdict, two versions), what is out of scope, and what real use would test next. |
| Lessons and agent workflow | [`LESSONS.md`](LESSONS.md): 13 rules learned from corrections in this project, each naming the correction (audit, decision or design-review entry) and what now enforces it. [`../AGENTS.md`](../AGENTS.md) was reviewed for stale, contradictory and missing rules; every change is in [D-019](DECISIONS.md) (session 6, T-20). [`../AGENTS.md`](../AGENTS.md) tells agents to read it before every task, and states the workflow: branch → PR with `gh` → `gate` passes → merge (D-018, T-18). |
| Security (session 9) | [`SECURITY.md`](SECURITY.md): entry points for outside text; the four bounding moves (data blocks in [`../src/tribunal/prompts.py`](../src/tribunal/prompts.py), no tools, format validation, no action from model output); least privilege; secrets; pinned dependencies; what is still not solved. Tests: [`../tests/test_security.py`](../tests/test_security.py) (injection cannot bypass validation; `<script>` escaped on every page; no tools in any request) (T-19). |
| Coordination design (session 8) | [`COORDINATION.md`](COORDINATION.md): the patterns (independent sealed advocates, run one after another; parallel judges; a format gate on every output; no aggregator), each role's boundary and what it may see, the JSON handoff contracts, how progress is watched, the failure plan (one network retry, one format retry, FAILED/PARTIAL, stop when an advocate is missing, the $0.25 cost cap), and the cost per version from the 6 real runs (Version 1 $0; Version 2 $0.0040 on average) (T-21, T-22). |
| Interface review (session 4) | [`DESIGN_REVIEW.md`](DESIGN_REVIEW.md): every page checked against spec §7 and "legible: shows, asks, admits" and "a failure must look like a failure". 7 issues, each with its before and after: 5 fixed by Claude Code (`dd586c9`), 2 by OpenCode in T-17 (`3ca5f17`), plus 4 problems found while reviewing OpenCode's change. |
| Merge gate | [`../scripts/merge_gate.py`](../scripts/merge_gate.py): one command that must pass before a change is merged or deployed. It runs `pytest`, then `verify_run.py` on every saved run with a call log, then a check that every link in the README and `docs/*.md` is a tracked file, then a hygiene check (no `.env`, `CLAUDE.md` or `.claude/` tracked; the key in no tracked file). It makes no model call. Result in T-FINAL-4. [`../.github/workflows/merge-gate.yml`](../.github/workflows/merge-gate.yml) runs it on every push and pull request with no secrets, so a failing change shows red on GitHub (badge in the README; [D-018](DECISIONS.md); T-FINAL-5). `main` is protected: a PR is required and `gate` must pass, admins included. Proved with PR #1, a deliberately failing test: GitHub refused a normal merge, an admin merge and a direct push, and the PR was closed unmerged ([`merge-gate-proof/`](merge-gate-proof/README.md), T-FINAL-6). |
| Commit before every agent run | In `git log`, each build turn's commit follows a `pre-T-xx` commit that left a clean tree: `f38d3ef` (pre-T-01), `182a6b4` (pre-T-02), `18ea582`, `de1a133`, `3d3652e`, `03e6eaf`, `05acb3a` (pre-T-07), `bf470c0` (pre-R-01), `7836833` (pre-T-08), `6ff3e32` (pre-T-10), `08e4128` (pre-T-12), `22dc632` (pre-T-15), `0f62839` (pre-T-16). T-11, T-13 and T-14 have no commit named `pre-`, but each started on a clean tree right after the previous turn's commit (`2808498`, `f742bc7`, `2aae812`). History was never rewritten. One commit message (`fa9f08a`) was mangled by Git Bash path conversion; it is recorded, not rewritten (T-FINAL-2). |
| Built by directing the coding agent OpenCode | **T-15**, **T-16** and **T-17** were done by OpenCode 1.19.6 with its default free model `opencode/big-pickle`, through non-interactive `opencode run`. Claude Code orchestrated and reviewed. It made no changes in T-15 and T-16, and fixed four problems in T-17, each named in the audit entry. Prompts, review and results: [`AUDIT_TRAIL.md`](AUDIT_TRAIL.md) (T-15, T-16, T-17). Console logs: [`agent-logs/T-15-opencode.txt`](agent-logs/T-15-opencode.txt), [`agent-logs/T-16-opencode.txt`](agent-logs/T-16-opencode.txt), [`agent-logs/T-17-opencode.txt`](agent-logs/T-17-opencode.txt). Commits: `b03a027`, `7ffac92`, `3ca5f17`. The other turns were done by Claude Code, as each audit entry says. |

## 2. Version 1 and Version 2 (spec §5, D-014 – D-017)

| What | Proof |
|---|---|
| Config | [`../config/models.yaml`](../config/models.yaml). `v1-single` uses one model, `nvidia/nemotron-3.5-super-vl:free`. `v2-seven` uses 7 distinct models from 7 families: Mistral, Qwen, Liquid, Google, OpenAI, DeepSeek, NVIDIA. `check_version()` in [`../src/tribunal/model_client.py`](../src/tribunal/model_client.py) refuses a v2 config with a shared model before any run. |
| How the models were chosen | [`DECISIONS.md`](DECISIONS.md) D-015 (free models: only 4 worked) and D-017 (5 cheap paid models). Probe logs: [`runs/probes/`](runs/probes/). |
| Local proof runs (all 4 files each) | Version 1: [`run-20261224-063202`](runs/run-20261224-063202-TRB-JS-001/) ([protocol.md](runs/run-20261224-063202-TRB-JS-001/protocol.md), [protocol.json](runs/run-20261224-063202-TRB-JS-001/protocol.json), [budget.json](runs/run-20261224-063202-TRB-JS-001/budget.json), [calls.jsonl](runs/run-20261224-063202-TRB-JS-001/calls.jsonl)). Version 2: [`run-20261224-063817`](runs/run-20261224-063817-TRB-JS-001/) ([protocol.md](runs/run-20261224-063817-TRB-JS-001/protocol.md), [protocol.json](runs/run-20261224-063817-TRB-JS-001/protocol.json), [budget.json](runs/run-20261224-063817-TRB-JS-001/budget.json), [calls.jsonl](runs/run-20261224-063817-TRB-JS-001/calls.jsonl)). |
| Deployed proof runs (all 4 files each, downloaded from the app) | Version 1: [`run-20261224-073758`](runs/run-20261224-073758-TRB-JS-001/) ([protocol.md](runs/run-20261224-073758-TRB-JS-001/protocol.md), [protocol.json](runs/run-20261224-073758-TRB-JS-001/protocol.json), [budget.json](runs/run-20261224-073758-TRB-JS-001/budget.json), [calls.jsonl](runs/run-20261224-073758-TRB-JS-001/calls.jsonl)). Version 2: [`run-20261224-074417`](runs/run-20261224-074417-TRB-JS-001/) ([protocol.md](runs/run-20261224-074417-TRB-JS-001/protocol.md), [protocol.json](runs/run-20261224-074417-TRB-JS-001/protocol.json), [budget.json](runs/run-20261224-074417-TRB-JS-001/budget.json), [calls.jsonl](runs/run-20261224-074417-TRB-JS-001/calls.jsonl)). Both are COMPLETE and were run on commit `f4f3630` (T-14). Final Version 2 proof, 25 Dec, commit `41419b4`: [`run-20261225-174558`](runs/run-20261225-174558-TRB-JS-001/) ([protocol.md](runs/run-20261225-174558-TRB-JS-001/protocol.md), [protocol.json](runs/run-20261225-174558-TRB-JS-001/protocol.json), [budget.json](runs/run-20261225-174558-TRB-JS-001/budget.json), [calls.jsonl](runs/run-20261225-174558-TRB-JS-001/calls.jsonl)), COMPLETE, $0.0038 (T-FINAL-5). Data-block proof, 26 Dec, commit `061d932`: [`run-20261226-155900`](runs/run-20261226-155900-TRB-JS-001/) ([protocol.md](runs/run-20261226-155900-TRB-JS-001/protocol.md), [protocol.json](runs/run-20261226-155900-TRB-JS-001/protocol.json), [budget.json](runs/run-20261226-155900-TRB-JS-001/budget.json), [calls.jsonl](runs/run-20261226-155900-TRB-JS-001/calls.jsonl)), COMPLETE, $0.0039; all 7 logged requests hold the `CHARGE SHEET` block and the data rule, the 3 judge requests also the `ADVOCATE ARGUMENTS` block, none offers tools (T-22). |
| Compare page snapshot | [`runs/compare-TRB-JS-001-20261224.html`](runs/compare-TRB-JS-001-20261224.html): the deployed `/compare/TRB-JS-001` page as served after the two deployed runs. It shows both runs side by side, one verdict per judge per version, and no combined verdict. |
| Index of all runs | [`runs/README.md`](runs/README.md) |

## 3. Definition of done (spec §11)

| # | Point | Proof |
|---|---|---|
| 1 | The user submits a charge sheet in the agreed format | [`../case/TRB-JS-001/`](../case/TRB-JS-001/), [`../src/tribunal/case_loader.py`](../src/tribunal/case_loader.py). Tests in [`../tests/test_case_loader.py`](../tests/test_case_loader.py): `test_real_case_loads`, `test_official_charge_sheet_is_valid`, `test_free_text_lists_every_missing_part`. Tests in [`../tests/test_web.py`](../tests/test_web.py): `test_home`, `test_case_view_shows_everything_sent`, `test_invalid_charge_sheet_lists_problems_and_starts_no_run`, `test_valid_charge_sheet_without_profiles_says_profiles_needed`. |
| 2 | 4 advocates and 3 judges run separately; no judge sees another's ruling | [`../src/tribunal/prompts.py`](../src/tribunal/prompts.py). Tests in [`../tests/test_runner.py`](../tests/test_runner.py): `test_no_advocate_sees_another_argument`, `test_no_judge_sees_another_ruling`, `test_prompt_builders_take_no_rulings`. Real runs: `verify_run.py` found isolation OK on all 5 runs with a call log (§5 below). |
| 3 | Each output follows the required format | [`../src/tribunal/formats.py`](../src/tribunal/formats.py), [`../tests/test_formats.py`](../tests/test_formats.py), `test_format_retry_recovers` in [`../tests/test_runner.py`](../tests/test_runner.py). Real format retries: Daenerys in [`run-20261224-073758/budget.json`](runs/run-20261224-073758-TRB-JS-001/budget.json) (`invalid_format`, then `ok`). |
| 4 | The 3 verdicts side by side, never combined | [`../src/tribunal/web/templates/protocol.html`](../src/tribunal/web/templates/protocol.html) and [`compare.html`](../src/tribunal/web/templates/compare.html). Tests: `test_protocol_keeps_three_rulings_apart` and `test_markdown_has_no_combined_verdict` ([`../tests/test_protocol.py`](../tests/test_protocol.py)); `test_compare_page_shows_each_judges_ruling_for_both_versions_separately` and `test_compare_page_contains_no_combined_verdict_majority_tally_or_score` ([`../tests/test_web.py`](../tests/test_web.py), T-15). Every saved `protocol.md` has no combining words (§5). |
| 5 | A failed run is shown as a failure, never as a verdict | `test_failed_run_is_shown_as_failure` and `test_partial_run_shows_failure_card_in_place` ([`../tests/test_web.py`](../tests/test_web.py)); `test_garbage_everywhere_is_failed` ([`../tests/test_runner.py`](../tests/test_runner.py)); `test_cost_cap_fails_the_run_loudly_and_judges_are_not_run` ([`../tests/test_protocol.py`](../tests/test_protocol.py)). Real FAILED and PARTIAL runs: [`run-20261221-084642`](runs/run-20261221-084642-TRB-JS-001/protocol.md) (429), [`run-20261221-085721`](runs/run-20261221-085721-TRB-JS-001/protocol.md) (PARTIAL), [`run-20261221-095828`](runs/run-20261221-095828-TRB-JS-001/protocol.md) (401 on the deployed app). |
| 6 | Deployed; public repository with audit trail | The deployed app (§6 below), this public repository, [`AUDIT_TRAIL.md`](AUDIT_TRAIL.md), and the deployed proof runs in §2. |
| 7 | Both versions in the same repository and deployed app | §2 above. Tests: `test_real_config_defines_both_versions` and `test_real_models_yaml_version_model_rules` (T-16) in [`../tests/test_model_client.py`](../tests/test_model_client.py); `test_v1_run_uses_one_model_everywhere_and_says_so` and `test_v2_run_uses_seven_distinct_models_role_by_role` in [`../tests/test_web.py`](../tests/test_web.py). |

## 4. Spec §9 checks

| Check | Proof |
|---|---|
| Case loads and validates | [`../tests/test_case_loader.py`](../tests/test_case_loader.py) (22 tests) |
| Formats reject bad output | [`../tests/test_formats.py`](../tests/test_formats.py): `test_advocate_missing_field`, `test_closing_over_120_words`, `test_verdict_must_be_exact` and others |
| Isolation | Fake-client tests `test_no_advocate_sees_another_argument` and `test_no_judge_sees_another_ruling` ([`../tests/test_runner.py`](../tests/test_runner.py)). Real runs: [`runs/verify_run.py`](runs/verify_run.py) on each downloaded `calls.jsonl` (§5). |
| No merging | `test_protocol_keeps_three_rulings_apart`, `test_markdown_has_no_combined_verdict`, and the two T-15 compare-page tests |
| Failure is visible | `test_garbage_everywhere_is_failed`, `test_failed_run_is_shown_as_failure`, `test_partial_run_shows_failure_card_in_place` |
| Single model client | `test_single_model_client` ([`../tests/test_model_client.py`](../tests/test_model_client.py)) checks that no `openrouter.ai` or `httpx` call appears outside `model_client.py` |
| Budget complete | `test_budget_totals_equal_sum_of_calls` ([`../tests/test_protocol.py`](../tests/test_protocol.py)). Real runs: `verify_run.py` budget check (§5). |
| Pasted charge sheet | `test_invalid_charge_sheet_lists_problems_and_starts_no_run`, `test_valid_charge_sheet_without_profiles_says_profiles_needed`, `test_paste_works_without_key_and_still_starts_no_run` ([`../tests/test_web.py`](../tests/test_web.py)) |
| No secrets in logs | `test_real_send_uses_header_and_never_logs_key`, `test_key_echoed_by_provider_is_not_logged`, `test_public_calls_jsonl_redacts_old_logs_too` ([`../tests/test_model_client.py`](../tests/test_model_client.py)); `test_calls_jsonl_download_never_contains_key_or_authorization` ([`../tests/test_web.py`](../tests/test_web.py)); `test_no_secrets_or_agent_files_tracked` ([`../tests/test_deploy.py`](../tests/test_deploy.py)). Real runs: §5. |
| Two versions | Version tests in [`../tests/test_model_client.py`](../tests/test_model_client.py) (`test_v2_with_a_shared_model_is_refused` and others), [`../tests/test_protocol.py`](../tests/test_protocol.py) (`test_v2_files_carry_version_and_every_role_model`, `test_runner_refuses_a_v2_config_with_a_shared_model_before_any_call`) and [`../tests/test_web.py`](../tests/test_web.py) (`test_v2_with_a_shared_model_starts_no_run`, `test_history_labels_each_run_with_its_version`, compare-page tests) |
| Seven distinct models | `verify_run.py` "version rule" on both real v2 runs: 7 distinct models, and protocol, budget and every call agree on each role's model (§5) |
| End-to-end | The two deployed proof runs in §2, all 4 files of each downloaded from the app |

Cost guard (spec v0.4.1 §5, D-016): `test_cost_cap_stops_calls_once_the_run_costs_more_than_the_cap` and `test_cost_cap_fails_the_run_loudly_and_judges_are_not_run`.

## 5. `verify_run.py` on every saved run (re-run 24 Dec 2026, T-FINAL-3)

[`runs/verify_run.py`](runs/verify_run.py) checks a run from its saved files alone and makes no model call: formats, the version rule, isolation, budget totals, secrets (`sk-or-v1-`, Authorization or bearer values, and the current key or its last 12 characters) and combining words. The isolation and version-rule checks need `calls.jsonl`, which was saved only from 23 Dec on.

| Run | Status | Version | Version rule | Isolation | Budget | Secrets / key | Combining words |
|---|---|---|---|---|---|---|---|
| `run-20261223-121410` (deployed) | COMPLETE | (arrangement single-model, before v0.4) | – | OK, 7 requests | OK | none / no | none |
| `run-20261224-063202` (local) | COMPLETE | v1-single | OK, 1 model | OK, 8 requests | OK | none / no | none |
| `run-20261224-063817` (local) | COMPLETE | v2-seven | OK, 7 distinct | OK, 7 requests | OK | none / no | none |
| `run-20261224-073758` (deployed) | COMPLETE | v1-single | OK, 1 model | OK, 8 requests | OK | none / no | none |
| `run-20261224-074417` (deployed) | COMPLETE | v2-seven | OK, 7 distinct | OK, 7 requests | OK | none / no | none |
| `run-20261225-174558` (deployed, `41419b4`) | COMPLETE | v2-seven | OK, 7 distinct | OK, 8 requests | OK | none / no | none |
| `run-20261226-155900` (deployed, `061d932`) | COMPLETE | v2-seven | OK, 7 distinct | OK, 7 requests | OK | none / no | none |

The 10 earlier runs (21–22 Dec: 4 COMPLETE, 2 PARTIAL, 4 FAILED) have only `protocol.json`, `protocol.md` and `budget.json`. On those files, every run passed the secrets search, the current-key search and the combining-words search, and every budget's totals equal the sum of its calls.

## 6. Deployed app

**https://tribunal-qf0m.onrender.com**. To confirm it runs the latest commit, compare `GET /healthz` with git:

```
curl -s https://tribunal-qf0m.onrender.com/healthz   # {"ok":true,...,"commit":"<short hash>"}
git log -1 --format=%h
```

`commit` comes from Render's `RENDER_GIT_COMMIT`. Render's auto-deploy did not always fire after a push (T-09, T-12). If the two differ, use **Manual Deploy → Deploy latest commit**. On 24 Dec `/healthz` reported `f4f3630`, equal to HEAD at that time, before the deployed proof runs (T-14). Later commits changed only tests and docs.

## 7. Cost

Total spend, from every saved call log (79 calls in `runs/**/calls.jsonl`): **$0.0205**. That is the paid-model probe $0.0043 + local v2 run $0.0037 + deployed v2 runs $0.0048 (24 Dec), $0.0038 (25 Dec, final proof) and $0.0039 (26 Dec, data-block proof); everything else ran on free models at $0. The 21–22 Dec runs, which have no call log, show $0 in their `budget.json` (free models). Each run has a cost cap of $0.25, and the key has a $5 limit (D-016). These are the costs OpenRouter reported per call; the key's usage page on OpenRouter is the final word.
