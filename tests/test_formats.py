import json

import pytest

from tests.samples import advocate_output, judge_output
from tribunal.formats import (
    clean_judge,
    parse_json_output,
    validate_advocate,
    validate_judge,
)


def test_valid_advocate():
    assert validate_advocate(advocate_output()) == []


def test_valid_judge_both_verdicts():
    assert validate_judge(judge_output("JUSTIFIED")) == []
    assert validate_judge(judge_output("NOT JUSTIFIED")) == []


@pytest.mark.parametrize("field", ["position", "argument", "strongest_point_against", "doubt", "closing"])
def test_advocate_missing_field(field):
    data = advocate_output()
    del data[field]
    errors = validate_advocate(data)
    assert any(f"'{field}'" in e for e in errors)


def test_closing_over_120_words():
    data = advocate_output()
    data["closing"] = " ".join(["word"] * 121)
    assert any("121 words" in e for e in validate_advocate(data))
    data["closing"] = " ".join(["word"] * 120)
    assert validate_advocate(data) == []


@pytest.mark.parametrize("n", [0, 2, 4])
def test_argument_must_have_three_points(n):
    data = advocate_output()
    data["argument"] = (data["argument"] * 2)[:n]
    assert any("exactly 3 points" in e for e in validate_advocate(data))


def test_argument_point_without_facts():
    data = advocate_output()
    data["argument"][1]["facts"] = ""
    assert any("item 2" in e for e in validate_advocate(data))


@pytest.mark.parametrize("verdict", ["justified", "Not Justified", "JUSTIFIED.", " JUSTIFIED",
                                     "PARTLY JUSTIFIED", "UNKNOWN", "", None, True])
def test_verdict_must_be_exact(verdict):
    errors = validate_judge(judge_output(verdict=verdict))
    assert any("verdict" in e for e in errors)


@pytest.mark.parametrize("field", ["verdict", "main_principle", "reasons", "strongest_objection", "doubt"])
def test_judge_missing_field(field):
    data = judge_output()
    del data[field]
    assert any(f"'{field}'" in e for e in validate_judge(data))


def test_judge_needs_two_reasons():
    data = judge_output()
    data["reasons"] = data["reasons"][:1]
    assert any("at least 2" in e for e in validate_judge(data))


def test_objection_must_have_answer():
    data = judge_output()
    data["strongest_objection"] = {"objection": "x"}
    assert validate_judge(data)


def test_non_object_is_invalid():
    assert validate_judge(["JUSTIFIED"]) == ["output must be a JSON object"]
    assert validate_advocate("text") == ["output must be a JSON object"]


def test_parse_json_plain_and_fenced():
    raw = json.dumps(judge_output())
    assert parse_json_output(raw)[0]["verdict"] == "JUSTIFIED"
    assert parse_json_output(f"```json\n{raw}\n```")[0]["verdict"] == "JUSTIFIED"


@pytest.mark.parametrize("raw", ["", None, "   ", "I think he was justified.", "[1, 2]", "{bad json"])
def test_parse_garbage(raw):
    data, errors = parse_json_output(raw)
    assert data is None and errors


def test_clean_drops_extra_fields():
    data = judge_output()
    data["majority"] = "2 of 3"
    assert "majority" not in clean_judge(data)
