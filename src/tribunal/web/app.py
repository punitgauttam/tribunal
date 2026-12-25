"""Web interface (spec §7): home, case view, live progress (SSE), protocol, history.

Runs execute in a background thread; only one run at a time per deployment.
No page shows a combined verdict, majority, tally or score.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from dotenv import load_dotenv
from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as StarletteHTTPException

from tribunal import PROJECT_ROOT, runs_dir
from tribunal.case_loader import CaseError, ChargeSheetError, list_cases, load_case, parse_charge_sheet
from tribunal.model_client import (CALLS_FILE, VERSION_IDS, ConfigError, ModelClient, ModelsConfig, api_key_present,
                                   api_key_shape_ok, check_version, list_versions, load_models_config,
                                   public_calls_jsonl)
from tribunal.protocol import (BUDGET_JSON, PROTOCOL_JSON, PROTOCOL_MD, latest_run, list_runs, load_protocol,
                               version_label)
from tribunal.runner import Runner

HERE = Path(__file__).resolve().parent
RUN_ID_PATTERN = re.compile(r"^run-\d{8}-\d{6}-[A-Z0-9][A-Z0-9-]{0,63}$")
TAGLINE = "Four advocates argue. Three judges rule alone. You decide."
CLOSING_LINE = "The judges have ruled. The judgment is yours."
DEFAULT_CASE = "TRB-JS-001"
FAILURE_HELP = {
    "invalid_format": "The model's answer did not match the required format, even after one retry.",
    "provider_error": "The model provider returned an error (often a free-model rate limit).",
    "timeout": "The model did not answer within the time limit.",
    "not_run": "This judge was not called because the record of arguments was incomplete.",
    "internal_error": "The Tribunal hit an internal error.",
    "budget": "This call was not sent: the run had already cost more than the per-run cost cap (D-016).",
}

# What the user can do about each kind of failure (spec §7.4: the failing role, the reason, and what to do).
FAILURE_ACTION = {
    "budget": "Running again will likely stop at the same point: check the models' prices in "
              "config/models.yaml and the cap in settings.max_run_cost_usd first.",
}
DEFAULT_ACTION = "Run the case again."


@dataclass
class LiveRun:
    run_id: str
    case_id: str
    version: str | None = None
    started: float = field(default_factory=time.time)
    events: list[dict[str, Any]] = field(default_factory=list)
    done: bool = False
    status: str = "RUNNING"


class RunManager:
    """Holds the one active run and its progress events."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.active: LiveRun | None = None
        self.recent: dict[str, LiveRun] = {}

    def busy(self) -> LiveRun | None:
        with self._lock:
            return self.active if self.active and not self.active.done else None

    def start(self, case_id: str, runner_factory: Callable[[Callable[[dict], None]], Runner],
              version: str | None = None) -> LiveRun:
        with self._lock:
            if self.active and not self.active.done:
                raise RuntimeError("a run is already in progress")
            holder: dict[str, LiveRun] = {}

            def sink(event: dict) -> None:
                live = holder.get("live")
                if live is not None:
                    live.events.append(event)

            runner = runner_factory(sink)
            live = LiveRun(run_id=runner.run_id, case_id=case_id, version=version)
            holder["live"] = live
            self.active = live
            self.recent[live.run_id] = live

        def work() -> None:
            try:
                result = runner.run()
                live.status = result.status
            except Exception as exc:  # the runner already catches; this is a last guard
                live.status = "FAILED"
                live.events.append({"type": "done", "run_id": live.run_id, "status": "FAILED",
                                    "error": f"internal error: {exc}"})
            finally:
                live.done = True

        threading.Thread(target=work, name=f"run-{live.run_id}", daemon=True).start()
        return live

    def get(self, run_id: str) -> LiveRun | None:
        return self.recent.get(run_id)


