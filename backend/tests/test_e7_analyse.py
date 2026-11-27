"""Tests for the E7 lawyer-review scorer: it un-blinds A/B with the key, rejects
incomplete or malformed sheets, and computes agreement, the preference sign test
and the introduced-error list correctly."""

import csv
import os
import sys

import pytest
from openpyxl import Workbook

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(BACKEND, "scripts"))

from e7_analyse import SheetError, analyse, cohen_kappa, load_key, load_ratings, sign_test  # noqa: E402

HEADERS = ["Item", "Question", "Answer A", "Answer B", "A: correct law in force?",
           "A: error introduced by the update?", "A: note", "B: correct law in force?",
           "B: error introduced by the update?", "B: note",
           "Which would you rather give a client or court?", "Comments"]

KEY = [
    {"item": 1, "A": "rewrite", "B": "append", "source": "lexeval", "system": "LexAI", "id": "q1",
     "relations": "equivalent"},
    {"item": 2, "A": "append", "B": "rewrite", "source": "sanhita", "system": "NoRAG", "id": "q2",
     "relations": "merged,split"},
    {"item": 3, "A": "append", "B": "rewrite", "source": "statute_drift", "system": "NoRAG", "id": "q3",
     "relations": "omitted"},
]


def write_key(path, rows=KEY):
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return path


def write_sheet(path, rows):
    """rows: per item (A correct, A error, A note, B correct, B error, B note, preference)."""
    wb = Workbook()
    wb.active.title = "Instructions"
    ws = wb.create_sheet("Items")
    ws.append(HEADERS)
    for item, (ac, ae, an, bc, be, bn, pref) in rows.items():
        ws.append([item, f"question {item}", "text A", "text B", ac, ae, an, bc, be, bn, pref, None])
    wb.save(path)
    return path


# Rater 1 prefers the rewrite on every item; on item 2 (A = append) that is "B".
RATER1 = {
    1: ("Correct", "No", None, "Partly correct", "No", None, "A"),
    2: ("Partly correct", "No", None, "Correct", "No", None, "B"),
    3: ("Incorrect", "No", None, "Correct", "Yes", "omitted section noted wrongly", "B"),
}
# Rater 2 agrees on items 1 and 2, has no preference on item 3, and uses loose spelling.
RATER2 = {
    1: (" correct ", "no", None, "Partly Correct", "No", None, "a"),
    2: ("Partly correct", "No", None, "Correct", "No", None, "B"),
    3: ("Incorrect", "Yes", "note contradicts answer", "Correct", "No", None, "no preference"),
}


@pytest.fixture
def key(tmp_path):
    return load_key(write_key(tmp_path / "key.csv"))


def test_unblinds_a_and_b_with_the_key(tmp_path, key):
    ratings = load_ratings(write_sheet(tmp_path / "r1.xlsx", RATER1), key)
    # Item 1: A is the rewrite.
    assert ratings[1]["rewrite"]["correct"] == "Correct"
    assert ratings[1]["append"]["correct"] == "Partly correct"
    assert ratings[1]["preference"] == "rewrite"
    # Item 2: A is the append, so A's answers belong to the append and "B" means rewrite.
    assert ratings[2]["append"]["correct"] == "Partly correct"
    assert ratings[2]["rewrite"]["correct"] == "Correct"
    assert ratings[2]["preference"] == "rewrite"
    assert ratings[3]["rewrite"]["error"] == "Yes"
    assert ratings[3]["rewrite"]["note"] == "omitted section noted wrongly"
    assert ratings[3]["append"]["note"] == ""


def test_normalises_case_and_spaces(tmp_path, key):
    ratings = load_ratings(write_sheet(tmp_path / "r2.xlsx", RATER2), key)
    assert ratings[1]["rewrite"] == {"correct": "Correct", "error": "No", "note": ""}
    assert ratings[1]["append"]["correct"] == "Partly correct"
    assert ratings[1]["preference"] == "rewrite"
    assert ratings[3]["preference"] == "none"


def test_blank_answer_is_rejected_with_its_item(tmp_path, key):
    rows = dict(RATER1)
    rows[2] = ("Correct", "No", None, None, "No", None, "A")
    with pytest.raises(SheetError, match=r"item 2 B correct: blank"):
        load_ratings(write_sheet(tmp_path / "r.xlsx", rows), key)


def test_unknown_answer_is_rejected(tmp_path, key):
    rows = dict(RATER1)
    rows[1] = ("Correct", "Maybe", None, "Correct", "No", None, "A")
    with pytest.raises(SheetError, match=r"item 1 A error: 'Maybe'"):
        load_ratings(write_sheet(tmp_path / "r.xlsx", rows), key)


