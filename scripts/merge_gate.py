"""Merge gate: the checks a change must pass before it is merged or deployed (T-FINAL-4).

Usage, from the repository root:  .venv/Scripts/python scripts/merge_gate.py
Makes no model call and no network request. Exits 0 only if every check passes.

1. pytest -q passes (tests use the fake model client).
2. docs/runs/verify_run.py passes on every saved run that has a calls.jsonl: version rule,
   isolation, budget totals, no secrets, no combining words.
3. Every relative link in README.md and docs/*.md points at a file or folder tracked by git.
4. Hygiene: no .env, CLAUDE.md or .claude/ tracked; no tracked file holds a string shaped like a
   real OpenRouter key (sk-or-v1- and 32+ letters or digits); if OPENROUTER_API_KEY is set, neither
   it nor its last 12 characters is in any tracked file. Only file names are printed, never a match.

CI (.github/workflows/merge-gate.yml) runs this on every push and pull request with no secrets;
there the exact-key check reports "not checked" and the key-shape check still runs.
"""
from __future__ import annotations

import os
import posixpath
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
KEY_SHAPE = re.compile(r"sk-or-v1-[A-Za-z0-9]{32,}")


def run(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(args, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")


def tracked() -> list[str]:
    return [p for p in run(["git", "ls-files"]).stdout.splitlines() if p]


def check_pytest() -> tuple[bool, str]:
    out = run([PY, "-m", "pytest", "-q"])
    lines = out.stdout.strip().splitlines() or ["no output"]
    failed = [ln for ln in lines if ln.startswith(("FAILED ", "ERROR "))]
    return out.returncode == 0, "\n  ".join([lines[-1]] + failed)  # name each failing test


def check_runs() -> tuple[bool, str]:
    runs = sorted(p for p in (ROOT / "docs" / "runs").glob("run-*") if (p / "calls.jsonl").is_file())
    bad = []
    for r in runs:
        text = run([PY, "docs/runs/verify_run.py", str(r.relative_to(ROOT))]).stdout
        problems = []
        if not re.search(r"^isolation over \d+ requests: OK$", text, re.M):
            problems.append("isolation")
        if not re.search(r"^budget: .*-> OK$", text, re.M):
            problems.append("budget")
        if re.search(r"^secrets in .*: (?!none$)", text, re.M):
            problems.append("secrets")
        if re.search(r"any file: (?!no$)", text, re.M):
            problems.append("key")
        if not re.search(r"^combining words in protocol.md: none$", text, re.M):
            problems.append("combining words")
        if "version rule:" in text and not re.search(r"-> OK; .*agree on every role's model: OK", text):
            problems.append("version rule")
        if problems:
            bad.append(f"{r.name}: {', '.join(problems)}")
    return not bad, f"{len(runs)} run(s) verified" + (f"; failed: {bad}" if bad else "")


def check_links(files: list[str]) -> tuple[bool, str]:
    have = set(files)
    dirs = set()
    for f in files:
        d = posixpath.dirname(f)
        while d:
            dirs.add(d)
            d = posixpath.dirname(d)
    docs = ["README.md"] + [f for f in files if f.startswith("docs/") and f.endswith(".md")
                            and not f.startswith("docs/runs/run-")]
    missing, count = [], 0
    for doc in docs:
        text = (ROOT / doc).read_text(encoding="utf-8")
        for link in re.findall(r"\]\(([^)\s]+)\)", text):
            if re.match(r"[a-z]+:|#", link):
                continue
            count += 1
            target = posixpath.normpath(posixpath.join(posixpath.dirname(doc), link.split("#")[0])).rstrip("/")
            if target not in have and target not in dirs:
                missing.append(f"{doc} -> {link}")
    return not missing, f"{count} link(s) in {len(docs)} file(s)" + (f"; missing: {missing}" if missing else "")


def check_hygiene(files: list[str]) -> tuple[bool, str]:
    banned = [f for f in files if re.search(r"(^|/)\.env$|(^|/)CLAUDE\.md$|^\.claude/", f)]
    key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    shaped, leaked = [], []
    for f in files:
        try:
            text = (ROOT / f).read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if KEY_SHAPE.search(text):
            shaped.append(f)
        if key and (key in text or key[-12:] in text):
            leaked.append(f)
    detail = (f"banned files: {banned or 'none'}; key-shaped strings: {', '.join(shaped) or 'none'}; "
              "key in tracked files: " + (("yes: " + ", ".join(leaked)) if leaked
                                          else ("no" if key else "not checked (key not set)")))
    return not banned and not shaped and not leaked, detail


def main() -> int:
    files = tracked()
    checks = [("pytest", check_pytest()), ("saved runs", check_runs()), ("links", check_links(files)),
              ("hygiene", check_hygiene(files))]
    for name, (ok, detail) in checks:
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")
    passed = all(ok for _, (ok, _) in checks)
    print("MERGE GATE:", "PASS" if passed else "FAIL")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
