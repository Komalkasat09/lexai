"""E3: answer external benchmark questions with NoRAG and LexAI and save every answer.

Runs the same systems and settings as the 393-query rerun on questions from
Statute Drift (held-out English current-law templates) or sanhita (current-law,
scenario and dated questions). Uses the same safeguards as rerun_eval.py: API
errors and empty answers are retried, never saved, and a stopped run resumes.
Translation and grading happen offline afterwards (e3_grade.py).

    python scripts/e3_external_run.py --benchmark statute_drift --data <questions.parquet> \
        --out evaluation/results_e3_statute_drift --env-file <.env with GROQ_API_KEY...>
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

import pandas as pd

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from rerun_eval import answer_with_retry, load_done  # noqa: E402

# Statute Drift paper_tables.py HELD_EN: the metric their Table 2 reports.
STATUTE_DRIFT_TEMPLATES = ("now_para_en", "now_plain_en", "post_edge_en")
SANHITA_TASKS = ("current", "scenario", "temporal")


def load_questions(benchmark, data, meta=None):
    """[(question id, question text)] for the benchmark's E3 subset.

    Args:
        benchmark: 'statute_drift' or 'sanhita'.
        data: Statute Drift questions.parquet, or sanhita prompts.jsonl.
        meta: sanhita tasks_meta.json (required for sanhita).

    Returns:
        Questions in file order.

    Raises:
        ValueError: for an unknown benchmark or missing sanhita metadata.
    """
    if benchmark == "statute_drift":
        qs = pd.read_parquet(data)
        qs = qs[(qs.split == "test") & qs.template.isin(STATUTE_DRIFT_TEMPLATES)]
        return list(zip(qs.qid, qs.text))
    if benchmark == "sanhita":
        if meta is None:
            raise ValueError("sanhita needs --meta tasks_meta.json")
        tasks = json.loads(Path(meta).read_text(encoding="utf-8"))
        prompts = [json.loads(l) for l in Path(data).read_text(encoding="utf-8").splitlines() if l.strip()]
        return [(p["id"], p["prompt"]) for p in prompts if tasks[p["id"]]["task"] in SANHITA_TASKS]
    raise ValueError(f"unknown benchmark {benchmark}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--benchmark", choices=["statute_drift", "sanhita"], required=True)
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--meta", type=Path, default=None)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--systems", nargs="+", default=["NoRAG", "LexAI"], choices=["NoRAG", "LexAI"])
    ap.add_argument("--env-file", type=Path, required=True)
    ap.add_argument("--index", default=str(BACKEND / "legal_research_db_v2"))
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args()

    from dotenv import load_dotenv
    load_dotenv(args.env_file, override=False)
    os.environ["LEXAI_CHROMA_PATH"] = str(Path(args.index).resolve())
    os.chdir(BACKEND)

    questions = load_questions(args.benchmark, args.data, args.meta)
    if args.limit:
        questions = questions[:args.limit]
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "run_config.json").write_text(json.dumps({
        "benchmark": args.benchmark, "questions": len(questions), "index": os.environ["LEXAI_CHROMA_PATH"],
        "model": os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"), "max_tokens": os.getenv("GROQ_MAX_TOKENS", "2048"),
        "eval_regime": "forced-answer", "started": time.strftime("%Y-%m-%dT%H:%M:%S%z")}, indent=2), encoding="utf-8")

    calls = {}
    if "LexAI" in args.systems:
        from evaluation.run_evaluation import EvaluationRunner
        runner = EvaluationRunner("evaluation/ground_truth_lexeval_key_393.xlsx", str(args.out),
                                  eval_regime="forced-answer")
        calls["LexAI"] = lambda q: runner.run_lexai([q], eval_mode=True)[0]
    if "NoRAG" in args.systems:
        from evaluation.baselines import BaselineRunner
        baselines = BaselineRunner()
        calls["NoRAG"] = lambda q: baselines.run_no_rag(q, eval_mode=True)

    for system in args.systems:
        path = args.out / f"{system.lower()}_responses.jsonl"
        done = load_done(path)
        todo = [(qid, text) for qid, text in questions if qid not in done]
        print(f"\n{system}: {len(done)} already saved, {len(todo)} to run", flush=True)
        with path.open("a", encoding="utf-8") as fh:
            for n, (qid, text) in enumerate(todo, 1):
                response = answer_with_retry(lambda: calls[system](text), qid, system)
                if response is None:
                    raise SystemExit(f"{system} stopped at {qid}; rerun the same command to resume")
                response.update(query_id=qid, query=text, system=system)
                fh.write(json.dumps(response, ensure_ascii=False, default=str) + "\n")
                fh.flush()
                print(f"  {system} {n}/{len(todo)} {qid}", flush=True)
    print("\nall requested systems complete:", args.out)


if __name__ == "__main__":
    main()
