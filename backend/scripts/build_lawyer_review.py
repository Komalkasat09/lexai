"""E7: build the blind sheet two advocates fill in to compare rewritten and appended answers.

Draws 60 answers whose citations the translator changes, from the 393-query
rerun and our answers on sanhita and Statute Drift, and shows each as two
versions (rewritten in place, and with the same correction appended) in random
order. Writes the sheet for the raters and, separately, the key they must not see.
Plan: research/citation_translation_plan.md, section E7 (committed before this ran).

    python scripts/build_lawyer_review.py --out ../research/lawyer_review
"""
import argparse
import csv
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.worksheet.datavalidation import DataValidation

BACKEND = Path(__file__).resolve().parent.parent
REPO = BACKEND.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from e3_grade import sanhita_task  # noqa: E402
from e6_rewrite_vs_flag import variants  # noqa: E402
from llm.citation_translator import CitationTranslator  # noqa: E402
from sensitivity_report import load  # noqa: E402

SEED = 20261127
QUOTAS = {"lexeval": 30, "sanhita": 15, "statute_drift": 15}
MAX_WORDS = 350
INSTRUCTIONS = [
    "Thank you for reviewing these answers. Each row is one legal question and two versions (A and B) of one answer.",
    "The versions differ only in how references to the old codes (IPC, CrPC, Evidence Act) are handled.",
    "Please judge each version as written, as if it were advice for today (the law in force now), without looking anything up beyond what you would normally check.",
    "For each of A and B:",
    "  1. Correct law in force? Correct / Partly correct / Incorrect: is the law the answer presents as in force today right?",
    "  2. Error introduced by the update? Yes / No: does the version contain a legal error caused by how old-code references are handled (wrong successor section, wrong act, misleading note)? Please add a short note if Yes.",
    "Then: which version would you rather give to a client or a court? A / B / No preference.",
    "Please work independently and do not discuss the items with the other reviewer until both of you have finished.",
    "",
    "Reviewer name:",
    "Bar enrolment year:",
    "Date completed:",
]


def lexeval_pool(translator: CitationTranslator) -> List[dict]:
    """Changed answers from the 393-query rerun (NoRAG and LexAI; statute and transition rows)."""
    gt = pd.read_excel(BACKEND / "evaluation" / "ground_truth_lexeval_key_393.xlsx")
    keep = gt[gt.category.isin(["IPC to BNS Transition", "Section Lookup", "Punishment Queries", "Amendment Specific"])]
    questions = dict(zip(keep.query_id, keep.query_text))
    pool = []
    for system in ("NoRAG", "LexAI"):
        for qid, r in load(BACKEND / "evaluation" / "results_rerun_full", system).items():
            if qid in questions:
                pool.append({"source": "lexeval", "system": system, "id": qid, "question": questions[qid],
                             "answer": r.get("answer") or ""})
    return pool


def sanhita_pool() -> List[dict]:
    """Changed gpt-oss-120b answers on sanhita's current and scenario tasks."""
    meta = json.loads((REPO / "external_data" / "sanhita" / "tasks_meta.json").read_text(encoding="utf-8"))
    prompts = {json.loads(l)["id"]: json.loads(l)["prompt"]
               for l in (REPO / "external_data" / "sanhita" / "prompts.jsonl").read_text(encoding="utf-8").splitlines()}
    pool = []
    for line in (BACKEND / "evaluation" / "results_e3_sanhita" / "norag_responses.jsonl").read_text().splitlines():
        r = json.loads(line)
        if sanhita_task(meta[r["query_id"]]) in ("current", "scenario"):
            pool.append({"source": "sanhita", "system": "NoRAG", "id": r["query_id"], "question": prompts[r["query_id"]],
                         "answer": r.get("answer") or ""})
    return pool


def statute_drift_pool() -> List[dict]:
    """Changed gpt-oss-120b answers on Statute Drift's English current-law questions."""
    qs = pd.read_parquet(REPO / "external_data" / "statute_drift" / "statute_drift_benchmark" / "questions.parquet")
    questions = dict(zip(qs.qid, qs.text))
    return [{"source": "statute_drift", "system": "NoRAG", "id": r["query_id"], "question": questions[r["query_id"]],
             "answer": r.get("answer") or ""}
            for r in map(json.loads, (BACKEND / "evaluation" / "results_e3_statute_drift" / "norag_responses.jsonl")
                         .read_text().splitlines())]


