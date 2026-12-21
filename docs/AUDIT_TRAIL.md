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
Commit: <fill in after the first commit>
