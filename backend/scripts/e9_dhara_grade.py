"""E9: grade Dhara's answers on Statute Drift's plain current-law questions, next to our systems.

Reads Dhara's answers (with and without its verifier, from one run), translates each with our
citation translator (+T), grades everything with Statute Drift's own parser, and compares Dhara
with HybridRAG and NoRAG on the same 285 questions (exact McNemar). Plan:
research/citation_translation_plan.md, section E9 (committed before any Dhara call).

    python scripts/e9_dhara_grade.py --answers <dhara answers.jsonl> --sd <Statute Drift folder> --out <report.json>
"""
import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List

import pandas as pd

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from evaluation.external.statute_drift_parser import classify  # noqa: E402
from llm.citation_translator import CitationTranslator  # noqa: E402
from score_rerun import mcnemar_exact  # noqa: E402

TEMPLATE = "now_plain_en"
PAIRS = [("Dhara", "HybridRAG"), ("Dhara", "HybridRAG+T"), ("Dhara+T", "Dhara"),
         ("Dhara", "Dhara (no verifier)"), ("Dhara+T", "HybridRAG+T"), ("Dhara (no verifier)+T", "Dhara (no verifier)")]


def last_rows(path: Path) -> Dict[str, dict]:
    """Dhara's answers by question id, keeping the last row written for each (retries append).

    @param path: the run_dhara.py output.
    @returns: id -> row.
    """
    rows = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            rows[str(row["id"])] = row
    return rows


def ours(folder: Path, prefix: str) -> Dict[str, str]:
    """Our stored answers for one system from the E3 run.

    @param folder: the E3 results folder.
    @param prefix: "lexai" (HybridRAG) or "norag".
    @returns: question id -> answer text.
    """
    out = {}
    for line in (folder / f"{prefix}_responses.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        out[str(r["query_id"])] = r.get("answer") or ""
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--answers", type=Path, required=True)
    ap.add_argument("--sd", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    qs = pd.read_parquet(args.sd / "unz" / "statute_drift_benchmark" / "questions.parquet")
    qs["ipc_family"] = qs.ipc_family.map(list)
    qs = qs[(qs.split == "test") & (qs.template == TEMPLATE)].set_index("qid")
    dhara = last_rows(args.answers)
    e3 = BACKEND / "evaluation" / "results_e3_statute_drift"
    hybrid, norag = ours(e3, "lexai"), ours(e3, "norag")
    translator = CitationTranslator()

    texts: Dict[str, Dict[str, str]] = {name: {} for name in ("Dhara", "Dhara (no verifier)", "HybridRAG", "NoRAG")}
    status = {"answered": 0, "abstained": 0, "declined_before_generation": 0, "llm_failed_or_error": 0, "missing": 0}
    for qid in qs.index:
        row = dhara.get(str(qid))
        if row is None:
            status["missing"] += 1
        elif row.get("error") or row.get("llm_failed"):
            status["llm_failed_or_error"] += 1
        else:
            status["declined_before_generation"] += bool(row.get("declined_before_generation"))
            status["abstained"] += bool(row["with_verifier"]["abstain"])
            status["answered"] += not row["with_verifier"]["abstain"]
        texts["Dhara"][qid] = "" if not row or row.get("error") else row["with_verifier"]["text"]
        texts["Dhara (no verifier)"][qid] = "" if not row or row.get("error") else row["without_verifier"]["text"]
        texts["HybridRAG"][qid] = hybrid.get(str(qid), "")
        texts["NoRAG"][qid] = norag.get(str(qid), "")
    for name in list(texts):
        texts[f"{name}+T"] = {qid: translator.translate(t).text for qid, t in texts[name].items()}

    grades: Dict[str, List[float]] = {
        name: [float(classify(texts[name][qid], qs.loc[qid].to_dict())["outcome"] == "CORRECT") for qid in qs.index]
        for name in texts}
    n = len(qs)
    report = {
        "template": TEMPLATE, "n": n, "dhara_status": status,
        "accuracy": {name: round(100 * sum(g) / n, 1) for name, g in grades.items()},
        "comparisons": {},
    }
    for a, b in PAIRS:
        p, only_a, only_b = mcnemar_exact(grades[a], grades[b])
        report["comparisons"][f"{a} vs {b}"] = {a: report["accuracy"][a], b: report["accuracy"][b],
                                                f"{a}_only": only_a, f"{b}_only": only_b, "mcnemar_p": round(p, 6)}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
