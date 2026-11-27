"""E8 (post hoc, descriptive): the extra numbers mock review 1 asked for.

1. Per model on Statute Drift (test split, current law): how often the model already cites the
   right old section (the most translation can reach), how much of that translation recovers,
   a 95% Wilson interval, and exact McNemar p-values with Holm correction across the 15 models.
2. Gains by relation type (equivalent, merged, split, partial, omitted) of the rewritten citations.
3. Exposure to the content risk: how often a rewritten citation shares a sentence with a statement
   about punishment, in our own gpt-oss-120b answers.
4. Wilson intervals for the headline accuracies of E3.
Added 28 Nov 2026 after mock review 1; not pre-registered.

    python scripts/e8_paper_analyses.py --sd <Statute Drift folder> --out <report.json>
"""
import argparse
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

from datetime import date

import pandas as pd

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from e2b_statute_drift_translation import group_of, offence_date  # noqa: E402
from evaluation.external.statute_drift_parser import classify  # noqa: E402
from llm.citation_translator import OLD_PATTERNS, CitationTranslator, find_citations, offence_date_from_text  # noqa: E402
from score_rerun import mcnemar_exact  # noqa: E402

PUNISHMENT = re.compile(r"(?i)\b(imprison\w*|fine[sd]?|death|punish\w*|years?|life)\b|कारावास|जुर्माना|मृत्युदंड|दंडनीय")
SENTENCE = re.compile(r"(?<=[.!?।])\s+|\n+")
OWN_ANSWERS = {"lexeval NoRAG": ("results_rerun_full", "norag"), "lexeval LexAI": ("results_rerun_full", "lexai"),
               "statute_drift NoRAG": ("results_e3_statute_drift", "norag"),
               "statute_drift LexAI": ("results_e3_statute_drift", "lexai"),
               "sanhita NoRAG": ("results_e3_sanhita", "norag"), "sanhita LexAI": ("results_e3_sanhita", "lexai")}
E3_REPORTS = {"statute_drift": "results_e3_statute_drift", "sanhita": "results_e3_sanhita"}


def wilson(successes: int, n: int, z: float = 1.959964) -> Tuple[float, float]:
    """95% Wilson score interval for a proportion, in percent.

    @param successes: number of successes.
    @param n: number of trials.
    @returns: (low, high) in percent, rounded to one decimal; (0, 0) when n is 0.
    """
    if n == 0:
        return 0.0, 0.0
    p = successes / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return round(100 * (centre - half), 1), round(100 * (centre + half), 1)


def holm(pvalues: Dict[str, float]) -> Dict[str, float]:
    """Holm-Bonferroni adjusted p-values.

    @param pvalues: name -> raw p-value.
    @returns: name -> adjusted p-value (monotone, capped at 1).
    """
    order = sorted(pvalues, key=pvalues.get)
    adjusted, running = {}, 0.0
    for rank, name in enumerate(order):
        running = max(running, min(1.0, (len(order) - rank) * pvalues[name]))
        adjusted[name] = round(running, 6)
    return adjusted


def primary_relation(relations: Sequence[str]) -> str:
    """One label for an answer whose rewritten citations may have several relation types.

    @param relations: the relation of each rewritten citation.
    @returns: the rarest-first label (split, omitted, partial, merged, equivalent) present, or "none".
    """
    for label in ("split", "omitted", "partial", "merged", "equivalent"):
        if label in relations:
            return label
    return "none"


def statute_drift(sd: Path, translator: CitationTranslator) -> dict:
    """Per-model ceiling, recovery, intervals and Holm-corrected tests; gains by relation type.

    @param sd: folder with unz/statute_drift_benchmark and outputs/results.
    @param translator: the citation translator.
    @returns: {"per_model": ..., "by_relation": ...} for the test split's current-law questions.
    """
    qs = pd.read_parquet(sd / "unz" / "statute_drift_benchmark" / "questions.parquet")
    qs["ipc_family"] = qs.ipc_family.map(list)
    qs = qs[(qs.split == "test") & (qs.template.map(group_of) == "current")].set_index("qid")
    base = sd / "outputs" / "results" / "baseline"
    per_model, raw_p = {}, {}
    by_relation = defaultdict(lambda: {"answers": 0, "gained": 0})
    stale_by = defaultdict(lambda: {"stale": 0, "recovered": 0})
    failures = Counter()
    for model_dir in sorted(p for p in base.iterdir() if (p / "gen.parquet").exists()):
        gen = pd.read_parquet(model_dir / "gen.parquet")
        gen = gen[gen.qid.isin(qs.index)]
        before, after, stale, recovered = [], [], 0, 0
        for qid, answer in zip(gen.qid, gen.answer):
            q = qs.loc[qid].to_dict()
            result = translator.translate(answer or "", offence_date=offence_date(q.get("date")))
            b = classify(answer or "", q)["outcome"]
            a = classify(result.text, q)["outcome"]
            before.append(float(b == "CORRECT"))
            after.append(float(a == "CORRECT"))
            if b == "STALE_IPC":
                stale += 1
                recovered += a == "CORRECT"
                lang_rel = [f"lang:{q['lang']}"] + [f"relation:{c.relation}" for c in result.changes[:1]]
                for key in lang_rel:
                    stale_by[key]["stale"] += 1
                    stale_by[key]["recovered"] += a == "CORRECT"
                if a != "CORRECT":
                    failures[failure_reason(answer or "", q, result, translator)] += 1
            if result.changes:
                label = primary_relation([c.relation for c in result.changes])
                by_relation[label]["answers"] += 1
                by_relation[label]["gained"] += b != "CORRECT" and a == "CORRECT"
        n = len(before)
        p, gained, lost = mcnemar_exact(after, before)
        raw_p[model_dir.name] = p
        per_model[model_dir.name] = {
            "n": n, "before": round(100 * sum(before) / n, 1), "after": round(100 * sum(after) / n, 1),
            "after_ci95": wilson(int(sum(after)), n),
            "ceiling_right_old_section": round(100 * (sum(before) + stale) / n, 1),
            "stale_ipc_answers": stale, "stale_recovered": recovered,
            "recovery_rate": round(100 * recovered / stale, 1) if stale else None,
            "gained": gained, "lost": lost, "mcnemar_p": round(p, 6)}
    for name, adjusted in holm(raw_p).items():
        per_model[name]["holm_p"] = adjusted
    for item in by_relation.values():
        item["gain_rate"] = round(100 * item["gained"] / item["answers"], 1) if item["answers"] else None
    for item in stale_by.values():
        item["recovery_rate"] = round(100 * item["recovered"] / item["stale"], 1) if item["stale"] else None
    return {"per_model": per_model, "by_relation": dict(by_relation),
            "right_old_section_recovery_by": dict(stale_by), "unconverted_reasons": dict(failures)}


