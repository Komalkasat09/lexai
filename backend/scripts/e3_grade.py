"""Grade external-benchmark answers before and after citation translation (E2d and E3).

E2d: sanhita's six published models (bench/out/raw/*.jsonl), behind a gate that
the copied classifier reproduces their published llm_report.json.
E3: our NoRAG and LexAI answers (e3_external_run.py) on Statute Drift and sanhita.
Grading uses each benchmark's own code (evaluation/external/). No model calls.
Plan: research/citation_translation_plan.md, sections E2d and E3.

    python scripts/e3_grade.py e2d --sanhita <sanhita folder> --out <dir>
    python scripts/e3_grade.py e3 --benchmark statute_drift --run <dir> --data <questions.parquet>
    python scripts/e3_grade.py e3 --benchmark sanhita --run <dir> --meta <tasks_meta.json>
"""
import argparse
import json
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path

import pandas as pd

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from e2b_statute_drift_translation import offence_date  # noqa: E402
from evaluation.external.sanhita_score import classify as sanhita_classify  # noqa: E402
from evaluation.external.statute_drift_parser import classify as sd_classify  # noqa: E402
from llm.citation_translator import CitationTranslator  # noqa: E402
from score_rerun import mcnemar_exact  # noqa: E402

# Stop tokens sanhita's score.py strips from raw model output before grading.
SANHITA_STOP = re.compile(r"<end_of_turn>|<\|im_end\|>|<\|eot_id\|>|<\|end\|>|<\|endoftext\|>|</s>")


def sanhita_task(meta):
    """sanhita's task label, with the year for temporal questions (as its report uses)."""
    return meta["task"] + (f"_{meta['year']}" if meta["task"] == "temporal" else "")


def sanhita_date(meta):
    """The offence date sanhita's temporal questions state (mid-year of the stated year)."""
    return date(int(meta["year"]), 6, 1) if meta.get("year") else None


def paired(before, after):
    """Accuracy before and after with discordant counts and exact McNemar p."""
    before, after = pd.Series(before, dtype=float), pd.Series(after, dtype=float)
    p, gained, lost = mcnemar_exact(after, before)
    return {"n": int(len(before)), "before": round(100 * before.mean(), 2), "after": round(100 * after.mean(), 2),
            "gained": gained, "lost": lost, "mcnemar_p": round(p, 5)}


