#!/bin/bash
# Run E3 end to end: NoRAG on both external benchmarks (in parallel), then LexAI
# on each, then grading. Every step resumes until complete, waiting out Groq
# daily-quota pauses, so the script can be re-run after any interruption.
#
#   caffeinate -is bash backend/scripts/run_e3_chain.sh
#
# EXT     folder with statute_drift/statute_drift_benchmark/ and sanhita/ (default ~/legal-website/external_data)
# ENVF    .env holding the GROQ_API_KEY* keys (default ~/Desktop/legal-website/backend/.env)
# PY      Python with the backend's dependencies (default the Desktop copy's venv)
set -u
cd "$(dirname "$0")/.." || exit 1
EXT=${EXT:-$HOME/legal-website/external_data}
ENVF=${ENVF:-$HOME/Desktop/legal-website/backend/.env}
PY=${PY:-$HOME/Desktop/legal-website/backend/venv/bin/python}
export GROQ_MODEL=openai/gpt-oss-120b GROQ_MAX_TOKENS=4096
# E3 was planned with LexAI as in the 393-query rerun: the hand-written transition
# map and no built-in translation (translation is applied offline when grading).
export LEXAI_TRANSITION_TABLE=hand LEXAI_CITATION_TRANSLATION=0
SD_DATA="$EXT/statute_drift/statute_drift_benchmark/questions.parquet"
SD_ARGS=(--benchmark statute_drift --data "$SD_DATA" --out evaluation/results_e3_statute_drift)
SA_ARGS=(--benchmark sanhita --data "$EXT/sanhita/prompts.jsonl" --meta "$EXT/sanhita/tasks_meta.json" --out evaluation/results_e3_sanhita)
LOG=evaluation/e3_chain.log
WAIT_S=1800
MAX_ATTEMPTS=16

log() { echo "$(date '+%Y-%m-%d %H:%M:%S') $*" >> "$LOG"; }
lines() { [ -f "$1" ] && wc -l < "$1" | tr -d ' ' || echo 0; }

for f in "$SD_DATA" "$EXT/sanhita/prompts.jsonl" "$EXT/sanhita/tasks_meta.json" "$ENVF"; do
  [ -f "$f" ] || { log "missing $f"; echo "missing $f" >&2; exit 1; }
done

run_until_done() {  # label system expected-count output-dir benchmark-args...
  local label=$1 system=$2 want=$3 outdir=$4; shift 4
  local f="$outdir/$(echo "$system" | tr 'A-Z' 'a-z')_responses.jsonl"
  for attempt in $(seq 1 $MAX_ATTEMPTS); do
    [ "$(lines "$f")" -ge "$want" ] && break
    log "$label: $(lines "$f")/$want, attempt $attempt"
    "$PY" scripts/e3_external_run.py "$@" --systems "$system" --env-file "$ENVF" >> "$outdir.$system.log" 2>&1
    [ "$(lines "$f")" -ge "$want" ] && break
    log "$label incomplete; waiting ${WAIT_S}s for quota"
    sleep $WAIT_S
  done
  log "$label: $(lines "$f")/$want answers"
}

mkdir -p evaluation/results_e3_statute_drift evaluation/results_e3_sanhita
log "E3 chain started"
run_until_done "NoRAG statute_drift" NoRAG 855 evaluation/results_e3_statute_drift "${SD_ARGS[@]}" &
run_until_done "NoRAG sanhita" NoRAG 440 evaluation/results_e3_sanhita "${SA_ARGS[@]}" &
wait
run_until_done "LexAI statute_drift" LexAI 855 evaluation/results_e3_statute_drift "${SD_ARGS[@]}"
run_until_done "LexAI sanhita" LexAI 440 evaluation/results_e3_sanhita "${SA_ARGS[@]}"
"$PY" scripts/e3_grade.py e3 --benchmark statute_drift --run evaluation/results_e3_statute_drift \
  --data "$SD_DATA" > evaluation/results_e3_statute_drift/grade.log 2>&1 && log "statute_drift graded"
"$PY" scripts/e3_grade.py e3 --benchmark sanhita --run evaluation/results_e3_sanhita \
  --meta "$EXT/sanhita/tasks_meta.json" > evaluation/results_e3_sanhita/grade.log 2>&1 && log "sanhita graded"
log "E3 chain finished"
