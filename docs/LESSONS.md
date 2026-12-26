# Lessons

What building the Tribunal taught us, drawn only from the record: [`AUDIT_TRAIL.md`](AUDIT_TRAIL.md), [`DECISIONS.md`](DECISIONS.md) and [`DESIGN_REVIEW.md`](DESIGN_REVIEW.md). Each lesson names the entry it comes from and what now enforces it. Coding agents read this file before every task ([`../AGENTS.md`](../AGENTS.md)). Add a lesson when an audit entry records a mistake worth not repeating.

## Models and providers

1. **Free models fail in ordinary ways, so plan for it, and let the failure show.** `z-ai/glm-5.3:free` returned HTTP 429 on two runs in a row (D-007). The account's daily free quota ran out mid-run (T-10). Daenerys's free model was rate-limited on the final proof and needed its logged retry (T-FINAL-5). *Enforced by:* one retry per call, FAILED and PARTIAL runs shown as failures (fixed point 5), and the real failed runs kept in `docs/runs/`.
2. **A network timeout is not a call deadline.** httpx's 90 s limits each wait between bytes, not the whole call. One provider held a call open for 9 minutes (D-008, T-08). *Enforced by:* the client streams the response and stops each attempt at 240 s; spec §5 was changed to match (T-09).
3. **"It answers" is not "it works".** In the probes, several models answered a short prompt but broke the format or timed out on a full-size one (T-10, D-015, D-017). *Enforced by:* choosing models only after a probe with the real advocate prompt (D-017).
4. **A spending limit needs a hard stop in code.** With paid models, the per-run cap of $0.25 lives in the one model client, so no path can bypass it (D-016). The whole project cost $0.0166 (T-FINAL-5).

## Secrets and deployment

5. **Pasted keys carry junk.** The first deployed run failed with HTTP 401 on every call, because the key pasted into Render was not accepted (T-07). *Enforced by:* `clean_key()` strips quotes, `Bearer ` and whitespace, and `/healthz` reports `api_key_shape_ok` without showing any part of the key (T-09).
6. **A secret check that matches too loosely gets ignored.** The first secret scan matched the bare prefix `sk-or-v1-` written in an audit entry (T-07). *Enforced by:* matching only the shape of a real key, both in the tests and in the merge gate's hygiene check (T-FINAL-5).
7. **Auto-deploy did not fire, so check what is live.** Render had not picked up a pushed commit 25 minutes later (T-09). *Enforced by:* `/healthz` reports the deployed commit, and every deployed proof records it (T-FINAL-5).

## Working with agents

8. **Review an agent's diff byte by byte, not only its test result.** OpenCode's T-17 change passed every test, yet it put an invisible byte-order mark ahead of the served page's doctype. It also changed separators it was not asked to touch, started a timer from the wrong clock, and left dead code (T-17). *Enforced by:* `test_every_page_starts_with_the_doctype`, and a Claude Code review named in every agent audit entry.
9. **Read the result before committing.** One commit went in before its failing test result was read (T-07), and a spec change rode inside an unrelated commit through `git add -A` (T-09). *Enforced by:* the merge gate on every pull request, with `main` protected so a failing change cannot be merged (D-018, T-FINAL-6).
10. **Test the test.** Before a check is trusted, make it fail on purpose: a planted combining row (T-15), a duplicated model in the config (T-16), a planted key-shaped string and a broken link (T-FINAL-4, T-FINAL-5), and a PR with a deliberately failing test, refused by GitHub (T-FINAL-6). The last also showed that the gate did not name the failing test, which was then fixed.

## The interface

11. **A failure card must say what to do, and the advice must be true.** A budget stop said "run again", which would stop at the same point (DESIGN_REVIEW D-1). *Enforced by:* a "What to do" line for each kind of failure, with its own tests.
12. **Admit what the page cannot do.** A run takes minutes and costs money, one call can take up to 4 minutes, the history list is lost on restart, and live updates can drop. Each is now said on the page where it happens (DESIGN_REVIEW D-3, D-5, D-6, D-7). An empty page says why it is empty and how to fill it (D-4).
