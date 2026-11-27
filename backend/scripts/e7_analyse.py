"""E7: score the two advocates' filled review sheets against the hidden key.

Reads both raters' copies of citation_review_sheet.xlsx, un-blinds A/B/C with the
key, and reports agreement (Cohen's kappa and raw agreement per question), which
version they prefer (counts, and exact sign tests of rewrite against append and
against flag), how often each version was rated correct or had a content error,
and every item flagged as having an error introduced by the update.
Plan: research/citation_translation_plan.md, section E7 and its amendment (committed before any rating).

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

LETTERS = ("A", "B", "C")
VERSIONS = ("rewrite", "append", "flag")
CORRECTNESS = ("Correct", "Partly correct", "Incorrect")
CONTENT = ("Yes", "No", "Not applicable")
YES_NO = ("Yes", "No")
PREFERENCE = ("A", "B", "C", "No preference")
QUESTIONS = {
    "correct": ("{x}: correct law in force?", CORRECTNESS),
    "content": ("{x}: content correct under the new code?", CONTENT),
    "error": ("{x}: error introduced by the update?", YES_NO),
}
NOTE_COLUMN = "{x}: note"
PREFERENCE_COLUMN = "Which would you rather give a client or court?"


class SheetError(ValueError):
    """A filled sheet is incomplete, has an unknown answer, or does not match the key."""


def blank(value: object) -> bool:
    """True for an empty cell (None, NaN or whitespace).

    @param value: the raw cell value.
    @returns: whether the cell is empty.
    """
    return value is None or (isinstance(value, float) and pd.isna(value)) or not str(value).strip()


def normalise(value: object, allowed: Sequence[str], where: str) -> str:
    """Map a cell to one of the allowed answers, ignoring case and surrounding spaces.

    @param value: the raw cell value.
    @param allowed: the answers the sheet's dropdown offers.
    @param where: a description of the cell, used in the error message.
    @returns: the matching allowed answer, spelled as in `allowed`.
    @throws SheetError: if the cell is blank or not one of the allowed answers.
    """
    if blank(value):
        raise SheetError(f"{where}: blank")
    text = str(value).strip()
    for option in allowed:
        if text.lower() == option.lower():
            return option
    raise SheetError(f"{where}: {text!r} is not one of {list(allowed)}")


def load_key(path: Path) -> Dict[int, dict]:
    """Read the hidden key: which version each of A, B and C shows, and where each item came from.

    @param path: the KEY csv written by build_lawyer_review.py.
    @returns: key rows by item number.
    @throws SheetError: if an item does not show each version exactly once.
    """
    with path.open(encoding="utf-8") as f:
        rows = {int(r["item"]): r for r in csv.DictReader(f)}
    for item, r in rows.items():
        if sorted(r[x] for x in LETTERS) != sorted(VERSIONS):
            raise SheetError(f"key item {item}: {[r[x] for x in LETTERS]}")
    return rows


def load_ratings(path: Path, key: Dict[int, dict]) -> Dict[int, dict]:
    """Read one rater's sheet and un-blind it, so answers are keyed by version.

    @param path: the rater's filled xlsx.
    @param key: the hidden key from load_key.
    @returns: per item, {version: {"correct", "content", "error", "note"}, "preference": version | "none",
              "comment": str}.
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
        version_of = {x: key[item][x] for x in LETTERS}
        entry = {}
        for letter, version in version_of.items():
            where = f"{path.name} item {item} {letter}"
            entry[version] = {name: normalise(row[column.format(x=letter)], allowed, f"{where} {name}")
                              for name, (column, allowed) in QUESTIONS.items()}
            note = row.get(NOTE_COLUMN.format(x=letter))
            entry[version]["note"] = "" if blank(note) else str(note).strip()
        choice = normalise(row[PREFERENCE_COLUMN], PREFERENCE, f"{path.name} item {item} preference")
        entry["preference"] = version_of.get(choice, "none")
        comment = row.get("Comments")
        entry["comment"] = "" if blank(comment) else str(comment).strip()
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


