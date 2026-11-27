# Dhara baseline (plan E9)

Files used to rebuild and run Dhara (github.com/Arav-Arun/Dhara, MIT, commit c99ba43) as a second retrieval baseline. They are copied into a clone of Dhara at `external_data/dhara_baseline/_arbiter_baseline/` (that folder is git-ignored because the rebuilt data is about 10 GB).

- `llm-token-cap.patch`: caps Dhara's model-call budget at 4,096 output tokens (its retries otherwise double up to 20,000).
- `fetch_raw.py`: downloads the public sources Dhara's build expects (NCRB tables, India Code PDFs, the 9,686 Supreme Court judgments listed in Dhara's published dataset).
- `rotating_client.py`: rotates Groq keys on rate limits and sets temperature 0; replaces Dhara's single-key client.
- `run_dhara.py`: answers a JSONL of questions, saving each answer before and after Dhara's verifier from one run.
- `run_chain.sh`: build, count check, 3-question trial, then the full run.

```
git clone https://github.com/Arav-Arun/Dhara.git external_data/dhara_baseline
cd external_data/dhara_baseline && git checkout c99ba432fdbc3fe93de400c2b1f8abb7fab062fa
mkdir _arbiter_baseline && cp ../../backend/scripts/dhara_baseline/* _arbiter_baseline/
git apply _arbiter_baseline/llm-token-cap.patch && uv sync
uv run python _arbiter_baseline/fetch_raw.py sources
uv run dhara build-statutes && uv run python -c "from dhara.mapping import build; build()"
nohup caffeinate -is bash _arbiter_baseline/run_chain.sh > /dev/null 2>&1 &
```
