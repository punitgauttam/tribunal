"""Load and validate a case folder (spec §3, §4 step 1).

A case folder holds charge_sheet.md, rules.md, output_formats.md,
advocates/*.md (4: 2 defence, 2 prosecution) and judges/*.md (3).
Profile files carry YAML front matter; the body is the role's instructions.
Case files are data: this module only reads them.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from tribunal import CASES_DIR

CASE_ID_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9-]{0,63}$")
SIDES = ("defence", "prosecution")
REQUIRED_FILES = ("charge_sheet.md", "rules.md", "output_formats.md")


class CaseError(Exception):
    """The case folder is missing, incomplete or malformed."""


@dataclass(frozen=True)
class Profile:
    id: str
    role: str  # "advocate" or "judge"
    title: str
    name: str  # display name from the first heading, e.g. "Jon Snow", "Judge A"
    body: str  # instructions sent to the model (front matter removed)
    side: str | None = None  # advocates only
    based_on: str | None = None  # judges only
    filename: str = ""


@dataclass(frozen=True)
class Case:
    case_id: str
    path: Path
    charge_sheet: str
    rules: str
    output_formats: str
    advocates: tuple[Profile, ...]
    judges: tuple[Profile, ...]

    def advocate(self, advocate_id: str) -> Profile:
        for p in self.advocates:
            if p.id == advocate_id:
                return p
        raise KeyError(advocate_id)

    def judge(self, judge_id: str) -> Profile:
        for p in self.judges:
            if p.id == judge_id:
                return p
        raise KeyError(judge_id)


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8").replace("\r\n", "\n")


def _split_front_matter(text: str, path: Path) -> tuple[dict, str]:
    if not text.startswith("---\n"):
        raise CaseError(f"{path.name}: missing YAML front matter")
    end = text.find("\n---\n", 4)
    if end == -1:
        raise CaseError(f"{path.name}: front matter is not closed with '---'")
    try:
        meta = yaml.safe_load(text[4:end]) or {}
    except yaml.YAMLError as exc:
        raise CaseError(f"{path.name}: invalid YAML front matter ({exc})") from exc
    if not isinstance(meta, dict):
        raise CaseError(f"{path.name}: front matter must be a mapping")
    return meta, text[end + 5 :].strip()


def _display_name(body: str, fallback: str) -> str:
    for line in body.splitlines():
        if line.startswith("# "):
            heading = line[2:].strip()
            heading = re.sub(r"^Advocate:\s*", "", heading)
            return heading.split(" — ")[0].strip() or fallback
    return fallback


def _load_profile(path: Path, expected_role: str) -> Profile:
    meta, body = _split_front_matter(_read(path), path)
    for key in ("id", "role", "title"):
        if not meta.get(key):
            raise CaseError(f"{path.name}: front matter lacks '{key}'")
    if meta["role"] != expected_role:
        raise CaseError(f"{path.name}: role is '{meta['role']}', expected '{expected_role}'")
    if not body:
        raise CaseError(f"{path.name}: profile body is empty")
    side = meta.get("side")
    based_on = meta.get("based_on")
    if expected_role == "advocate" and side not in SIDES:
        raise CaseError(f"{path.name}: side must be one of {SIDES}, got {side!r}")
    if expected_role == "judge" and not based_on:
        raise CaseError(f"{path.name}: front matter lacks 'based_on'")
    return Profile(
        id=str(meta["id"]),
        role=expected_role,
        title=str(meta["title"]),
        name=_display_name(body, str(meta["id"])),
        body=body,
        side=side,
        based_on=str(based_on) if based_on else None,
        filename=path.name,
    )


def _load_profiles(folder: Path, role: str) -> list[Profile]:
    if not folder.is_dir():
        raise CaseError(f"missing folder '{folder.name}/'")
    return [_load_profile(p, role) for p in sorted(folder.glob("*.md"))]


def validate_case_id(case_id: str) -> str:
    if not isinstance(case_id, str) or not CASE_ID_PATTERN.match(case_id):
        raise CaseError(f"invalid case ID {case_id!r}")
    return case_id


def load_case(case_id: str, cases_dir: Path | None = None) -> Case:
    """Load `case/<case_id>/` and validate it. Raises CaseError on any problem."""
    validate_case_id(case_id)
    folder = (cases_dir or CASES_DIR) / case_id
    if not folder.is_dir():
        raise CaseError(f"case folder not found: {case_id}")

    texts: dict[str, str] = {}
    for name in REQUIRED_FILES:
        path = folder / name
        if not path.is_file():
            raise CaseError(f"{case_id}: missing {name}")
        texts[name] = _read(path).strip()
        if not texts[name]:
            raise CaseError(f"{case_id}: {name} is empty")

    advocates = _load_profiles(folder / "advocates", "advocate")
    judges = _load_profiles(folder / "judges", "judge")

    if len(advocates) != 4:
        raise CaseError(f"{case_id}: expected exactly 4 advocates, found {len(advocates)}")
    for side in SIDES:
        count = sum(1 for a in advocates if a.side == side)
        if count != 2:
            raise CaseError(f"{case_id}: expected 2 {side} advocates, found {count}")
    if len(judges) != 3:
        raise CaseError(f"{case_id}: expected exactly 3 judges, found {len(judges)}")
    ids = [p.id for p in advocates + judges]
    if len(set(ids)) != len(ids):
        raise CaseError(f"{case_id}: role IDs must be unique, got {ids}")

    # Fixed order: defence before prosecution (file order within a side); judges by ID (A, B, C).
    advocates.sort(key=lambda a: SIDES.index(a.side or ""))
    judges.sort(key=lambda j: j.id)

    return Case(
        case_id=case_id,
        path=folder,
        charge_sheet=texts["charge_sheet.md"],
        rules=texts["rules.md"],
        output_formats=texts["output_formats.md"],
        advocates=tuple(advocates),
        judges=tuple(judges),
    )


def list_cases(cases_dir: Path | None = None) -> list[str]:
    """Case IDs of folders under `case/` (not validated)."""
    base = cases_dir or CASES_DIR
    if not base.is_dir():
        return []
    return sorted(p.name for p in base.iterdir() if p.is_dir() and CASE_ID_PATTERN.match(p.name))
