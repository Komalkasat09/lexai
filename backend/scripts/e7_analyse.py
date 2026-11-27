"""E7: score the two advocates' filled review sheets against the hidden key.

Reads both raters' copies of citation_review_sheet.xlsx, un-blinds A/B with the
key, and reports agreement (Cohen's kappa per question), which version they
prefer (exact sign test, ties excluded and counted), how often each version was
rated correct, and every item flagged as having an error introduced by the update.
Plan: research/citation_translation_plan.md, section E7 (committed before the sample was drawn).

    python scripts/e7_analyse.py --sheets r1.xlsx r2.xlsx \
        --key ../research/lawyer_review/citation_review_KEY_do_not_send.csv \
        --out ../research/results/e7_report.json
"""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Dict, List, Sequence

import pandas as pd
from scipy.stats import binomtest

VERSIONS = ("rewrite", "append")
CORRECTNESS = ("Correct", "Partly correct", "Incorrect")
YES_NO = ("Yes", "No")
PREFERENCE = ("A", "B", "No preference")
COLUMNS = {
    "correct": "{v}: correct law in force?",
    "error": "{v}: error introduced by the update?",
    "note": "{v}: note",
}
PREFERENCE_COLUMN = "Which would you rather give a client or court?"


class SheetError(ValueError):
    """A filled sheet is incomplete, has an unknown answer, or does not match the key."""


def normalise(value: object, allowed: Sequence[str], where: str) -> str:
    """Map a cell to one of the allowed answers, ignoring case and surrounding spaces.

    @param value: the raw cell value.
    @param allowed: the answers the sheet's dropdown offers.
    @param where: a description of the cell, used in the error message.
    @returns: the matching allowed answer, spelled as in `allowed`.
    @throws SheetError: if the cell is blank or not one of the allowed answers.
    """
    text = "" if value is None or (isinstance(value, float) and pd.isna(value)) else str(value).strip()
    for option in allowed:
        if text.lower() == option.lower():
            return option
    raise SheetError(f"{where}: {text!r} is not one of {list(allowed)}" if text else f"{where}: blank")


def load_key(path: Path) -> Dict[int, dict]:
    """Read the hidden key: which of A and B is the rewrite, and where each item came from.

    @param path: the KEY csv written by build_lawyer_review.py.
    @returns: key rows by item number.
    @throws SheetError: if an item does not show exactly one rewrite and one append.
    """
    with path.open(encoding="utf-8") as f:
        rows = {int(r["item"]): r for r in csv.DictReader(f)}
    for item, r in rows.items():
        if {r["A"], r["B"]} != set(VERSIONS):
            raise SheetError(f"key item {item}: A={r['A']!r}, B={r['B']!r}")
    return rows


def load_ratings(path: Path, key: Dict[int, dict]) -> Dict[int, dict]:
    """Read one rater's sheet and un-blind it, so answers are keyed by rewrite/append.

    @param path: the rater's filled xlsx.
    @param key: the hidden key from load_key.
    @returns: per item, {"rewrite": {"correct", "error", "note"}, "append": {...},
              "preference": "rewrite" | "append" | "none", "comment": str}.
    @throws SheetError: if items are missing, extra, or any required answer is blank or unknown.
    """
    sheet = pd.read_excel(path, sheet_name="Items")
    items = [int(i) for i in sheet["Item"].dropna()]
    if sorted(items) != sorted(key):
        missing, extra = sorted(set(key) - set(items)), sorted(set(items) - set(key))
        raise SheetError(f"{path.name}: items do not match the key (missing {missing}, extra {extra})")
    ratings = {}
    for _, row in sheet.iterrows():
        item = int(row["Item"])
        label_of = {"A": key[item]["A"], "B": key[item]["B"]}
        entry = {}
        for letter, version in label_of.items():
            where = f"{path.name} item {item} {letter}"
            note = row.get(COLUMNS["note"].format(v=letter))
            entry[version] = {
                "correct": normalise(row[COLUMNS["correct"].format(v=letter)], CORRECTNESS, where + " correct"),
                "error": normalise(row[COLUMNS["error"].format(v=letter)], YES_NO, where + " error"),
                "note": "" if note is None or pd.isna(note) else str(note).strip(),
            }
        choice = normalise(row[PREFERENCE_COLUMN], PREFERENCE, f"{path.name} item {item} preference")
        entry["preference"] = label_of[choice] if choice in label_of else "none"
        comment = row.get("Comments")
        entry["comment"] = "" if comment is None or pd.isna(comment) else str(comment).strip()
        ratings[item] = entry
    return ratings


