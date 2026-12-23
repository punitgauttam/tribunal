import shutil
from pathlib import Path

import pytest

from tribunal import CASES_DIR
from tribunal.case_loader import CaseError, list_cases, load_case

REAL = "TRB-JS-001"


@pytest.fixture
def case_copy(tmp_path: Path) -> Path:
    """A writable copy of the real case in a temp cases dir."""
    shutil.copytree(CASES_DIR / REAL, tmp_path / REAL)
    return tmp_path


def test_real_case_loads():
    case = load_case(REAL)
    assert case.case_id == REAL
    assert [a.id for a in case.advocates] == [
        "jon_snow", "tyrion_lannister", "daenerys_targaryen", "grey_worm"
    ]
    assert [a.side for a in case.advocates] == ["defence", "defence", "prosecution", "prosecution"]
    assert [j.id for j in case.judges] == ["judge_a", "judge_b", "judge_c"]
    assert [j.based_on for j in case.judges] == ["Kant", "Mill", "Arendt"]
    assert case.advocate("jon_snow").name == "Jon Snow"
    assert case.judge("judge_b").name == "Judge B"
    assert "Allowed verdicts" in case.charge_sheet
    assert "What counts as evidence" in case.rules
    # front matter is stripped from the body sent to the model
    assert not case.advocate("grey_worm").body.startswith("---")


def test_list_cases_includes_real_case():
    assert REAL in list_cases()


def test_copy_loads(case_copy: Path):
    assert load_case(REAL, cases_dir=case_copy).case_id == REAL


def test_missing_case_folder(tmp_path: Path):
    with pytest.raises(CaseError, match="not found"):
        load_case("TRB-NONE-999", cases_dir=tmp_path)


@pytest.mark.parametrize("bad_id", ["../etc", "trb-js-001", "", "A/B"])
def test_invalid_case_id(bad_id: str):
    with pytest.raises(CaseError, match="invalid case ID"):
        load_case(bad_id)


def test_missing_rules(case_copy: Path):
    (case_copy / REAL / "rules.md").unlink()
    with pytest.raises(CaseError, match="missing rules.md"):
        load_case(REAL, cases_dir=case_copy)


def test_three_advocates(case_copy: Path):
    (case_copy / REAL / "advocates" / "grey_worm.md").unlink()
    with pytest.raises(CaseError, match="exactly 4 advocates"):
        load_case(REAL, cases_dir=case_copy)


def test_unbalanced_sides(case_copy: Path):
    path = case_copy / REAL / "advocates" / "grey_worm.md"
    path.write_text(path.read_text(encoding="utf-8").replace("side: prosecution", "side: defence"),
                    encoding="utf-8")
    with pytest.raises(CaseError, match="2 defence advocates"):
        load_case(REAL, cases_dir=case_copy)


def test_four_judges(case_copy: Path):
    src = case_copy / REAL / "judges" / "judge_c_arendt.md"
    text = src.read_text(encoding="utf-8").replace("id: judge_c", "id: judge_d")
    (case_copy / REAL / "judges" / "judge_d.md").write_text(text, encoding="utf-8")
    with pytest.raises(CaseError, match="exactly 3 judges"):
        load_case(REAL, cases_dir=case_copy)


def test_missing_front_matter(case_copy: Path):
    path = case_copy / REAL / "judges" / "judge_a_kant.md"
    path.write_text("# Judge A\n\nNo front matter here.\n", encoding="utf-8")
    with pytest.raises(CaseError, match="front matter"):
        load_case(REAL, cases_dir=case_copy)


def test_bad_side_value(case_copy: Path):
    path = case_copy / REAL / "advocates" / "jon_snow.md"
    path.write_text(path.read_text(encoding="utf-8").replace("side: defence", "side: jury"),
                    encoding="utf-8")
    with pytest.raises(CaseError, match="side must be one of"):
        load_case(REAL, cases_dir=case_copy)


def test_duplicate_ids(case_copy: Path):
    path = case_copy / REAL / "advocates" / "grey_worm.md"
    path.write_text(path.read_text(encoding="utf-8").replace("id: grey_worm", "id: daenerys_targaryen"),
                    encoding="utf-8")
    with pytest.raises(CaseError, match="unique"):
        load_case(REAL, cases_dir=case_copy)


