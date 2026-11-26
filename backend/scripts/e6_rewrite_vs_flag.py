"""E6: does rewriting old citations in place beat appending a note or deleting them?

Takes stored answers (no model calls) and builds four versions of each from the
same translator output: the original, our in-place rewrite, the original plus a
closing note with the same corrections (what concurrent tools suggest), and the
original with the sentences holding stale citations deleted. Each version is
graded by each benchmark's own code under a strict reading (first citation) and
a lenient one (any citation).
Plan: research/citation_translation_plan.md, section E6 (committed before this was written).

Gate: Original and Rewrite under the strict reading must reproduce the committed
E1, E2b and E2d results, or the script stops before writing any E6 result.

    python scripts/e6_rewrite_vs_flag.py --sd <sd_root> --sanhita <sanhita bench folder>
"""
import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Callable, Dict, List, Optional

import pandas as pd

BACKEND = Path(__file__).resolve().parent.parent
REPO = BACKEND.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from e2b_statute_drift_translation import group_of, offence_date  # noqa: E402
from e3_grade import SANHITA_STOP, sanhita_date, sanhita_task  # noqa: E402
from evaluation.external.sanhita_cite import find_citations as sanhita_citations  # noqa: E402
from evaluation.external.sanhita_score import classify as sanhita_classify  # noqa: E402
from evaluation.external.sanhita_score import num as sanhita_num  # noqa: E402
from evaluation.external.statute_drift_parser import classify as sd_classify  # noqa: E402
from evaluation.external.statute_drift_parser import extract_mentions  # noqa: E402
from llm.citation_translator import COMMENCEMENT, CitationTranslator  # noqa: E402
from score_rerun import mcnemar_exact  # noqa: E402
from sensitivity_report import load, score_rows  # noqa: E402

VARIANTS = ("original", "rewrite", "append", "drop")
PAIRS = [("rewrite", "append"), ("rewrite", "drop"), ("rewrite", "original"), ("append", "original"),
         ("drop", "original")]
SENTENCE_END = re.compile(r"(?<=[.!?।])\s+|\n+")


def variants(translator: CitationTranslator, answer: str, when: Optional[date]) -> Dict[str, str]:
    """The four versions of one answer, all built from one translator pass.

    Args:
        translator: The NCRB-table translator.
        answer: The stored answer.
        when: The question's offence date, or None for the law in force today.

    Returns:
        {"original", "rewrite", "append", "drop"} -> text.
    """
    result = translator.translate(answer, offence_date=when)
    out = {"original": answer, "rewrite": result.text, "append": answer, "drop": answer}
    if not result.changes:
        return out
    out["append"] = answer.rstrip() + "\n\nNote on current law: " + "; ".join(c.replacement for c in result.changes) + "."
    if when is not None and when < COMMENCEMENT:
        return out  # the date rule keeps old citations for old offences, so nothing is stale to drop
    stale = [c.original for c in result.changes]
    kept = [s for s in SENTENCE_END.split(answer) if s and not any(o in s for o in stale)]
    out["drop"] = " ".join(kept)
    return out


def paired(a: pd.Series, b: pd.Series, name_a: str, name_b: str) -> dict:
    """Accuracy of a and b on the same items, discordant counts and exact McNemar p."""
    p, a_only, b_only = mcnemar_exact(a, b)
    return {"n": int(len(a)), name_a: round(100 * a.mean(), 2), name_b: round(100 * b.mean(), 2),
            f"{name_a}_only": a_only, f"{name_b}_only": b_only, "mcnemar_p": round(p, 5)}


def summarise(frame: pd.DataFrame, by: List[str]) -> dict:
    """Accuracy per variant and the pre-specified comparisons, per reading and group."""
    out = {}
    groups = list(frame.groupby(by)) if by else [("all", frame)]
    for key, sub in groups:
        label = "/".join(key) if isinstance(key, tuple) else str(key)
        block = {}
        for reading in ("strict", "lenient"):
            block[reading] = {"accuracy": {v: round(100 * sub[f"{v}|{reading}"].mean(), 2) for v in VARIANTS},
                              "comparisons": {f"{a} vs {b}": paired(sub[f"{a}|{reading}"], sub[f"{b}|{reading}"], a, b)
                                              for a, b in PAIRS}}
        block["drop_left_no_citation"] = int(sub["drop_empty"].sum())
        out[label] = block
    return out


