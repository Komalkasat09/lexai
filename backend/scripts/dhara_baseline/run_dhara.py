"""Answers a file of benchmark questions with Dhara's research pipeline and saves the answers.

Each question gets one retrieval and one model answer. The saved row holds both the answer as
Dhara shows it (after its citation checker) and the model's answer before that checker, so the
with- and without-checker results come from the same run and cost the same model calls.

Run from the repo root inside Dhara's environment:
    uv run python _arbiter_baseline/run_dhara.py --input questions.jsonl --output answers.jsonl
Input rows need an id and a question (field names are flags). Re-running skips finished ids.
"""

import argparse
import json
import time
from datetime import date
from pathlib import Path
from typing import Any

import sys

from dhara import agent, generate, llm
from dhara.agent import Pipeline, Trace
from dhara.config import ROOT, settings
from dhara.retrieve import Index

NO_ANSWER = "The model did not return an answer."


def build_pipeline(use_gate: bool, followups: int) -> Pipeline:
    """Build the pipeline the way the live API does (dhara/api.py, pipeline()).

    @param use_gate: whether the reranker's scope check may decline a question before generation.
    @param followups: how many extra searches the model may ask for (2 in the live system).
    @returns: a ready pipeline.
    @throws FileNotFoundError: when the index or the reranker has not been built or downloaded.
    """
    model = settings.processed_dir / "models" / "dhara-reranker"
    if not (model / "config.json").exists():
        raise FileNotFoundError(f"reranker missing at {model}; download AravArun/dhara-reranker there")
    calibration = json.loads((ROOT / "eval" / "results" / "abstention.json").read_text())
    return Pipeline(
        Index(),
        reranker=str(model),
        gate=str(model) if use_gate else None,
        abstain_below=calibration["threshold"] if use_gate else None,
        gate_top=calibration.get("top", 20),
        followups=followups,
    )


def render(short_answer: str, points: list[dict[str, Any]]) -> str:
    """Flatten an answer into plain text for scoring.

    @param short_answer: the one- or two-sentence answer.
    @param points: the cited points, each with kind, text and cites.
    @returns: the short answer followed by one line per point.
    @throws Nothing.
    """
    lines = [short_answer.strip()] if short_answer.strip() else []
    lines += [f"- {p.get('text', '').strip()} {' '.join(f'[{c}]' for c in p.get('cites', []))}" for p in points]
    return "\n".join(lines)


def usage_lines() -> int:
    """Count logged model responses so far (dhara/llm.py writes one line per response).

    @returns: the number of lines in data/processed/llm_usage.jsonl.
    @throws Nothing.
    """
    path = settings.processed_dir / "llm_usage.jsonl"
    return len(path.read_text().splitlines()) if path.exists() else 0


