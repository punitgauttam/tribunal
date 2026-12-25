"""A fake model client for tests: same interface and logging as ModelClient, no network.

It subclasses ModelClient and replaces only `_send` (the HTTP call) and key
handling, so tests exercise the real retry, validation and calls.jsonl code.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any, Callable

from tests.samples import advocate_output, judge_output
from tribunal.model_client import ModelClient, ModelsConfig, _Attempt

ROLES = ("jon_snow", "tyrion_lannister", "daenerys_targaryen", "grey_worm", "judge_a", "judge_b", "judge_c")


FAKE_V2_MODELS = {r: f"fake/{r.replace('_', '-')}:free" for r in ROLES}  # 7 distinct fake models


def fake_config(version: str = "v1-single", **overrides: Any) -> ModelsConfig:
    roles = dict(FAKE_V2_MODELS) if version == "v2-seven" else {r: "fake/model:free" for r in ROLES}
    values: dict[str, Any] = dict(
        version=version,
        roles=roles,
        label="Version 2" if version == "v2-seven" else "Version 1",
        temperature=0.0,
        timeout_seconds=1,
        max_retries=1,
        retry_backoff_seconds=0,
    )
    values.update(overrides)
    return ModelsConfig(**values)


class HTTPFailure:
    """Return this from a responder to simulate an HTTP error status."""

    def __init__(self, status: int, message: str = "fake failure") -> None:
        self.status, self.message = status, message


class NetworkFailure:
    """Return this from a responder to simulate a timeout / connection error."""


def default_responder(role: str, messages: list[dict], n: int) -> str:
    """Valid JSON for every role; each output is tagged with the role so leaks are detectable."""
    tag = f"[[OUTPUT-OF-{role}]]"
    if role.startswith("judge"):
        verdict = "JUSTIFIED" if role == "judge_b" else "NOT JUSTIFIED"
        return json.dumps(judge_output(verdict=verdict, tag=tag))
    return json.dumps(advocate_output(tag=tag))


Responder = Callable[[str, list[dict], int], "str | HTTPFailure | NetworkFailure | None"]


class FakeModelClient(ModelClient):
    def __init__(self, run_dir: Path, responder: Responder = default_responder,
                 config: ModelsConfig | None = None) -> None:
        super().__init__(run_dir, config=config or fake_config(), api_key="unused", sleep=lambda s: None)
        self.responder = responder
        self.sent: list[tuple[str, list[dict]]] = []  # (role, messages) for every attempt
        self._count: dict[str, int] = {}
        self._fake_lock = threading.Lock()

    def _get_key(self, api_key: str | None) -> str:
        return "fake-key"

    def _send(self, payload: dict[str, Any], *, role: str) -> _Attempt:
        with self._fake_lock:
            n = self._count.get(role, 0) + 1
            self._count[role] = n
            self.sent.append((role, payload["messages"]))
        reply = self.responder(role, payload["messages"], n)
        if isinstance(reply, NetworkFailure):
            return _Attempt(None, None, "network error: ConnectError")
        if isinstance(reply, HTTPFailure):
            return _Attempt(reply.status, {"error": {"code": reply.status, "message": reply.message}}, None)
        body = {
            "model": payload["model"],
            "choices": [{"message": {"role": "assistant", "content": reply}}],
            "usage": {"prompt_tokens": 100 + n, "completion_tokens": 50, "cost": 0.0001},
        }
        return _Attempt(200, body, None)


def app_client_factory(responder: Responder = default_responder):
    """`client_factory(run_dir, config)` for create_app: the fake client, with the chosen version's models and cost cap."""
    def factory(run_dir: Path, config: ModelsConfig) -> FakeModelClient:
        return FakeModelClient(run_dir, responder=responder,
                               config=fake_config(config.version, roles=dict(config.roles),
                                                  max_run_cost_usd=config.max_run_cost_usd))
    return factory
