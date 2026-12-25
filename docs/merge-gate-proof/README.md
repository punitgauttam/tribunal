# Merge gate proof: GitHub refuses a failing change (T-FINAL-6, 25 Dec 2026)

`main` is protected (decision D-018 in [`../DECISIONS.md`](../DECISIONS.md)). Every change must come through a pull request, and the `gate` check (workflow [`../../.github/workflows/merge-gate.yml`](../../.github/workflows/merge-gate.yml), which runs [`../../scripts/merge_gate.py`](../../scripts/merge_gate.py)) must pass on a branch that is up to date with `main`. The rule also binds administrators, so the owner cannot bypass it.

## The rule as GitHub holds it

[`protection-main-20261225.json`](protection-main-20261225.json), read back with `gh api repos/punitgauttam/tribunal/branches/main/protection`:

| Setting | Value |
|---|---|
| Required check | `gate`, from GitHub Actions only (`app_id` 15368), so no other app or script can report it as passed |
| Branch must be up to date with `main` | yes (`strict`) |
| Pull request required | yes; 0 approvals, because GitHub does not let an author approve their own PR. The human review is the person who reads the diff and merges it. |
| Applies to administrators | yes (`enforce_admins`) |
| Force pushes, branch deletion | not allowed |

## The test

1. Branch `proof/failing-gate` added one test, `tests/test_gate_proof.py`, that always fails (`assert 1 + 1 == 3`). It was commit `74860d2`, on top of `main` at `5417511`.
2. Pull request [#1](https://github.com/punitgauttam/tribunal/pull/1) was opened from it. The gate ran twice (once for the push, once for the PR, runs `51826137827` and `51826148323`) and **failed** both times: `[FAIL] pytest: 1 failed, 187 passed`, `MERGE GATE: FAIL`. The other three checks passed.
3. GitHub showed the PR as `mergeStateStatus: BLOCKED`, with both `gate` checks at `FAILURE`.
4. Three ways in were tried, and all three were **refused**:
   - `gh pr merge 1 --merge` → "not mergeable: the base branch policy prohibits the merge", exit 1.
   - `gh pr merge 1 --merge --admin`, the owner trying to bypass → `Required status check "gate" is failing`, exit 1.
   - `git push origin proof/failing-gate:main`, a direct push to `main` → `GH006: Protected branch update failed … Required status check "gate" is failing`, `(protected branch hook declined)`, exit 1.
5. The PR was closed without merging (`state: CLOSED`, `mergedAt: null`), and the branch was deleted. `main` on GitHub stayed at `5417511`, and `tests/test_gate_proof.py` is not on `main` (HTTP 404).

The full output of steps 2–5 is in [`proof-20261225.txt`](proof-20261225.txt), as printed.

## What it showed, and one fix

The gate's CI output showed *that* pytest failed but not *which* test, because the gate printed only pytest's last line. `merge_gate.py` now also lists each `FAILED` / `ERROR` line from pytest. That fix came through the PR that added this page, under the same rule.