def draw(pool: List[dict], quota: int, rng: random.Random) -> List[dict]:
    """Round-robin over relation types so rarer ones (split, merged, omitted) are represented."""
    by_relation: Dict[str, List[dict]] = defaultdict(list)
    for item in pool:
        by_relation[item["relation"]].append(item)
    for items in by_relation.values():
        rng.shuffle(items)
    order = sorted(by_relation, key=lambda r: (len(by_relation[r]), r))
    chosen = []
    while len(chosen) < quota and any(by_relation.values()):
        for relation in order:
            if by_relation[relation] and len(chosen) < quota:
                chosen.append(by_relation[relation].pop())
    return chosen


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=REPO / "research" / "lawyer_review")
    args = ap.parse_args()
    rng = random.Random(SEED)
    translator = CitationTranslator()

    pools = {"lexeval": lexeval_pool(translator), "sanhita": sanhita_pool(), "statute_drift": statute_drift_pool()}
    stats, items = {}, []
    for source, pool in pools.items():
        changed, too_long = [], 0
        for item in pool:
            texts = variants(translator, item["answer"], None)
            if texts["rewrite"] == item["answer"]:
                continue
            if len(item["answer"].split()) > MAX_WORDS:
                too_long += 1
                continue
            result = translator.translate(item["answer"])
            relations = sorted({c.relation for c in result.changes})
            changed.append({**item, "rewrite": texts["rewrite"], "append": texts["append"],
                            "relation": "split" if "split" in relations else ("omitted" if "omitted" in relations else
                                        ("merged" if "merged" in relations else relations[0])),
                            "relations": ",".join(relations)})
        stats[source] = {"answers": len(pool), "changed_and_short": len(changed), "changed_but_over_350_words": too_long}
        items += draw(changed, QUOTAS[source], rng)
    rng.shuffle(items)

    args.out.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ins = wb.active
    ins.title = "Instructions"
    for i, line in enumerate(INSTRUCTIONS, start=1):
        ins.cell(row=i, column=1, value=line)
    ins.column_dimensions["A"].width = 140
    ws = wb.create_sheet("Items")
    headers = ["Item", "Question", "Answer A", "Answer B", "A: correct law in force?", "A: error introduced by the update?",
               "A: note", "B: correct law in force?", "B: error introduced by the update?", "B: note",
               "Which would you rather give a client or court?", "Comments"]
    ws.append(headers)
    for c in ws[1]:
        c.font = Font(bold=True)
    key_rows = []
    for n, item in enumerate(items, start=1):
        a_is_rewrite = rng.random() < 0.5
        a, b = (item["rewrite"], item["append"]) if a_is_rewrite else (item["append"], item["rewrite"])
        ws.append([n, item["question"], a, b] + [""] * 8)
        key_rows.append({"item": n, "A": "rewrite" if a_is_rewrite else "append",
                         "B": "append" if a_is_rewrite else "rewrite", "source": item["source"],
                         "system": item["system"], "id": item["id"], "relations": item["relations"]})
    widths = {"A": 6, "B": 45, "C": 60, "D": 60, "E": 16, "F": 16, "G": 25, "H": 16, "I": 16, "J": 25, "K": 18, "L": 25}
    for col, w in widths.items():
        ws.column_dimensions[col].width = w
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    last = len(items) + 1
    for cols, options in ((("E", "H"), "Correct,Partly correct,Incorrect"), (("F", "I"), "Yes,No"),
                          (("K",), "A,B,No preference")):
        dv = DataValidation(type="list", formula1=f'"{options}"', allow_blank=True)
        ws.add_data_validation(dv)
        for col in cols:
            dv.add(f"{col}2:{col}{last}")
    sheet = args.out / "citation_review_sheet.xlsx"
    wb.save(sheet)
    key = args.out / "citation_review_KEY_do_not_send.csv"
    with key.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(key_rows[0]))
        w.writeheader()
        w.writerows(key_rows)
    summary = {"seed": SEED, "pools": stats, "items": len(items),
               "by_source": Counter(r["source"] for r in key_rows),
               "by_primary_relation": Counter(i["relation"] for i in items),
               "rewrite_shown_as_A": sum(r["A"] == "rewrite" for r in key_rows)}
    (args.out / "sample_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    print("wrote", sheet, "and", key)


if __name__ == "__main__":
    main()
