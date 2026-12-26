# Lessons

Rules learned from corrections in this project, and only those. Each one comes from a time when something went wrong, or was found wrong in a review, and was corrected. Each names the record entry ([`AUDIT_TRAIL.md`](AUDIT_TRAIL.md), [`DECISIONS.md`](DECISIONS.md), [`DESIGN_REVIEW.md`](DESIGN_REVIEW.md)) and what now enforces the rule. Precautions taken before anything went wrong are not lessons and live in the decisions instead (for example the cost cap, D-016). Coding agents read this file before every task ([`../AGENTS.md`](../AGENTS.md)). When an audit entry records a new correction, add its rule here.

## Models and providers

1. **Expect a free model to fail, and let the failure show.** *Correction:* the first default model, `z-ai/glm-5.3:free`, returned HTTP 429 on two runs in a row and was replaced (D-006 → D-007). The account's daily free quota ran out mid-run (T-10), and the final proof needed a logged retry after a 429 (T-FINAL-5). *Enforced by:* one retry per call; FAILED and PARTIAL runs shown as failures (fixed point 5); the real failed runs kept in `docs/runs/`.
2. **A network timeout is not a call deadline.** *Correction:* httpx's 90 s limits each wait between bytes, not the whole call, and one provider held a call open for 9 minutes (D-008, T-08). *Enforced by:* the client streams the response and stops each attempt at 240 s; spec §5 was changed to match (T-09).
3. **Choose a model with the real prompt, not a short one.** *Correction:* models that answered a tiny probe timed out or broke the format on a full-size prompt (T-10, D-015). *Enforced by:* models are chosen only after a probe with the real advocate prompt (D-017).

## Secrets and deployment

4. **Clean a pasted key, and check its shape without showing it.** *Correction:* the first deployed run failed with HTTP 401 on every call, because the key pasted into Render was not accepted (T-07). *Enforced by:* `clean_key()` strips quotes, `Bearer ` and whitespace, and `/healthz` reports `api_key_shape_ok`, never any part of the key (T-09).
5. **Match a secret by its real shape.** *Correction:* the first secret scan matched the bare prefix `sk-or-v1-` written in an audit entry (T-07). *Enforced by:* matching only the shape of a real key, in the tests and in the merge gate's hygiene check (T-FINAL-5).
6. **Check what is live; do not assume a push deployed.** *Correction:* Render had not picked up a pushed commit 25 minutes later (T-09). *Enforced by:* `/healthz` reports the deployed commit, and every deployed proof records it (T-FINAL-5).

## Working with agents

7. **Review an agent's diff byte by byte, not only its test result.** *Correction:* OpenCode's T-17 change passed every test, yet it put an invisible byte-order mark ahead of the served page's doctype. It also changed separators it was not asked to touch, started a timer from the wrong clock, and left dead code (T-17). *Enforced by:* `test_every_page_starts_with_the_doctype`, and a Claude Code review named in every agent audit entry.
8. **Read the result before committing, and commit only the task.** *Correction:* one commit went in before its failing test result was read (T-07), and a spec change rode inside an unrelated commit through `git add -A` (T-09). *Enforced by:* the merge gate on every pull request, with `main` protected so a failing change cannot be merged (D-018, T-FINAL-6).
9. **Make a check fail on purpose before trusting it.** *Correction:* the PR with a deliberately failing test showed that the gate said "1 failed" without naming the test; the gate was fixed (T-FINAL-6). *Enforced by:* a mutation or negative control in each audit entry that adds a check (T-15, T-16, T-FINAL-4, T-FINAL-5, T-19).
10. **Check every claim in a document against its source before committing.** *Correction:* a design-review citation in the first draft of this file was wrong, and was fixed before commit (T-18). *Enforced by:* the audit entry's *Checked* line names what was looked up; the merge gate checks that every link resolves.
11. **Check that a record ID is free before using it.** *Correction:* a brief named an entry T-09, an ID already used, and it became T-11 (T-11). *Enforced by:* looking up the last ID in `AUDIT_TRAIL.md` and `DECISIONS.md` before writing an entry.

## The interface

12. **A failure card must say what to do, and the advice must be true.** *Correction:* a budget stop said "run again", which would stop at the same point (DESIGN_REVIEW D-1). *Enforced by:* a "What to do" line for each kind of failure, with its own tests.
13. **Say on the page what it cannot do.** *Correction:* the design review found pages that hid what a run costs and how long it takes, a slow call that looked frozen, a history list that is lost on restart without saying so, a dropped live connection that showed nothing, and an empty compare page with no way forward (DESIGN_REVIEW D-3 to D-7). *Enforced by:* each is now said on the page where it happens, with a test for each.
