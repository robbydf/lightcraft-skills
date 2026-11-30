#!/usr/bin/env bash
# ISO per photo id (catalog.query has none): prints "ID ISO", one per line ("?" when the file has none).
#
# Usage (from Bash, after lc-env.sh):  bash "$LC_SCRIPTS/iso.sh" 501-530 614
HERE="$(dirname "${BASH_SOURCE[0]}")"
source "$HERE/lc-env.sh" >/dev/null 2>&1
[ -n "${CLI:-}" ] || { echo "iso: LightCraft CLI not found" >&2; exit 1; }
[ $# -gt 0 ] || { echo "usage: iso.sh ID|A-B ..." >&2; exit 1; }
read -r -a IDS <<< "$("$LC_PY" -I "$HERE/lcargs.py" ids "$@" | tr -d '\r')"
[ ${#IDS[@]} -gt 0 ] || exit 1
set -o pipefail   # without it the pipe's status is tr's, and a failed call looks fine
rc=0
for id in "${IDS[@]}"; do
  v=$("$CLI" run --connect photo.allMetadata id="$id" | "$LC_PY" -I "$HERE/lcjson.py" iso | tr -d '\r') || { v="error"; rc=1; }
  echo "$id $v"
done
exit $rc
