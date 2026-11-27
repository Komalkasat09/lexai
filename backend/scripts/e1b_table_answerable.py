"""E1b (post hoc): E1 again, without the questions the correspondence table can answer by itself.

Some benchmark questions name an old section and ask for its new number ("What is IPC 411 in
BNS?"). Translating an answer that merely repeats the question's section produces the right new
section from the table alone, so those questions measure the table, not the model. This re-scores
E1's comparisons with every such question removed. Added on 28 Nov 2026 after a mock review raised
the point; it was not in the original plan and is reported as post hoc.

A statute question is "table-answerable" when an old-code section named in the question maps,
under the table, to one of the question's non-echo targets.

    python scripts/e1b_table_answerable.py --run evaluation/results_rerun_full --out <report.json>
"""
import argparse
import json
import sys
from pathlib import Path
from typing import Iterable, Set, Tuple

import pandas as pd

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from e1_translation_offline import PAIRS, SYSTEMS, translate_run  # noqa: E402
from evaluation.answer_key import row_targets  # noqa: E402
from llm.citation_translator import OLD_PATTERNS, CitationTranslator, find_citations  # noqa: E402
from sensitivity_report import compare, load, score_rows, statute_cited  # noqa: E402


FULL_NAMES = {"bharatiya nyaya sanhita": "BNS", "bharatiya nagarik suraksha sanhita": "BNSS",
              "bharatiya sakshya adhiniyam": "BSA"}


def short_act(name: str) -> str:
    """The table's short code for an act named in full in the answer key.

    @param name: e.g. "Bharatiya Nyaya Sanhita 2023".
    @returns: "BNS", "BNSS" or "BSA", or the name upper-cased when it is not a new code.
    """
    low = name.lower()
    return next((code for full, code in FULL_NAMES.items() if low.startswith(full)), name.upper())


def table_successors(query: str, translator: CitationTranslator) -> Set[Tuple[str, str]]:
    """The new-code sections the table gives for every old-code section the question names.

    @param query: the question text.
    @param translator: supplies the table lookup.
    @returns: (new act, section) pairs, e.g. ("BNS", "317").
    """
    found = set()
    for _, _, act, sections in find_citations(query, OLD_PATTERNS):
        for section in sections:
            _, targets = translator.resolve(act, section)
            found |= {tuple(t.split(":", 1)) for t in targets}
    return found


def table_answerable_ids(gt: pd.DataFrame, translator: CitationTranslator) -> Set[str]:
    """Statute questions whose non-echo targets include a table successor of a section they name.

    @param gt: the answer key, with the question text in column "query".
    @param translator: supplies the table lookup.
    @returns: the query ids to exclude.
    """
    ids = set()
    for g in gt.to_dict("records"):
        ttype, _, acceptable, _ = row_targets(g)
        if ttype != "S":
            continue
        new_targets = {(short_act(a), str(s).upper()) for a, s in acceptable if not statute_cited(g["query"], a, s)}
        if new_targets & {(a.upper(), s.upper()) for a, s in table_successors(g["query"], translator)}:
            ids.add(g["query_id"])
    return ids


def blocks(frame: pd.DataFrame, exclude: Iterable[str]) -> dict:
    """The E1 comparison blocks on non-echo rows, with the excluded questions removed.

    @param frame: score_rows output.
    @param exclude: query ids to drop.
    @returns: label -> (rows, rules).
    """
    kept = frame[~frame.query_id.isin(set(exclude)) & ~frame.echo]
    return {
        "overall (non-echo)": (kept, ["A_new"]),
        "statute (non-echo)": (kept[kept.type == "S"], ["A_new", "B_new"]),
        "IPC to BNS transition (non-echo)": (kept[kept.category == "IPC to BNS Transition"], ["A_new", "B_new"]),
        "punishment (non-echo)": (kept[kept.category == "Punishment Queries"], ["A_new", "B_new"]),
    }


E5_RUNS = {"v3": "results_e5_v3", "Control": "results_e5_control", "Table": "results_e5_table",
           "Stored": "results_rerun_full"}
E5_PAIRS = [("v3", "Control"), ("v3", "Control+T"), ("Table", "Control"), ("Control", "Stored")]


def e5_without(gt: pd.DataFrame, translator: CitationTranslator, excluded: Set[str]) -> dict:
    """E5's pre-specified comparisons on the transition and punishment questions that remain.

    @param gt: the answer key, with the question text in column "query".
    @param translator: used to make Control+T.
    @param excluded: table-answerable query ids.
    @returns: rule -> comparison -> result, plus the number of questions kept.
    """
    rows = gt[gt.category.isin(["IPC to BNS Transition", "Punishment Queries"])]
    runs = {name: load(BACKEND / "evaluation" / folder, "LexAI") for name, folder in E5_RUNS.items()}
    runs["Control+T"], _ = translate_run(runs["Control"], translator)
    frame = score_rows(rows, runs)
    kept = frame[~frame.echo & ~frame.query_id.isin(excluded)]
    return {"kept": int(len(kept)),
            **{rule: {f"{a} vs {b}": compare(kept, a, b, rule) for a, b in E5_PAIRS} for rule in ("A_new", "B_new")}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", type=Path, required=True)
    ap.add_argument("--ground-truth", default="evaluation/ground_truth_lexeval_key_393.xlsx")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    translator = CitationTranslator()
    gt = pd.read_excel(BACKEND / args.ground_truth).rename(columns={"query_text": "query"})
    runs = {}
    for system in SYSTEMS:
        runs[system] = load(args.run, system)
        runs[f"{system}+T"], _ = translate_run(runs[system], translator)
    frame = score_rows(gt, runs)
    excluded = table_answerable_ids(gt, translator)
    non_echo = frame[~frame.echo]
    report = {
        "post_hoc": True,
        "excluded_table_answerable": len(excluded),
        "excluded_by_category": non_echo[non_echo.query_id.isin(excluded)].category.value_counts().to_dict(),
        "excluded_ids": sorted(excluded),
        "comparisons": {label: {rule: {f"{a} vs {b}": compare(rows, a, b, rule) for a, b in PAIRS} for rule in rules}
                        for label, (rows, rules) in blocks(frame, excluded).items()},
    }
    report["e5_without_table_answerable"] = e5_without(gt, translator, excluded)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "excluded_ids"}, indent=2))


if __name__ == "__main__":
    main()
