"""Tests for the E7 lawyer-review scorer: it un-blinds A/B/C with the key, rejects
incomplete or malformed sheets, and computes agreement, the preference sign tests,
the content-error counts and the introduced-error list correctly."""

import csv
import os
import sys

import pytest
from openpyxl import Workbook

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(BACKEND, "scripts"))

from e7_analyse import SheetError, analyse, cohen_kappa, load_key, load_ratings, sign_test  # noqa: E402

LETTERS = ("A", "B", "C")
HEADERS = ["Item", "Question", "Answer A", "Answer B", "Answer C"]
for _x in LETTERS:
    HEADERS += [f"{_x}: correct law in force?", f"{_x}: content correct under the new code?",
                f"{_x}: error introduced by the update?", f"{_x}: note"]
HEADERS += ["Which would you rather give a client or court?", "Comments"]

KEY = [
    {"item": 1, "A": "rewrite", "B": "append", "C": "flag", "source": "lexeval", "system": "LexAI", "id": "q1",
     "relations": "equivalent"},
    {"item": 2, "A": "flag", "B": "append", "C": "rewrite", "source": "sanhita", "system": "NoRAG", "id": "q2",
     "relations": "merged,split"},
    {"item": 3, "A": "append", "B": "rewrite", "C": "flag", "source": "statute_drift", "system": "NoRAG",
     "id": "q3", "relations": "omitted"},
]


def write_key(path, rows=KEY):
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return path


def write_sheet(path, rows):
    """rows: item -> ({letter: (correct, content, error, note)}, preference)."""
    wb = Workbook()
    wb.active.title = "Instructions"
    ws = wb.create_sheet("Items")
    ws.append(HEADERS)
    for item, (per_letter, pref) in rows.items():
        cells = [item, f"question {item}", "text A", "text B", "text C"]
        for x in LETTERS:
            cells += list(per_letter[x])
        ws.append(cells + [pref, None])
    wb.save(path)
    return path


OK = ("Correct", "Not applicable", "No", None)
# Rater 1 prefers the rewrite on every item: item 1 "A", item 2 "C", item 3 "B".
RATER1 = {
    1: ({"A": OK, "B": ("Partly correct", "Yes", "No", None), "C": ("Incorrect", "Not applicable", "No", None)}, "A"),
    2: ({"A": ("Incorrect", "Not applicable", "No", None), "B": ("Partly correct", "Yes", "No", None), "C": OK}, "C"),
    3: ({"A": ("Incorrect", "No", "No", None), "B": ("Correct", "No", "Yes", "punishment now five years"),
         "C": ("Incorrect", "Not applicable", "No", None)}, "B"),
}
# Rater 2 agrees on items 1 and 2 (loose spelling) except for a content error only it sees in item 2's flag,
# prefers the flag on item 3 and flags the append there.
RATER2 = {
    1: ({"A": (" correct ", "not applicable", "no", None), "B": ("Partly Correct", "Yes", "No", None),
         "C": ("Incorrect", "Not applicable", "No", None)}, "a"),
    2: ({"A": ("Incorrect", "No", "No", None), "B": ("Partly correct", "Yes", "No", None), "C": OK}, "C"),
    3: ({"A": ("Incorrect", "No", "Yes", "note contradicts answer"), "B": ("Correct", "Yes", "No", None),
         "C": ("Partly correct", "Not applicable", "No", None)}, "C"),
}


@pytest.fixture
def key(tmp_path):
    return load_key(write_key(tmp_path / "key.csv"))


def test_unblinds_letters_with_the_key(tmp_path, key):
    ratings = load_ratings(write_sheet(tmp_path / "r1.xlsx", RATER1), key)
    assert ratings[1]["rewrite"]["correct"] == "Correct"
    assert ratings[1]["append"]["correct"] == "Partly correct"
    assert ratings[1]["flag"]["correct"] == "Incorrect"
    assert ratings[1]["preference"] == "rewrite"
    # Item 2: A is the flag, C the rewrite.
    assert ratings[2]["flag"]["correct"] == "Incorrect"
    assert ratings[2]["rewrite"]["correct"] == "Correct"
    assert ratings[2]["preference"] == "rewrite"
    # Item 3: B is the rewrite; its content and error answers belong to it.
    assert ratings[3]["rewrite"] == {"correct": "Correct", "content": "No", "error": "Yes",
                                     "note": "punishment now five years"}
    assert ratings[3]["append"]["note"] == ""
    assert ratings[3]["preference"] == "rewrite"


def test_normalises_case_and_spaces(tmp_path, key):
    ratings = load_ratings(write_sheet(tmp_path / "r2.xlsx", RATER2), key)
    assert ratings[1]["rewrite"] == {"correct": "Correct", "content": "Not applicable", "error": "No", "note": ""}
    assert ratings[1]["append"]["correct"] == "Partly correct"
    assert ratings[1]["preference"] == "rewrite"
    assert ratings[3]["preference"] == "flag"


def test_no_preference_maps_to_none(tmp_path, key):
    rows = dict(RATER1)
    rows[2] = (RATER1[2][0], " No Preference ")
    assert load_ratings(write_sheet(tmp_path / "r.xlsx", rows), key)[2]["preference"] == "none"


