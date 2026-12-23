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
from tribunal.formats import VERDICTS  # the only verdicts the judge format accepts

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


class ChargeSheetError(CaseError):
    """A pasted charge sheet does not follow the agreed format. `problems` lists every gap."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("charge sheet is invalid: " + "; ".join(problems))
        self.problems = problems


@dataclass(frozen=True)
class ChargeSheet:
    case_id: str
    question: str
    allowed_verdicts: tuple[str, ...]
    agreed_facts: tuple[str, ...]
    open_questions: tuple[str, ...]


CHARGE_SHEET_MAX_CHARS = 50_000
_TABLE_ROW = re.compile(r"^\s*\|(.+)\|\s*$")
_TABLE_SEPARATOR = re.compile(r"^[\s|:-]+$")
_HEADING = re.compile(r"^\s*#{1,6}\s+(.*?)\s*$")
_LIST_ITEM = re.compile(r"^\s*(?:\d+[.)]|[-*+])\s+(\S.*)$")
_VERDICT_SPLIT = re.compile(r"\s*(?:\bor\b|,|/|;)\s*", re.IGNORECASE)


def _table_fields(text: str) -> dict[str, str]:
    """Two-column `| Field | Value |` rows, keyed by lower-case field name."""
    fields: dict[str, str] = {}
    for line in text.splitlines():
        row = _TABLE_ROW.match(line)
        if not row or _TABLE_SEPARATOR.match(line):
            continue
        cells = [c.strip() for c in row.group(1).split("|")]
        if len(cells) >= 2 and cells[0]:
            fields.setdefault(cells[0].strip("*_ ").lower(), "|".join(cells[1:]).strip())
    return fields


def _section_items(text: str, heading_pattern: str) -> list[str] | None:
    """List items under the first heading matching the pattern; None if no such heading."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        heading = _HEADING.match(line)
        if heading and re.search(heading_pattern, heading.group(1), re.IGNORECASE):
            items = []
            for body_line in lines[i + 1:]:
                if _HEADING.match(body_line):
                    break
                item = _LIST_ITEM.match(body_line)
                if item:
                    items.append(item.group(1).strip())
            return items
    return None


def _verdicts(value: str) -> tuple[str, ...]:
    parts = (p.strip(" `*_\"'.").upper() for p in _VERDICT_SPLIT.split(value))
    return tuple(p for p in parts if p)


def parse_charge_sheet(text: str) -> ChargeSheet:
    """Validate a pasted charge sheet against the agreed format (the one used by TRB-JS-001).

    Required: a `Case ID` row, a `Question` row and an `Allowed verdicts` row in the case-record table,
    an agreed-facts section and an open-questions section, each with at least one list item.
    Raises ChargeSheetError listing every problem found; never fills a gap with a default.
    """
    text = (text or "").replace("\r\n", "\n").strip()
    if not text:
        raise ChargeSheetError(["the charge sheet is empty"])
    if len(text) > CHARGE_SHEET_MAX_CHARS:
        raise ChargeSheetError([f"the charge sheet is longer than {CHARGE_SHEET_MAX_CHARS} characters"])

    problems: list[str] = []
    fields = _table_fields(text)

    case_id = fields.get("case id", "").strip("`*_ ")
    if not case_id:
        problems.append("Case ID: missing (add a table row '| Case ID | TRB-XX-001 |')")
    elif not CASE_ID_PATTERN.match(case_id):
        problems.append(f"Case ID: {case_id!r} is not valid (capital letters, digits and hyphens only)")

    question = fields.get("question", "")
    if not question:
        problems.append("Question: missing (add a table row '| Question | ... |')")

    verdicts: tuple[str, ...] = ()
    raw_verdicts = fields.get("allowed verdicts", "")
    if not raw_verdicts:
        problems.append("Allowed verdicts: missing (add a table row '| Allowed verdicts | JUSTIFIED or NOT JUSTIFIED |')")
    else:
        verdicts = _verdicts(raw_verdicts)
        if sorted(verdicts) != sorted(VERDICTS):
            problems.append(f"Allowed verdicts: must be exactly {' or '.join(VERDICTS)}, got {raw_verdicts!r}")

    facts = _section_items(text, r"agreed fact")
    if facts is None:
        problems.append("Agreed facts: missing section (add a heading '## Agreed factual record')")
    elif not facts:
        problems.append("Agreed facts: the section has no numbered or bulleted facts")

    questions = _section_items(text, r"open question")
    if questions is None:
        problems.append("Open questions: missing section (add a heading '## Open questions')")
    elif not questions:
        problems.append("Open questions: the section has no bulleted questions")

    if problems:
        raise ChargeSheetError(problems)
    return ChargeSheet(case_id=case_id, question=question, allowed_verdicts=verdicts,
                       agreed_facts=tuple(facts or ()), open_questions=tuple(questions or ()))


def list_cases(cases_dir: Path | None = None) -> list[str]:
    """Case IDs of folders under `case/` (not validated)."""
    base = cases_dir or CASES_DIR
    if not base.is_dir():
        return []
    return sorted(p.name for p in base.iterdir() if p.is_dir() and CASE_ID_PATTERN.match(p.name))
