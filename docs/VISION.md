# Product vision (session 10)

## The user

A **student or teacher examining a hard decision from the past**. The decision is one where reasonable people disagree, and where the facts are settled but the judgment is not. The first case is a fictional one, chosen because everyone can argue it: was Jon Snow justified in killing Daenerys Targaryen?

- **The student** wants to understand the decision before taking a side.
- **The teacher** wants a shared, checkable record to discuss in class: the same facts, four arguments and three rulings, each with its reasons.

Neither of them wants to be told the answer.

## The one primary usefulness

**Seeing one decision judged from separate traditions, while keeping the judgment yourself.**

Four advocates argue from the same charge sheet. Three judges, each working from a different tradition (duty and right after Kant, harm and liberty after Mill, power and responsibility after Arendt), each rule alone and give their main principle, reasons, the strongest objection and their doubt. The page puts the three rulings side by side and stops there. Its last line is "The judges have ruled. The judgment is yours."

Everything else in the product serves this one use. The live progress shows the work is real. The protocol and budget files make it checkable. The two versions show whether the model matters.

## Decisions this settled

| Decision | Why | Where |
|---|---|---|
| **No combined verdict**: no majority, tally, "2 of 3", agreement count or score, within a run or across versions | A combined verdict would make the decision for the user, which is the one thing the Tribunal must not do. Separate rulings keep the disagreement visible, and the disagreement is what the user came to see. | Spec §1, §7.2; AGENTS.md fixed point 4; tests in `tests/test_protocol.py` and `tests/test_web.py` |
| **Each judge rules alone; advocates never see each other** | A judge who sees another's ruling drifts towards it, and the traditions blur. | Spec §4; `prompts.py`; isolation tests and `verify_run.py` |
| **A failure is shown as a failure** | A missing ruling must never be filled in, or the user would trust a verdict nobody gave. | Spec §7.4; AGENTS.md fixed point 5 |
| **Two versions**: Version 1, one model for all seven roles; Version 2, seven distinct models | It shows whether the verdicts come from the profiles or from the model. In all 30 rulings saved in `docs/runs/` (both versions and the earlier arrangements, on 6 different judge models), each judge always gave the same verdict: A NOT JUSTIFIED 11 times, B JUSTIFIED 10 times, C NOT JUSTIFIED 9 times. That suggests the traditions drive the rulings more than the model does. It is still a small sample on one case, not proof. | Spec §5; D-014 – D-017; `docs/runs/` |
| **Every call is logged and every run is checkable** | A teacher can show students exactly what each model was asked and said. | Spec §6; `calls.jsonl` download |
| **Cheap and capped** | Version 1 is free, a Version 2 run costs about half a cent, and a run is stopped above $0.25, so a class can run it without a budget. | D-016, D-017 |

## Out of scope (this release)

- Running a new case from pasted text. A pasted charge sheet is checked against the format, but a case runs only from a full folder with its own advocate and judge profiles (D-011).
- Generating or editing profiles in the interface.
- Any combined verdict, recommendation or "what you should think".
- Accounts, saved history across restarts, and multi-user use. The deployed history lasts until the server restarts; the evidence runs live in the repository.
- Real-world cases about living people, and legal or medical advice. The evidence rules allow only the agreed facts and the source work.

## What real use would test next

1. **Does it help someone form their own view?** Give a class the protocol before a discussion. Ask each student for a verdict and their reasons before and after reading it. Does their reasoning get more specific (naming facts, objections, doubts), or do they just adopt the ruling they like? This is the test of the one primary usefulness, and no run so far measures it.
2. **Are the rulings stable?** Run each version several times. Does each judge keep its verdict, and do its reasons change? So far each judge has given the same verdict on every model tried, but there are only a few runs.
3. **Do the traditions hold on a second case?** Write the profiles for one more real-history case, such as a ruler's decision with settled facts, and see whether the three traditions still disagree in useful ways rather than converging.
4. **Can a teacher check a run without help?** Hand a teacher the four downloaded files and `verify_run.py`, and see whether they can confirm that no judge saw another judge's ruling.
5. **Does the side-by-side page invite counting anyway?** Watch whether readers still say "two of three said NOT JUSTIFIED". If they do, the layout or the closing line needs more work, because the product's main promise is at stake.
