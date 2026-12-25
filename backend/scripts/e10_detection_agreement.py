"""E10b (post hoc, camera-ready): our IPC citation detector against Statute Drift's own parser, by language.

The reference is an independently written parser, not human annotation, so the figures are agreement
(precision/recall/F1 with that parser as reference), not accuracy. Unit: a distinct IPC section in an answer.
Answers: the 15 published models, test split, current-law and earlier-offence templates (n = 42,750).
Script group of an answer: Hindi (Devanagari only), English (no Devanagari), mixed (both, ignoring
bare Latin digits and the act abbreviations' punctuation).

    python scripts/e10_detection_agreement.py --sd <sd_root> --out <report.json>
"""
import argparse
import importlib.util
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

BACKEND = Path(__file__).resolve().parent.parent


def load(name, path):
    """Import one file without its package (llm/__init__ needs the Groq client)."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


translator = load("citation_translator", BACKEND / "llm" / "citation_translator.py")
parser_sd = load("statute_drift_parser", BACKEND / "evaluation" / "external" / "statute_drift_parser.py")


def script_of(text):
    """'english', 'hindi' or 'mixed' by the letters used."""
    deva, latin = bool(re.search(r"[ऀ-ॿ]", text)), bool(re.search(r"[A-Za-z]{2,}", text))
    return "mixed" if deva and latin else "hindi" if deva else "english"


def main():
    """Score agreement and list example disagreements."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sd", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    qs = pd.read_parquet(args.sd / "unz" / "statute_drift_benchmark" / "questions.parquet").set_index("qid")
    counts, examples, total = defaultdict(Counter), defaultdict(list), 0
    for folder in sorted((args.sd / "outputs" / "results" / "baseline").iterdir()):
        if not (folder / "gen.parquet").exists():
            continue
        gen = pd.read_parquet(folder / "gen.parquet")
        for qid, answer in zip(gen.qid, gen.answer):
            q = qs.loc[qid]
            if q.split != "test" or q.template.startswith("map"):
                continue
            total += 1
            answer = answer or ""
            ours = {s for _, _, act, secs in translator.find_citations(answer, translator.OLD_PATTERNS)
                    if act == "IPC" for s in secs}
            theirs = {m["num"] for m in parser_sd.extract_mentions(answer) if m["label"] == "IPC"}
            for key in ("all", "script:" + script_of(answer), "question:" + q.lang):
                counts[key].update(tp=len(ours & theirs), fp=len(ours - theirs), fn=len(theirs - ours), answers=1)
            for kind, extra in (("only_ours", ours - theirs), ("only_theirs", theirs - ours)):
                if extra:
                    examples[kind].append([folder.name, qid, sorted(extra), answer[:200]])
    scores = {}
    for key, c in counts.items():
        p, r = c["tp"] / max(1, c["tp"] + c["fp"]), c["tp"] / max(1, c["tp"] + c["fn"])
        scores[key] = {**c, "precision": round(100 * p, 1), "recall": round(100 * r, 1),
                       "f1": round(200 * p * r / max(1e-9, p + r), 1)}
    step = {k: max(1, len(v) // 25) for k, v in examples.items()}
    report = {"post_hoc": True, "reference": "Statute Drift parser (not human annotation)", "answers": total,
              "scores": scores, "disagreeing_answers": {k: len(v) for k, v in examples.items()},
              "sampled_disagreements": {k: v[::step[k]][:25] for k, v in examples.items()}}
    args.out.write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "sampled_disagreements"}, indent=1))
    for k, v in report["sampled_disagreements"].items():
        for e in v[:14]:
            print(k, e[0], e[2], repr(e[3][:150]))


if __name__ == "__main__":
    main()
