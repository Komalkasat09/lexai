"""E10c (post hoc, camera-ready): the offence-date reader on hand-written ambiguous questions.

    python scripts/e10_date_cases.py --translator <citation_translator.py> --out <report.json>
"""
import argparse
import importlib.util
import json
import sys
from collections import defaultdict
from pathlib import Path

CASES = Path(__file__).resolve().parent.parent / "evaluation" / "date_cases" / "ambiguous_dates.json"


def main():
    """Score one version of the reader by category and list its errors."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--translator", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    spec = importlib.util.spec_from_file_location("reader", args.translator)
    reader = importlib.util.module_from_spec(spec)
    sys.modules["reader"] = reader
    spec.loader.exec_module(reader)
    score, errors = defaultdict(lambda: [0, 0]), []
    for category, expected, text in json.loads(CASES.read_text(encoding="utf-8"))["cases"]:
        got = reader.offence_date_from_text(text)
        side = "undated" if got is None else "pre" if got < reader.COMMENCEMENT else "post"
        for key in (category, "all"):
            score[key][0] += side == expected
            score[key][1] += 1
        if side != expected:
            errors.append({"category": category, "expected": expected, "got": side, "date": str(got), "text": text})
    report = {"post_hoc": True, "correct_of_total": dict(score), "errors": errors}
    args.out.write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report["correct_of_total"]))
    for e in errors:
        print(f"  {e['category']}: expected {e['expected']}, got {e['got']} | {e['text']}")


if __name__ == "__main__":
    main()
