"""Command line: `python -m tribunal run TRB-JS-001 --version v2-seven`, `list` and `probe`."""

from __future__ import annotations

import argparse
import sys

from dotenv import load_dotenv

from tribunal import PROJECT_ROOT, runs_dir
from tribunal.case_loader import list_cases
from tribunal.model_client import VERSION_IDS, ConfigError, ModelClient, api_key_present, load_models_config
from tribunal.protocol import list_runs
from tribunal.runner import COMPLETE, Runner


def _print_event(event: dict) -> None:
    if event["type"] == "role":
        reason = f" — {event['reason']}" if event.get("reason") else ""
        print(f"  {event['role']:<20} {event['status']}{reason}", flush=True)
    elif event["type"] == "run":
        print(f"Run {event['run_id']} started", flush=True)


def cmd_run(case_id: str, version: str | None = None) -> int:
    if not api_key_present():
        print("error: OPENROUTER_API_KEY is not set (put it in .env or the environment). No run started.",
              file=sys.stderr)
        return 2
    try:
        config = load_models_config(version=version)  # refuses a v2 config that reuses a model
    except ConfigError as exc:
        print(f"error: {exc}. No run started.", file=sys.stderr)
        return 2
    print(f"Version: {config.version} ({config.label})")
    for role, model in config.roles.items():
        print(f"  {role:<20} {model}")
    result = Runner(case_id, on_event=_print_event,
                    client_factory=lambda run_dir: ModelClient(run_dir, config=config)).run()
    print(f"Status: {result.status}" + (f" — {result.error}" if result.error else ""))
    print(f"Files:  {result.run_dir}")
    return 0 if result.status == COMPLETE else 1


def cmd_list() -> int:
    print("Cases:", ", ".join(list_cases()) or "none")
    runs = list_runs(runs_dir())
    if not runs:
        print("No runs yet.")
    for r in runs:
        print(f"  {r['run_id']}  {r.get('version') or '-':<10} {r['status']:<8}  ${r['total_cost_usd']:.6f}")
    return 0


PROBE_SHORT = [{"role": "user", "content": 'Answer with this JSON object and nothing else: {"ok": true}'}]


def _short_check(text: str | None) -> list[str]:
    from tribunal.formats import parse_json_output
    data, errors = parse_json_output(text)
    return errors or ([] if isinstance(data, dict) and data.get("ok") is True else ['expected {"ok": true}'])


def cmd_models(paid: bool = False, max_output: float | None = None) -> int:
    """Print OpenRouter's current models with prices (no key needed, no quota used).

    Free models only by default; with --paid, also paid ones up to --max-output USD per million
    output tokens (D-016).
    """
    from tribunal.model_client import list_models
    for m in list_models(free_only=not paid, max_output_per_m=max_output):
        rf = "json" if {"response_format", "structured_outputs"} & set(m["supported_parameters"]) else "-"
        print(f"{m['id']:<60} {m['family']:<16} ctx={m['context_length'] or '?':<8} {rf:<5} "
              f"in=${m['prompt_usd_per_m']:.3f}/M out=${m['output_usd_per_m']:.3f}/M")
    return 0


def cmd_probe(models: list[str], kind: str, case_id: str = "TRB-JS-001") -> int:
    """One call per model, no retry, through ModelClient; logged under runs/probe-<time>/ (D-015)."""
    import json
    from datetime import datetime, timezone

    from tribunal.case_loader import load_case
    from tribunal.model_client import ModelsConfig
    from tribunal.prompts import advocate_messages
    from tribunal.runner import _validator

    if not api_key_present():
        print("error: OPENROUTER_API_KEY is not set. No probe sent.", file=sys.stderr)
        return 2
    base = load_models_config()
    run_dir = runs_dir() / f"probe-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}-{kind}"
    if kind == "advocate":
        case = load_case(case_id)
        profile = case.advocate("grey_worm")
        messages, validator = advocate_messages(case, profile), _validator("advocate")
    else:
        messages, validator = PROBE_SHORT, _short_check
    results = []
    for model in models:
        config = ModelsConfig(version="probe", roles={"probe": model}, timeout_seconds=base.timeout_seconds,
                              call_deadline_seconds=base.call_deadline_seconds, max_retries=0,
                              temperature=base.temperature)
        client = ModelClient(run_dir, config=config)
        try:
            res = client.complete("probe", messages, validator=validator, purpose=f"probe-{kind}")
        finally:
            client.close()
        calls = [c for c in __import__("tribunal.model_client", fromlist=["read_calls"]).read_calls(run_dir)
                 if c["call_id"] in res.call_ids]
        c = calls[-1] if calls else {}
        row = {"model": model, "outcome": res.outcome, "latency_ms": c.get("latency_ms"),
               "prompt_tokens": c.get("prompt_tokens"), "completion_tokens": c.get("completion_tokens"),
               "cost_usd": c.get("cost_usd"), "http_status": c.get("http_status"), "errors": res.errors[:2]}
        results.append(row)
        err = ("; ".join(res.errors))[:160]
        print(f"{model:<58} {res.outcome:<15} {row['latency_ms'] or 0:>7} ms  "
              f"${row['cost_usd'] or 0:.5f}  {err}", flush=True)
    (run_dir / "probe.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"Log: {run_dir}")
    return 0


def main(argv: list[str] | None = None) -> int:
    load_dotenv(PROJECT_ROOT / ".env")  # local only; on Render the key comes from the environment
    parser = argparse.ArgumentParser(prog="python -m tribunal", description="Run the Tribunal.")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run a case once")
    run.add_argument("case_id", help="case folder under case/, e.g. TRB-JS-001")
    run.add_argument("--version", choices=VERSION_IDS, dest="tribunal_version",
                     help="v1-single (one model for all 7 roles) or v2-seven (7 distinct models); "
                          "default: default_version in config/models.yaml")
    sub.add_parser("list", help="list cases and earlier runs")
    models = sub.add_parser("models", help="list OpenRouter's current models and prices (no quota used)")
    models.add_argument("--paid", action="store_true", help="include paid models")
    models.add_argument("--max-output", type=float, default=None,
                        help="with --paid: highest output price, USD per million tokens")
    probe = sub.add_parser("probe", help="one call per model, no retry, to see which models answer (uses quota)")
    probe.add_argument("kind", choices=("short", "advocate"), help="a tiny JSON prompt, or a full advocate prompt")
    probe.add_argument("models", nargs="+", help="OpenRouter model IDs")
    args = parser.parse_args(argv)
    if args.command == "run":
        return cmd_run(args.case_id, args.tribunal_version)
    if args.command == "models":
        return cmd_models(args.paid, args.max_output)
    if args.command == "probe":
        return cmd_probe(args.models, args.kind)
    return cmd_list()


if __name__ == "__main__":
    sys.exit(main())