def statute_drift_grades(answer: str, q: dict) -> Dict[str, float]:
    """Strict (their first-citation outcome) and lenient (any correct mention) grades for one answer."""
    strict = float(sd_classify(answer, q)["outcome"] == "CORRECT")
    mentions = extract_mentions(answer)
    if q["expect"] == "new":
        lenient = any(m["num"] == str(q["bns"]) and m["label"] != "IPC" for m in mentions)
    else:
        lenient = any(m["num"] in set(q["ipc_family"]) and m["label"] != "BNS" for m in mentions)
    return {"strict": strict, "lenient": float(lenient)}


def sanhita_grades(answer: str, meta: dict) -> Dict[str, float]:
    """Strict (first citation correct) and lenient (their classifier) grades for one answer."""
    lenient = float(sanhita_classify(meta, answer) == "correct")
    cites = sanhita_citations(answer)
    strict = 0.0
    if cites:
        first = cites[0]
        if meta["task"] == "temporal" and meta["year"] == 2022:
            strict = float(first.act == meta["old"].split(":")[0] and first.section == sanhita_num(meta["old"]))
        else:
            strict = float(first.act == meta["new_act"] and first.section in {sanhita_num(g) for g in meta["gold"]})
    return {"strict": strict, "lenient": lenient}


def grade_rows(translator: CitationTranslator, items, grade: Callable[[str, dict], Dict[str, float]]) -> List[dict]:
    """One row per answer with strict and lenient grades for every variant.

    Args:
        translator: The NCRB-table translator.
        items: (row fields, answer, grader input, offence date) tuples.
        grade: Benchmark grader returning {"strict", "lenient"}.

    Returns:
        Rows with "<variant>|<reading>" columns and "drop_empty".
    """
    rows = []
    for fields, answer, q, when in items:
        texts = variants(translator, answer or "", when)
        row = dict(fields)
        for v, text in texts.items():
            for reading, value in grade(text, q).items():
                row[f"{v}|{reading}"] = value
        row["drop_empty"] = texts["drop"] != texts["original"] and not texts["drop"].strip()
        rows.append(row)
    return rows


def statute_drift_items(sd: Path):
    """Statute Drift answers: 15 published models (test split, current and pre) and our gpt-oss NoRAG."""
    qs = pd.read_parquet(sd / "unz" / "statute_drift_benchmark" / "questions.parquet")
    qs["ipc_family"] = qs.ipc_family.map(list)
    qs["group"] = qs.template.map(group_of)
    qmap = qs.set_index("qid")
    base = sd / "outputs" / "results" / "baseline"
    for model_dir in sorted(p for p in base.iterdir() if (p / "gen.parquet").exists()):
        gen = pd.read_parquet(model_dir / "gen.parquet")
        for qid, answer in zip(gen.qid, gen.answer):
            q = qmap.loc[qid]
            if q["split"] != "test" or q["group"] == "map":
                continue
            qd = q.to_dict()
            yield ({"set": "published", "model": model_dir.name, "qid": qid, "group": q["group"], "lang": q["lang"]},
                   answer, qd, offence_date(qd.get("date")))
    for line in (BACKEND / "evaluation" / "results_e3_statute_drift" / "norag_responses.jsonl").read_text().splitlines():
        r = json.loads(line)
        qd = qmap.loc[r["query_id"]].to_dict()
        yield ({"set": "gpt-oss-120b NoRAG", "model": "gpt-oss-120b", "qid": r["query_id"], "group": qd["group"],
                "lang": qd["lang"]}, r.get("answer"), qd, offence_date(qd.get("date")))


