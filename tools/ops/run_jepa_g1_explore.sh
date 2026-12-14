#!/usr/bin/bash
set -euo pipefail
umask 077

root=/home/m53/JEPA-jepa-explore
pack=/home/m53/jepa_explore_20261214
ready=$pack/handover/C_READY.json
scheduler=$pack/handover/SCHEDULER.json
log=$root/logs/jepa_g1_explore/tranches
lock=/home/m53/JEPA-Drift-experiments/logs/.jepa_execution.lock
budget_config=$root/configs/jepa_g1_explore.json
python=$root/.venv/bin/python
export PATH="$root/.venv/bin:/usr/bin:/bin"

fail() { printf '%s\n' "$2" >&2; exit "$1"; }
hash() { local result; result=$(sha256sum -- "$1"); printf '%s' "${result%% *}"; }

permission() {
    [[ ! -e $pack/STOP && ! -L $pack/STOP && -f $scheduler && ! -L $scheduler ]] &&
        jq -e --arg owner "$owner" --arg lock "$lock" '
            .source_session_uuid == $owner and .lock_realpath == $lock and
            .allow_numeric_start == true and .pca_priority_reserved == false and
            (.permission_version | type == "number") and
            (.max_workers | . == 1 or . == 2) and
            (.cpu_budget_s | type == "number" and . > 0) and
            (.memory_max_gib | type == "number" and . > 0)' "$scheduler" >/dev/null
}

check_paths() {
    [[ $(pwd -P) == "$root" && $(git rev-parse HEAD) == 52fee4cb8eba946ad08ce6df1312ae04e23980ab &&
       $(git branch --show-current) == explore/jepa-g1-20261214 &&
       -z $(git status --porcelain -uno) && ! -e $root/data && ! -L $root/data &&
       ! -e $root/incoming && ! -L $root/incoming && ! -e $root/external && ! -L $root/external ]] ||
        fail 65 'Exploratory worktree identity or data isolation check failed'
    owner=$(jq -er '.session_uuid' "$ready")
    [[ -f $lock && ! -L $lock && $(realpath -e -- "$lock") == "$lock" &&
       $(stat -Lc '%d:%i' "$lock") == "$(jq -r '.lock | "\(.device):\(.inode)"' "$ready")" ]] ||
        fail 65 'Physical lock identity does not match C_READY'
}

check_phase() {
    case "$phase" in
        lock-check) [[ $design == - && $pair == - ]] || fail 64 'lock-check takes no design or pair'; return ;;
        technical-check|technical-recheck|profile|historical|export|audit) [[ $pair == - ]] || fail 64 'Unexpected pair argument' ;;
        train-pair|evaluate) [[ $pair =~ ^[1-6]$ ]] || fail 64 'Registered pair ordinal required' ;;
        *) fail 64 'Unknown numerical phase' ;;
    esac
    [[ $design =~ ^/home/m53/JEPA-jepa-explore/results/jepa_g1_explore/[a-f0-9]{64}$ &&
       $(realpath -e -- "$design") == "$design" && -f $design/protocol.json && -f $design/sources.sha256 ]] ||
        fail 65 'Expected a sealed design directory from describe'
}

