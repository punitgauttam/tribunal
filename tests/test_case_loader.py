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
