#!/bin/bash
# Run E5 after E3: LexAI v3, a same-day control and a table-only run on the 90
# transition and punishment queries, then score them. Waits until the E3 chain
# has finished (both use the same Groq keys), and resumes each run through
# daily-quota pauses, so it can be re-run after any interruption.
#
#   nohup caffeinate -is bash backend/scripts/run_e5_chain.sh > /dev/null 2>&1 &
#
# ENVF    .env holding the GROQ_API_KEY* keys (default ~/Desktop/legal-website/backend/.env)
# PY      Python with the backend's dependencies (default the Desktop copy's venv)
set -u
cd "$(dirname "$0")/.." || exit 1
ENVF=${ENVF:-$HOME/Desktop/legal-website/backend/.env}
PY=${PY:-$HOME/Desktop/legal-website/backend/venv/bin/python}
export GROQ_MODEL=openai/gpt-oss-120b GROQ_MAX_TOKENS=4096
LOG=evaluation/e5_chain.log
E3_LOG=evaluation/e3_chain.log
WAIT_S=1800
MAX_ATTEMPTS=16
WANT=90
CATS=("IPC to BNS Transition" "Punishment Queries")

log() { echo "$(date '+%Y-%m-%d %H:%M:%S') $*" >> "$LOG"; }
lines() { [ -f "$1" ] && wc -l < "$1" | tr -d ' ' || echo 0; }

[ -f "$ENVF" ] || { log "missing $ENVF"; exit 1; }
log "E5 chain started; waiting for E3 to finish"
until grep -q "E3 chain finished" "$E3_LOG" 2>/dev/null; do sleep 600; done
log "E3 finished; starting E5"

run_until_done() {  # label table translation output-dir
  local label=$1 table=$2 translation=$3 outdir=$4
  local f="$outdir/lexai_responses.jsonl"
  for attempt in $(seq 1 $MAX_ATTEMPTS); do
    [ "$(lines "$f")" -ge "$WANT" ] && break
    log "$label: $(lines "$f")/$WANT, attempt $attempt"
    LEXAI_TRANSITION_TABLE=$table LEXAI_CITATION_TRANSLATION=$translation \
      "$PY" scripts/rerun_eval.py --systems LexAI --categories "${CATS[@]}" \
      --index legal_research_db_v2 --out "$outdir" --env-file "$ENVF" >> "$outdir.log" 2>&1
    [ "$(lines "$f")" -ge "$WANT" ] && break
    log "$label incomplete; waiting ${WAIT_S}s for quota"
    sleep $WAIT_S
  done
  log "$label: $(lines "$f")/$WANT answers"
}

run_until_done "v3" ncrb 1 evaluation/results_e5_v3
run_until_done "Control" hand 0 evaluation/results_e5_control
run_until_done "Table only" ncrb 0 evaluation/results_e5_table
"$PY" scripts/e5_compare.py > evaluation/results_e5_compare.log 2>&1 && log "E5 scored"
log "E5 chain finished"
