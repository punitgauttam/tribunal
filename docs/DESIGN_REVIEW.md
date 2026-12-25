# Design review of the interface (session 4)

Review date: 25 Dec 2026. Reviewer: Claude Code. Five issues were fixed by Claude Code; D-4 and D-5 were fixed by OpenCode in T-17 (see `docs/AUDIT_TRAIL.md`).

Every page was checked against spec §7 and the course's two design tests:

- **Legible: shows, asks, admits.** The page shows what will happen and what did happen, asks before it acts, and admits limits and failures.
- **A failure must look like a failure.** It is red and names the role and the reason, with what to do next. It never looks like a verdict.

§7 has four parts: the user flow with its wrong paths (§7.1), the information hierarchy of the protocol page (§7.2), the interaction model (§7.3) and the feedback when a run is slow, has failed or has nothing to show (§7.4).

Method: I read every template, the CSS and `live.js`, and the routes in `web/app.py`. I put each page into its states (normal, empty, running, PARTIAL, FAILED, budget stop, no key, run already in progress, invalid input) with the fake client in tests. I fixed only what breaks a §7 rule or the two tests above. Polish that breaks no rule is listed under "Checked, not changed".

## Pages checked

| Page | States checked | Verdict |
|---|---|---|
| Home `/` | normal, no key, run in progress, configuration unreadable | 1 issue (D-2, D-3) |
| Case `/case/<id>` | normal, no key, run in progress, a version that cannot run | OK |
| Running `/runs/<id>/live` | waiting, running, done, failed role, dropped connection | 2 issues (D-5, D-7) |
| Protocol `/runs/<id>` | COMPLETE, PARTIAL, FAILED, advocate failure (judges not run), budget stop | 1 issue (D-1) |
| History `/history` | empty, with runs | 1 issue (D-6) |
| Compare `/compare/<id>` | both versions, one version only, none, a failed ruling | 1 issue (D-4) |
| Charge sheet check `/charge-sheet` | invalid, valid without profiles, valid with an existing folder | 1 issue (D-2) |
| Error pages | no key, run in progress, no or unknown version, v2 shared model, unknown case or run | OK |

## Issues, before and after

### D-1 · A budget stop showed no reason and gave the wrong advice (protocol page) — fixed by Claude Code
- **Rule:** §7.4 says a failure shows the failing role, the reason and what to do. A failure must look like a failure.
- **Before:** the per-run cost cap (D-016) added a new failure kind, `budget`, but the page's explanations (`FAILURE_HELP`) had no entry for it. The card read "Reason: budget. budget cap: …" with no plain sentence, and then "What to do: run the case again". That advice is wrong, because a re-run with the same models is likely to stop at the same point.
- **After:** the card explains "This call was not sent: the run had already cost more than the per-run cost cap". Its **What to do** points to the models' prices in `config/models.yaml` and the cap setting. Each failure kind can now have its own action (`FAILURE_ACTION`); the others still say "Run the case again."
- **Tests:** `test_budget_stop_card_explains_itself_and_does_not_just_say_run_again` and `test_other_failures_still_say_run_again`. The test fake now passes the config's cost cap to the fake client, so the cap can be tested through the web app.

### D-2 · "In v1" now reads as "Version 1" (home page, pasted-sheet page) — fixed by Claude Code
- **Rule:** legible (shows). D-014 renamed the release "this release" so that "Version 1" means only the one-model version.
- **Before:** "In v1 a case also needs its own advocate and judge profiles …" on the home page and "In v1 a case runs only from a full case folder" on the pasted-sheet page. A reader who had just chosen Version 2 could think the limit applied to Version 1 only.
- **After:** both say "In this release …".
- **Test:** `test_no_ambiguous_v1_wording_and_honest_time_and_cost_on_home`.

### D-3 · The home page hid what a run costs and how long it takes — fixed by Claude Code
- **Rule:** legible (admits); §7.4 feedback.
- **Before:** "A run takes a few minutes on free models." Since D-017 this is untrue for Version 2, which uses five paid models, and the page never mentioned cost or the cap.
- **After:** "A run takes about 3–7 minutes. Version 1 runs on a free model; Version 2 uses five cheap paid models and costs about half a cent per run. A run that costs more than $0.25 is stopped." The times and costs are those of the four runs from 24 Dec in `docs/runs/`.
- **Test:** same as D-2.

