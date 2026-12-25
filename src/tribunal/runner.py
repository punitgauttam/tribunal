"""The fixed run sequence (spec §4).

1. load + validate the case (fail before any model call);
2–3. each advocate alone, validated, one format retry, else FAILED;
4. any advocate failed -> run FAILED, judges are not called;
5–6. each judge alone (in parallel) with all four arguments, validated, one retry, else FAILED;
7. status COMPLETE / PARTIAL / FAILED.

Nothing here fills a gap: a failed role keeps output=None and a failure record.
"""

from __future__ import annotations

import traceback
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from tribunal import runs_dir as default_runs_dir
from tribunal.case_loader import Case, CaseError, Profile, load_case, validate_case_id
from tribunal.formats import (
    clean_advocate,
    clean_judge,
    parse_json_output,
    validate_advocate,
    validate_judge,
)
from tribunal.model_client import (BUDGET_STOP, INVALID_FORMAT, OK, CallResult, ConfigError, MissingKeyError, ModelClient,
                                   check_version)
from tribunal.protocol import write_run
from tribunal.prompts import advocate_messages, format_retry_messages, judge_messages

COMPLETE, PARTIAL, FAILED, RUNNING = "COMPLETE", "PARTIAL", "FAILED", "RUNNING"
WAITING, ROLE_RUNNING, DONE, ROLE_FAILED = "waiting", "running", "done", "failed"

ClientFactory = Callable[[Path], ModelClient]
EventSink = Callable[[dict[str, Any]], None]


@dataclass
class Failure:
    kind: str  # invalid_format | provider_error | timeout | budget | not_run | internal_error
    message: str
    errors: list[str] = field(default_factory=list)


@dataclass
class RoleRecord:
    id: str
    kind: str  # advocate | judge
    name: str
    title: str
    side: str | None
    based_on: str | None
    model: str | None = None
    status: str = WAITING
    output: dict | None = None
    failure: Failure | None = None
    call_ids: list[str] = field(default_factory=list)
    started_at: str | None = None
    finished_at: str | None = None


@dataclass
class RunResult:
    run_id: str
    case_id: str
    status: str
    run_dir: Path
    version: str | None = None  # "v1-single" or "v2-seven" (spec v0.4 §5)
    models: dict[str, str] = field(default_factory=dict)
    max_run_cost_usd: float | None = None  # the per-run cost cap this run ran under (D-016)
    started_at: str = ""
    finished_at: str | None = None
    error: str | None = None
    charge_sheet: str | None = None
    advocates: list[RoleRecord] = field(default_factory=list)
    judges: list[RoleRecord] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["run_dir"] = str(self.run_dir)
        return data


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_run_id(case_id: str, base: Path) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    run_id = f"run-{stamp}-{case_id}"
    n = 2
    while (base / run_id).exists():
        run_id = f"run-{stamp}-{case_id}-{n}"
        n += 1
    return run_id


def _record(profile: Profile) -> RoleRecord:
    return RoleRecord(id=profile.id, kind=profile.role, name=profile.name, title=profile.title,
                      side=profile.side, based_on=profile.based_on)


def _failure_from(result: CallResult) -> Failure:
    if result.outcome == INVALID_FORMAT:
        return Failure("invalid_format", "Output did not match the required format after one retry.",
                       list(result.errors))
    if result.outcome == BUDGET_STOP:
        return Failure("budget", result.errors[0], list(result.errors))
    message = result.errors[0] if result.errors else "unknown provider failure"
    kind = "timeout" if "timeout" in message else "provider_error"
    return Failure(kind, message, list(result.errors))


def _validator(kind: str) -> Callable[[str | None], list[str]]:
    check = validate_advocate if kind == "advocate" else validate_judge

    def validate(text: str | None) -> list[str]:
        data, errors = parse_json_output(text)
        return errors or check(data)

    return validate