def test_blank_answer_is_rejected_with_its_item(tmp_path, key):
    rows = dict(RATER1)
    rows[2] = ({**RATER1[2][0], "B": ("Partly correct", None, "No", None)}, "C")
    with pytest.raises(SheetError, match=r"item 2 B content: blank"):
        load_ratings(write_sheet(tmp_path / "r.xlsx", rows), key)


def test_unknown_answer_is_rejected(tmp_path, key):
    rows = dict(RATER1)
    rows[1] = ({**RATER1[1][0], "A": ("Correct", "Not applicable", "Maybe", None)}, "A")
    with pytest.raises(SheetError, match=r"item 1 A error: 'Maybe'"):
        load_ratings(write_sheet(tmp_path / "r.xlsx", rows), key)


def test_unknown_preference_is_rejected(tmp_path, key):
    rows = dict(RATER1)
    rows[1] = (RATER1[1][0], "D")
    with pytest.raises(SheetError, match=r"item 1 preference: 'D'"):
        load_ratings(write_sheet(tmp_path / "r.xlsx", rows), key)


def test_missing_item_is_rejected(tmp_path, key):
    rows = {k: v for k, v in RATER1.items() if k != 3}
    with pytest.raises(SheetError, match=r"missing \[3\]"):
        load_ratings(write_sheet(tmp_path / "r.xlsx", rows), key)


def test_key_with_a_repeated_version_is_rejected(tmp_path):
    bad = [dict(KEY[0], C="rewrite")]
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


def test_sign_test_counts_only_the_pair():
    prefs = ["rewrite"] * 9 + ["append"] + ["flag"] * 3 + ["none"] * 2
    assert sign_test(prefs, "rewrite", "append") == {"rewrite": 9, "append": 1, "neither": 5,
                                                     "p_two_sided": 0.021484}
    assert sign_test(prefs, "rewrite", "flag") == {"rewrite": 9, "flag": 3, "neither": 3, "p_two_sided": 0.145996}
    assert sign_test(["none", "flag"], "rewrite", "append")["p_two_sided"] is None
    with pytest.raises(ValueError):
        sign_test(["rewrite", "B"], "rewrite", "append")


def test_analyse_report(tmp_path, key):
    r1 = load_ratings(write_sheet(tmp_path / "r1.xlsx", RATER1), key)
    r2 = load_ratings(write_sheet(tmp_path / "r2.xlsx", RATER2), key)
    report = analyse([r1, r2], key)

    assert report["items"] == 3
    assert report["preference"]["rater1"]["counts"] == {"rewrite": 3, "append": 0, "flag": 0, "none": 0}
    assert report["preference"]["rater1"]["rewrite_vs_append"] == {"rewrite": 3, "append": 0, "neither": 0,
                                                                   "p_two_sided": 0.25}
    assert report["preference"]["rater2"]["counts"] == {"rewrite": 2, "append": 0, "flag": 1, "none": 0}
    assert report["preference"]["rater2"]["rewrite_vs_flag"]["flag"] == 1
    assert report["preference"]["agreed_items"]["n"] == 2
    assert report["preference"]["agreed_items"]["counts"]["rewrite"] == 2
    assert report["agreement"]["correct/rewrite"]["observed_agreement"] == 1.0
    assert report["agreement"]["preference"]["observed_agreement"] == round(2 / 3, 4)
    assert report["agreement"]["content/rewrite"]["observed_agreement"] == round(2 / 3, 4)

    assert report["ratings"]["rewrite/rater1"]["correct"] == {"Correct": 3, "Partly correct": 0, "Incorrect": 0}
    assert report["ratings"]["rewrite/rater1"]["content"] == {"Yes": 0, "No": 1, "Not applicable": 2}
    assert report["ratings"]["append/rater1"]["correct"] == {"Correct": 0, "Partly correct": 2, "Incorrect": 1}
    assert report["ratings"]["rewrite/both_correct"] == 3
    assert report["ratings"]["flag/both_correct"] == 0
    assert report["ratings"]["rewrite/either_content_error"] == 1
    assert report["ratings"]["append/either_content_error"] == 1
    assert report["ratings"]["flag/either_content_error"] == 1

    flagged = {(f["item"], f["version"]): f for f in report["introduced_errors"]}
    assert set(flagged) == {(3, "rewrite"), (3, "append")}
    assert flagged[(3, "rewrite")]["flagged_by"] == [1]
    assert flagged[(3, "rewrite")]["notes"] == ["punishment now five years"]
    assert flagged[(3, "append")]["flagged_by"] == [2]
    assert flagged[(3, "append")]["source"] == "statute_drift"

    assert set(report["by_relation"]) == {"equivalent", "merged", "split", "omitted"}
    assert report["by_relation"]["merged"] == report["by_relation"]["split"] == {
        "items": 1, "rewrite_preferred": 2, "rewrite_error_flags": 0, "append_preferred": 0,
        "append_error_flags": 0, "flag_preferred": 0, "flag_error_flags": 0}
    assert report["by_relation"]["omitted"]["rewrite_error_flags"] == 1
    assert report["by_relation"]["omitted"]["flag_preferred"] == 1


def test_analyse_needs_two_raters(tmp_path, key):
    r1 = load_ratings(write_sheet(tmp_path / "r1.xlsx", RATER1), key)
    with pytest.raises(ValueError):
        analyse([r1], key)