def failure_reason(answer: str, q: dict, result, translator: CitationTranslator) -> str:
    """Why an answer citing an IPC section of the right offence family still fails after translation.

    @param answer: the original answer.
    @param q: the Statute Drift question (bns = gold section).
    @param result: the translation of the answer.
    @param translator: supplies the table lookup.
    @returns: "not detected" (no citation rewritten), "table differs from gold" (the table maps the
              cited section to sections that exclude the benchmark's answer), or "other" (rewritten to
              the gold section but still graded wrong, e.g. a label or grader issue).
    """
    if not result.changes:
        return "not detected"
    first = result.changes[0]
    _, targets = translator.resolve(first.act, first.sections[0]) if first.sections else (None, [])
    if f"BNS:{q['bns']}" not in targets:
        return "table differs from gold"
    return "other"


def date_rule_accuracy(sd: Path) -> dict:
    """How well the translator reads offence dates from Statute Drift's questions, against their date field.

    @param sd: folder with unz/statute_drift_benchmark.
    @returns: per template group, questions with a date, how many the reader got exactly, and how many
              it put on the wrong side of 1 July 2024.
    """
    qs = pd.read_parquet(sd / "unz" / "statute_drift_benchmark" / "questions.parquet")
    out = {}
    for template, rows in qs.groupby("template"):
        dated = rows[rows.date.notna()]
        if dated.empty:
            continue
        exact = wrong_side = missed = 0
        for text, gold in zip(dated.text, dated.date):
            gold = offence_date(gold)
            got = offence_date_from_text(text)
            missed += got is None
            exact += got == gold
            wrong_side += got is not None and (got < date(2024, 7, 1)) != (gold < date(2024, 7, 1))
        out[template] = {"dated": int(len(dated)), "exact": exact, "missed": missed, "wrong_side_of_commencement": wrong_side}
    return out


def content_exposure(translator: CitationTranslator) -> dict:
    """How often a rewritten citation sits in a sentence that also states a punishment.

    @param translator: the citation translator.
    @returns: per answer set, rewritten citations and how many share a sentence with punishment words.
    """
    out = {}
    for label, (folder, prefix) in OWN_ANSWERS.items():
        path = BACKEND / "evaluation" / folder / f"{prefix}_responses.jsonl"
        rewrites = with_punishment = answers_with_any = 0
        for line in path.read_text(encoding="utf-8").splitlines():
            answer = json.loads(line).get("answer") or ""
            result = translator.translate(answer)
            hit = False
            for change in result.changes:
                rewrites += 1
                sentence = next((s for s in SENTENCE.split(answer) if change.original in s), "")
                if PUNISHMENT.search(sentence.replace(change.original, " ")):
                    with_punishment += 1
                    hit = True
            answers_with_any += hit
        out[label] = {"rewritten_citations": rewrites, "sharing_sentence_with_punishment": with_punishment,
                      "share": round(100 * with_punishment / rewrites, 1) if rewrites else None,
                      "answers_affected": answers_with_any}
    return out


def e3_intervals() -> dict:
    """95% Wilson intervals for the E3 accuracies, from the per-question grades.

    @returns: benchmark -> system -> {"accuracy", "ci95", "n"}.
    """
    out = {}
    for bench, folder in E3_REPORTS.items():
        frame = pd.read_csv(BACKEND / "evaluation" / folder / "e3_per_question.csv", index_col=0)
        out[bench] = {}
        for system in ("NoRAG", "NoRAG+T", "LexAI", "LexAI+T"):
            col = frame[system].dropna()
            out[bench][system] = {"n": int(len(col)), "accuracy": round(100 * col.mean(), 1),
                                  "ci95": wilson(int(col.sum()), int(len(col)))}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sd", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    translator = CitationTranslator()
    report = {"post_hoc": True, "statute_drift": statute_drift(args.sd, translator),
              "content_exposure": content_exposure(translator), "e3_intervals": e3_intervals(),
              "date_rule": date_rule_accuracy(args.sd)}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