def e2d(args):
    """Translation on sanhita's six published models, gated on reproducing their report."""
    meta = json.loads((args.sanhita / "tasks_meta.json").read_text(encoding="utf-8"))
    published = json.loads((args.sanhita / "out" / "llm_report.json").read_text(encoding="utf-8"))
    translator = CitationTranslator()
    gate, rows = {}, []
    for path in sorted((args.sanhita / "out" / "raw").glob("*.jsonl")):
        model = path.stem
        outcomes = Counter()
        for line in path.read_text(encoding="utf-8").splitlines():
            d = json.loads(line)
            m = meta.get(d["id"])
            if not m:
                continue
            out = SANHITA_STOP.split(d["output"] or "", 1)[0]
            before = sanhita_classify(m, out)
            after = sanhita_classify(m, translator.translate(out, offence_date=sanhita_date(m)).text)
            outcomes[(sanhita_task(m), before)] += 1
            rows.append({"model": model, "id": d["id"], "task": sanhita_task(m),
                         "before": float(before == "correct"), "after": float(after == "correct")})
        ours = {}
        for (task, outcome), count in outcomes.items():
            ours.setdefault(task, {})[outcome] = count
        mismatches = []
        for task, counts in ours.items():
            n = sum(counts.values())
            pub = published.get(model, {}).get("tasks", {}).get(task)
            if pub is None or pub["n"] != n or any(abs(round(c / n, 4) - pub.get(k, 0)) > 1e-9 for k, c in counts.items()):
                mismatches.append(task)
        gate[model] = mismatches
    args.out.mkdir(parents=True, exist_ok=True)
    failed = {m: t for m, t in gate.items() if t}
    if failed:
        (args.out / "gate_failed.json").write_text(json.dumps(gate, indent=2), encoding="utf-8")
        raise SystemExit(f"gate failed (copied classifier differs from published report): {failed}")
    frame = pd.DataFrame(rows)
    report = {"gate": "all models and tasks reproduce llm_report.json",
              "per_model": {m: {t: paired(s.before, s.after) for t, s in ms.groupby("task")}
                            for m, ms in frame.groupby("model")},
              "pooled": {t: paired(s.before, s.after) for t, s in frame.groupby("task")}}
    (args.out / "e2d_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    frame.to_csv(args.out / "e2d_per_answer.csv", index=False)
    print(json.dumps(report["pooled"], indent=2))


def e3(args):
    """Our NoRAG and LexAI answers on one external benchmark, before and after translation."""
    translator = CitationTranslator()
    if args.benchmark == "statute_drift":
        qs = pd.read_parquet(args.data)
        qs["ipc_family"] = qs.ipc_family.map(list)
        qmap = qs.set_index("qid")
        grade = lambda qid, text: float(sd_classify(text, qmap.loc[qid].to_dict())["outcome"] == "CORRECT")
        when = lambda qid: offence_date(qmap.loc[qid].to_dict().get("date"))
        group = lambda qid: "heldout_en"
    else:
        meta = json.loads(args.meta.read_text(encoding="utf-8"))
        grade = lambda qid, text: float(sanhita_classify(meta[qid], text) == "correct")
        when = lambda qid: sanhita_date(meta[qid])
        group = lambda qid: sanhita_task(meta[qid])

    scores = {}
    for system in ("NoRAG", "LexAI"):
        path = args.run / f"{system.lower()}_responses.jsonl"
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            qid, answer = r["query_id"], r.get("answer") or ""
            translated = translator.translate(answer, offence_date=when(qid)).text
            scores.setdefault(qid, {"group": group(qid)})
            scores[qid][system] = grade(qid, answer)
            scores[qid][f"{system}+T"] = grade(qid, translated)
    frame = pd.DataFrame.from_dict(scores, orient="index")
    pairs = [("NoRAG+T", "NoRAG"), ("NoRAG+T", "LexAI"), ("LexAI+T", "LexAI")]
    report = {"accuracy": {}, "comparisons": {}}
    for g, sub in list(frame.groupby("group")) + [("all", frame)]:
        report["accuracy"][g] = {s: round(100 * sub[s].dropna().mean(), 2) for s in ("NoRAG", "NoRAG+T", "LexAI", "LexAI+T")
                                 if s in sub and sub[s].notna().any()}
        report["comparisons"][g] = {}
        for a, b in pairs:
            if a in sub and b in sub:
                both = sub[[a, b]].dropna()
                if len(both):
                    p, a_only, b_only = mcnemar_exact(both[a], both[b])
                    report["comparisons"][g][f"{a} vs {b}"] = {"n": int(len(both)), a: round(100 * both[a].mean(), 2),
                                                               b: round(100 * both[b].mean(), 2), f"{a}_only": a_only,
                                                               f"{b}_only": b_only, "mcnemar_p": round(p, 5)}
    (args.run / "e3_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    frame.to_csv(args.run / "e3_per_question.csv")
    print(json.dumps(report, indent=2))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="mode", required=True)
    a = sub.add_parser("e2d")
    a.add_argument("--sanhita", type=Path, required=True)
    a.add_argument("--out", type=Path, default=BACKEND / "evaluation" / "results_e2d_sanhita")
    b = sub.add_parser("e3")
    b.add_argument("--benchmark", choices=["statute_drift", "sanhita"], required=True)
    b.add_argument("--run", type=Path, required=True)
    b.add_argument("--data", type=Path)
    b.add_argument("--meta", type=Path)
    args = ap.parse_args()
    e2d(args) if args.mode == "e2d" else e3(args)


if __name__ == "__main__":
    main()