def test_crlf_files_load(case_copy: Path):
    for path in (case_copy / REAL).rglob("*.md"):
        path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    case = load_case(REAL, cases_dir=case_copy)
    assert len(case.advocates) == 4


# --- pasted charge sheets (spec §3) ---------------------------------------------------------------

from tribunal.case_loader import ChargeSheetError, parse_charge_sheet  # noqa: E402

NEW_SHEET = """# Charge sheet — TRB-XY-002: A new case

| Field | Case record |
|---|---|
| Case ID | TRB-XY-002 |
| Question | Was the decision justified? |
| Allowed verdicts | `JUSTIFIED` or `NOT JUSTIFIED` |

## Agreed factual record

1. Something happened.
2. Something else happened.

## Open questions

- **Necessity:** Was there another way?
"""


def test_official_charge_sheet_is_valid():
    sheet = parse_charge_sheet((CASES_DIR / REAL / "charge_sheet.md").read_text(encoding="utf-8"))
    assert sheet.case_id == REAL
    assert sheet.allowed_verdicts == ("JUSTIFIED", "NOT JUSTIFIED")
    assert len(sheet.agreed_facts) == 8 and len(sheet.open_questions) == 6
    assert sheet.question.startswith("Was Jon Snow justified")


def test_new_charge_sheet_is_valid():
    sheet = parse_charge_sheet(NEW_SHEET.replace("\n", "\r\n"))
    assert sheet.case_id == "TRB-XY-002"
    assert sheet.question == "Was the decision justified?"
    assert sheet.agreed_facts == ("Something happened.", "Something else happened.")
    assert sheet.open_questions == ("**Necessity:** Was there another way?",)


def _problems(text: str) -> list[str]:
    with pytest.raises(ChargeSheetError) as exc:
        parse_charge_sheet(text)
    assert isinstance(exc.value, CaseError)
    return exc.value.problems


@pytest.mark.parametrize("text", ["", "   \n  "])
def test_empty_charge_sheet(text):
    assert _problems(text) == ["the charge sheet is empty"]


def test_free_text_lists_every_missing_part():
    problems = _problems("Jon did a bad thing. Was he right?")
    labels = [p.split(":")[0] for p in problems]
    assert labels == ["Case ID", "Question", "Allowed verdicts", "Agreed facts", "Open questions"]
    assert all("missing" in p for p in problems)


@pytest.mark.parametrize("remove, label", [
    ("| Case ID | TRB-XY-002 |\n", "Case ID"),
    ("| Question | Was the decision justified? |\n", "Question"),
    ("| Allowed verdicts | `JUSTIFIED` or `NOT JUSTIFIED` |\n", "Allowed verdicts"),
])
def test_missing_table_row(remove, label):
    problems = _problems(NEW_SHEET.replace(remove, ""))
    assert len(problems) == 1 and problems[0].startswith(f"{label}: missing")


def test_invalid_case_id():
    problems = _problems(NEW_SHEET.replace("| Case ID | TRB-XY-002 |", "| Case ID | ../etc |"))
    assert problems == ["Case ID: '../etc' is not valid (capital letters, digits and hyphens only)"]


@pytest.mark.parametrize("verdicts", ["GUILTY or NOT GUILTY", "JUSTIFIED", "JUSTIFIED or NOT JUSTIFIED or UNSURE"])
def test_wrong_allowed_verdicts(verdicts):
    problems = _problems(NEW_SHEET.replace("`JUSTIFIED` or `NOT JUSTIFIED`", verdicts))
    assert len(problems) == 1 and problems[0].startswith("Allowed verdicts: must be exactly JUSTIFIED or NOT JUSTIFIED")


def test_missing_and_empty_sections():
    no_facts = NEW_SHEET.replace("## Agreed factual record\n\n1. Something happened.\n2. Something else happened.\n", "")
    assert _problems(no_facts) == ["Agreed facts: missing section (add a heading '## Agreed factual record')"]
    empty_questions = NEW_SHEET.replace("- **Necessity:** Was there another way?\n", "Nothing yet.\n")
    assert _problems(empty_questions) == ["Open questions: the section has no bulleted questions"]


def test_too_long_charge_sheet():
    assert "longer than" in _problems(NEW_SHEET + "x" * 60_000)[0]
