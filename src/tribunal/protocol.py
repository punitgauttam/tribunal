"""Writes a run's outputs (spec §6): protocol.json, protocol.md, budget.json, and the history index.

The three rulings are kept apart. No field, sentence or number here combines
verdicts (AGENTS.md fixed point 4). Budget figures come only from calls.jsonl.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from tribunal.model_client import read_calls

PROTOCOL_JSON, PROTOCOL_MD, BUDGET_JSON = "protocol.json", "protocol.md", "budget.json"
INDEX_DB = "index.db"
CLOSING_LINE = "The judges have ruled. The judgment is yours."
BUDGET_CALL_FIELDS = ("call_id", "role", "model", "purpose", "attempt", "prompt_tokens",
                      "completion_tokens", "cost_usd", "latency_ms", "outcome", "error")


# --------------------------------------------------------------------------- budget


def build_budget(run_dir: Path, run_id: str, started_at: str | None = None,
                 finished_at: str | None = None, version: str | None = None,
                 models: dict[str, str] | None = None,
                 max_run_cost_usd: float | None = None) -> dict[str, Any]:
    calls = [{k: c.get(k) for k in BUDGET_CALL_FIELDS} for c in read_calls(run_dir)]
    prompt = sum(c["prompt_tokens"] or 0 for c in calls)
    completion = sum(c["completion_tokens"] or 0 for c in calls)
    wall_ms = None
    if started_at and finished_at:
        wall_ms = int((datetime.fromisoformat(finished_at) - datetime.fromisoformat(started_at))
                      .total_seconds() * 1000)
    return {
        "run_id": run_id,
        "version": version,
        "models": dict(models or {}),  # role -> model
        "max_run_cost_usd": max_run_cost_usd,  # per-run cost cap (D-016); null = none recorded
        "calls": calls,
        "totals": {
            "calls": len(calls),
            "prompt_tokens": prompt,
            "completion_tokens": completion,
            "total_tokens": prompt + completion,
            "cost_usd": round(sum(c["cost_usd"] or 0.0 for c in calls), 8),
            "latency_ms": sum(c["latency_ms"] or 0 for c in calls),
            "wall_time_ms": wall_ms,
        },
        "models_used": sorted({c["model"] for c in calls if c["model"]}),
    }


# --------------------------------------------------------------------------- protocol.json


def _failure(rec: dict) -> dict | None:
    return rec.get("failure")


def build_protocol(result: Any) -> dict[str, Any]:
    """`result` is a runner.RunResult."""
    data = result.to_dict()
    return {
        "run_id": data["run_id"],
        "case_id": data["case_id"],
        "status": data["status"],
        "error": data["error"],
        "version": data["version"],
        "models": data["models"],  # role -> model, for every role
        "started_at": data["started_at"],
        "finished_at": data["finished_at"],
        "charge_sheet": data.get("charge_sheet"),
        "arguments": [
            {"advocate": a["id"], "name": a["name"], "side": a["side"], "title": a["title"],
             "model": a["model"], "status": a["status"], "argument": a["output"], "failure": _failure(a)}
            for a in data["advocates"]
        ],
        "rulings": [
            {"judge": j["id"], "name": j["name"], "title": j["title"], "based_on": j["based_on"],
             "model": j["model"], "status": j["status"], "ruling": j["output"], "failure": _failure(j)}
            for j in data["judges"]
        ],
    }


# --------------------------------------------------------------------------- protocol.md


def _cell(text: Any) -> str:
    return str(text).replace("|", "\\|").replace("\r", "").replace("\n", "<br>")


def _failure_md(name: str, failure: dict | None) -> str:
    if not failure:
        return f"**FAILED** — {name}: no output."
    extra = "; ".join(failure.get("errors") or [])
    reason = failure["message"] + (f" ({extra})" if extra and extra not in failure["message"] else "")
    return f"**FAILED** — {name}: {failure['kind'].replace('_', ' ')}. {reason}"


def _argument_md(arg: dict) -> list[str]:
    head = f"### {arg['name']} — *{arg['title']}*"
    if arg["argument"] is None:
        return [head, "", "> " + _failure_md(arg["name"], arg["failure"]), ""]
    a = arg["argument"]
    lines = [head, "", f"**Position.** {a['position']}", "", "**Argument.**", ""]
    lines += [f"{i}. {p['point']} *Facts:* {p['facts']}" for i, p in enumerate(a["argument"], start=1)]
    lines += [
        "",
        f"**Strongest point against.** {a['strongest_point_against']['objection']}",
        f"*Answer:* {a['strongest_point_against']['answer']}",
        "",
        f"**Doubt.** {a['doubt']}",
        "",
        f"**Closing.** {a['closing']}",
        "",
    ]
    return lines


def _rulings_table(rulings: list[dict]) -> list[str]:
    header = "| | " + " | ".join(f"{r['name']} — {r['title']} (based on {r['based_on']})" for r in rulings) + " |"
    sep = "|---|" + "---|" * len(rulings)

    def row(label: str, getter) -> str:
        cells = []
        for r in rulings:
            cells.append(_cell(getter(r["ruling"])) if r["ruling"] is not None else
                         (_cell(_failure_md(r["name"], r["failure"])) if label == "Verdict" else "—"))
        return f"| **{label}** | " + " | ".join(cells) + " |"

    return [
        header, sep,
        row("Verdict", lambda x: f"**{x['verdict']}**"),
        row("Main principle", lambda x: x["main_principle"]),
        row("Reasons", lambda x: "\n".join(f"{i}. {r['reason']} (Facts: {r['facts']})"
                                           for i, r in enumerate(x["reasons"], start=1))),
        row("Strongest objection", lambda x: f"{x['strongest_objection']['objection']}\n"
                                             f"Answer: {x['strongest_objection']['answer']}"),
        row("Doubt", lambda x: x["doubt"]),
        "| **Model** | " + " | ".join(_cell(r["model"]) for r in rulings) + " |",
    ]


VERSION_LABELS = {"v1-single": "Version 1 (v1-single: one model for all 7 roles)",
                  "v2-seven": "Version 2 (v2-seven: 7 distinct models, one per role)"}


def version_label(record: dict) -> str:
    """Version of a protocol or history row; older runs (before spec v0.4) have an arrangement instead."""
    if record.get("version"):
        return VERSION_LABELS.get(record["version"], record["version"])
    if record.get("arrangement"):
        return f"none (before v0.4; arrangement {record['arrangement']})"
    return "—"


def render_markdown(protocol: dict, budget: dict) -> str:
    lines = [
        f"# Tribunal protocol — {protocol['case_id']}",
        "",
        f"**Run status: {protocol['status']}**" + (f" — {protocol['error']}" if protocol["error"] else ""),
        "",
        f"Run ID: `{protocol['run_id']}` · Started: {protocol['started_at']} · Finished: {protocol['finished_at']}"
        f" · Version: {version_label(protocol)}",
        "",
    ]
    if protocol.get("models"):
        names = {a["advocate"]: a["name"] for a in protocol["arguments"]}
        names.update({r["judge"]: r["name"] for r in protocol["rulings"]})
        lines += ["## Models", "", "| Role | Model |", "|---|---|"]
        lines += [f"| {_cell(names.get(role, role))} | {_cell(model)} |" for role, model in protocol["models"].items()]
        lines += [""]
    if protocol.get("charge_sheet"):
        lines += ["## Charge sheet", "", protocol["charge_sheet"], ""]
    if protocol["arguments"]:
        for side, title in (("defence", "Defence"), ("prosecution", "Prosecution")):
            lines += [f"## Arguments — {title}", ""]
            for arg in protocol["arguments"]:
                if arg["side"] == side:
                    lines += _argument_md(arg)
    if protocol["rulings"]:
        lines += ["## The three rulings, side by side", ""]
        lines += _rulings_table(protocol["rulings"]) + [""]
    t = budget["totals"]
    lines += [
        "## Budget",
        "",
        f"Models: {', '.join(budget['models_used']) or '—'} · Calls: {t['calls']} · "
        f"Tokens: {t['prompt_tokens']} prompt + {t['completion_tokens']} completion = {t['total_tokens']} · "
        f"Cost: ${t['cost_usd']:.6f} · Model time: {t['latency_ms'] / 1000:.1f} s"
        + (f" · Wall time: {t['wall_time_ms'] / 1000:.1f} s" if t["wall_time_ms"] is not None else "")
        + (f" · Cost cap: ${budget['max_run_cost_usd']:.2f} per run"
           if budget.get("max_run_cost_usd") is not None else ""),
        "",
        "| Role | Model | Purpose | Attempt | Prompt tok. | Completion tok. | Cost (USD) | Latency (ms) | Outcome |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for c in budget["calls"]:
        lines.append(f"| {c['role']} | {c['model']} | {c['purpose']} | {c['attempt']} | {c['prompt_tokens']} | "
                     f"{c['completion_tokens']} | {c['cost_usd']:.6f} | {c['latency_ms']} | {c['outcome']} |")
    lines += ["", "---", "", f"*{CLOSING_LINE}*", ""]
    return "\n".join(lines)


# --------------------------------------------------------------------------- index (history)


def _connect(runs_base: Path) -> sqlite3.Connection:
    runs_base.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(runs_base / INDEX_DB)
    con.execute("""CREATE TABLE IF NOT EXISTS runs (
        run_id TEXT PRIMARY KEY, case_id TEXT NOT NULL, status TEXT NOT NULL,
        started_at TEXT, finished_at TEXT, total_cost_usd REAL, calls INTEGER, arrangement TEXT)""")
    columns = {row[1] for row in con.execute("PRAGMA table_info(runs)")}
    for name, kind in (("version", "TEXT"), ("total_tokens", "INTEGER"), ("wall_time_ms", "INTEGER")):
        if name not in columns:  # index written before spec v0.4
            con.execute(f"ALTER TABLE runs ADD COLUMN {name} {kind}")
    return con


def index_run(runs_base: Path, protocol: dict, budget: dict) -> None:
    con = _connect(runs_base)
    with con:
        con.execute("""INSERT OR REPLACE INTO runs (run_id, case_id, status, started_at, finished_at,
            total_cost_usd, calls, arrangement, version, total_tokens, wall_time_ms)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)""", (
            protocol["run_id"], protocol["case_id"], protocol["status"], protocol["started_at"],
            protocol["finished_at"], budget["totals"]["cost_usd"], budget["totals"]["calls"],
            protocol.get("arrangement"), protocol.get("version"), budget["totals"]["total_tokens"],
            budget["totals"]["wall_time_ms"]))
    con.close()


def list_runs(runs_base: Path) -> list[dict]:
    if not (runs_base / INDEX_DB).exists():
        return []
    con = _connect(runs_base)
    con.row_factory = sqlite3.Row
    rows = [dict(r) for r in con.execute("SELECT * FROM runs ORDER BY started_at DESC, run_id DESC")]
    con.close()
    for row in rows:
        row["version_label"] = version_label(row)
    return rows


def latest_run(runs_base: Path, case_id: str, version: str) -> dict | None:
    """The most recent indexed run of `case_id` in `version` (any status), or None."""
    for row in list_runs(runs_base):
        if row["case_id"] == case_id and row.get("version") == version:
            return row
    return None


# --------------------------------------------------------------------------- write


def write_run(result: Any) -> dict[str, Path]:
    """Write protocol.json, protocol.md, budget.json for a finished run and index it."""
    run_dir = Path(result.run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    protocol = build_protocol(result)
    budget = build_budget(run_dir, result.run_id, result.started_at, result.finished_at,
                          version=result.version, models=result.models,
                          max_run_cost_usd=getattr(result, "max_run_cost_usd", None))
    paths = {name: run_dir / name for name in (PROTOCOL_JSON, PROTOCOL_MD, BUDGET_JSON)}
    paths[PROTOCOL_JSON].write_text(json.dumps(protocol, indent=2, ensure_ascii=False), encoding="utf-8")
    paths[BUDGET_JSON].write_text(json.dumps(budget, indent=2, ensure_ascii=False), encoding="utf-8")
    paths[PROTOCOL_MD].write_text(render_markdown(protocol, budget), encoding="utf-8")
    index_run(run_dir.parent, protocol, budget)
    return paths


def load_protocol(run_dir: Path) -> tuple[dict, dict]:
    protocol = json.loads((run_dir / PROTOCOL_JSON).read_text(encoding="utf-8"))
    budget = json.loads((run_dir / BUDGET_JSON).read_text(encoding="utf-8"))
    return protocol, budget