def sign_test(preferences: List[str], first: str, second: str) -> Dict[str, object]:
    """Exact two-sided sign test of one version against another, over items where one of the two was chosen.

    @param preferences: one version name or "none" per item.
    @param first: the version tested (e.g. "rewrite").
    @param second: the version it is compared with (e.g. "append").
    @returns: how often each was chosen, how many items chose neither, and the binomial p-value
              (None when neither was ever chosen).
    @throws ValueError: if a preference is not a version name or "none".
    """
    counts = Counter(preferences)
    unknown = set(counts) - set(VERSIONS) - {"none"}
    if unknown:
        raise ValueError(f"unknown preference values: {unknown}")
    decided = counts[first] + counts[second]
    p = binomtest(counts[first], decided, 0.5).pvalue if decided else None
    return {first: counts[first], second: counts[second], "neither": len(preferences) - decided,
            "p_two_sided": None if p is None else round(float(p), 6)}


def analyse(raters: List[Dict[int, dict]], key: Dict[int, dict]) -> dict:
    """Build the pre-registered E7 report from two un-blinded raters.

    @param raters: exactly two outputs of load_ratings.
    @param key: the hidden key.
    @returns: the report dictionary (agreement, preference, correctness, content, introduced errors, by relation).
    @throws ValueError: if there are not exactly two raters.
    """
    if len(raters) != 2:
        raise ValueError("E7 is planned for exactly two raters")
    items = sorted(key)
    r1, r2 = raters

    agreement = {}
    for question in QUESTIONS:
        for version in VERSIONS:
            agreement[f"{question}/{version}"] = cohen_kappa([r1[i][version][question] for i in items],
                                                             [r2[i][version][question] for i in items])
        agreement[f"{question}/all"] = cohen_kappa([r1[i][v][question] for i in items for v in VERSIONS],
                                                   [r2[i][v][question] for i in items for v in VERSIONS])
    agreement["preference"] = cohen_kappa([r1[i]["preference"] for i in items], [r2[i]["preference"] for i in items])

    preference = {}
    for n, r in enumerate(raters, 1):
        chosen = [r[i]["preference"] for i in items]
        preference[f"rater{n}"] = {"counts": {v: chosen.count(v) for v in VERSIONS + ("none",)},
                                   "rewrite_vs_append": sign_test(chosen, "rewrite", "append"),
                                   "rewrite_vs_flag": sign_test(chosen, "rewrite", "flag")}
    agreed = [r1[i]["preference"] for i in items if r1[i]["preference"] == r2[i]["preference"]]
    preference["agreed_items"] = {"n": len(agreed), "counts": {v: agreed.count(v) for v in VERSIONS + ("none",)},
                                  "rewrite_vs_append": sign_test(agreed, "rewrite", "append"),
                                  "rewrite_vs_flag": sign_test(agreed, "rewrite", "flag")}

    ratings = {}
    for version in VERSIONS:
        for n, r in enumerate(raters, 1):
            correct = Counter(r[i][version]["correct"] for i in items)
            content = Counter(r[i][version]["content"] for i in items)
            ratings[f"{version}/rater{n}"] = {"correct": {label: correct[label] for label in CORRECTNESS},
                                              "content": {label: content[label] for label in CONTENT}}
        ratings[f"{version}/both_correct"] = sum(r1[i][version]["correct"] == "Correct" == r2[i][version]["correct"]
                                                 for i in items)
        ratings[f"{version}/either_content_error"] = sum("No" in (r1[i][version]["content"], r2[i][version]["content"])
                                                         for i in items)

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
        by_relation[relation] = {"items": len(rel_items)}
        for version in VERSIONS:
            by_relation[relation][f"{version}_preferred"] = sum(r[i]["preference"] == version
                                                                for r in raters for i in rel_items)
            by_relation[relation][f"{version}_error_flags"] = sum(r[i][version]["error"] == "Yes"
                                                                  for r in raters for i in rel_items)

    return {"items": len(items), "agreement": agreement, "preference": preference, "ratings": ratings,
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
    print(json.dumps({k: report[k] for k in ("agreement", "preference", "ratings")}, indent=2))
    print(f"{len(report['introduced_errors'])} item-version pairs flagged with an introduced error; wrote {args.out}")


if __name__ == "__main__":
    main()
