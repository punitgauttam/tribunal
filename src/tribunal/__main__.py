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
    args = parser.parse_args(argv)
    return cmd_run(args.case_id, args.tribunal_version) if args.command == "run" else cmd_list()


if __name__ == "__main__":
    sys.exit(main())
