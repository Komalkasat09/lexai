"""Lightweight imports, without llm/__init__.py's network clients."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parents[1] / "backend"
OUT = HERE / "results"
DATA = HERE / "data"
sys.path[:0] = [str(BACKEND / "llm"), str(BACKEND / "evaluation/external")]
import citation_translator as ct
from statute_drift_parser import classify


def save(name, obj):
    OUT.mkdir(exist_ok=True)
    (OUT / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf8")


def load_questions(sd):
    import pandas as pd
    df = pd.read_parquet(sd / "unz/statute_drift_benchmark/questions.parquet")
    assert len(df) == df.qid.nunique() == 4884
    return df.set_index("qid").to_dict("index")
