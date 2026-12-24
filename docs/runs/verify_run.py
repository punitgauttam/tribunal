"""Check a run folder (spec §9): formats, isolation, budget totals, no secrets, no combined verdict.

Usage, from the repository root:  .venv/Scripts/python docs/runs/verify_run.py docs/runs/<run_id>
Reads only the saved files; it makes no model call.

Isolation: an advocate request must not contain text from another advocate's argument, and a judge
request must contain all four closings and no text from another judge's ruling. Text that is shared
by design (the case files, and for judges the four arguments, which rulings often quote) is not
counted as a leak.
"""
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, "src")
from tribunal.formats import validate_advocate, validate_judge, word_count  # noqa: E402

run = Path(sys.argv[1])
p = json.loads((run / "protocol.json").read_text(encoding="utf-8"))
b = json.loads((run / "budget.json").read_text(encoding="utf-8"))
calls = [json.loads(l) for l in (run / "calls.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
print("status:", p["status"], "| version:", p.get("version") or f"none (arrangement {p.get('arrangement')})",
      "| calls:", len(calls), "| error:", p.get("error"))

# version rule (spec v0.4 §5): v1 one model for all 7 roles, v2 seven distinct models; files agree
models = p.get("models") or {}
if p.get("version"):
    n = len(set(models.values()))
    rule = {"v1-single": n == 1, "v2-seven": n == 7 == len(models)}.get(p["version"], False)
    agree = (b.get("version") == p["version"] and b.get("models") == models
             and all(a["model"] == models[a["advocate"]] for a in p["arguments"])
             and all(r["model"] == models[r["judge"]] for r in p["rulings"])
             and all(c["model"] == models[c["role"]] for c in calls))
    print(f"version rule: {n} distinct model(s) for {len(models)} roles -> {'OK' if rule else 'BROKEN'}; "
          f"protocol, budget and calls agree on every role's model: {'OK' if agree else 'MISMATCH'}")
    for role, model in models.items():
        print(f"  {role:20} {model}")

args = {a["advocate"]: a for a in p["arguments"]}
rulings = {r["judge"]: r for r in p["rulings"]}
for aid, a in args.items():
    errs = validate_advocate(a["argument"]) if a["argument"] else ["no argument"]
    print(f"  advocate {aid:20} {a['status']:8} model={a['model']} closing={word_count(a['argument']['closing']) if a['argument'] else '-'}w errors={errs}")
for jid, r in rulings.items():
    errs = validate_judge(r["ruling"]) if r["ruling"] else ["no ruling"]
    print(f"  judge {jid:8} {r['status']:8} model={r['model']} verdict={r['ruling']['verdict'] if r['ruling'] else '-'} errors={errs}")


def snippets(obj):
    """Distinctive strings (>= 40 chars) of an output, to search for in other requests."""
    out = []
    if isinstance(obj, dict):
        for v in obj.values():
            out += snippets(v)
    elif isinstance(obj, list):
        for v in obj:
            out += snippets(v)
    elif isinstance(obj, str) and len(obj) >= 40:
        out.append(obj[:80])
    return out


from tribunal.case_loader import load_case  # noqa: E402
case = load_case(p["case_id"])
shared = "\n".join([case.charge_sheet, case.rules, case.output_formats] + [x.body for x in case.advocates + case.judges])


def leaks(output, text):
    """Snippets of `output` found in `text` that are not shared case text."""
    return [s for s in snippets(output) if s in text and s not in shared]


all_args = "\n".join(json.dumps(a["argument"], ensure_ascii=False) for a in p["arguments"] if a["argument"])
all_args += "\n" + "\n".join(x for a in p["arguments"] if a["argument"] for x in snippets(a["argument"]))
problems = []
checked = 0
for c in calls:
    checked += 1
    sent_plain = "\n".join(m["content"] for m in c["request"]["messages"])
    role = c["role"]
    if role in args:  # advocate: must not contain any other advocate's output
        for other, a in args.items():
            if other != role and a["argument"] and leaks(a["argument"], sent_plain):
                problems.append(f"advocate {role} request contains output of {other}")
    elif role in rulings:  # judge: must contain all 4 closings, no other ruling
        for other, r in rulings.items():
            # rulings may quote the advocates word for word; every judge legitimately receives those
            if other != role and r["ruling"] and [x for x in leaks(r["ruling"], sent_plain) if x not in all_args]:
                problems.append(f"judge {role} request contains ruling of {other}")
        missing = [aid for aid, a in args.items() if a["argument"] and a["argument"]["closing"][:80] not in sent_plain]
        if missing:
            problems.append(f"judge {role} request lacks closings of {missing}")
print(f"isolation over {checked} requests:", "OK" if not problems else problems)

# budget
sums = {k: sum(c[k] for c in calls) for k in ("prompt_tokens", "completion_tokens", "latency_ms")}
cost = round(sum(c["cost_usd"] for c in calls), 8)
t = b["totals"]
ok = (t["calls"] == len(calls) == len(b["calls"]) and all(t[k] == v for k, v in sums.items())
      and abs(t["cost_usd"] - cost) < 1e-9)
print(f"budget: totals={t} | sums={sums} cost={cost} -> {'OK' if ok else 'MISMATCH'}")
print("outcomes:", [(c["role"], c["attempt"], c["outcome"], c["latency_ms"]) for c in calls])

# secrets
pat = re.compile(r'sk-or-v1-[A-Za-z0-9]|\\?"authorization\\?"\s*:|authorization:\s*bearer|bearer\s+sk-|[\s"]bearer\s+[A-Za-z0-9._-]{24,}', re.I)
for f in sorted(run.iterdir()):
    hits = pat.findall(f.read_text(encoding="utf-8"))
    print(f"secrets in {f.name}: {hits or 'none'}")
key = os.environ.get("OPENROUTER_API_KEY", "").strip()
if key:  # the value itself is never printed
    found = [f.name for f in sorted(run.iterdir()) if key in f.read_text(encoding="utf-8")
             or key[-12:] in f.read_text(encoding="utf-8")]
    print("current API key (or its last 12 characters) in any file:", found or "no")

# no combined verdict
md = (run / "protocol.md").read_text(encoding="utf-8")
comb = re.findall(r"majority|tally|unanim|consensus|combined verdict|overall verdict|\bscore\b|\b[0-3] of 3\b", md, re.I)
print("combining words in protocol.md:", comb or "none")
