"""Builds the messages for every role (spec §4; AGENTS.md fixed points 3 and 8).

This is the only module that assembles prompts. Isolation is structural:
- `advocate_messages` takes no other role's output at all;
- `judge_messages` takes the four advocate arguments and nothing from any judge.
`rules.md` is part of every prompt.
"""

from __future__ import annotations

import json
import re

from tribunal.case_loader import Case, Profile
from tribunal.formats import ADVOCATE_SCHEMA, CLOSING_MAX_WORDS, JUDGE_SCHEMA

Messages = list[dict[str, str]]


def _section(markdown: str, heading: str) -> str:
    """Return the '## <heading>' section of a Markdown text (heading included)."""
    pattern = rf"^## {re.escape(heading)}\s*$.*?(?=^## |\Z)"
    match = re.search(pattern, markdown, re.MULTILINE | re.DOTALL)
    return match.group(0).strip() if match else markdown.strip()


def _json_instructions(schema: dict) -> str:
    return (
        "Answer with ONE JSON object and nothing else: no Markdown, no code fence, no text before or after it.\n"
        "It must match this JSON Schema exactly (all fields required, all values plain strings unless shown):\n"
        f"{json.dumps(schema, indent=2, ensure_ascii=False)}"
    )


def advocate_messages(case: Case, advocate: Profile) -> Messages:
    """Messages for one advocate: rules + charge sheet + own profile + advocate format. Nothing else."""
    side = "DEFENCE (argue the killing was justified)" if advocate.side == "defence" \
        else "PROSECUTION (argue the killing was not justified)"
    system = "\n\n".join([
        f"You are {advocate.name}, an advocate before the Tribunal in case {case.case_id}. "
        f"Your side: {side}. You argue alone; you do not see any other advocate's argument.",
        "# Rules of the Tribunal (binding)\n\n" + case.rules,
        "# Your advocate profile (your instructions)\n\n" + advocate.body,
        "# Required output format\n\n" + _section(case.output_formats, "Advocate output"),
        "Field mapping: `position` = Position (one sentence); `argument` = exactly 3 points, each with "
        "`point` and the charge-sheet `facts` behind it; `strongest_point_against` = the strongest point "
        "against you (`objection`, stated fairly) and your `answer`; `doubt` = one unclear fact or "
        f"\"what if\"; `closing` = {CLOSING_MAX_WORDS} words or fewer, leaving the verdict to the judges.",
        _json_instructions(ADVOCATE_SCHEMA),
    ])
    user = (
        "# Charge sheet\n\n" + case.charge_sheet +
        f"\n\nPresent your argument as {advocate.name} now, as one JSON object."
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def render_argument(advocate: Profile, argument: dict) -> str:
    """One advocate's validated argument as plain text for the judges."""
    lines = [
        f"## {advocate.name} — {advocate.side} — \"{advocate.title}\"",
        f"Position: {argument['position']}",
        "Argument:",
    ]
    for i, point in enumerate(argument["argument"], start=1):
        lines.append(f"  {i}. {point['point']} (Facts: {point['facts']})")
    against = argument["strongest_point_against"]
    lines += [
        f"Strongest point against: {against['objection']}",
        f"Answer: {against['answer']}",
        f"Doubt: {argument['doubt']}",
        f"Closing: {argument['closing']}",
    ]
    return "\n".join(lines)


def judge_messages(case: Case, judge: Profile, arguments: dict[str, dict]) -> Messages:
    """Messages for one judge: rules + charge sheet + all 4 arguments + own profile + judge format.

    `arguments` maps advocate ID -> validated advocate output. No judge's ruling is ever passed in.
    """
    missing = [a.id for a in case.advocates if a.id not in arguments]
    if missing:
        raise ValueError(f"a judge needs all four arguments; missing {missing}")
    rendered = "\n\n".join(render_argument(a, arguments[a.id]) for a in case.advocates)
    system = "\n\n".join([
        f"You are {judge.name} ({judge.title}), one of three judges of the Tribunal in case {case.case_id}. "
        "You rule alone. You do not see, and must not guess, any other judge's ruling.",
        "# Rules of the Tribunal (binding)\n\n" + case.rules,
        "# Your judge profile (your instructions)\n\n" + judge.body,
        "# Required output format\n\n" + _section(case.output_formats, "Judge output"),
        "Field mapping: `verdict` = exactly \"JUSTIFIED\" or \"NOT JUSTIFIED\" (nothing else, no other "
        "wording); `main_principle` = the principle from your profile that matters most; `reasons` = at "
        "least two, each with the `reason` and the `facts` it rests on; `strongest_objection` = the "
        "strongest objection to your verdict (`objection`) and your `answer`; `doubt` = the assumption that "
        "would most likely flip your verdict if it were wrong.",
        _json_instructions(JUDGE_SCHEMA),
    ])
    user = (
        "# Charge sheet\n\n" + case.charge_sheet +
        "\n\n# The four advocates' arguments\n\n" + rendered +
        f"\n\nGive your ruling as {judge.name} now, as one JSON object."
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def format_retry_messages(messages: Messages, bad_reply: str | None, errors: list[str]) -> Messages:
    """The same conversation plus the role's own invalid reply and the validation errors (one retry)."""
    problems = "\n".join(f"- {e}" for e in errors)
    return messages + [
        {"role": "assistant", "content": bad_reply or ""},
        {"role": "user", "content": (
            "Your answer did not match the required format:\n" + problems +
            "\n\nAnswer again with ONE corrected JSON object that matches the schema. Nothing else."
        )},
    ]
