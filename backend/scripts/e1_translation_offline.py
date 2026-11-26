"""E1: score stored answers before and after translating their old-code citations.

Applies llm/citation_translator.py to every stored answer of the 393-query rerun
(no new model calls) and compares each system with its translated version, and
translated NoRAG with LexAI, under the fixed rules of sensitivity_report.py.
Written and committed before it was run (research/citation_translation_plan.md).

Pre-specified comparisons, each under rule A (full and non-echo) and rule B:
    NoRAG+T vs NoRAG      does translation help a model with no retrieval?
    NoRAG+T vs LexAI      translation against retrieval
    LexAI+T vs LexAI      does translation add to retrieval?
    SimpleRAG+T vs SimpleRAG
on overall, statute, case-law and IPC-to-BNS transition rows, and the transition
rows split by whether the queried section is in LexAI's hand-written map.

Run from backend/:

    python scripts/e1_translation_offline.py --run evaluation/results_rerun_full
"""
import argparse
import copy
import json
import sys
from pathlib import Path

import pandas as pd

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from evaluation.citation_validity import check_answer  # noqa: E402
from llm.citation_translator import CitationTranslator  # noqa: E402
from sensitivity_report import compare, load, score_rows  # noqa: E402

SYSTEMS = ("NoRAG", "SimpleRAG", "LexAI")
PAIRS = [("NoRAG+T", "NoRAG"), ("NoRAG+T", "LexAI"), ("LexAI+T", "LexAI"), ("SimpleRAG+T", "SimpleRAG")]


def translate_run(responses, translator):
    """Translated copies of the responses (answer text only) and per-system statistics."""
    out, stats = {}, {"answers": 0, "answers_changed": 0, "citations_rewritten": 0, "already_current": 0,
                      "unknown_old_sections": 0, "nonexistent_new_sections": 0, "relations": {}}
    for qid, response in responses.items():
        result = translator.translate(response.get("answer") or "")
        new = copy.deepcopy(response)
        new["answer"] = result.text
        out[qid] = new
        stats["answers"] += 1
        stats["answers_changed"] += bool(result.changes)
        stats["citations_rewritten"] += len(result.changes)
        stats["already_current"] += result.already_current
        stats["unknown_old_sections"] += len(result.unknown)
        stats["nonexistent_new_sections"] += len(result.nonexistent)
        for change in result.changes:
            stats["relations"][change.relation] = stats["relations"].get(change.relation, 0) + 1
    return out, stats


def invented(responses):
    """Invented sections and placeholder cases across answers (evaluation/citation_validity.py)."""
    checks = [check_answer(r.get("answer") or "") for r in responses.values()]
    return {"section_claims": sum(c["section_claims"] for c in checks),
            "invented": sum(c["invented"] for c in checks)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", type=Path, required=True)
    ap.add_argument("--ground-truth", default="evaluation/ground_truth_lexeval_key_393.xlsx")
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()

    translator = CitationTranslator()
    gt = pd.read_excel(BACKEND / args.ground_truth).rename(columns={"query_text": "query"})
    runs, translation_stats, validity = {}, {}, {}
    for system in SYSTEMS:
        runs[system] = load(args.run, system)
        runs[f"{system}+T"], translation_stats[system] = translate_run(runs[system], translator)
        validity[system] = invented(runs[system])
        validity[f"{system}+T"] = invented(runs[f"{system}+T"])

    frame = score_rows(gt, runs)
    new = frame[~frame.echo]
    trans = new[new.category == "IPC to BNS Transition"]
    blocks = {
        "overall (full benchmark)": (frame, ["A_full"]),
        "overall (non-echo)": (new, ["A_new"]),
        "statute (non-echo)": (new[new.type == "S"], ["A_new", "B_new"]),
        "case law (non-echo)": (new[new.type == "C"], ["A_new"]),
        "IPC to BNS transition (non-echo)": (trans, ["A_new", "B_new"]),
    }
    for group in ("in map", "not in map", "no section named"):
        blocks[f"transition, {group} (non-echo)"] = (trans[trans.map_group == group], ["A_new", "B_new"])

    results = {label: {rule: {f"{a} vs {b}": compare(sub, a, b, rule) for a, b in PAIRS} for rule in rules}
               for label, (sub, rules) in blocks.items()}
    report = {"table": "transition/ncrb_correspondence.json", "translation": translation_stats,
              "citation_validity": validity, "comparisons": results}
    out = args.out or args.run / "e1_translation_report.json"
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    frame.to_csv(out.with_suffix(".csv"), index=False)
    print(json.dumps(report, indent=2))
    print("\nwrote", out)


if __name__ == "__main__":
    main()