def create_app(*, client_factory: Callable[[Path, ModelsConfig], ModelClient] | None = None,
               runs_base: Path | None = None, key_check: Callable[[], bool] = api_key_present,
               cases_dir: Path | None = None, config_path: Path | None = None) -> FastAPI:
    """`client_factory(run_dir, config)` builds the model client of a run (tests pass the fake client)."""
    load_dotenv(PROJECT_ROOT / ".env")  # no-op when .env is absent (e.g. on Render)
    app = FastAPI(title="Tribunal", docs_url=None, redoc_url=None, openapi_url=None)
    templates = Jinja2Templates(directory=str(HERE / "templates"))
    app.mount("/static", StaticFiles(directory=str(HERE / "static")), name="static")
    manager = RunManager()
    app.state.manager = manager

    def base_dir() -> Path:
        return Path(runs_base) if runs_base else runs_dir()

    def page(request: Request, name: str, status_code: int = 200, **ctx: Any) -> HTMLResponse:
        ctx.update(request=request, tagline=TAGLINE, key_ok=key_check(), busy=manager.busy())
        return templates.TemplateResponse(request, name, ctx, status_code=status_code)

    def error_page(request: Request, title: str, message: str, status_code: int,
                   action: tuple[str, str] | None = None) -> HTMLResponse:
        return page(request, "error.html", status_code=status_code, title=title, message=message, action=action)

    def run_dir_for(run_id: str) -> Path:
        if not RUN_ID_PATTERN.match(run_id):
            raise HTTPException(status_code=404, detail="no such run")
        return base_dir() / run_id

    def versions_info() -> tuple[list[Any], str | None]:
        """Both versions for the version picker, or ([], reason) if the config cannot be read."""
        try:
            return list_versions(config_path), None
        except ConfigError as exc:
            return [], str(exc)

    def page_versions() -> dict[str, Any]:
        versions, error = versions_info()
        return {"versions": versions, "versions_error": error}

    @app.get("/healthz")
    def healthz() -> dict[str, Any]:
        # booleans only: never any part of the key. `commit` is the git commit Render deployed (None locally).
        commit = os.environ.get("RENDER_GIT_COMMIT") or None
        return {"ok": True, "api_key_configured": key_check(), "api_key_shape_ok": api_key_shape_ok(),
                "commit": commit[:7] if commit else None}

    @app.get("/", response_class=HTMLResponse)
    def home(request: Request) -> HTMLResponse:
        cases = list_cases(cases_dir)
        return page(request, "home.html", cases=cases, default_case=DEFAULT_CASE if DEFAULT_CASE in cases
                    else (cases[0] if cases else None), **page_versions())

    @app.get("/case/{case_id}", response_class=HTMLResponse)
    def case_view(request: Request, case_id: str) -> HTMLResponse:
        try:
            case = load_case(case_id, cases_dir=cases_dir)
        except CaseError as exc:
            return error_page(request, "Case cannot be loaded", str(exc), 404, ("/", "Back to cases"))
        return page(request, "case.html", case=case, **page_versions())

    @app.post("/run")
    def start_run(request: Request, case_id: str = Form(...), version: str = Form("")) -> Response:
        if not key_check():
            return error_page(
                request, "No API key configured",
                "OPENROUTER_API_KEY is not set on this server, so no run was started. "
                "Set it in the environment (Render: Environment → OPENROUTER_API_KEY) and reload.", 503,
                ("/", "Back to home"))
        live = manager.busy()
        if live:
            return error_page(request, "A run is already in progress",
                              "Only one run at a time. No second run was started.", 409,
                              (f"/runs/{live.run_id}/live", "Watch the current run"))
        if version not in VERSION_IDS:
            return error_page(request, "Choose a version",
                              f"Choose Version 1 (v1-single) or Version 2 (v2-seven) before running"
                              f"{'' if not version else f'; {version!r} is not a version'}. No run was started.",
                              400, (f"/case/{case_id}" if re.fullmatch(r"[A-Z0-9-]+", case_id) else "/",
                                    "Back to the case"))
        try:
            case = load_case(case_id, cases_dir=cases_dir)
        except CaseError as exc:
            return error_page(request, "Case cannot be run", str(exc), 400, ("/", "Back to cases"))
        try:
            config = load_models_config(config_path, version=version)
            check_version(version, config.roles, [p.id for p in case.advocates + case.judges])
        except ConfigError as exc:
            return error_page(request, "This version cannot run", str(exc), 400,
                              (f"/case/{case_id}", "Back to the case"))

        def make_client(run_dir: Path) -> ModelClient:
            return (client_factory or (lambda d, c: ModelClient(d, config=c)))(run_dir, config)

        def factory(sink: Callable[[dict], None]) -> Runner:
            return Runner(case_id, client_factory=make_client, runs_base=base_dir(), on_event=sink,
                          cases_dir=cases_dir)

        try:
            live = manager.start(case_id, factory, version=version)
        except RuntimeError:
            return error_page(request, "A run is already in progress",
                              "Only one run at a time. No second run was started.", 409)
        return RedirectResponse(f"/runs/{live.run_id}/live", status_code=303)

    @app.post("/charge-sheet", response_class=HTMLResponse)
    def submit_charge_sheet(request: Request, charge_sheet: str = Form("")) -> HTMLResponse:
        """Validate a pasted charge sheet. Never starts a run (spec §3, §10: v1 runs full case folders only)."""
        try:
            sheet = parse_charge_sheet(charge_sheet)
        except ChargeSheetError as exc:
            return page(request, "charge_sheet.html", status_code=400, sheet=None, problems=exc.problems,
                        pasted=charge_sheet)
        return page(request, "charge_sheet.html", status_code=422, sheet=sheet, problems=[],
                    pasted=charge_sheet, folder_exists=sheet.case_id in list_cases(cases_dir))

    @app.get("/runs/{run_id}/live", response_class=HTMLResponse)
    def live_page(request: Request, run_id: str) -> Response:
        run_dir = run_dir_for(run_id)
        live = manager.get(run_id)
        if live is None:
            if (run_dir / PROTOCOL_JSON).exists():
                return RedirectResponse(f"/runs/{run_id}", status_code=303)
            raise HTTPException(status_code=404, detail="no such run")
        try:
            case = load_case(live.case_id, cases_dir=cases_dir)
            roles = [{"id": p.id, "name": p.name, "kind": p.role, "detail": p.side or p.title}
                     for p in case.advocates + case.judges]
        except CaseError:
            roles = []
        return page(request, "live.html", run_id=run_id, case_id=live.case_id, roles=roles,
                    started=int(live.started * 1000), version=version_label({"version": live.version}))

    @app.get("/runs/{run_id}/events")
    async def events(run_id: str) -> StreamingResponse:
        run_dir = run_dir_for(run_id)
        live = manager.get(run_id)
        if live is None and not (run_dir / PROTOCOL_JSON).exists():
            raise HTTPException(status_code=404, detail="no such run")

        async def stream():
            if live is None:  # finished before this server started: report its status once
                protocol, _ = load_protocol(run_dir)
                yield _sse({"type": "done", "run_id": run_id, "status": protocol["status"]})
                return
            sent, last_ping = 0, time.time()
            while True:
                while sent < len(live.events):
                    yield _sse(live.events[sent])
                    sent += 1
                if live.done and sent >= len(live.events):
                    return
                if time.time() - last_ping > 15:
                    yield ": keep-alive\n\n"
                    last_ping = time.time()
                await asyncio.sleep(0.3)

        return StreamingResponse(stream(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @app.get("/runs/{run_id}", response_class=HTMLResponse)
    def protocol_page(request: Request, run_id: str) -> Response:
        run_dir = run_dir_for(run_id)
        live = manager.get(run_id)
        if live is not None and not live.done:
            return RedirectResponse(f"/runs/{run_id}/live", status_code=303)
        if not (run_dir / PROTOCOL_JSON).exists():
            raise HTTPException(status_code=404, detail="no such run")
        protocol, budget = load_protocol(run_dir)
        defence = [a for a in protocol["arguments"] if a["side"] == "defence"]
        prosecution = [a for a in protocol["arguments"] if a["side"] == "prosecution"]
        names = {a["advocate"]: (a["name"], "advocate", a["side"]) for a in protocol["arguments"]}
        names.update({r["judge"]: (r["name"], "judge", r["title"]) for r in protocol["rulings"]})
        model_rows = [{"role": role, "name": names.get(role, (role, "", ""))[0],
                       "kind": names.get(role, ("", "", ""))[1], "detail": names.get(role, ("", "", ""))[2],
                       "model": model} for role, model in (protocol.get("models") or {}).items()]
        return page(request, "protocol.html", p=protocol, budget=budget, defence=defence,
                    version=version_label(protocol), model_rows=model_rows,
                    prosecution=prosecution, failure_help=FAILURE_HELP, failure_action=FAILURE_ACTION,
                    default_action=DEFAULT_ACTION, closing=CLOSING_LINE,
                    has_calls=(run_dir / CALLS_FILE).is_file())

    @app.get("/runs/{run_id}/{filename}")
    def download(run_id: str, filename: str) -> Response:
        if filename not in (PROTOCOL_MD, BUDGET_JSON, PROTOCOL_JSON, CALLS_FILE):
            raise HTTPException(status_code=404, detail="no such file")
        path = run_dir_for(run_id) / filename
        if not path.is_file():
            raise HTTPException(status_code=404, detail="no such file")
        if filename == CALLS_FILE:  # the call log, so isolation can be checked; secrets redacted again
            return Response(public_calls_jsonl(path.parent), media_type="application/x-ndjson; charset=utf-8",
                            headers={"Content-Disposition": f'attachment; filename="{run_id}-{CALLS_FILE}"'})
        media = "text/markdown; charset=utf-8" if filename.endswith(".md") else "application/json"
        return FileResponse(path, media_type=media, filename=f"{run_id}-{filename}")

    @app.get("/compare/{case_id}", response_class=HTMLResponse)
    def compare(request: Request, case_id: str) -> HTMLResponse:
        """Latest v1 and latest v2 run of one case, next to each other. Nothing is combined (spec §7.1 step 6)."""
        if case_id not in list_cases(cases_dir):
            return error_page(request, "Case not found", f"No case folder {case_id!r}.", 404, ("/", "Back to home"))
        columns = []
        for version in VERSION_IDS:
            row = latest_run(base_dir(), case_id, version)
            run = None
            if row and (base_dir() / row["run_id"] / PROTOCOL_JSON).exists():
                protocol, budget = load_protocol(base_dir() / row["run_id"])
                run = {"protocol": protocol, "budget": budget}
            columns.append({"version": version, "label": "Version 1" if version == VERSION_IDS[0] else "Version 2",
                            "full_label": version_label({"version": version}), "run": run})
        judges = []
        for col in columns:
            for r in (col["run"]["protocol"]["rulings"] if col["run"] else []):
                if r["judge"] not in [j["judge"] for j in judges]:
                    judges.append({"judge": r["judge"], "name": r["name"], "title": r["title"]})
        judges.sort(key=lambda j: j["judge"])
        return page(request, "compare.html", case_id=case_id, columns=columns, judges=judges)

    @app.get("/history", response_class=HTMLResponse)
    def history(request: Request) -> HTMLResponse:
        return page(request, "history.html", runs=list_runs(base_dir()))

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> HTMLResponse:
        return error_page(request, "Not found" if exc.status_code == 404 else "Error", str(exc.detail),
                          exc.status_code, ("/", "Back to home"))

    return app


def _sse(event: dict[str, Any]) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


app = create_app()
