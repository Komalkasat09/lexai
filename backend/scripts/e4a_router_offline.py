"""E4a: route each question to the plain model or to LexAI, on stored answers.

LexAI's own query classifier (unchanged) sends case-search and citation-lookup
questions to NoRAG+T and everything else to LexAI+T. Scored with the fixed rules
of sensitivity_report.py. No model calls.
Plan: research/citation_translation_plan.md, section E4a (committed before this ran).

    python scripts/e4a_router_offline.py --run evaluation/results_rerun_full
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from e1_translation_offline import translate_run  # noqa: E402
from evaluation.answer_key import row_targets  # noqa: E402
from llm.citation_translator import CitationTranslator  # noqa: E402
from retrieval.smart_retriever import QueryType, classify_query  # noqa: E402
from sensitivity_report import compare, load, score_rows  # noqa: E402

TO_PLAIN_MODEL = {QueryType.CASE_SEARCH, QueryType.CITATION_LOOKUP}
PAIRS = [("Router", "NoRAG+T"), ("Router", "LexAI+T"), ("Router", "LexAI")]


def route(query):
    """'NoRAG+T' for questions LexAI's classifier calls case search or citation lookup, else 'LexAI+T'."""
    return "NoRAG+T" if classify_query(query) in TO_PLAIN_MODEL else "LexAI+T"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", type=Path, required=True)
    ap.add_argument("--ground-truth", default="evaluation/ground_truth_lexeval_key_393.xlsx")
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()

    translator = CitationTranslator()
    gt = pd.read_excel(BACKEND / args.ground_truth).rename(columns={"query_text": "query"})
    runs = {"NoRAG": load(args.run, "NoRAG"), "LexAI": load(args.run, "LexAI")}
    runs["NoRAG+T"], _ = translate_run(runs["NoRAG"], translator)
    runs["LexAI+T"], _ = translate_run(runs["LexAI"], translator)
    routes = {row["query_id"]: route(row["query"]) for row in gt.to_dict("records")}
    runs["Router"] = {qid: runs[source][qid] for qid, source in routes.items()}

    confusion = Counter()
    for row in gt.to_dict("records"):
        ttype = row_targets(row)[0]
        if ttype in ("S", "C"):
            confusion[(ttype, routes[row["query_id"]])] += 1

    frame = score_rows(gt, runs)
    new = frame[~frame.echo]
    blocks = {
        "overall (full benchmark)": (frame, ["A_full"]),
        "overall (non-echo)": (new, ["A_new"]),
        "statute (non-echo)": (new[new.type == "S"], ["A_new", "B_new"]),
        "case law (non-echo)": (new[new.type == "C"], ["A_new"]),
        "IPC to BNS transition (non-echo)": (new[new.category == "IPC to BNS Transition"], ["A_new", "B_new"]),
    }
    report = {
        "routes": dict(Counter(routes.values())),
        "routing_vs_target_type": {f"{t} -> {r}": n for (t, r), n in sorted(confusion.items())},
        "comparisons": {label: {rule: {f"{a} vs {b}": compare(sub, a, b, rule) for a, b in PAIRS} for rule in rules}
                        for label, (sub, rules) in blocks.items()},
    }
    out = args.out or args.run / "e4a_router_report.json"
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print("\nwrote", out)


if __name__ == "__main__":
    main()
