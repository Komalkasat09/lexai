"""E5: score LexAI v3 against a same-day control on the transition and punishment queries.

Reads the three E5 runs (v3, control, table only) and the stored 393-query LexAI
answers, adds offline translation to the control and table-only answers, and
scores everything under the fixed rules of sensitivity_report.py. No model calls.
Plan: research/citation_translation_plan.md, section E5 (committed before any E5 run).

    python scripts/e5_compare.py
"""
import argparse
import json
import sys
from pathlib import Path
from typing import Dict, Optional

import pandas as pd

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from e1_translation_offline import translate_run  # noqa: E402
from llm.citation_translator import CitationTranslator  # noqa: E402
from sensitivity_report import compare, load, score_rows  # noqa: E402

CATEGORIES = ("IPC to BNS Transition", "Punishment Queries")
PAIRS = [("v3", "Control"), ("v3", "Control+T"), ("Table", "Control"), ("Control", "Stored")]
REFERENCE = [("Stored+T", "Stored"), ("Table+T", "Table"), ("Control+T", "Control")]
RULES = ("A_full", "A_new", "B_new")


def read_config(run_dir: Path) -> Optional[dict]:
    """The run_config.json a run wrote, or None when the run has not started."""
    path = run_dir / "run_config.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def check_config(name: str, config: Optional[dict], table: str, translation: bool) -> None:
    """Stop if a run was made with a different LexAI build than the plan names.

    Args:
        name: The run's label.
        config: Its run_config.json, or None.
        table: The transition table the plan requires.
        translation: Whether the plan requires built-in translation.

    Raises:
        SystemExit: when the recorded switches or model settings differ from the plan.
    """
    if config is None:
        return
    expected = {"transition_table": table, "citation_translation": translation, "model": "openai/gpt-oss-120b",
                "max_tokens": "4096", "eval_regime": "forced-answer", "lexai_variant": "full"}
    wrong = {k: (config.get(k), v) for k, v in expected.items() if config.get(k) != v}
    if wrong or not str(config.get("index", "")).endswith("legal_research_db_v2"):
        raise SystemExit(f"{name} was not run as planned: {wrong or config.get('index')}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stored", type=Path, default=BACKEND / "evaluation" / "results_rerun_full")
    ap.add_argument("--v3", type=Path, default=BACKEND / "evaluation" / "results_e5_v3")
    ap.add_argument("--control", type=Path, default=BACKEND / "evaluation" / "results_e5_control")
    ap.add_argument("--table", type=Path, default=BACKEND / "evaluation" / "results_e5_table")
    ap.add_argument("--ground-truth", default="evaluation/ground_truth_lexeval_key_393.xlsx")
    ap.add_argument("--out", type=Path, default=BACKEND / "evaluation" / "results_e5_report.json")
    args = ap.parse_args()

    check_config("v3", read_config(args.v3), "ncrb", True)
    check_config("Control", read_config(args.control), "hand", False)
    check_config("Table", read_config(args.table), "ncrb", False)

    gt = pd.read_excel(BACKEND / args.ground_truth).rename(columns={"query_text": "query"})
    gt = gt[gt.category.isin(CATEGORIES)]
    ids = set(gt.query_id)
    translator = CitationTranslator()
    runs: Dict[str, dict] = {}
    for name, path in (("Stored", args.stored), ("v3", args.v3), ("Control", args.control), ("Table", args.table)):
        answers = {q: r for q, r in load(path, "LexAI").items() if q in ids}
        if answers:
            runs[name] = answers
    for name in ("Stored", "Control", "Table"):
        if name in runs:
            runs[f"{name}+T"], _ = translate_run(runs[name], translator)

    frame = score_rows(gt, runs)
    blocks = {"transition": frame[frame.category == CATEGORIES[0]],
              "punishment": frame[frame.category == CATEGORIES[1]], "both": frame}
    report = {"answered": {name: len(r) for name, r in runs.items()}, "of": len(ids), "accuracy": {},
              "comparisons": {}, "reference": {}}
    for label, sub in blocks.items():
        report["accuracy"][label] = {
            rule: {name: round(100 * sub[f"{name}|{rule}"].dropna().mean(), 1)
                   for name in runs if f"{name}|{rule}" in sub and sub[f"{name}|{rule}"].notna().any()}
            for rule in RULES}
        report["comparisons"][label] = {rule: {f"{a} vs {b}": compare(sub, a, b, rule) for a, b in PAIRS
                                               if a in runs and b in runs} for rule in RULES}
        report["reference"][label] = {rule: {f"{a} vs {b}": compare(sub, a, b, rule) for a, b in REFERENCE
                                             if a in runs and b in runs} for rule in RULES}
    args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    frame.to_csv(args.out.with_suffix(".csv"), index=False)
    print(json.dumps({"answered": report["answered"], "accuracy": report["accuracy"]}, indent=2))
    print("\nwrote", args.out)


if __name__ == "__main__":
    main()