### D-4 · The compare page with no runs was an empty grid of dashes — fixed by OpenCode (T-17)
- **Rule:** §7.4 (empty).
- **Before:** on a fresh deployment, or after a redeploy, `/compare/TRB-JS-001` showed a table with "No Version 1 run of this case yet" in one cell and "—" in every other, and no judge rows at all. It neither said what to do nor linked to the run.
- **After:** with no run of either version, the page shows a card "No runs of this case yet. There are no Version 1 or Version 2 runs of TRB-JS-001 to compare yet." with a **Run this case** button to `/case/TRB-JS-001`, and no table. With one version only, the table stays, and the missing version's cells keep "No Version 2 run of this case yet."
- **Tests (OpenCode):** `test_compare_page_no_runs_links_to_case`, `test_compare_page_with_only_one_version_keeps_table_and_per_cell_message`, and the updated first assertions of `test_compare_page_shows_latest_v1_and_v2_side_by_side_without_combining`.

### D-5 · A running role gave no sign of time, so a slow call looked frozen (live page) — fixed by OpenCode (T-17)
- **Rule:** §7.4 (slow: "live progress per role, never a blank page").
- **Before:** a role showed only "running" for as long as its call lasted, up to 240 s (D-008). The page showed only the total elapsed time, so a long call looked the same as a hung page.
- **After:** the page says once, "A single call can take up to 4 minutes." Each running role shows its own time running (m:ss), updated every second, which stops when the role ends. In review, Claude Code made the time count from the server's start time of the role (`started_at`, now in every role event), not from when the browser heard of it. A page opened mid-run therefore shows the true time instead of 0:00.
- **Tests:** `test_live_page_shows_per_role_timer_and_four_minute_note` (OpenCode); `test_role_events_carry_the_server_start_time_for_the_live_timer` (Claude Code).

### D-6 · History did not admit that it is lost on restart — fixed by Claude Code
- **Rule:** legible (admits).
- **Before:** after each Render redeploy the deployed history was empty, showing only "No runs yet.", with no hint that earlier runs had existed or where their record is.
- **After:** a note above the list, in both states: "Runs started on this server. The list is kept until the server restarts or is redeployed; the evidence runs are saved for good in the repository under `docs/runs/`." "No runs yet." stays, as §7.4 requires.
- **Test:** `test_history_admits_it_is_lost_on_restart`.

### D-7 · A dropped live connection showed nothing (live page) — fixed by Claude Code
- **Rule:** §7.4 (slow: never a blank page); legible (admits).
- **Before:** `live.js` showed "Live updates were interrupted" only when the browser had given up (`readyState CLOSED`). On a dropped connection the browser retries by itself (`CONNECTING`), so the note never appeared, and the list froze silently.
- **After:** the note appears on any error while the run is unfinished: "Live updates were interrupted; reconnecting. The run continues on the server. If this stays, open the protocol once the run has ended." It is in the warning colour and hides again when events arrive.
- **Test:** `test_live_page_says_when_updates_are_interrupted` (checks the script; there is no browser in the tests).

## Checked, not changed

- **Information hierarchy (§7.2):** the protocol page follows the order exactly: status banner (red for FAILED), version and role → model table, three rulings in equal columns (stacked under 860 px), arguments grouped Defence | Prosecution, charge sheet collapsed, budget with three downloads, closing line. No tally anywhere (tests `test_protocol_keeps_three_rulings_apart`, T-15 compare tests).
- **Asks:** the version picker has no preselected choice (`required` radios), and the case page shows every role's model for each version before the run.
- **Wrong paths (§7.1):** each has its own error page with a red banner, the words "No run was started", and a way back. Covered by tests: no key, run in progress (button disabled and a 409 page), no or unknown version, v2 with a shared model, invalid pasted sheet, valid sheet without profiles.
- **A failure looks like a failure:** failure cards are red-bordered, start with "FAILED — <role>", and take the place of the missing output. A FAILED run's banner says "It produced no verdict", and the closing line becomes "Run the case again". PARTIAL is amber, never green.
- **Not changed (polish, no rule broken):** the nav link "Compare versions" points to TRB-JS-001, the only case. Times in History are UTC, which the column heading says.

## Problems found while reviewing OpenCode's T-17 change (fixed by Claude Code)

- **A byte-order mark** (U+FEFF) at the start of `compare.html` and `live.js`. In a Jinja child template, text before `{% extends %}` is sent to the browser, so every compare page began with an invisible character before `<!DOCTYPE html>`, which can put browsers into quirks mode. Removed. `test_every_page_starts_with_the_doctype` now checks every page, and that no template, script or stylesheet starts with a BOM.
- **Separators changed without being asked:** "·" became "—" in the compare and live titles and on the live page, which made them differ from the other pages. Restored.
- **Dead code in `live.js`:** a branch that assigned a value to itself. Removed.
- **The timer started when the browser heard of the role,** not when the role started. Fixed with `started_at` (see D-5).