class Runner:
    """Runs one case once. Emits progress events for the live page (spec §7.1 step 3)."""

    def __init__(self, case_id: str, *, client_factory: ClientFactory | None = None,
                 runs_base: Path | None = None, on_event: EventSink | None = None,
                 cases_dir: Path | None = None, run_id: str | None = None) -> None:
        self.case_id = case_id
        self.runs_base = Path(runs_base or default_runs_dir())
        self.runs_base.mkdir(parents=True, exist_ok=True)
        self.client_factory = client_factory or (lambda run_dir: ModelClient(run_dir))
        self.on_event = on_event or (lambda event: None)
        self.cases_dir = cases_dir
        safe_case = case_id if _safe(case_id) else "INVALID"
        self.run_id = run_id or new_run_id(safe_case, self.runs_base)
        self.run_dir = self.runs_base / self.run_id
        self.result = RunResult(run_id=self.run_id, case_id=case_id, status=RUNNING,
                                run_dir=self.run_dir, started_at=now_iso())

    # -- events
    def _emit(self, type_: str, **data: Any) -> None:
        try:
            self.on_event({"type": type_, "run_id": self.run_id, **data})
        except Exception:  # a broken listener must never break the run
            pass

    def _set_status(self, rec: RoleRecord, status: str) -> None:
        rec.status = status
        if status == ROLE_RUNNING:
            rec.started_at = now_iso()
        elif status in (DONE, ROLE_FAILED):
            rec.finished_at = now_iso()
        self._emit("role", role=rec.id, kind=rec.kind, status=status, started_at=rec.started_at,
                   reason=rec.failure.message if rec.failure else None)

    # -- sequence
    def run(self) -> RunResult:
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self._emit("run", status=RUNNING)
        try:
            self._run()
        except Exception as exc:  # loud: an unexpected error is a FAILED run, never a verdict
            self.result.status = FAILED
            self.result.error = f"internal error: {type(exc).__name__}: {exc}"
            (self.run_dir / "error.txt").write_text(traceback.format_exc(), encoding="utf-8")
            for rec in self.result.advocates + self.result.judges:
                if rec.status in (WAITING, ROLE_RUNNING):
                    rec.output = None
                    rec.failure = Failure("internal_error", self.result.error)
                    self._set_status(rec, ROLE_FAILED)
        self.result.finished_at = now_iso()
        self._finish()
        self._emit("done", status=self.result.status, error=self.result.error)
        return self.result

    def _finish(self) -> None:
        """Write protocol.json, protocol.md, budget.json and the history index (spec §6)."""
        try:
            write_run(self.result)
        except Exception as exc:  # the files are the record: failing to write them is a failed run
            self.result.status = FAILED
            self.result.error = f"could not write run files: {type(exc).__name__}: {exc}"
            (self.run_dir / "error.txt").write_text(traceback.format_exc(), encoding="utf-8")

    def _run(self) -> None:
        try:
            validate_case_id(self.case_id)
            case = load_case(self.case_id, cases_dir=self.cases_dir)
        except CaseError as exc:
            self.result.status = FAILED
            self.result.error = f"case invalid: {exc}"
            return

        try:
            client = self.client_factory(self.run_dir)
        except MissingKeyError as exc:
            self.result.status = FAILED
            self.result.error = f"no API key configured: {exc}"
            return
        try:
            self._run_case(case, client)
        finally:
            client.close()

    def _run_case(self, case: Case, client: ModelClient) -> None:
        self.result.version = client.config.version
        self.result.max_run_cost_usd = client.config.max_run_cost_usd
        # Last guard (the app and CLI check first): a bad version config never reaches a model.
        try:
            check_version(client.config.version, client.config.roles,
                          [p.id for p in case.advocates + case.judges])
        except ConfigError as exc:
            self.result.status = FAILED
            self.result.error = f"version configuration invalid: {exc}"
            return
        self.result.charge_sheet = case.charge_sheet
        self.result.advocates = [_record(a) for a in case.advocates]
        self.result.judges = [_record(j) for j in case.judges]
        for rec in self.result.advocates + self.result.judges:
            rec.model = client.model_for(rec.id)
        self.result.models = {rec.id: rec.model or "" for rec in self.result.advocates + self.result.judges}
        self._emit("roles", roles=[{"id": r.id, "kind": r.kind, "name": r.name, "status": r.status}
                                   for r in self.result.advocates + self.result.judges])

        # Steps 2–3: advocates, one at a time, each alone.
        for profile, rec in zip(case.advocates, self.result.advocates):
            self._call_role(client, rec, advocate_messages(case, profile))

        # Step 4: judges never rule on an incomplete record.
        failed = [r.name for r in self.result.advocates if r.output is None]
        if failed:
            for rec in self.result.judges:
                rec.failure = Failure("not_run", f"Not run: advocate(s) failed ({', '.join(failed)}).")
                self._set_status(rec, ROLE_FAILED)
            self.result.status = FAILED
            self.result.error = _with_budget(client, f"advocate(s) failed: {', '.join(failed)}")
            return

        # Steps 5–6: judges in parallel; each sees all four arguments and no ruling.
        arguments = {r.id: r.output for r in self.result.advocates if r.output is not None}
        jobs = [(rec, judge_messages(case, profile, arguments))
                for profile, rec in zip(case.judges, self.result.judges)]
        with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
            list(pool.map(lambda job: self._call_role(client, *job), jobs))

        valid = sum(1 for r in self.result.judges if r.output is not None)
        self.result.status = COMPLETE if valid == len(self.result.judges) else PARTIAL if valid else FAILED
        if self.result.status != COMPLETE:
            names = [r.name for r in self.result.judges if r.output is None]
            self.result.error = _with_budget(client, f"judge(s) failed: {', '.join(names)}")

    def _call_role(self, client: ModelClient, rec: RoleRecord, messages: list[dict[str, str]]) -> None:
        self._set_status(rec, ROLE_RUNNING)
        validate = _validator(rec.kind)
        result = client.complete(rec.id, messages, validator=validate, purpose="first")
        rec.call_ids += result.call_ids
        if result.outcome == INVALID_FORMAT:
            retry = format_retry_messages(messages, result.text, result.errors)
            result = client.complete(rec.id, retry, validator=validate, purpose="format_retry")
            rec.call_ids += result.call_ids
        if result.outcome == OK:
            data, _ = parse_json_output(result.text)
            assert data is not None
            rec.output = clean_advocate(data) if rec.kind == "advocate" else clean_judge(data)
            self._set_status(rec, DONE)
        else:
            rec.output = None
            rec.failure = _failure_from(result)
            self._set_status(rec, ROLE_FAILED)


def _with_budget(client: ModelClient, error: str) -> str:
    """Put the cost cap first in the run's error when it is what stopped the run (D-016)."""
    return f"stopped by the {client.budget_message()}; {error}" if client.over_budget else error


def _safe(case_id: str) -> bool:
    try:
        validate_case_id(case_id)
        return True
    except CaseError:
        return False


def run_case(case_id: str, **kwargs: Any) -> RunResult:
    return Runner(case_id, **kwargs).run()


__all__ = ["Runner", "RunResult", "RoleRecord", "Failure", "run_case", "COMPLETE", "PARTIAL", "FAILED"]
