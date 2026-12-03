#!/usr/bin/bash

worker_with_lock() {
    local lock_path=$1 status=0
    shift
    exec 9>>"$lock_path" || return
    /usr/bin/flock -n -E 75 9 || status=$?
    if (( status == 0 )); then
        "$@" 9>&- || status=$?
    fi
    exec 9>&-
    return "$status"
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
    set -euo pipefail
    root=$(cd -- "$(dirname -- "$0")/../.." && pwd -P)
    python="$root/.venv/bin/python"
    supervisor="$root/logs/stream-32-t7-p1-p4/t7-p1-p4-supervisor.py"
    lock="/__REDACTED_REPO_ROOT__/logs/.jepa_execution.lock"
    export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42 MPLBACKEND=Agg

    status=0
    worker_with_lock "$lock" "$python" -B "$supervisor" held "$@" || status=$?
    if (( status != 75 )); then
        exec 9>&-
        "$python" -B "$supervisor" notify "${3:-}" "${2:-}" "$status" || true
    fi
    exit "$status"
fi