def test_missing_item_is_rejected(tmp_path, key):
    rows = {k: v for k, v in RATER1.items() if k != 3}
    with pytest.raises(SheetError, match=r"missing \[3\]"):
        load_ratings(write_sheet(tmp_path / "r.xlsx", rows), key)


def test_key_with_two_rewrites_is_rejected(tmp_path):
    bad = [dict(KEY[0], B="rewrite")]
    with pytest.raises(SheetError, match="key item 1"):
        load_key(write_key(tmp_path / "key.csv", bad))


def test_cohen_kappa_known_value():
    # observed 3/4; chance (2*1 + 2*3)/16 = 0.5; kappa = (0.75 - 0.5) / 0.5 = 0.5
    assert cohen_kappa(["a", "a", "b", "b"], ["a", "b", "b", "b"]) == {
        "n": 4, "observed_agreement": 0.75, "kappa": 0.5}
    # Unequal margins: observed 2/4; chance (3*1 + 1*3)/16 = 0.375; kappa = 0.125 / 0.625 = 0.2
    assert cohen_kappa(["a", "a", "a", "b"], ["a", "b", "b", "b"])["kappa"] == 0.2
    assert cohen_kappa(["a", "b", "c"], ["a", "b", "c"])["kappa"] == 1.0
    assert cohen_kappa(["a", "b"], ["b", "a"])["kappa"] == -1.0


def test_cohen_kappa_undefined_and_invalid():
    assert cohen_kappa(["x", "x"], ["x", "x"]) == {"n": 2, "observed_agreement": 1.0, "kappa": None}
    with pytest.raises(ValueError):
        cohen_kappa(["a"], ["a", "b"])
    with pytest.raises(ValueError):
        cohen_kappa([], [])


def test_sign_test_excludes_and_counts_ties():
    result = sign_test(["rewrite"] * 9 + ["append"] + ["none"] * 2)
    assert result == {"rewrite": 9, "append": 1, "no_preference": 2, "p_two_sided": 0.021484}
    assert sign_test(["none", "none"])["p_two_sided"] is None
    with pytest.raises(ValueError):
        sign_test(["rewrite", "B"])


def test_analyse_report(tmp_path, key):
    r1 = load_ratings(write_sheet(tmp_path / "r1.xlsx", RATER1), key)
    r2 = load_ratings(write_sheet(tmp_path / "r2.xlsx", RATER2), key)
    report = analyse([r1, r2], key)

    assert report["items"] == 3
    assert report["preference"]["rater1"] == {"rewrite": 3, "append": 0, "no_preference": 0, "p_two_sided": 0.25}
    assert report["preference"]["rater2"]["rewrite"] == 2
    assert report["preference"]["rater2"]["no_preference"] == 1
    assert report["preference"]["agreed_items"]["rewrite"] == 2
    assert report["agreement"]["correct/rewrite"]["observed_agreement"] == 1.0
    assert report["agreement"]["preference"]["observed_agreement"] == round(2 / 3, 4)
    assert report["correctness"]["rewrite/rater1"] == {"Correct": 3, "Partly correct": 0, "Incorrect": 0}
    assert report["correctness"]["append/rater1"] == {"Correct": 0, "Partly correct": 2, "Incorrect": 1}
    assert report["correctness"]["rewrite/both_correct"] == 3
    assert report["correctness"]["append/both_correct"] == 0

    flagged = {(f["item"], f["version"]): f for f in report["introduced_errors"]}
    assert set(flagged) == {(3, "rewrite"), (3, "append")}
    assert flagged[(3, "rewrite")]["flagged_by"] == [1]
    assert flagged[(3, "rewrite")]["notes"] == ["omitted section noted wrongly"]
    assert flagged[(3, "append")]["flagged_by"] == [2]
    assert flagged[(3, "append")]["source"] == "statute_drift"

    assert set(report["by_relation"]) == {"equivalent", "merged", "split", "omitted"}
    assert report["by_relation"]["merged"] == report["by_relation"]["split"] == {
        "items": 1, "rewrite_preferred": 2, "append_preferred": 0,
        "rewrite_error_flags": 0, "append_error_flags": 0}
    assert report["by_relation"]["omitted"]["rewrite_error_flags"] == 1


def test_analyse_needs_two_raters(tmp_path, key):
    r1 = load_ratings(write_sheet(tmp_path / "r1.xlsx", RATER1), key)
    with pytest.raises(ValueError):
        analyse([r1], key)
