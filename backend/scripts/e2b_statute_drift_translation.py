"""E2b: translate the stored answers of Statute Drift's 15 models and re-grade them.

Applies llm/citation_translator.py to every answer the 15 open-weight models gave
on the Statute Drift benchmark, using each question's date as the offence date,
and grades original and translated answers with Statute Drift's own parser
(evaluation/external/statute_drift_parser.py). No model calls.
Plan: research/citation_translation_plan.md, section E2b (committed before this ran).

Validity gate: the copied parser must reproduce the published grades
(parsed.parquet) on the untranslated answers for at least 99% of answers of every
model, or the script stops before computing any translated result.

    python scripts/e2b_statute_drift_translation.py --sd <folder holding
        unz/statute_drift_benchmark/questions.parquet and outputs/results/baseline>
"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

import pandas as pd

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from evaluation.external.statute_drift_parser import classify  # noqa: E402
from llm.citation_translator import CitationTranslator  # noqa: E402
from score_rerun import mcnemar_exact  # noqa: E402

GATE = 0.99


def group_of(template):
    """'current' (expects BNS), 'pre' (expects IPC) or 'map' for a Statute Drift template."""
    if template.startswith("map"):
        return "map"
    if template.startswith("pre"):
        return "pre"
    return "current"


def offence_date(value):
    """The question's date as a date, or None when the question has none."""
    if value is None or (isinstance(value, float)) or not str(value).strip():
        return None
    return date.fromisoformat(str(value)[:10])


def grade(answers, questions):
    """1.0/0.0 per answer: is Statute Drift's outcome CORRECT."""
    return [float(classify(a, q)["outcome"] == "CORRECT") for a, q in zip(answers, questions)]


def compare(before, after):
    """Accuracy before and after, discordant counts and exact McNemar p."""
    p, gained, lost = mcnemar_exact(after, before)
    return {"n": int(len(before)), "before": round(100 * before.mean(), 2), "after": round(100 * after.mean(), 2),
            "gained": gained, "lost": lost, "mcnemar_p": round(p, 5)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sd", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=BACKEND / "evaluation" / "results_e2b_statute_drift")
    args = ap.parse_args()

    qs = pd.read_parquet(args.sd / "unz" / "statute_drift_benchmark" / "questions.parquet")
    qs["ipc_family"] = qs.ipc_family.map(list)
    qs["group"] = qs.template.map(group_of)
    qmap = qs.set_index("qid")
    translator = CitationTranslator()
    base = args.sd / "outputs" / "results" / "baseline"
    models = sorted(p.name for p in base.iterdir() if (p / "gen.parquet").exists())

    gate, rows, stats = {}, [], {}
    for model in models:
        gen = pd.read_parquet(base / model / "gen.parquet")
        published = pd.read_parquet(base / model / "parsed.parquet").set_index("qid").outcome
        questions = [qmap.loc[q].to_dict() for q in gen.qid]
        ours = [classify(a, q)["outcome"] for a, q in zip(gen.answer, questions)]
        agree = sum(o == published.get(q) for o, q in zip(ours, gen.qid)) / len(gen)
        gate[model] = round(agree, 4)
        translated, changed = [], 0
        for answer, q in zip(gen.answer, questions):
            result = translator.translate(answer or "", offence_date=offence_date(q.get("date")))
            translated.append(result.text)
            changed += bool(result.changes)
        stats[model] = {"answers": len(gen), "answers_changed": changed}
        before, after = grade(gen.answer, questions), grade(translated, questions)
        for q, b, a in zip(gen.qid, before, after):
            rows.append({"model": model, "qid": q, "split": qmap.loc[q, "split"], "group": qmap.loc[q, "group"],
                         "lang": qmap.loc[q, "lang"], "before": b, "after": a})

    failed = {m: g for m, g in gate.items() if g < GATE}
    args.out.mkdir(parents=True, exist_ok=True)
    if failed:
        (args.out / "gate_failed.json").write_text(json.dumps({"gate": gate}, indent=2), encoding="utf-8")
        raise SystemExit(f"validity gate failed (parser agreement < {GATE}): {failed}")

    frame = pd.DataFrame(rows)
    report = {"parser_agreement_with_published": gate, "translation": stats, "test": {}, "dev": {}}
    for split in ("test", "dev"):
        sub = frame[frame.split == split]
        report[split]["pooled"] = {g: compare(s.before, s.after) for g, s in sub.groupby("group")}
        report[split]["pooled_by_lang"] = {f"{g}/{l}": compare(s.before, s.after)
                                           for (g, l), s in sub.groupby(["group", "lang"])}
        report[split]["per_model"] = {m: {g: compare(s.before, s.after) for g, s in ms.groupby("group")}
                                      for m, ms in sub.groupby("model")}
    (args.out / "e2b_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    frame.to_csv(args.out / "e2b_per_answer.csv", index=False)
    print(json.dumps({k: report[k] for k in ("parser_agreement_with_published",)}, indent=2))
    print(json.dumps(report["test"]["pooled"], indent=2))
    print(json.dumps(report["test"]["pooled_by_lang"], indent=2))
    print("\nwrote", args.out)


if __name__ == "__main__":
    main()
