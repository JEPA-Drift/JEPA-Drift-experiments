#!/usr/bin/bash
set -euo pipefail
umask 077
root=/home/m53/JEPA-jepa-explore
cd "$root"
export PATH="$root/.venv/bin:/usr/bin:/bin"
unset PYTHONHOME PYTHONPATH
python="$root/.venv/bin/python"
action=${1:?phase required}
design=${2:?design path required}
shift 2
permission=$("$python" -B -m experiments.jepa_g1_transfer_detect admission "$action" "$design")
memory=$(jq -er '.memory_bytes' <<<"$permission")
wall=$(jq -er '.wall_cap_per_invocation_s' <<<"$permission")
logs="$root/logs/jepa_g1_transfer_detect"
mkdir -p "$logs"
job=$(mktemp -d "$logs/jx-XXXXXXXX")
unit="jepa-jx-suite-${job##*/}.service"
printf '%s %s\n' "$action" "$job"
status=0
/usr/bin/systemd-run --user --wait --collect --unit="$unit" --working-directory="$root" \
    --property=Type=exec --property=KillMode=control-group --property=CPUAccounting=yes --property=MemoryAccounting=yes \
    --property=CPUQuota=100% --property=TasksMax=32 --property="MemoryMax=$memory" \
    --property="RuntimeMaxSec=$((wall - 15))s" --property=TimeoutStopSec=15s \
    --property="StandardOutput=append:$job/worker.log" --property="StandardError=append:$job/worker.log" \
    --setenv="PATH=$PATH" --setenv="JX_UNIT_WALL=$wall" --setenv=PYTHONDONTWRITEBYTECODE=1 \
    "$python" -B -m experiments.jepa_g1_transfer_detect supervise "$action" "$design" --job "$job" "$@" \
    > "$job/systemd.log" 2>&1 || status=$?
if [[ -f $job/active ]]; then
    jq -e 'select(.drained==true and .cpu_usage_us!=null)' "$job/receipt.json" >/dev/null || exit 74
    group=$(jq -er '.cgroup' "$job/receipt.json")
    [[ ! -d $group ]] || grep -qx 'populated 0' "$group/cgroup.events" || exit 74
    (cd "$job" && sha256sum receipt.json systemd.log > CLOSED.sha256)
fi
exit "$status"
