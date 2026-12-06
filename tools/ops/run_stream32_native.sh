#!/usr/bin/bash

acquire_execution_lock() {
    local lock=$1
    [[ -f $lock && ! -L $lock && -O $lock ]] || return 78
    exec 9<"$lock" || return 78
    flock -n -x -E 75 9
}

check_budget() {
    local ledger=$1 line=$2 charge_cpu=$3 charge_wall=$4 cpu wall
    case "$line" in
        LA) cpu=900; wall=1200 ;;
        LB1|LB2) cpu=1800; wall=2400 ;;
        P0) cpu=1200; wall=2400 ;;
        S15|S10) cpu=7200; wall=8400 ;;
        R22) cpu=7200; wall=9000 ;;
        R22-a) cpu=150; wall=300 ;;
        *) return 78 ;;
    esac
    [[ -f $ledger && ! -L $ledger && $charge_cpu =~ ^[0-9]{1,6}$ && $charge_wall =~ ^[0-9]{1,6}$ ]] || return 78
    jq -es --arg line "$line" --arg cpu_charge "$charge_cpu" --arg wall_charge "$charge_wall" \
        --argjson cpu "$cpu" --argjson wall "$wall" '
        def seconds: type == "number" and . >= 0 and . == floor;
        map(select(.line == $line)) as $rows |
        ($rows | all((.session | type == "string" and length > 0) and (.cpu_s | seconds) and (.wall_s | seconds))) and
        ($rows | group_by(.session) | all(map(.event) == ["ADMITTED", "TERMINAL"])) and
        ($rows | map(select(.event == "ADMITTED"))) as $jobs |
        (($jobs | map(.cpu_s) | add // 0) + ($cpu_charge | tonumber) <= $cpu) and
        (($jobs | map(.wall_s) | add // 0) + ($wall_charge | tonumber) <= $wall)
    ' "$ledger" 9>&- >/dev/null || return 78
}

run_limited() {
    local wall=$1 drain=$2 cpu=$3 file_bytes=$4
    local python=${BASH_SOURCE[0]%/*}/../../.venv/bin/python
    shift 4
    "$python" -IB -c '
import ctypes
import os
import signal
import subprocess
import sys

PR_SET_CHILD_SUBREAPER = 36
prctl = ctypes.CDLL(None, use_errno=True).prctl
prctl.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
prctl.restype = ctypes.c_int
if prctl(PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0) != 0:
    error = ctypes.get_errno()
    raise OSError(error, os.strerror(error))

leader_pid = None
pending_signal = None

def relay(signum, _frame):
    global pending_signal
    if leader_pid is None:
        pending_signal = signum
        return
    try:
        os.kill(leader_pid, signum)
    except ProcessLookupError:
        pass

for signum in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP, signal.SIGQUIT):
    signal.signal(signum, relay)

leader = subprocess.Popen(sys.argv[1:], start_new_session=True)
leader_pid = leader.pid
if pending_signal is not None:
    relay(pending_signal, None)

os.waitid(os.P_PID, leader.pid, os.WEXITED | os.WNOWAIT)
try:
    os.killpg(leader.pid, signal.SIGKILL)
except ProcessLookupError:
    pass
leader_pid = None
status = leader.wait()
while True:
    try:
        os.waitpid(-1, 0)
    except ChildProcessError:
        break
sys.exit(128 - status if status < 0 else status)
' timeout -k "$drain" "$wall" prlimit --cpu="$cpu:$((cpu + 1))" --fsize="$file_bytes" -- "$@" 9>&-
}

valid_session() {
    [[ $1 =~ ^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$ ]]
}

sealed_exit() {
    local stem=$1 step=$2 phase=$3 session=$4 suffix expected digest code receipt
    [[ -f $stem.receipt.json && ! -L $stem.receipt.json && -f $stem.exit && ! -L $stem.exit ]] || return 78
    receipt=$(jq -ces --arg step "$step" --arg phase "$phase" --arg session "$session" '
        if length == 1 and (.[0] | keys == ["exit", "phase", "session", "sha256", "step"] and
            .step == $step and .phase == $phase and .session == $session and
            (.exit | type == "number" and . >= 0 and . <= 255 and . == floor) and
            (.sha256 | type == "object" and (keys - ["preflight", "log", "usage"] | length == 0) and
                all(.[]; type == "string" and test("^[0-9a-f]{64}$"))) and
            (.exit != 0 or (.sha256 | keys == ["log", "preflight", "usage"]))) then .[0] else error("receipt mismatch") end
    ' "$stem.receipt.json" 2>/dev/null) || return 78
    code=$(jq -er '.exit' <<< "$receipt") || return 78
    [[ $(< "$stem.exit") == "$code" ]] || return 78
    for suffix in preflight log usage; do
        expected=$(jq -r --arg suffix "$suffix" '.sha256[$suffix] // empty' <<< "$receipt") || return 78
        if [[ -z $expected ]]; then
            [[ ! -e $stem.$suffix && ! -L $stem.$suffix ]] || return 78
            continue
        fi
        [[ -f $stem.$suffix && ! -L $stem.$suffix ]] || return 78
        digest=$(sha256sum -- "$stem.$suffix") || return 78
        [[ ${digest%% *} == "$expected" ]] || return 78
    done
    printf '%s\n' "$code"
}

valid_tdd() {
    [[ $3 =~ ^(red|green)$ ]] &&
        [[ ( $1 == A && $2 =~ ^(a0[1-6]|a-review)$ ) || ( $1 == B && $2 =~ ^b0[1-7]$ ) ]]
}

refuse_arguments() {
    printf 'unexpected or invalid runtime arguments\n' >&2
    return 2
}

verify_tree() {
    [[ $(git -C "$root" branch --show-current 9>&-) == stream-32-native &&
       $(git -C "$root" rev-parse HEAD 9>&-) == 059a571d416f4f5f2780767e8f7b4da5ca30dc16 ]]
}

select_tdd() {
    charge=65
    wall=22
    drain=30
    line=LA
    tests=tests/test_pca_info_online_native.py
    module=experiments/pca_info_online_native.py
    case "$step" in
        a-review) charge=40; wall=8; drain=20 ;;
        b0[1-4]) line=LB1; tests=tests/test_native_reference_qp.py; module=experiments/native_reference_qp.py ;;
        b05) line=LB1; tests=tests/test_stream32_native_audit.py; module=tools/ops/audit_stream32_native.py ;;
        b06) line=LB1; tests=tests/test_stream32_native_audit.py; module=tools/ops/run_stream32_native.sh ;;
        b07) line=R22-a; charge=40; wall=12; drain=15
             tests=tests/test_native_reference_qp_wiener.py; module=experiments/native_reference_qp_wiener.py ;;
    esac
}

record() {
    local target=$1 value=$2
    printf '%s\n' "$value" > "$target.tmp" && sync "$target.tmp" && mv -T -- "$target.tmp" "$target" && sync "$job"
}

event() {
    local status=$1 cpu=$2 wall=$3
    jq -cn --arg line "$line" --arg session "$session" --arg step "$step" --arg phase "$phase" --arg event "$status" \
        --argjson cpu_s "$cpu" --argjson wall_s "$wall" --argjson elapsed_s "$SECONDS" \
        '{$line,$event,$session,$step,$phase,$cpu_s,$wall_s,$elapsed_s}'
}

seal() {
    local rc=$1 suffix digest proofs='{}' receipt
    for suffix in preflight log usage; do
        if [[ -f $stem.$suffix ]]; then
            digest=$(sha256sum -- "$stem.$suffix") || return
            proofs=$(jq -ce --arg k "$suffix" --arg v "${digest%% *}" '.[$k]=$v' <<< "$proofs") || return
        fi
    done
    receipt=$(jq -nce --arg step "$step" --arg phase "$phase" --arg session "$session" \
        --argjson exit "$rc" --argjson sha256 "$proofs" '{$step,$phase,$session,$exit,$sha256}') || return
    record "$stem.receipt.json" "$receipt"
}

finish_tdd() {
    local rc=$1 message callback_rc=0
    trap - EXIT
    set +e
    if "$admitted"; then
        event TERMINAL 0 0 9>&- >> "$ledger" && sync "$ledger" 9>&- || rc=74
    fi
    seal "$rc" 9>&- || rc=74
    record "$stem.exit" "$rc" 9>&- || rc=74
    exec 9>&-
    message="Stream 32-native A2 TDD $step $phase session $session terminal (exit $rc). Inspect $stem.receipt.json and $stem.log."
    timeout 8s codex queue --resume --thread "$CODEX_THREAD_ID" --message "$message" > "$stem.callback" 2>&1 || callback_rc=$?
    if (( callback_rc == 0 )) && ! rg -qi 'warning|failed' "$stem.callback"; then
        record "$stem.notification" QUEUE_REQUESTED
    else
        printf 'queue_exit=%s\n' "$callback_rc" >> "$stem.callback"
        record "$stem.notification" MANUAL_FALLBACK
    fi
    exit "$rc"
}

run_tdd_worker() {
    : "${INVOCATION_ID:?}" "${CODEX_THREAD_ID:?}" "${XDG_RUNTIME_DIR:?}" "${DBUS_SESSION_BUS_ADDRESS:?}"
    local test_digest module_digest=ABSENT auxiliary= provision_digest=ABSENT negative_control=0
    cd -- "$root"
    mkdir -- "$job"
    admitted=false
    SECONDS=0
    trap 'finish_tdd "$?"' EXIT
    trap 'exit 143' TERM
    acquire_execution_lock /home/m53/JEPA-Drift-experiments/logs/.jepa_execution.lock
    verify_tree
    [[ ! -L $ledger ]]
    if [[ ! -e $ledger ]]; then
        touch -- "$ledger" 9>&-
    fi
    if ! check_budget "$ledger" "$line" "$charge" "$charge" ||
        (( $(du -sb -- "$directory" 9>&- | cut -f 1 9>&-) + 67108864 > 2147483648 )); then
        record "$stem.preflight" "${line}_ADMISSION_REFUSED" 9>&-
        return 78
    fi
    event ADMITTED "$charge" "$charge" 9>&- >> "$ledger"
    sync "$ledger" 9>&-
    admitted=true
    test_digest=$(sha256sum -- "$tests" 9>&-)
    if [[ -f $module ]]; then
        module_digest=$(sha256sum -- "$module" 9>&-)
    fi
    if [[ $step == b06 ]]; then
        if [[ -f tools/ops/provision_stream32_native_r.sh ]]; then
            provision_digest=$(sha256sum -- tools/ops/provision_stream32_native_r.sh 9>&-)
        fi
        auxiliary=" provision_sha256=${provision_digest%% *}"
    fi
    record "$stem.preflight" "RUNNING lock=held line=$line cpu_charge_s=$charge wall_charge_s=$charge memory_max=4GiB network=unshared tests_sha256=${test_digest%% *} module_sha256=${module_digest%% *}$auxiliary" 9>&-
    if [[ $step == a06 && $phase == red ]]; then
        negative_control=1
    fi
    run_limited "$wall" "$drain" 20 33554432 \
        /usr/bin/time -f 'user_s=%U system_s=%S elapsed_s=%e maxrss_kib=%M' -o "$stem.usage" \
        bwrap --die-with-parent --unshare-net --unshare-pid --ro-bind /usr /usr --ro-bind /etc /etc \
        --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib64 /lib64 --dev /dev --proc /proc \
        --tmpfs /tmp --ro-bind "$root" "$root" --tmpfs "$root/data" --remount-ro "$root/data" \
        --ro-bind /home/m53/JEPA-Drift-experiments/.venv /home/m53/JEPA-Drift-experiments/.venv \
        --ro-bind /home/m53/miniforge3/envs/Trading /home/m53/miniforge3/envs/Trading \
        --chdir "$root" --remount-ro / -- \
        env -u PYTHONPATH -u PYTEST_ADDOPTS -u CODEX_THREAD_ID PYTHONDONTWRITEBYTECODE=1 \
        STREAM32_NATIVE_A06_NEGATIVE_CONTROL="$negative_control" \
        OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42 MPLBACKEND=Agg \
        "$root/.venv/bin/python" -m pytest "$tests" -q -p no:cacheprovider \
        --basetemp="/tmp/s32n-bt-$session" > "$stem.log" 2>&1
}

launch_tdd() {
    : "${CODEX_THREAD_ID:?}" "${XDG_RUNTIME_DIR:?}" "${DBUS_SESSION_BUS_ADDRESS:?}"
    verify_tree
    [[ -f $root/$tests && -d $directory && ! -L $directory ]] || return 78
    session=$(uuidgen -r)
    valid_session "$session"
    local unit=jepa-native-a2-tdd-$step-$phase-$session.service
    systemd-run --user --no-block --collect --unit="$unit" --property=Type=exec \
        --property="RuntimeMaxSec=$((charge - 3))s" --property=TimeoutStopSec=3s --property=KillMode=control-group \
        --property=CPUQuota=100% --property=MemoryMax=4G --property=MemorySwapMax=0 --property=TasksMax=128 \
        --working-directory="$root" --setenv=CODEX_THREAD_ID --setenv=XDG_RUNTIME_DIR --setenv=DBUS_SESSION_BUS_ADDRESS \
        "--setenv=PATH=$PATH" "$root/tools/ops/run_stream32_native.sh" internal-tdd "$lot" "$step" "$phase" "$session"
    printf 'status: systemctl --user status %s\n' "$unit"
    printf 'MANUAL_FALLBACK: %s/tdd-%s-%s-%s/job.receipt.json\n' "$directory" "$step" "$phase" "$session"
    systemctl --user show --property=ActiveState,SubState,MainPID,MemoryMax,CPUQuotaPerSecUSec,TasksMax "$unit" || true
}

main() {
    local command=${1-}
    shift || return 2
    root=$(realpath -e -- "${BASH_SOURCE[0]%/*}/../..")
    directory=$root/logs/stream-32-native/a2
    ledger=$directory/budget-ledger.jsonl
    export PATH="$root/.venv/bin:/usr/bin:/bin:/home/m53/.local/bin"
    local lot
    case "$command" in
        qualify-production)
            [[ $# == 4 && $1 == --config && $3 == --intent ]] || { refuse_arguments; return 2; }
            if ! verify_tree; then
                printf '%s\n' 'VI2_AUTHORITY_REFUSED: signed qualification checkout required' >&2
                return 78
            fi
            if [[ ${VI2_PHASE-} == continuous || ${VI2_PHASE-} == resume ]]; then
                exec /usr/bin/bwrap --die-with-parent --ro-bind / / \
                    --ro-bind "$root/tools/ops/run_stream32_native_vi2_qualified.sh" "$root/tools/ops/run_stream32_native.sh" \
                    -- "$root/.venv/bin/python" -IB "$root/tools/ops/qualify_stream32_native_vi2.py" "$@" 9>&-
            fi
            exec "$root/.venv/bin/python" -IB "$root/tools/ops/qualify_stream32_native_vi2.py" "$@" 9>&-
            ;;
        run-production)
            [[ $# == 6 && $1 == --config && $3 == --intent && $5 == --go ]] || { refuse_arguments; return 2; }
            export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42 MPLBACKEND=Agg
            exec "$root/.venv/bin/python" -IB "$root/tools/ops/run_stream32_native_production.py" "$@" 9>&-
            ;;
        tdd|resume)
            if (( $# < 6 )) || [[ $1 != --lot || $3 != --step || $5 != --phase ]] || ! valid_tdd "$2" "$4" "$6"; then
                refuse_arguments
                return 2
            fi
            lot=$2 step=$4 phase=$6
            shift 6
            if [[ $command == tdd ]]; then
                (( $# == 0 )) || { refuse_arguments; return 2; }
                select_tdd
                launch_tdd
            else
                [[ $# == 2 && $1 == --session ]] && valid_session "$2" || { refuse_arguments; return 2; }
                sealed_exit "$directory/tdd-$step-$phase-$2/job" "$step" "$phase" "$2"
            fi
            ;;
        internal-tdd)
            [[ $# == 4 ]] && valid_tdd "$1" "$2" "$3" && valid_session "$4" || { refuse_arguments; return 2; }
            lot=$1 step=$2 phase=$3 session=$4
            job=$directory/tdd-$step-$phase-$session
            stem=$job/job
            select_tdd
            run_tdd_worker
            ;;
        r-test)
            [[ $# == 4 && $1 == --lib && $2 =~ ^(official|p1|p2|p1p2)$ && $3 == --case && $4 =~ ^[a-z][a-z0-9-]*$ ]] ||
                { refuse_arguments; return 2; }
            printf 'NATIVE_R_ENV_UNPROVISIONED\n' >&2
            return 78
            ;;
        *) refuse_arguments ;;
    esac
}

if [[ ${BASH_SOURCE[0]} == "$0" ]]; then
    set -euo pipefail
    umask 077
    main "$@"
fi