def answer_one(pipeline: Pipeline, question: str, as_of: date) -> dict[str, Any]:
    """Run one question and keep the model's raw answer next to the checked one.

    @param pipeline: the pipeline from build_pipeline.
    @param question: the benchmark question, as given.
    @param as_of: the date the law is applied on (filters statutes in force and judgments decided by then).
    @returns: a result row without the id fields.
    @throws Exception: whatever retrieval raises; model failures come back as a flagged row instead.
    """
    captured: dict[str, Any] = {}
    original = generate.answer

    def capture(*args: Any, **kwargs: Any) -> dict[str, Any]:
        captured["raw"] = original(*args, **kwargs)
        return captured["raw"]

    agent.generate.answer = capture  # agent.py calls generate.answer through the module
    calls_before, started = usage_lines(), time.perf_counter()
    try:
        out = pipeline.run(question, as_of=as_of, trace=Trace())
    finally:
        agent.generate.answer = original
    raw = captured.get("raw")
    verify_event = next((e for e in out.get("trace", []) if e["stage"] == "verify"), {})
    checked = {
        "abstain": bool(out.get("abstain")),
        "short_answer": out.get("short_answer", ""),
        "points": out.get("points", []),
        "authorities": out.get("authorities", []),
        "text": "" if out.get("abstain") else render(out.get("short_answer", ""), out.get("points", [])),
        "dropped": verify_event.get("dropped", []),
    }
    unchecked = (
        {
            "abstain": bool(raw.get("abstain")),
            "short_answer": raw.get("short_answer", ""),
            "points": raw.get("points", []),
            "authorities": raw.get("authorities", []),
            "text": render(raw.get("short_answer", ""), raw.get("points", [])),
        }
        if raw is not None
        else dict(checked)  # declined before generation (scope gate or section lookup): nothing to check
    )
    return {
        "as_of": as_of.isoformat(),
        "route": out.get("route"),
        "declined_before_generation": raw is None,
        "llm_failed": raw is not None and NO_ANSWER in raw.get("caveats", []),
        "with_verifier": checked,
        "without_verifier": unchecked,
        "context": [{"id": c["id"], "unit": c["unit"], "title": c["title"]} for c in out.get("context", [])],
        "llm_responses": usage_lines() - calls_before,
        "seconds": round(time.perf_counter() - started, 1),
        "trace": out.get("trace", []),
    }


def main() -> None:
    """Read questions, answer each in turn, append one JSON line per answer.

    @returns: None.
    @throws FileNotFoundError: when the input file or the built data is missing.
    """
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--id-field", default="id")
    ap.add_argument("--question-field", default="question")
    ap.add_argument("--as-of", default=None, help="YYYY-MM-DD; a row's own 'as_of' field wins; default today")
    ap.add_argument("--no-gate", action="store_true", help="never decline on the scope check")
    ap.add_argument("--followups", type=int, default=2)
    ap.add_argument("--sleep", type=float, default=0.0, help="seconds to wait between questions (rate limits)")
    ap.add_argument("--retry-failed", action="store_true", help="redo rows whose model call failed")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--groq-env", type=Path, required=True, help=".env holding GROQ_API_KEY and GROQ_API_KEY_<n>")
    args = ap.parse_args()

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from rotating_client import RotatingClient, read_keys

    keys = read_keys(args.groq_env)
    rotating = RotatingClient(keys)
    llm.client = lambda: rotating  # json_call looks the client up through the module at call time
    print(f"{len(keys)} Groq keys; temperature 0")

    done: set[str] = set()
    if args.output.exists():
        for line in args.output.read_text().splitlines():
            row = json.loads(line)
            if not (args.retry_failed and (row.get("llm_failed") or row.get("error"))):
                done.add(str(row["id"]))
    rows = [json.loads(x) for x in args.input.read_text().splitlines() if x.strip()]
    todo = [r for r in rows if str(r[args.id_field]) not in done][: args.limit or None]
    print(f"model {settings.dhara_llm_model}; {len(rows)} questions, {len(todo)} to run")
    pipeline = build_pipeline(use_gate=not args.no_gate, followups=args.followups)
    default_as_of = date.fromisoformat(args.as_of) if args.as_of else date.today()

    with args.output.open("a") as out:
        for i, row in enumerate(todo, 1):
            qid, question = str(row[args.id_field]), row[args.question_field]
            as_of = date.fromisoformat(row["as_of"]) if row.get("as_of") else default_as_of
            try:
                result = {"id": qid, "question": question, **answer_one(pipeline, question, as_of)}
            except Exception as e:  # keep going; the row is marked and --retry-failed picks it up
                result = {"id": qid, "question": question, "error": f"{type(e).__name__}: {e}"}
            out.write(json.dumps(result, default=str) + "\n")
            out.flush()
            print(f"[{i}/{len(todo)}] {qid} failed={result.get('llm_failed', 'error' in result)} "
                  f"calls={result.get('llm_responses')} {result.get('seconds')}s")
            if args.sleep:
                time.sleep(args.sleep)


if __name__ == "__main__":
    main()