def sanhita_items(bench: Path):
    """sanhita answers: six published models and our gpt-oss NoRAG (current, scenario, temporal)."""
    meta = json.loads((bench / "tasks_meta.json").read_text(encoding="utf-8"))
    for path in sorted((bench / "out" / "raw").glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            d = json.loads(line)
            m = meta.get(d["id"])
            if not m or m["task"] == "convert":
                continue
            answer = SANHITA_STOP.split(d["output"] or "", 1)[0]
            yield ({"set": "published", "model": path.stem, "id": d["id"], "task": sanhita_task(m)},
                   answer, m, sanhita_date(m))
    for line in (BACKEND / "evaluation" / "results_e3_sanhita" / "norag_responses.jsonl").read_text().splitlines():
        r = json.loads(line)
        m = meta[r["query_id"]]
        yield ({"set": "gpt-oss-120b NoRAG", "model": "gpt-oss-120b", "id": r["query_id"], "task": sanhita_task(m)},
               r.get("answer"), m, sanhita_date(m))


def lexeval(translator: CitationTranslator, run: Path, ground_truth: Path) -> pd.DataFrame:
    """Our 393-query benchmark: every variant of NoRAG, SimpleRAG and LexAI scored by rules A and B."""
    gt = pd.read_excel(ground_truth).rename(columns={"query_text": "query"})
    runs = {}
    for system in ("NoRAG", "SimpleRAG", "LexAI"):
        for qid, response in load(run, system).items():
            for v, text in variants(translator, response.get("answer") or "", None).items():
                runs.setdefault(f"{system}:{v}", {})[qid] = {**response, "answer": text}
    return score_rows(gt, runs)


def lexeval_summary(frame: pd.DataFrame) -> dict:
    """Per system and row block: accuracy per variant and comparisons, rule B strict and rule A lenient."""
    new = frame[~frame.echo]
    blocks = {"statute (non-echo)": new[new.type == "S"],
              "IPC to BNS transition (non-echo)": new[new.category == "IPC to BNS Transition"]}
    out = {}
    for label, sub in blocks.items():
        out[label] = {}
        for system in ("NoRAG", "SimpleRAG", "LexAI"):
            block = {}
            for reading, rule in (("strict", "B_new"), ("lenient", "A_new")):
                cols = {v: f"{system}:{v}|{rule}" for v in VARIANTS}
                scored = sub[list(cols.values())].dropna()
                block[reading] = {"rule": rule,
                                  "accuracy": {v: round(100 * scored[c].mean(), 1) for v, c in cols.items()},
                                  "comparisons": {f"{a} vs {b}": paired(scored[cols[a]], scored[cols[b]], a, b)
                                                  for a, b in PAIRS}}
            out[label][system] = block
    return out


def gate(sd_frame: pd.DataFrame, sa_frame: pd.DataFrame, lx_frame: pd.DataFrame, refs: Dict[str, Path]) -> List[str]:
    """Differences between E6's Original/Rewrite (strict) and the committed E1, E2b and E2d results.

    Args:
        sd_frame: Statute Drift rows.
        sa_frame: sanhita rows.
        lx_frame: 393-query rows.
        refs: {"e1", "e2b", "e2d"} -> report made with the same translator version.

    Returns:
        One line per mismatch; empty when everything reproduces.
    """
    problems = []
    e2b = json.loads(refs["e2b"].read_text())["test"]["pooled"]
    pub = sd_frame[sd_frame.set == "published"]
    for group, sub in pub.groupby("group"):
        ours = (round(100 * sub["original|strict"].mean(), 2), round(100 * sub["rewrite|strict"].mean(), 2))
        if ours != (e2b[group]["before"], e2b[group]["after"]) or len(sub) != e2b[group]["n"]:
            problems.append(f"E2b {group}: {ours} n={len(sub)} vs {e2b[group]}")
    e2d = json.loads(refs["e2d"].read_text())["pooled"]
    pub = sa_frame[sa_frame.set == "published"]
    for task, sub in pub.groupby("task"):
        ours = (round(100 * sub["original|lenient"].mean(), 2), round(100 * sub["rewrite|lenient"].mean(), 2))
        if ours != (e2d[task]["before"], e2d[task]["after"]) or len(sub) != e2d[task]["n"]:
            problems.append(f"E2d {task}: {ours} n={len(sub)} vs {e2d[task]}")
    e1 = json.loads(refs["e1"].read_text())["comparisons"]["statute (non-echo)"]["B_new"]
    new = lx_frame[(~lx_frame.echo) & (lx_frame.type == "S")]
    for system in ("NoRAG", "LexAI"):
        stored = e1[f"{system}+T vs {system}"]
        scored = new[[f"{system}:original|B_new", f"{system}:rewrite|B_new"]].dropna()
        ours = (round(100 * scored.iloc[:, 1].mean(), 1), round(100 * scored.iloc[:, 0].mean(), 1))
        if ours != (stored[f"{system}+T"], stored[system]):
            problems.append(f"E1 {system} rule B statute: {ours} vs {stored}")
    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sd", type=Path, required=True, help="folder with unz/statute_drift_benchmark and outputs/results")
    ap.add_argument("--sanhita", type=Path, required=True, help="sanhita bench/ folder (tasks_meta.json, out/raw)")
    ap.add_argument("--run", type=Path, default=BACKEND / "evaluation" / "results_rerun_full")
    ap.add_argument("--ground-truth", type=Path, default=BACKEND / "evaluation" / "ground_truth_lexeval_key_393.xlsx")
    ap.add_argument("--out", type=Path, default=BACKEND / "evaluation" / "results_e6_rewrite_vs_flag")
    # The gate compares with results made by the same translator version.
    results = REPO / "research" / "results"
    ap.add_argument("--e1-ref", type=Path, default=results / "e1_translation_report_v2.json")
    ap.add_argument("--e2b-ref", type=Path, default=results / "e2b_v2" / "e2b_report.json")
    ap.add_argument("--e2d-ref", type=Path, default=results / "e2d" / "e2d_report.json")
    args = ap.parse_args()

    translator = CitationTranslator()
    sd = pd.DataFrame(grade_rows(translator, statute_drift_items(args.sd), statute_drift_grades))
    sa = pd.DataFrame(grade_rows(translator, sanhita_items(args.sanhita), sanhita_grades))
    lx = lexeval(translator, args.run, args.ground_truth)

    args.out.mkdir(parents=True, exist_ok=True)
    problems = gate(sd, sa, lx, {"e1": args.e1_ref, "e2b": args.e2b_ref, "e2d": args.e2d_ref})
    if problems:
        (args.out / "gate_failed.json").write_text(json.dumps(problems, indent=2), encoding="utf-8")
        raise SystemExit("gate failed (E6 does not reproduce committed results):\n" + "\n".join(problems))

    report = {
        "gate": "Original and Rewrite reproduce committed E1 (rule B), E2b (strict) and E2d (lenient) results",
        "statute_drift": {s: {"pooled": summarise(sub, []), "by_group": summarise(sub, ["group"]),
                              "by_group_lang": summarise(sub, ["group", "lang"])} for s, sub in sd.groupby("set")},
        "sanhita": {s: {"pooled": summarise(sub, []), "by_task": summarise(sub, ["task"])}
                    for s, sub in sa.groupby("set")},
        "lexeval_393": lexeval_summary(lx),
    }
    (args.out / "e6_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    sd.to_csv(args.out / "e6_statute_drift_per_answer.csv", index=False)
    sa.to_csv(args.out / "e6_sanhita_per_answer.csv", index=False)
    lx.to_csv(args.out / "e6_lexeval_per_query.csv", index=False)
    for bench in ("statute_drift", "sanhita"):
        for s, block in report[bench].items():
            for reading in ("strict", "lenient"):
                print(bench, s, reading, block["pooled"]["all"][reading]["accuracy"])
    for label, systems in report["lexeval_393"].items():
        for system, block in systems.items():
            for reading in ("strict", "lenient"):
                print("lexeval", label, system, reading, block[reading]["accuracy"])
    print("\nwrote", args.out)


if __name__ == "__main__":
    main()
