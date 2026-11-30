#!/usr/bin/env bash
# AI Denoise a list of photos at one amount, with noise reduction 10/15 (no double noise reduction).
#
# Usage (from Bash, after lc-env.sh; the orchestrator, as a BACKGROUND tool call):
#   bash "$LC_SCRIPTS/denoise-batch.sh" "$SP" 75 501-520 614 [--per 8]
#   cat "$SP/denoise-batch.done"      # ALL DONE n, or STOP: reason
#
# Exit 0 all done, 1 failed, 3 stopped by $SP/stop (delete that file before the next batch).
# Per sub-batch: check the stop flag ($SP/stop) and that GPU rendering is still on if it was on at the
# start (a crash switches it off); save each photo's settings to $SP/pre-denoise/ID.dev; turn denoise on
# and set the amount; verify that nothing else changed; queue and wait with denoise-wait.sh.
# Safe to run again: a finished photo is set to the same values. Log: $SP/denoise-batch.log.
# Check face colour before and after (facelift.py gains on exports): denoise can warm skin.
usage="usage: denoise-batch.sh SP AMOUNT ID|A-B ... [--per 8]"
SP="${1:?$usage}"; AMOUNT="${2:?$usage}"; shift 2
PER=8; ARGS=()
while [ $# -gt 0 ]; do
  case "$1" in --per) PER="${2:?--per needs a number}"; shift 2 ;; *) ARGS+=("$1"); shift ;; esac
done
HERE="$(dirname "${BASH_SOURCE[0]}")"
source "$HERE/lc-env.sh" >/dev/null 2>&1
mkdir -p "$SP/pre-denoise"
DONE="$SP/denoise-batch.done"; LOG="$SP/denoise-batch.log"; rm -f "$DONE"
say() { echo "$(date +%H:%M:%S) $*" >> "$LOG"; }
die() { say "STOP: $*"; echo "STOP: $*" | tee "$DONE" >&2; exit "${RC:-1}"; }
[ -n "${CLI:-}" ] || die "LightCraft CLI not found"
case "$AMOUNT" in ''|*[!0-9]*) die "amount must be a whole number, got '$AMOUNT'" ;; esac
[ ${#ARGS[@]} -gt 0 ] || die "$usage"
case "$PER" in ''|*[!0-9]*|0*) die "--per must be a positive whole number, got '$PER'" ;; esac
read -r -a IDS <<< "$("$LC_PY" -I "$HERE/lcargs.py" ids "${ARGS[@]}" | tr -d '\r')"
[ ${#IDS[@]} -gt 0 ] || die "bad id list: ${ARGS[*]}"
gpu_on() { "$CLI" run --connect app.gpu wait=false 2>/dev/null | grep -q '"enabled":true'; }
GPU=0; gpu_on && GPU=1
say "todo ${#IDS[@]} at $AMOUNT, gpu rendering $GPU"
for ((i = 0; i < ${#IDS[@]}; i += PER)); do
  [ -f "$SP/stop" ] && RC=3 die "stop flag (before ${IDS[i]})"
  if [ "$GPU" = 1 ] && ! gpu_on; then die "GPU rendering switched off (a crash?): check app.gpu, then run again"; fi
  batch=("${IDS[@]:i:PER}"); list=$(IFS=,; echo "${batch[*]}")
  for id in "${batch[@]}"; do
    before="$SP/pre-denoise/$id.dev"
    now="$SP/pre-denoise/$id.now"
    "$CLI" run --connect develop.get id="$id" > "$now" || die "develop.get $id"
    [ -f "$before" ] || cp "$now" "$before"
    if ! grep -q '"denoise_on":[[:space:]]*true' "$now"; then
      "$CLI" run --connect denoise.toggle id="$id" enabled=true > /dev/null || die "denoise.toggle $id"
    fi
    "$CLI" run --connect library.select "ids=[$id]" develop.merge \
      "settings={\"enhance\":{\"denoise\":$AMOUNT},\"detail\":{\"nr_luminance\":10,\"nr_color\":15}}" > /dev/null \
      || die "develop.merge $id"
    why=$("$CLI" run --connect develop.get id="$id" | "$LC_PY" -I "$HERE/lcjson.py" dncheck "$now" "$AMOUNT" 2>&1) \
      || die "$id: $why"
    rm -f "$now"
  done
  "$CLI" run --connect denoise.queue "ids=[$list]" > /dev/null || die "denoise.queue [$list]"
  rm -f "$SP/denoise.done"
  bash "$HERE/denoise-wait.sh" "$SP" --ids "$list" --max 1500
  w=$(cat "$SP/denoise.done" 2>/dev/null)
  say "[$list] $w"
  case "$w" in "done after"*) ;; *) die "wait: $w" ;; esac
done
say "ALL DONE ${#IDS[@]}"
echo "ALL DONE ${#IDS[@]}" | tee "$DONE"
exit 0
