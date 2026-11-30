#!/usr/bin/env bash
# SAM 3 masks for several photos in one call (Path A of the face-lift skill).
#
# Usage (from Bash, after lc-env.sh; run it as a BACKGROUND tool call):
#   bash "$LC_SCRIPTS/seg-batch.sh" "$SP" Subject "$SP/jobs.txt" [--add] [--max 420]
#   timeout 170 bash -c 'until [ -f "$0/seg-batch.done" ]; do sleep 5; done' "$SP"; cat "$SP/seg-batch.done"
#
# jobs.txt has one photo per line: ID|part|part. A part is a text prompt, or clicked points:
#   501|girl in red skirt|boy in yellow shirt
#   502|points=[[0.41,0.52],[0.42,0.60]];exclude=[[0.1,0.1]]
# Runs seg-chain.sh for each photo and appends its result and total time to "$SP/seg-batch.log"
# (the "prepare:" part shows where the time goes). `touch "$SP/stop"` stops after the current photo.
# A failed photo is logged and the batch goes on. After a timeout the prompt may still be pending, so
# the batch first waits until SAM is idle (up to SEG_BATCH_IDLE_MAX s, default 600) and stops if it
# isn't: switching photos then would lose the mask or put it on the wrong photo. Check a failed photo
# for a stray mask. Writes "$SP/seg-batch.done". Exit 0 finished, 1 bad input, 3 stopped by the stop
# flag (delete it before the next batch), 4 stopped because SAM stayed busy.
# Run no other LightCraft command while it runs.
usage="usage: seg-batch.sh SP NAME JOBS.txt [--add] [--max 420]"
SP="${1:?$usage}"; NAME="${2:?$usage}"; JOBS="${3:?$usage}"; shift 3
MAX=420; ADD=()
while [ $# -gt 0 ]; do
  case "$1" in
    --add) ADD=(--add); shift ;;
    --max) MAX="${2:?--max needs seconds}"; shift 2 ;;
    *) echo "$usage" >&2; exit 1 ;;
  esac
done
HERE="$(dirname "${BASH_SOURCE[0]}")"
DONE="$SP/seg-batch.done"; LOG="$SP/seg-batch.log"; rm -f "$DONE"
[ -f "$JOBS" ] || { echo "FAILED no jobs file $JOBS" | tee "$DONE" >&2; exit 1; }
lines=()   # read in a loop: macOS ships bash 3.2, which has no mapfile
while IFS= read -r line || [ -n "$line" ]; do line=${line%$'\r'}; lines+=("$line"); done < "$JOBS"
ok=0; bad=0; failed=""
idle() {  # wait until SAM has nothing running or being analyzed
  local t0 s; t0=$(date +%s)
  source "$HERE/lc-env.sh" >/dev/null 2>&1
  while :; do
    s=$("$CLI" run --connect segment.model.status 2>/dev/null)
    case "$s" in *'"analyzing":false'*) case "$s" in *'"busy":false'*) return 0 ;; esac ;; esac
    [ $(( $(date +%s) - t0 )) -ge "${SEG_BATCH_IDLE_MAX:-600}" ] && return 1
    sleep 2
  done
}
for line in "${lines[@]}"; do
  [ -n "$line" ] || continue
  IFS='|' read -r -a f <<< "$line"
  id="${f[0]}"; parts=()
  for p in "${f[@]:1}"; do
    case "$p" in
      points=*";exclude="*) parts+=("${p%%;exclude=*}" "exclude=${p#*;exclude=}") ;;
      ?*) parts+=("$p") ;;
    esac
  done
  if [ -f "$SP/stop" ]; then
    echo "stopped (stop flag) before $id: $ok ok, $bad failed$failed" | tee "$DONE"; exit 3
  fi
  t0=$(date +%s); rm -f "$SP/seg-$id.done"
  case "$id" in ''|*[!0-9]*) parts=() ;; esac
  if [ ${#parts[@]} -eq 0 ]; then
    bad=$((bad + 1)); failed="$failed ${id:-?}"; echo "$id FAILED bad line: $line" >> "$LOG"; continue
  fi
  bash "$HERE/seg-chain.sh" "$SP" "$id" "$NAME" "${parts[@]}" "${ADD[@]}" --max "$MAX" > /dev/null 2>&1
  rc=$?
  if [ $rc -eq 0 ]; then ok=$((ok + 1)); else bad=$((bad + 1)); failed="$failed $id"; fi
  echo "$id $(cat "$SP/seg-$id.done" 2>/dev/null || echo 'FAILED (no result)') total $(( $(date +%s) - t0 ))s" >> "$LOG"
  if [ $rc -eq 2 ] && ! idle; then
    echo "stopped: SAM still busy after $id timed out: $ok ok, $bad failed$failed" | tee "$DONE"; exit 4
  fi
done
echo "done: $ok ok, $bad failed$failed" | tee "$DONE"
exit 0