def cohen_kappa(first: Sequence[str], second: Sequence[str]) -> Dict[str, float]:
    """Cohen's kappa for two raters' labels on the same items.

    @param first: rater 1's labels.
    @param second: rater 2's labels, in the same item order.
    @returns: {"n", "observed_agreement", "kappa"}; kappa is None when chance agreement is 1
              (both raters used a single identical label throughout), where it is undefined.
    @throws ValueError: if the two lists differ in length or are empty.
    """
    if len(first) != len(second) or not first:
        raise ValueError("kappa needs two equal-length, non-empty label lists")
    n = len(first)
    observed = sum(a == b for a, b in zip(first, second)) / n
    c1, c2 = Counter(first), Counter(second)
    expected = sum(c1[label] * c2[label] for label in set(c1) | set(c2)) / (n * n)
    kappa = None if expected == 1 else (observed - expected) / (1 - expected)
    return {"n": n, "observed_agreement": round(observed, 4), "kappa": None if kappa is None else round(kappa, 4)}


def sign_test(preferences: List[str]) -> Dict[str, object]:
    """Exact two-sided sign test of rewrite vs append, ties excluded and counted.

    @param preferences: one of "rewrite", "append", "none" per item.
    @returns: counts and the binomial p-value (None when every item is a tie).
    @throws ValueError: if a preference is not one of the three values.
    """
    counts = Counter(preferences)
    if set(counts) - {"rewrite", "append", "none"}:
        raise ValueError(f"unknown preference values: {set(counts) - {'rewrite', 'append', 'none'}}")
    decided = counts["rewrite"] + counts["append"]
    p = binomtest(counts["rewrite"], decided, 0.5).pvalue if decided else None
    return {"rewrite": counts["rewrite"], "append": counts["append"], "no_preference": counts["none"],
            "p_two_sided": None if p is None else round(float(p), 6)}


def analyse(raters: List[Dict[int, dict]], key: Dict[int, dict]) -> dict:
    """Build the pre-registered E7 report from two un-blinded raters.

    @param raters: exactly two outputs of load_ratings.
    @param key: the hidden key.
    @returns: the report dictionary (agreement, preference, correctness, introduced errors, by relation).
    @throws ValueError: if there are not exactly two raters.
    """
    if len(raters) != 2:
        raise ValueError("E7 is planned for exactly two raters")
    items = sorted(key)
    r1, r2 = raters

    agreement = {}
    for question in ("correct", "error"):
        for version in VERSIONS:
            agreement[f"{question}/{version}"] = cohen_kappa([r1[i][version][question] for i in items],
                                                             [r2[i][version][question] for i in items])
        agreement[f"{question}/both"] = cohen_kappa([r1[i][v][question] for i in items for v in VERSIONS],
                                                    [r2[i][v][question] for i in items for v in VERSIONS])
    agreement["preference"] = cohen_kappa([r1[i]["preference"] for i in items], [r2[i]["preference"] for i in items])

    preference = {f"rater{n}": sign_test([r[i]["preference"] for i in items]) for n, r in enumerate(raters, 1)}
    preference["agreed_items"] = sign_test([r1[i]["preference"] for i in items
                                            if r1[i]["preference"] == r2[i]["preference"]])

    correctness = {}
    for version in VERSIONS:
        for n, r in enumerate(raters, 1):
            counts = Counter(r[i][version]["correct"] for i in items)
            correctness[f"{version}/rater{n}"] = {label: counts[label] for label in CORRECTNESS}
        both = sum(r1[i][version]["correct"] == "Correct" == r2[i][version]["correct"] for i in items)
        correctness[f"{version}/both_correct"] = both

    flagged = []
    for i in items:
        for version in VERSIONS:
            raters_yes = [n for n, r in enumerate(raters, 1) if r[i][version]["error"] == "Yes"]
            if raters_yes:
                flagged.append({"item": i, "version": version, "flagged_by": raters_yes,
                                "notes": [r[i][version]["note"] for r in raters if r[i][version]["note"]],
                                "source": key[i]["source"], "system": key[i]["system"], "id": key[i]["id"],
                                "relations": key[i]["relations"]})

    by_relation = {}
    for relation in sorted({rel for i in items for rel in key[i]["relations"].split(",") if rel}):
        rel_items = [i for i in items if relation in key[i]["relations"].split(",")]
        by_relation[relation] = {
            "items": len(rel_items),
            "rewrite_preferred": sum(r[i]["preference"] == "rewrite" for r in raters for i in rel_items),
            "append_preferred": sum(r[i]["preference"] == "append" for r in raters for i in rel_items),
            "rewrite_error_flags": sum(r[i]["rewrite"]["error"] == "Yes" for r in raters for i in rel_items),
            "append_error_flags": sum(r[i]["append"]["error"] == "Yes" for r in raters for i in rel_items),
        }

    return {"items": len(items), "agreement": agreement, "preference": preference, "correctness": correctness,
            "introduced_errors": flagged, "by_relation": by_relation}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sheets", type=Path, nargs=2, required=True, help="the two raters' filled sheets")
    ap.add_argument("--key", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    key = load_key(args.key)
    report = analyse([load_ratings(p, key) for p in args.sheets], key)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("agreement", "preference", "correctness")}, indent=2))
    print(f"{len(report['introduced_errors'])} item-version pairs flagged with an introduced error; wrote {args.out}")


if __name__ == "__main__":
    main()
