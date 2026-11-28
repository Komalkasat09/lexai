#!/bin/bash
# E9, second half: answer all 285 questions once the index is built (run_chain.sh stopped after its trial).
#   nohup caffeinate -is bash _arbiter_baseline/run_answers.sh > /dev/null 2>&1 &
set -u
cd "$(dirname "$0")/.." || exit 1
LOG=_arbiter_baseline/run/chain.log
ENVF=${ENVF:-$HOME/Desktop/legal-website/backend/.env}
export DHARA_LLM_MODEL=${DHARA_LLM_MODEL:-openai/gpt-oss-120b}
export DHARA_MAX_COMPLETION_TOKENS=${DHARA_MAX_COMPLETION_TOKENS:-4096}
Q=_arbiter_baseline/run/sd_now_plain_en.jsonl
OUT=_arbiter_baseline/run/sd_now_plain_en_answers.jsonl
log() { echo "$(date '+%Y-%m-%d %H:%M:%S') $*" >> "$LOG"; }
log "answers run started (model $DHARA_LLM_MODEL, cap $DHARA_MAX_COMPLETION_TOKENS)"
for attempt in 1 2 3 4; do
  uv run python _arbiter_baseline/run_dhara.py --input "$Q" --output "$OUT" --retry-failed --groq-env "$ENVF" >> _arbiter_baseline/run/answers.log 2>&1
  DONE=$(uv run python -c "
import json; rows=[json.loads(l) for l in open('$OUT')]; ok={r['id'] for r in rows if not (r.get('error') or r.get('llm_failed'))}; print(len(ok))")
  log "attempt $attempt: $DONE/285 answered"
  [ "$DONE" -ge 285 ] && break
done
log "chain finished"
