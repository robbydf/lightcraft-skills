#!/usr/bin/env bash
# Export photos with their masks switched off (amount 0), then put every amount back.
#
# Usage (from Bash, after lc-env.sh; run it as a BACKGROUND tool call, so a tool timeout can't kill it):
#   bash "$LC_SCRIPTS/mask-off.sh" "$SP/nm" 501 502 503 [--name Subject] [--edge 2000]   # -> $SP/nm/501-nm.jpg
#   bash "$LC_SCRIPTS/mask-off.sh" --restore "$SP/nm" [ID ...]                           # after a killed run
#
# --name switches off only the masks called NAME (default: every mask). One photo at a time: write the
# amounts to DIR/ID.amounts, set 0, export, restore, read develop.get again to compare, delete the file.
# A trap restores if the export fails or the script is stopped. A killed process runs no trap: the
# .amounts files left in DIR say what to put back (--restore, or the next run on that photo does it).
# A photo without such a mask is skipped. Stops at the first photo it can't read, export or restore.
# Exit 0 done, 1 failed, 3 stopped by DIR/stop or the stop file beside DIR ($SP/stop).
usage="usage: mask-off.sh DIR ID [ID ...] [--name NAME] [--edge 2000] | mask-off.sh --restore DIR [ID ...]"
RESTORE=0
if [ "${1:-}" = "--restore" ]; then RESTORE=1; shift; fi
DIR="${1:?$usage}"; shift
EDGE=2000; NAME=""; ARGS=()
while [ $# -gt 0 ]; do
  case "$1" in
    --edge) EDGE="${2:?--edge needs pixels}"; shift 2 ;;
    --name) NAME="${2:?--name needs a mask name}"; shift 2 ;;
    *) ARGS+=("$1"); shift ;;
  esac
done
HERE="$(dirname "${BASH_SOURCE[0]}")"
source "$HERE/lc-env.sh" >/dev/null 2>&1
set -o pipefail   # without it a failed develop.get looks like "no masks"
[ -n "${CLI:-}" ] || { echo "mask-off: LightCraft CLI not found" >&2; exit 1; }
IDS=()
if [ ${#ARGS[@]} -gt 0 ]; then
  read -r -a IDS <<< "$("$LC_PY" -I "$HERE/lcargs.py" ids "${ARGS[@]}" | tr -d '\r')"
  [ ${#IDS[@]} -gt 0 ] || exit 1
elif [ "$RESTORE" = 1 ]; then
  for f in "$DIR"/*.amounts; do [ -f "$f" ] && IDS+=("$(basename "$f" .amounts)"); done
else
  echo "$usage" >&2; exit 1
fi
mkdir -p "$DIR"
# "1:100 2:80" for the masks to switch off
amounts() {
  "$CLI" run --connect develop.get id="$1" | "$LC_PY" -I "$HERE/lcjson.py" amounts ${NAME:+"$NAME"} | tr -d '\r'
}
set_amount() { "$CLI" run --connect library.select ids="[$1]" mask.adjust id="$2" "values={\"amount\":$3}" > /dev/null; }
restore() {  # restore ID: put back what DIR/ID.amounts records, check it, remove the record
  local file="$DIR/$1.amounts" saved m now
  [ -f "$file" ] || return 0
  saved=$(tr -d '\r\n' < "$file")
  for m in $saved; do set_amount "$1" "${m%%:*}" "${m#*:}"; done
  now=$(NAME=""; amounts "$1") || now="?"
  for m in $saved; do
    case " $now " in
      *" $m "*) ;;
      *) echo "mask-off: NOT RESTORED on $1: amounts are '$now', were '$saved' (kept $file)" >&2; return 1 ;;
    esac
  done
  rm -f "$file"
}
if [ "$RESTORE" = 1 ]; then
  rc=0
  for id in "${IDS[@]}"; do restore "$id" || rc=1; done
  echo "mask-off: restore of ${#IDS[@]} photos $([ $rc = 0 ] && echo done || echo FAILED)"
  exit $rc
fi
CUR=""
trap '[ -z "$CUR" ] || restore "$CUR"' EXIT
trap 'exit 130' INT TERM
done_n=0
for id in "${IDS[@]}"; do
  if [ -f "$DIR/stop" ] || [ -f "$(dirname "$DIR")/stop" ]; then
    echo "mask-off: stop flag, stopped before $id"; exit 3
  fi
  restore "$id" || exit 1   # a record left by a killed run
  saved=$(amounts "$id") || { echo "mask-off: can't read the masks of $id" >&2; exit 1; }
  if [ -z "$saved" ]; then echo "mask-off: $id has no mask${NAME:+ called $NAME}, skipped" >&2; continue; fi
  for m in $saved; do
    [ "${m#*:}" = 100 ] || echo "mask-off: $id mask ${m%%:*} was already at amount ${m#*:} (left that way)" >&2
  done
  echo "$saved" > "$DIR/$id.amounts"
  CUR="$id"
  for m in $saved; do set_amount "$id" "${m%%:*}" 0 || exit 1; done
  bash "$HERE/export-ids.sh" "$DIR" nm "$EDGE" "$id" || exit 1
  restore "$id" || exit 1
  CUR=""; done_n=$((done_n + 1))
done
echo "mask-off: $done_n done, amounts restored"
