#!/bin/bash
# E9: build Dhara from public sources, check it, try 3 questions, then answer all 285 (plan E9).
#   nohup caffeinate -is bash _arbiter_baseline/run_chain.sh > /dev/null 2>&1 &
set -u
cd "$(dirname "$0")/.." || exit 1
LOG=_arbiter_baseline/run/chain.log
ENVF=${ENVF:-$HOME/Desktop/legal-website/backend/.env}
# Dhara defaults to an OpenAI model name and an unbounded token cap; the plan (E9) fixes both.
export DHARA_LLM_MODEL=${DHARA_LLM_MODEL:-openai/gpt-oss-120b}
export DHARA_MAX_COMPLETION_TOKENS=${DHARA_MAX_COMPLETION_TOKENS:-4096}
Q=_arbiter_baseline/run/sd_now_plain_en.jsonl
OUT=_arbiter_baseline/run/sd_now_plain_en_answers.jsonl
TRIAL=_arbiter_baseline/run/trial_answers.jsonl
log() { echo "$(date '+%Y-%m-%d %H:%M:%S') $*" >> "$LOG"; }
step() { log "start: $1"; shift; "$@" >> _arbiter_baseline/run/build.log 2>&1 || { log "FAILED: $*"; exit 1; }; log "done"; }
log "chain started"
step "judgment PDFs" uv run python _arbiter_baseline/fetch_raw.py pdfs
step "judgments" uv run dhara build-judgments
step "index" uv run dhara index
step "reranker" uv run python -c "from huggingface_hub import snapshot_download; snapshot_download('AravArun/dhara-reranker', revision='6b6dfa413bff575ba0a3f57a2f0566034f5dda25', local_dir='data/processed/models/dhara-reranker')"
step "counts" uv run python -c "
import sqlite3; c=sqlite3.connect('data/processed/dhara.sqlite')
for t in [r[0] for r in c.execute(\"select name from sqlite_master where type='table'\")]: print(t, c.execute(f'select count(*) from {t}').fetchone()[0])"
step "trial (3 questions)" uv run python _arbiter_baseline/run_dhara.py --input "$Q" --output "$TRIAL" --limit 3 --groq-env "$ENVF"
BAD=$(uv run python -c "
import json; rows=[json.loads(l) for l in open('$TRIAL')]
print(sum(1 for r in rows if r.get('error') or r.get('llm_failed')))")
[ "$BAD" = "0" ] || { log "trial had $BAD failed rows; stopping before the full run"; exit 1; }
log "trial clean; full run"
for attempt in 1 2 3 4; do
  uv run python _arbiter_baseline/run_dhara.py --input "$Q" --output "$OUT" --retry-failed --groq-env "$ENVF" >> _arbiter_baseline/run/answers.log 2>&1
  DONE=$(uv run python -c "
import json; rows=[json.loads(l) for l in open('$OUT')]; ok={r['id'] for r in rows if not (r.get('error') or r.get('llm_failed'))}; print(len(ok))")
  log "attempt $attempt: $DONE/285 answered"
  [ "$DONE" -ge 285 ] && break
done
log "chain finished"
