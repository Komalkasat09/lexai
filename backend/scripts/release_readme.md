# Rewrite, Don't Flag: code and data (anonymous release for review)

This folder reproduces every offline number in the paper from stored model answers, with no API calls.

- `backend/llm/citation_translator.py`: the citation resolver (detection, table lookup, in-place rewrite, date rule, Hindi).
- `backend/transition/ncrb_correspondence.json`: the correspondence table (1,274 old-code sections), from the official NCRB tables as distributed in the Dhara dataset (CC-BY-4.0).
- `backend/evaluation/external/`: our copies of the Statute Drift parser and the sanhita classifier. Each experiment first checks that the copy reproduces the benchmark's published grades on untranslated answers, and stops if it does not.
- `backend/evaluation/results_*/`: our stored gpt-oss-120b answers (NoRAG, SimpleRAG, HybridRAG) and the settings each run used.
- `backend/evaluation/ground_truth_lexeval_key_393.xlsx`: our benchmark (393 questions) and its answer key.
- `expected/`: the reports behind the paper's tables, to compare a re-run against.

## Setup

Python 3.13.

```
python -m venv venv && . venv/bin/activate
pip install -r requirements.txt
cd backend
python -m pytest tests -q          # 64 tests
```

## External benchmarks (not redistributed)

Download them from their authors and arrange them as below; the paths are passed on the command line.

- **Statute Drift**, Zenodo record 23333395, v1.0.0. Make a folder `SD` with:
  - `SD/unz/statute_drift_benchmark/` (unzip `statute_drift_benchmark.zip` into `SD/unz/`);
  - `SD/outputs/results/` (unzip the model-outputs archive into `SD/outputs/`);
  - `SD/code/statute_drift_code/` (unzip the code archive into `SD/code/`).
- **sanhita**, GitHub, commit `a1439e8faea033b3f45e1e6363f237ce9763cf50`. `SA` below is the repository's `bench/` folder.

## Reproducing the paper

Run from `backend/` after `mkdir -p out`. Each command writes a report; compare it with the file of the same name in `../expected/`.

| Paper | Command | Report |
|---|---|---|
| §5.1, Table 1 | `python scripts/e1_translation_offline.py --run evaluation/results_rerun_full --out out/e1_translation_report.json` | `e1_translation_report.json` |
| §5.2, Statute Drift | `python scripts/e2b_statute_drift_translation.py --sd SD --out out/e2b` | `e2b_report.json` |
| §5.2, sanhita | `python scripts/e3_grade.py e2d --sanhita SA --out out/e2d` | `e2d_report.json` |
| §5.3, Table 2 | `python scripts/e2c_repairs_plus_translation.py --sd SD --out out/e2c` | `e2c_report.json` |
| §5.4, Table 3 | `python scripts/e6_rewrite_vs_flag.py --sd SD --sanhita SA --out out/e6 --e1-ref ../expected/e1_translation_report.json --e2b-ref ../expected/e2b_report.json --e2d-ref ../expected/e2d_report.json` | `e6_report.json` |
| §5.5, Table 4 | `python scripts/e3_grade.py e3 --benchmark statute_drift --run evaluation/results_e3_statute_drift --data SD/unz/statute_drift_benchmark/questions.parquet` | `e3_report.json` in the run folder; compare with `e3_statute_drift_report.json` |
| §5.5, Table 4 | `python scripts/e3_grade.py e3 --benchmark sanhita --run evaluation/results_e3_sanhita --meta SA/tasks_meta.json` | compare with `e3_sanhita_report.json` |
| §5.6 | `python scripts/e5_compare.py` | `evaluation/results_e5_report.json`; compare with `e5_report.json` |

All eight reports were reproduced byte-for-byte from this folder before release.

## Not included

- **Live generation.** Producing new answers needs the full retrieval pipeline, its vector index of the new codes and a Groq API key; the stored answers here are the ones the paper scores. `run_config.json` in each answer folder records the model, token limit, prompt regime and pipeline settings.
- `backend/retrieval/smart_retriever.py` here holds only the two hand-written section maps the scorer reads, copied word for word from the pipeline.
- The lawyer review sheets (`scripts/build_lawyer_review.py` draws the sample; `scripts/e7_analyse.py` scores the filled sheets).
