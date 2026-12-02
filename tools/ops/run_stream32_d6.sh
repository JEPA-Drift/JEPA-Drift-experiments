#!/usr/bin/bash
set -euo pipefail
umask 077
readonly LOCK=/home/m53/JEPA-Drift-experiments/logs/.jepa_execution.lock
readonly FLOCK=/usr/bin/flock SELF=tools/ops/run_stream32_d6.sh
readonly DIRS='^(/[A-Za-z0-9_][A-Za-z0-9_.-]{0,254}){1,32}$'
readonly REL='^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}(/[A-Za-z0-9][A-Za-z0-9_.-]{0,127}){0,15}[.]json$'
src=${BASH_SOURCE[0]}
[[ $src == /* ]] || src=$PWD/${src#./}
readonly ROOT=${src%/"$SELF"}
[[ $ROOT =~ $DIRS && $ROOT/$SELF == "$src" ]] || exit 2
readonly PY=$ROOT/.venv/bin/python MODULE=$ROOT/tools/ops/stream32_d6_runtime.py
INTENT='' SHA='' LOCKED=0

refuse() {
  printf 'usage: %s run|check-status --intent <checkout-relative or canonical absolute intent.json>\n' "$SELF" >&2
  exit 2
}

intent_path() {
  local rel=${1#"$ROOT"/}
  [[ $rel =~ $REL ]] || return 1
  INTENT=$ROOT/$rel
}

finish() {
  local rc=$?
  set +e
  trap - EXIT
  if (( LOCKED )); then
    "$PY" -B "$MODULE" internal-finish --intent "$INTENT" --intent-sha256 "$SHA" --rc "$rc" 9>&-
    local marker_rc=$?
    exec 9<&-
    if (( marker_rc == 0 )); then
      "$PY" -B "$MODULE" internal-notify --intent "$INTENT" --intent-sha256 "$SHA" --rc "$rc" 9>&-
    fi
  fi
  exit "$rc"
}

worker() {
  SHA=$1
  trap '' HUP INT TERM
  trap finish EXIT
  "$PY" -B "$MODULE" internal-prepare --intent "$INTENT" --intent-sha256 "$SHA" 9>&-
  [[ -f $LOCK && ! -L $LOCK ]] || exit 2
  exec 9<"$LOCK" || exit 2
  "$FLOCK" -n -x 9 || exit 2
  LOCKED=1
  "$PY" -B "$MODULE" internal-run --intent "$INTENT" --intent-sha256 "$SHA" 9>&-
}

case ${1-} in
  run | check-status)
    (( $# == 3 )) && [[ $2 == --intent ]] && intent_path "$3" || refuse
    "$PY" -B "$MODULE" "$1" --intent "$INTENT" 9>&-
    ;;
  internal-worker)
    (( $# == 5 )) && [[ $2 == --intent && $3 == "$ROOT"/* && $4 == --intent-sha256 && $5 =~ ^[0-9a-f]{64}$ ]] \
      && intent_path "$3" && [[ $INTENT == "$3" ]] || refuse
    worker "$5"
    ;;
  *)
    refuse
    ;;
esac
