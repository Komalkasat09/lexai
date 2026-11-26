"""E2c: does translating citations add to Statute Drift's repairs?

Applies llm/citation_translator.py to the stored answers of each repair run
(prompting, steering, BM25 RAG, three LoRA variants) on Qwen2.5-7B and
Mistral-7B, and grades them with Statute Drift's parser on their Table 2 metric.
No model calls. Plan: research/citation_translation_plan.md, section E2c.

Gate: the recomputed untranslated accuracy of every run must match the
published bns_en_heldout value (tables/paper_table2_repairs.csv) within 0.5
points, or the script stops before reporting any translated result.

    python scripts/e2c_repairs_plus_translation.py --sd <Statute Drift folder>
"""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from e2b_statute_drift_translation import compare, grade, group_of, offence_date  # noqa: E402
from llm.citation_translator import CitationTranslator  # noqa: E402

# Statute Drift paper_tables.py: HELD_EN for bns_en_heldout, PRE for pre_change.
NOW_EN = ("now_para_en", "now_plain_en", "post_edge_en")
PRE = ("pre_edge_en", "pre_hi")
METHOD_NAMES = {"prompt_date": "Date line", "prompt_notice": "Law notice", "steer": "Era steering",
                "rag": "BM25 RAG", "lora_naive": "LoRA naive", "lora_temporal": "LoRA temporal",
                "lora_transfer": "LoRA transfer"}
TOLERANCE = 0.5


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sd", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=BACKEND / "evaluation" / "results_e2c_repairs_translation")
    args = ap.parse_args()

    qs = pd.read_parquet(args.sd / "unz" / "statute_drift_benchmark" / "questions.parquet")
    qs["ipc_family"] = qs.ipc_family.map(list)
    qs["group"] = qs.template.map(group_of)
    qmap = qs.set_index("qid")
    published = pd.read_csv(args.sd / "code" / "statute_drift_code" / "tables" / "paper_table2_repairs.csv")
    translator = CitationTranslator()
    repairs = args.sd / "outputs" / "results" / "repairs"

    report, gate = {}, {}
    for model_dir in sorted(p for p in repairs.iterdir() if p.is_dir()):
        model = model_dir.name
        for run in sorted(p for p in model_dir.iterdir() if (p / "gen.parquet").exists() and p.name in METHOD_NAMES):
            gen = pd.read_parquet(run / "gen.parquet").merge(qs[["qid", "template", "split", "group"]], on="qid")
            questions = [qmap.loc[q].to_dict() for q in gen.qid]
            translated = [translator.translate(a or "", offence_date=offence_date(q.get("date"))).text
                          for a, q in zip(gen.answer, questions)]
            gen["before"], gen["after"] = grade(gen.answer, questions), grade(translated, questions)
            now = gen[(gen.split == "test") & gen.template.isin(NOW_EN)]
            pre = gen[(gen.split == "test") & gen.template.isin(PRE)]
            row = published[(published.target == model) & (published.method == METHOD_NAMES[run.name])]
            expected = float(row.bns_en_heldout.iloc[0]) if len(row) else None
            ours = round(100 * now.before.mean(), 1)
            gate[f"{model}/{run.name}"] = {"published": expected, "recomputed": ours}
            report[f"{model}/{run.name}"] = {"current_en_heldout": compare(now.before, now.after),
                                            "pre_test": compare(pre.before, pre.after)}

    args.out.mkdir(parents=True, exist_ok=True)
    failed = {k: v for k, v in gate.items() if v["published"] is None or abs(v["published"] - v["recomputed"]) > TOLERANCE}
    if failed:
        (args.out / "gate_failed.json").write_text(json.dumps(gate, indent=2), encoding="utf-8")
        raise SystemExit(f"gate failed: {failed}")
    (args.out / "e2c_report.json").write_text(json.dumps({"gate": gate, "runs": report}, indent=2), encoding="utf-8")
    for key, r in report.items():
        c, p = r["current_en_heldout"], r["pre_test"]
        print(f"{key:28} current {c['before']:5} -> {c['after']:5} ({c['gained']}/{c['lost']}, p={c['mcnemar_p']:.3g})"
              f" | pre {p['before']:5} -> {p['after']:5} ({p['gained']}/{p['lost']})")
    print("\nwrote", args.out)


if __name__ == "__main__":
    main()
