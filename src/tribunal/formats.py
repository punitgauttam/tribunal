"""Output formats for advocates and judges (spec §4 steps 3 and 6).

Each role answers in JSON. `ADVOCATE_SCHEMA` / `JUDGE_SCHEMA` are JSON Schemas
shown to the model; `validate_advocate` / `validate_judge` return a list of
human-readable errors (empty list = valid). Nothing here fills in a missing
field: invalid output stays invalid.
"""

from __future__ import annotations

import json
import re
from typing import Any

VERDICTS = ("JUSTIFIED", "NOT JUSTIFIED")
CLOSING_MAX_WORDS = 120
ARGUMENT_POINTS = 3
MIN_REASONS = 2

_OBJECTION = {
    "type": "object",
    "properties": {
        "objection": {"type": "string", "description": "The strongest point against you, stated fairly."},
        "answer": {"type": "string", "description": "Your answer to it."},
    },
    "required": ["objection", "answer"],
}

ADVOCATE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "position": {"type": "string", "description": "One sentence: was the killing justified, and why."},
        "argument": {
            "type": "array",
            "minItems": ARGUMENT_POINTS,
            "maxItems": ARGUMENT_POINTS,
            "items": {
                "type": "object",
                "properties": {
                    "point": {"type": "string"},
                    "facts": {"type": "string", "description": "Facts from the charge sheet that back the point."},
                },
                "required": ["point", "facts"],
            },
        },
        "strongest_point_against": _OBJECTION,
        "doubt": {"type": "string", "description": "One unclear fact or 'what if' that could change the outcome."},
        "closing": {"type": "string", "description": f"{CLOSING_MAX_WORDS} words or fewer."},
    },
    "required": ["position", "argument", "strongest_point_against", "doubt", "closing"],
}

JUDGE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": list(VERDICTS)},
        "main_principle": {"type": "string", "description": "The principle from your profile that matters most."},
        "reasons": {
            "type": "array",
            "minItems": MIN_REASONS,
            "items": {
                "type": "object",
                "properties": {
                    "reason": {"type": "string"},
                    "facts": {"type": "string", "description": "The facts the reason rests on."},
                },
                "required": ["reason", "facts"],
            },
        },
        "strongest_objection": _OBJECTION,
        "doubt": {"type": "string", "description": "The assumption that would most likely flip your verdict."},
    },
    "required": ["verdict", "main_principle", "reasons", "strongest_objection", "doubt"],
}


def word_count(text: str) -> int:
    return len(text.split())


def parse_json_output(text: str | None) -> tuple[dict | None, list[str]]:
    """Parse a model's reply as one JSON object. Tolerates a ```json fence; nothing else."""
    if text is None or not text.strip():
        return None, ["response is empty"]
    body = text.strip()
    fence = re.match(r"^```(?:json)?\s*\n(.*)\n```$", body, re.DOTALL)
    if fence:
        body = fence.group(1).strip()
    try:
        data = json.loads(body)
    except json.JSONDecodeError as exc:
        return None, [f"response is not valid JSON ({exc.msg} at line {exc.lineno} column {exc.colno})"]
    if not isinstance(data, dict):
        return None, ["response must be a JSON object"]
    return data, []


def _text(data: dict, key: str, label: str, errors: list[str]) -> None:
    value = data.get(key)
    if key not in data:
        errors.append(f"missing field '{key}' ({label})")
    elif not isinstance(value, str) or not value.strip():
        errors.append(f"field '{key}' must be a non-empty string")


def _objects(items: Any, key: str, fields: tuple[str, ...], errors: list[str]) -> None:
    for i, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            errors.append(f"'{key}' item {i} must be an object with {', '.join(fields)}")
            continue
        for field in fields:
            value = item.get(field)
            if not isinstance(value, str) or not value.strip():
                errors.append(f"'{key}' item {i}: '{field}' must be a non-empty string")


def _objection(data: dict, key: str, errors: list[str]) -> None:
    value = data.get(key)
    if key not in data:
        errors.append(f"missing field '{key}'")
    elif not isinstance(value, dict):
        errors.append(f"field '{key}' must be an object with 'objection' and 'answer'")
    else:
        _objects([value], key, ("objection", "answer"), errors)


def validate_advocate(data: Any) -> list[str]:
    """Errors in an advocate output; [] if it matches the format."""
    if not isinstance(data, dict):
        return ["output must be a JSON object"]
    errors: list[str] = []
    _text(data, "position", "one sentence", errors)
    argument = data.get("argument")
    if "argument" not in data:
        errors.append("missing field 'argument' (exactly 3 points)")
    elif not isinstance(argument, list) or len(argument) != ARGUMENT_POINTS:
        n = len(argument) if isinstance(argument, list) else "not a list"
        errors.append(f"field 'argument' must have exactly {ARGUMENT_POINTS} points (got {n})")
    else:
        _objects(argument, "argument", ("point", "facts"), errors)
    _objection(data, "strongest_point_against", errors)
    _text(data, "doubt", "one unclear fact or what-if", errors)
    _text(data, "closing", f"≤ {CLOSING_MAX_WORDS} words", errors)
    closing = data.get("closing")
    if isinstance(closing, str) and word_count(closing) > CLOSING_MAX_WORDS:
        errors.append(f"field 'closing' has {word_count(closing)} words; the limit is {CLOSING_MAX_WORDS}")
    return errors


def validate_judge(data: Any) -> list[str]:
    """Errors in a judge ruling; [] if it matches the format."""
    if not isinstance(data, dict):
        return ["output must be a JSON object"]
    errors: list[str] = []
    if "verdict" not in data:
        errors.append("missing field 'verdict'")
    elif data["verdict"] not in VERDICTS:
        errors.append(f"field 'verdict' must be exactly \"JUSTIFIED\" or \"NOT JUSTIFIED\" (got {data['verdict']!r})")
    _text(data, "main_principle", "principle from your profile", errors)
    reasons = data.get("reasons")
    if "reasons" not in data:
        errors.append(f"missing field 'reasons' (at least {MIN_REASONS})")
    elif not isinstance(reasons, list) or len(reasons) < MIN_REASONS:
        n = len(reasons) if isinstance(reasons, list) else "not a list"
        errors.append(f"field 'reasons' must have at least {MIN_REASONS} items (got {n})")
    else:
        _objects(reasons, "reasons", ("reason", "facts"), errors)
    _objection(data, "strongest_objection", errors)
    _text(data, "doubt", "assumption that could flip the verdict", errors)
    return errors


def clean_advocate(data: dict) -> dict:
    """Keep only the format's fields (call after validation passes)."""
    return {k: data[k] for k in ADVOCATE_SCHEMA["required"]}


def clean_judge(data: dict) -> dict:
    """Keep only the format's fields (call after validation passes)."""
    return {k: data[k] for k in JUDGE_SCHEMA["required"]}
