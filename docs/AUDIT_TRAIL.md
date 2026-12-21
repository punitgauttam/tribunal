# Audit trail

One entry per agent turn. Each links the specification section it serves, what the agent was asked, what it did, and how the result was checked. The matching commit hash goes in the entry.

Format:

```
### T-NN · YYYY-MM-DD · <short title>
Spec: §x.y
Agent: <OpenCode + model>
Asked: <the instruction, or a link to it under docs/prompts/>
Did: <files changed, in 2–4 lines>
Checked: <tests run and result; manual checks>
Result: accepted | changed | rejected (why)
Commit: <hash>
```

---

### T-00 · 2026-12-21 · Specification, context file and case pack
Spec: all
Agent: none (written by the team)
Asked: —
Did: Added `docs/SPECIFICATION.md`, `AGENTS.md`, `docs/DECISIONS.md`, `docs/BUILD_PLAN.md`, the TRB-JS-001 case files, `.gitignore`, `.env.example`, `requirements.txt`.
Checked: Case files compared line by line with the course asset pack (version 1.0).
Result: accepted
Commit: e850c42

### T-01 · 2026-12-21 · Case loader
Spec: §3, §4 step 1
Agent: Claude Code (Claude Opus 5.5)
Asked: Turn 1 of `docs/BUILD_PLAN.md` — implement `src/tribunal/case_loader.py` (load `case/<CASE_ID>/`, parse front matter, validate 1 charge sheet, rules, output formats, 4 advocates (2+2), 3 judges, raise `CaseError`), add `tests/test_case_loader.py` with the real folder and ≥3 invalid temp folders, add `pyproject.toml`.
Did: Added `case_loader.py` (`Case`/`Profile` dataclasses, `load_case`, `list_cases`, case-ID pattern check against path traversal, fixed role order defence→prosecution and judges A→C), `pyproject.toml` (src layout, pytest pythonpath), project paths in `tribunal/__init__.py`. Before the first commit `.gitignore` was changed from `runs/` to `/runs/`, because the old pattern also hid `docs/runs/`, which spec §6 says must be committed.
Checked: `python -m pytest -q` → 16 passed (real case, copy, missing folder, bad IDs, missing rules, 3 advocates, unbalanced sides, 4 judges, no front matter, bad side, duplicate IDs, CRLF files).
Result: accepted
Commit: 097cc59

### T-02 · 2026-12-21 · Output formats
Spec: §4 steps 3 and 6
Agent: Claude Code (Claude Opus 5.5)
Asked: Turn 2 of `docs/BUILD_PLAN.md` — implement `src/tribunal/formats.py` with JSON schemas and validators for advocate output (position, argument with exactly 3 points, strongest_point_against, doubt, closing ≤ 120 words) and judge output (verdict exactly "JUSTIFIED"/"NOT JUSTIFIED", main_principle, reasons ≥ 2, strongest_objection, doubt), returning human-readable errors; add `tests/test_formats.py`.
Did: Added `formats.py` (`ADVOCATE_SCHEMA`, `JUDGE_SCHEMA`, `parse_json_output` that only tolerates a ```json fence, `validate_advocate`, `validate_judge`, `clean_*` that keep only the format's fields so no extra field such as a tally can leak into the protocol). Each argument point and each reason carries its own `facts`; objections carry `objection` + `answer`. Added `tests/samples.py` and `tests/test_formats.py`.
Checked: `python -m pytest -q` → 53 passed (missing fields, closing 121 vs 120 words, 0/2/4 points, 9 near-miss verdicts such as "justified", " JUSTIFIED", "PARTLY JUSTIFIED", 1 reason, garbage JSON).
Result: accepted
Commit: <pending>