limits() {
    cpu_budget=$(jq -er --slurpfile config "$budget_config" '
        ([.cpu_budget_s, $config[0].limits.cpu_seconds] | min) * 1000000 | floor' "$scheduler")
    memory=$(jq -er --slurpfile config "$budget_config" '
        ([.memory_max_gib * 1073741824, $config[0].limits.memory_bytes] | min) | floor' "$scheduler")
    fit_cap=$(jq -er --slurpfile config "$budget_config" '
        ([.fit_cpu_seconds // 300, $config[0].limits.fit_cpu_seconds] | min) | floor' "$scheduler")
    wall_cap=$(jq -er --slurpfile config "$budget_config" '
        ([.wall_seconds // 600, $config[0].limits.wall_seconds] | min) | floor' "$scheduler")
    output_cap=$(jq -er --slurpfile config "$budget_config" '
        ([.output_bytes // 2147483648, $config[0].limits.output_bytes] | min) | floor' "$scheduler")
    (( cpu_budget > 2000000 && memory > 0 && fit_cap > 1 && wall_cap > 15 && output_cap > 0 )) ||
        fail 75 'Insufficient resource ceiling'
}

read_cpu() {
    local key value
    while read -r key value; do
        if [[ $key == usage_usec && $value =~ ^[0-9]+$ ]]; then
            result_cpu=$value
            return 0
        fi
    done < "$cgroup/cpu.stat"
    return 1
}

output_size() {
    local paths=("$root/logs/jepa_g1_explore") path
    for path in "$root/results/jepa_g1_explore" "$root/figures/jepa_g1_explore"; do
        [[ ! -d $path ]] || paths+=("$path")
    done
    du --apparent-size --bytes --total -- "${paths[@]}" | tail -1 | cut -f1
}

spent_total() {
    local attempt receipt count
    spent=0
    shopt -s nullglob
    for attempt in "$log"/jx-*; do
        [[ -e $attempt/active && $attempt != "$job" ]] || continue
        receipt=$attempt/receipt.json
        count=$(jq -er '
            select(.drained == true and .accounting == "CGROUP_V2" and .cpu_usage_us >= 0)
            | .cpu_usage_us' "$receipt") || fail 74 "A prior tranche lacks a drained CPU receipt: $attempt"
        spent=$((spent + count))
    done
}

members_drained() {
    local -a members
    mapfile -t members < "$cgroup/cgroup.procs" && [[ ${members[*]} == "$$" ]]
}

finish() {
    local rc=$? peak=null drained=false observed=null
    local accounting=CPU_COUNTER_LOST
    trap - EXIT
    set +e
    if [[ -n ${child:-} ]]; then
        kill -TERM "$child" 2>/dev/null
        wait "$child" 2>/dev/null
    fi
    if (( rc != 0 )) && [[ $reason == COMPLETE ]]; then reason=SUPERVISOR_FAILED; fi
    if members_drained; then
        drained=true
    else
        rc=74
        reason=DRAIN_UNVERIFIED
    fi
    if [[ -r $cgroup/memory.peak ]]; then read -r peak < "$cgroup/memory.peak"; fi
    if ! [[ $peak =~ ^[0-9]+$ ]]; then
        peak=null
        rc=74
        reason=MEMORY_COUNTER_LOST
    fi
    if [[ $reason != CPU_COUNTER_LOST ]] && read_cpu; then
        accounting=CGROUP_V2
        observed=$result_cpu
    else
        rc=74
        reason=CPU_COUNTER_LOST
    fi
    if [[ $observed != null ]] && (( observed + spent > cpu_budget )); then
        rc=74
        reason=CPU_CEILING_EXCEEDED
    fi
    jq -nc --arg phase "$phase" --arg pair "$pair" --arg design "${design##*/}" --arg unit "$unit" \
        --arg reason "$reason" --arg accounting "$accounting" --arg permission "$JX_SCHEDULER_SHA" \
        --arg candidate "$launcher_sha" --arg cgroup "$cgroup" \
        --argjson exit "$rc" --argjson drained "$drained" --argjson cpu "$observed" \
        --argjson peak "$peak" --argjson spent "$spent" --argjson budget "$cpu_budget" \
        --arg milli "$SECONDS" --slurpfile attempts "$job/fit-attempts.jsonl" '
        {schema:1,$phase,pair:(if $pair=="-" then null else $pair|tonumber end),
         design_id:$design,$unit,$cgroup,$reason,$accounting,exit_code:$exit,$drained,
         cpu_usage_us:$cpu,previous_cpu_usage_us:$spent,cpu_budget_us:$budget,memory_peak_bytes:$peak,
         wall_seconds:($milli|tonumber),scheduler_sha256:$permission,launcher_sha256:$candidate,fit_attempts:$attempts}' \
        > "$job/receipt.json.tmp" && mv -T -- "$job/receipt.json.tmp" "$job/receipt.json" || rc=74
    exit "$rc"
}

run_child() {
    local label=$1 prereq_status rc=0 child_cpu_start child_cpu_end now_used observed_output mark stop_at
    shift
    reason=COMPLETE
    permission && [[ $(hash "$scheduler") == "$JX_SCHEDULER_SHA" ]] ||
        { reason=PERMISSION_REVOKED; return 75; }
    if ! read_cpu; then reason=CPU_COUNTER_LOST; return 74; fi
    child_cpu_start=$result_cpu
    (( spent + child_cpu_start + 2000000 < cpu_budget )) || { reason=PARTIAL_BUDGET; return 75; }
    observed_output=$(output_size) || { reason=STORAGE_COUNTER_LOST; return 74; }
    (( observed_output + 52428800 < output_cap )) || { reason=PARTIAL_BUDGET_STORAGE; return 75; }
    "$@" &
    child=$!
    stop_at=-1
    mark=-1
    while kill -0 "$child" 2>/dev/null; do
        if ! read_cpu; then
            reason=CPU_COUNTER_LOST
            kill -TERM "$child" 2>/dev/null || true
            break
        fi
        now_used=$((spent + result_cpu))
        if (( stop_at < 0 )); then
            if (( now_used + 2000000 >= cpu_budget || SECONDS >= wall_cap - 18 )); then
                reason=PARTIAL_BUDGET
            elif (( interrupted )); then
                reason=INTERRUPTED
            elif (( SECONDS != mark )); then
                mark=$SECONDS
                prereq_status=0
                permission && [[ $(hash "$scheduler") == "$JX_SCHEDULER_SHA" ]] || prereq_status=1
                observed_output=$(output_size) || prereq_status=2
                case "$prereq_status" in
                    1) reason=PERMISSION_REVOKED_OR_STOP ;;
                    2) reason=STORAGE_COUNTER_LOST ;;
                    0) if (( observed_output + 52428800 >= output_cap )); then reason=PARTIAL_BUDGET_STORAGE; fi ;;
                esac
            fi
            if [[ $reason != COMPLETE ]]; then
                stop_at=$SECONDS
                kill -TERM "$child" 2>/dev/null || true
            fi
        elif (( now_used + 250000 >= cpu_budget || SECONDS >= stop_at + 3 )); then
            kill -KILL "$child" 2>/dev/null || true
        fi
        sleep .15
    done
    if [[ $reason == CPU_COUNTER_LOST ]]; then
        kill -KILL "$child" 2>/dev/null || true
    fi
    wait "$child" || rc=$?
    child=
    child_cpu_end=null
    if read_cpu; then child_cpu_end=$((result_cpu - child_cpu_start)); else reason=CPU_COUNTER_LOST; fi
    jq -nc --arg operation "$label" --argjson rc "$rc" --argjson cpu "$child_cpu_end" \
        '{$operation,exit_code:$rc,cgroup_cpu_interval_us:$cpu}' >> "$job/fit-attempts.jsonl" ||
        { reason=RECEIPT_WRITE_FAILED; return 74; }
    case "$reason" in
        CPU_COUNTER_LOST|STORAGE_COUNTER_LOST) return 74 ;;
        COMPLETE)
            if (( rc == 75 )); then reason=FIT_OR_PHASE_INCOMPLETE
            elif (( rc != 0 )); then reason=CHILD_FAILED; fi
            return "$rc" ;;
        *) return 75 ;;
    esac
}

worker() {
    local cg_id
    interrupted=0 child= reason=COMPLETE
    read -r cg_id < /proc/self/cgroup
    [[ $cg_id == 0::*/"$unit" && $unit == jepa-jx-*.service ]] || fail 65 'Expected the scoped cgroup'
    cgroup=/sys/fs/cgroup${cg_id#0::}
    [[ -r $cgroup/cpu.stat && -r $cgroup/memory.peak && -r $cgroup/cgroup.procs ]] ||
        fail 74 'The scoped cgroup counters are unavailable'
    check_paths
    permission || fail 75 'C has deferred numeric starts or STOP is present'
    JX_SCHEDULER_SHA=$(hash "$scheduler")
    export JX_SCHEDULER_SHA
    exec 9<"$lock"
    [[ $(stat -Lc '%d:%i' /proc/self/fd/9) == "$(jq -r '.lock | "\(.device):\(.inode)"' "$ready")" ]] ||
        fail 65 'Physical lock descriptor changed'
    flock -n -x -E 75 9 || fail 75 'Physical lock occupied'
    SECONDS=0
    permission && [[ $(hash "$scheduler") == "$JX_SCHEDULER_SHA" ]] || fail 75 'Permission changed under the lock'
    limits
    (( memory == unit_memory && wall_cap == unit_wall )) || fail 75 'Resource ceilings changed before acquisition'
    spent_total
    launcher_sha=$(hash "$root/tools/ops/run_jepa_g1_explore.sh")
    : > "$job/fit-attempts.jsonl"
    printf '%s\n' "$unit" > "$job/active"
    trap finish EXIT
    trap 'interrupted=1' TERM INT
    export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_CBWR=COMPATIBLE
    export PYTHONHASHSEED=42 PYTHONDONTWRITEBYTECODE=1 MPLBACKEND=Agg
    export MPLCONFIGDIR="$job/matplotlib"
    unset PYTHONPATH PYTHONHOME
    if [[ $phase == lock-check ]]; then
        if (exec 9<&-; exec 8<"$lock"; flock -n -x 8); then
            reason=LOCK_CONTENTION_FAILED
            return 74
        fi
        run_child drain-fixture /usr/bin/sleep .05
        return
    fi
    sha256sum --status -c "$design/sources.sha256" || { reason=SOURCE_HASH_MISMATCH; return 65; }
    [[ -n $(find "$log" -name receipt.json -exec jq -r --arg sha "$launcher_sha" '
        select(.phase == "lock-check" and .exit_code == 0 and .drained == true and .launcher_sha256 == $sha) | .unit' {} +) ]] ||
        { reason=LOCK_CHECK_REQUIRED; return 65; }
    local -a cmd=(/usr/bin/prlimit --fsize=52428799:52428799)
    if [[ $phase == technical-recheck ]]; then
        run_child "$phase" "${cmd[@]}" -- /usr/bin/env JX_REUSE_BASELINE_FIXTURE=1 \
            "$python" -B -m experiments.jepa_g1_explore technical-check --design "$design"
    elif [[ $phase == train-pair ]]; then
        for variant in XG1_C004 XG1_C040; do
            run_child "$variant" "${cmd[@]}" --cpu="$((fit_cap - 1)):$fit_cap" -- \
                "$python" -B -m experiments.jepa_g1_explore "$phase" --design "$design" --pair "$pair" --variant "$variant"
        done
    elif [[ $phase == audit ]]; then
        local audit_script="$root/tools/ops/audit_jepa_g1_explore.py"
        [[ -f $audit_script && ! -L $audit_script &&
           $(hash "$audit_script") == "$(<"$design/audit_source.sha256")" ]] ||
            { reason=AUDIT_HASH_MISMATCH; return 65; }
        run_child "$phase" "${cmd[@]}" -- "$python" -B -m tools.ops.audit_jepa_g1_explore --design "$design"
    else
        if [[ $pair != - ]]; then set -- --pair "$pair"; else set --; fi
        run_child "$phase" "${cmd[@]}" -- "$python" -B -m experiments.jepa_g1_explore "$phase" --design "$design" "$@"
    fi
}

if [[ ${1:-} == --worker ]]; then
    [[ $# == 8 ]] || fail 64 'Worker arguments differ'
    phase=$2 design=$3 pair=$4 job=$5 unit=$6 unit_memory=$7 unit_wall=$8
    worker
else
    [[ $# -ge 1 && $# -le 3 ]] || fail 64 'Usage: run_jepa_g1_explore.sh PHASE [DESIGN [PAIR]]'
    phase=$1 design=${2:--} pair=${3:--}
    check_paths
    check_phase
    permission || fail 75 'C has deferred numeric starts or STOP is present'
    limits
    job=
    spent_total
    (( spent + 2000000 < cpu_budget )) || fail 75 'The CPU budget is exhausted'
    if [[ $phase != lock-check ]]; then
        sha256sum --status -c "$design/sources.sha256" || fail 65 'Candidate hashes changed before dispatch'
    fi
    mkdir -p "$log"
    job=$(mktemp -d "$log/jx-XXXXXXXX")
    unit="jepa-${job##*/}.service"
    printf '%s %s\n' "$phase" "$job"
    rc=0
    /usr/bin/systemd-run --user --wait --collect --unit="$unit" --working-directory="$root" \
        --property=Type=exec --property=KillMode=control-group --property=CPUAccounting=yes --property=MemoryAccounting=yes \
        --property=CPUQuota=100% --property=TasksMax=32 --property="MemoryMax=$memory" \
        --property="RuntimeMaxSec=$((wall_cap - 15))s" --property=TimeoutStopSec=15s \
        --property="StandardOutput=append:$job/worker.log" --property="StandardError=append:$job/worker.log" \
        /usr/bin/bash "$root/tools/ops/run_jepa_g1_explore.sh" --worker "$phase" "$design" "$pair" "$job" "$unit" "$memory" "$wall_cap" \
        > "$job/systemd.log" 2>&1 || rc=$?
    [[ ! -e $job/active || -s $job/receipt.json ]] || fail 74 "Missing closing CPU receipt, execution halted: $job"
    if [[ -s $job/receipt.json ]]; then
        jq -e '.drained and (.accounting == "CGROUP_V2")' "$job/receipt.json" >/dev/null ||
            fail 74 "Accounting or drainage incident: $job"
        path=$(jq -er '.cgroup | select(startswith("/sys/fs/cgroup/") and endswith(".service"))' "$job/receipt.json")
        if [[ -d $path ]]; then
            grep -qx 'populated 0' "$path/cgroup.events" ||
                fail 74 "The closed cgroup remained populated: $job"
        fi
        jq -nc --arg receipt_sha256 "$(hash "$job/receipt.json")" --arg systemd_log_sha256 "$(hash "$job/systemd.log")" \
            '{state:"CLOSED_DRAINED",$receipt_sha256,$systemd_log_sha256}' > "$job/closed.json"
    fi
    exit "$rc"
fi
