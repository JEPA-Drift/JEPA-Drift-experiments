#!/usr/bin/bash
set -euo pipefail
umask 077
export LC_ALL=C

job=$1
thread=$2
unit=$3
lock=$4
expected_reservation=$5
phase=$6
case "$phase" in LOT4_RED|LOT4_GREEN|QUAL|PROFILE) ;; *) exit 78 ;; esac
root=$(pwd -P)
session=${job##*/}
design=0454887c02d3190d2aa3f275b9b400c5da6e642e9b700a97a8a5d0b04dd0f4be
[[ $job == "$root"/logs/jepa-gaussian-repair/qual/"$design"/"$session" ]]
[[ $(realpath -e -- "$job") == "$job" && $unit == "jepa-jr-qual-$session.service" ]]
cg="/sys/fs/cgroup$(sed -n 's/^0:://p' /proc/self/cgroup)"
[[ $cg == */"$unit" && -r $cg/cgroup.procs ]]

sha() {
    local digest
    digest=$(sha256sum -- "$1") || return
    printf '%s\n' "${digest%% *}"
}

atomic() {
    printf '%s\n' "$2" > "$1.tmp" && sync "$1.tmp" &&
        mv -T -- "$1.tmp" "$1" && sync "${1%/*}"
}

[[ -f $job/reservation.json && ! -L $job/reservation.json && $(sha "$job/reservation.json") == "$expected_reservation" ]]
reservation=$(cat -- "$job/reservation.json")
[[ $(printf '%s\n' "$reservation" | sha -) == "$expected_reservation" ]]
token=$(jq -er --arg sid "$session" --arg thread "$thread" --arg unit "$unit" --arg phase "$phase" --arg design "$design" '
    select(.session==$sid and .thread==$thread and .unit==$unit and .phase==$phase and .state=="RESERVED"
           and .design_id==$design) | .token
' <<< "$reservation")
[[ $token =~ ^[0-9a-f-]{36}$ ]]
wrapper_sha=$(jq -er '.wrapper_sha256 | select(test("^[0-9a-f]{64}$"))' <<< "$reservation")
inventory_sha=$(jq -er '.wrapper_manifest_sha256 | select(test("^[0-9a-f]{64}$"))' <<< "$reservation")
[[ $(sha "$0") == "$wrapper_sha" && -f $job/sources.sha256 && ! -L $job/sources.sha256 &&
   $(sha "$job/sources.sha256") == "$inventory_sha" ]]
mapfile -t inventory < "$job/sources.sha256"
[[ $(printf '%s\n' "${inventory[@]}" | sha -) == "$inventory_sha" ]]
previous=
for entry in "${inventory[@]}"; do
    name=${entry:66}
    [[ $name > $previous && $entry =~ ^[0-9a-f]{64}\ \ [a-zA-Z0-9_][a-zA-Z0-9_.\/-]*$ ]]
    [[ $(realpath -e -- "$root/$name") == "$root/$name" && -f $root/$name && $(sha "$root/$name") == "${entry:0:64}" ]]
    previous=$name
done

coord=/home/m53/JEPA-Drift-experiments/logs/.jepa-coordination-jr-20261209
registry=
if [[ $root == /var/tmp/jepa-jr-*/pytest/* ]]; then
    [[ $phase == LOT4_RED && $lock == "$root/isolated.lock" ]]
else
    [[ $root == /home/m53/JEPA-jepa-gaussian-repair-20261209 && $0 == "$root/tools/ops/run_jr_qual.sh" ]]
    [[ $lock == /home/m53/JEPA-Drift-experiments/logs/.jepa_execution.lock && $thread == "${CODEX_THREAD_ID:-}" ]]
    [[ $(sha "$coord/coordination.json") == "$(jq -er .coordination_sha256 <<< "$reservation")" ]]
    registry=$(cat -- "$coord/coordination.json")
    [[ $(printf '%s\n' "$registry" | sha -) == "$(jq -er .coordination_sha256 <<< "$reservation")" ]]
    go_sha=$(jq -er .go_sha256 <<< "$reservation")
    amendment_sha=$(jq -er .audit_remediation_amendment_sha256 <<< "$reservation")
    [[ $(sha "$coord/GO-JR02-TECHNICAL.json") == "$go_sha" && $(sha "$coord/GO-JR02-TECHNICAL-AMENDMENT-10.json") == "$amendment_sha" ]]
    active=$(jq -ce --arg w "$root" --arg t "$thread" --arg d "$design" --arg go "$go_sha" --arg a "$amendment_sha" '
      select(.worktree==$w and .threads.jr==$t) | .threads.c as $c | .scientific_gos[$d]
      | select(.active_technical_amendment=="audit_remediation_amendment" and .go_sha256==$go) | .audit_remediation_amendment
      | select(.sequence==10 and .authorized_thread==$t and .writer_thread==$c and .sha256==$a)
    ' <<< "$registry")
    if [[ $phase == QUAL || $phase == PROFILE ]]; then
        seal_sha=$(jq -er .source_seal_sha256 <<< "$reservation")
        seal=$(jq -er --arg sha "$seal_sha" '.source_binding | select(.state=="REGISTERED" and
            .qual_profile_launch_authorized==true and .sha256==$sha) | .path' <<< "$active")
        [[ $seal == "$coord/"* && $(realpath -e -- "$seal") == "$seal" && $(sha "$seal") == "$seal_sha" ]]
        jq -e --arg d "$design" --arg go "$go_sha" --arg a "$amendment_sha" --arg m "$inventory_sha" --arg w "$wrapper_sha" '
          .design_id==$d and .base_go_sha256==$go and .audit_remediation_amendment_sha256==$a and
          .wrapper_manifest_sha256==$m and .wrapper_sha256==$w
        ' "$seal" >/dev/null
    fi
fi

locked=0
started=$EPOCHSECONDS
termination=0
child=

on_term() {
    termination=143
    if [[ -n $child && $(ps -o ppid= -p "$child" | tr -d ' ') == "$$" ]]; then
        kill -TERM "$child" 2>/dev/null || :
    fi
}

run_payload() {
    local status=0
    ( exec "$@" 9>&- ) &
    child=$!
    if (( termination )); then on_term; fi
    while :; do
        wait "$child" && status=0 || status=$?
        if (( !termination )) || ! kill -0 "$child" 2>/dev/null; then break; fi
    done
    child=
    if (( termination )); then return "$termination"; fi
    return "$status"
}

finish() {
    local rc=$? drained=false ledger=RESERVED fd9=NOT_ACQUIRED callback notice artifact status_sha callback_start queue_limits
    local usage_us peak_bytes key value path
    local wrapper_pid=$BASHPID attempt=0
    local -a members=() first_members=()
    trap - EXIT
    set +e
    while :; do
        members=()
        mapfile -t members < "$cg/cgroup.procs" || members=()
        if (( attempt == 0 )); then first_members=("${members[@]}"); fi
        usage_us=
        peak_bytes=
        while read -r key value; do
            if [[ $key == usage_usec ]]; then usage_us=$value; fi
        done < "$cg/cpu.stat"
        read -r peak_bytes < "$cg/memory.peak"
        if (( ${#members[@]} == 1 )) && [[ ${members[0]} == "$wrapper_pid" && $usage_us =~ ^[0-9]+$ && $peak_bytes =~ ^[0-9]+$ ]] &&
            ! compgen -G "$cg/*/cgroup.procs" >/dev/null; then
            drained=true ledger=CLOSED
            break
        fi
        if (( attempt == 30 )); then
            atomic "$job/job.blocked" "ledger=RESERVED wrapper_pid=$wrapper_pid pids=[${members[*]}] cpu_usage_us=$usage_us memory_peak_bytes=$peak_bytes"
        fi
        sleep 0.1
        (( attempt += 1 ))
    done
    if (( termination )); then rc=$termination; fi
    if ! atomic "$job/job.drain" "wrapper_pid=$wrapper_pid additional_samples=$attempt first_pids=[${first_members[*]}] final_pids=[${members[*]}] drained=$drained"; then
        exit 74
    fi
    if (( locked )); then fd9=HELD_DURING_RUN; fi
    artifact=$(
        for item in sources.sha256 command.txt environment.log pytest.log junit.xml runtime.log job.preflight job.drain job.blocked \
                    QUAL/qualification.json QUAL/manifest.json QUAL/module-origins.json \
                    PROFILE/resource_profile.json PROFILE/manifest.json PROFILE/module-origins.json; do
            if [[ -f $job/$item ]]; then printf '%s\t%s\n' "$item" "$(sha "$job/$item")"; fi
        done | jq -Rn '[inputs|split("\t")|{key:.[0],value:.[1]}]|from_entries'
    )
    status_sha=$(jq -nc --arg session "$session" --arg token "$token" --arg unit "$unit" \
        --arg phase "$phase" --arg reservation_sha256 "$expected_reservation" --arg fd9 "$fd9" \
        --arg ledger "$ledger" --argjson exit "$rc" --argjson drained "$drained" \
        --argjson cpu_usage_us "$usage_us" --argjson memory_peak_bytes "$peak_bytes" \
        --argjson wall_seconds "$((EPOCHSECONDS - started))" --argjson sha256 "$artifact" \
        '{schema:1,$session,$token,$unit,$phase,$reservation_sha256,$fd9,$ledger,$exit,$drained,$cpu_usage_us,$memory_peak_bytes,$wall_seconds,$sha256}')
    queue_limits=$(prlimit --pid "$$" --fsize --output=SOFT,HARD --noheadings --raw)
    [[ -n $status_sha ]] && atomic "$job/job.receipt.json" "$status_sha" && atomic "$job/job.exit" "$rc" || exit 74
    if (( locked )); then exec 9>&-; fi
    callback_start=$EPOCHSECONDS
    callback=78
    notice=MANUAL_FALLBACK
    if [[ $queue_limits == 'unlimited unlimited' && $drained == true ]]; then
        timeout --kill-after=3s 30s codex queue --resume --thread "$thread" \
            --message "JR02 QUAL $session token=$token exit=$rc receipt=$job/job.receipt.json" > "$job/job.callback" 2>&1
        callback=$?
        if (( callback == 0 )) && ! rg -qi 'warn|failed|error' "$job/job.callback"; then notice=QUEUE_REQUESTED; fi
    else
        printf '%s\n' 'Queue refused: inherited finite RLIMIT_FSIZE or cgroup not drained' > "$job/job.callback"
    fi
    atomic "$job/job.notification" "$(jq -nc --arg status "$notice" \
        --argjson queue_exit "$callback" --argjson duration "$((EPOCHSECONDS - callback_start))" \
        --arg queue_fsize "$queue_limits" '{$status,$queue_exit,$duration,$queue_fsize}')"
    exit "$rc"
}

[[ -f $lock && ! -L $lock && -O $lock && ! -e /proc/$$/fd/9 ]]
exec 9< "$lock"
flock -xn -E 75 9
locked=1
if [[ -n $registry ]]; then
    [[ $(sha "$coord/coordination.json") == "$(jq -er .coordination_sha256 <<< "$reservation")" ]]
    for candidate in "${job%/*}"/*/reservation.json; do
        prior=${candidate%/*}
        [[ $prior != "$job" ]] || continue
        if [[ -f $prior/job.exit ]] && jq -e '.ledger=="CLOSED" and .drained==true' "$prior/job.receipt.json" >/dev/null; then
            continue
        fi
        jq -e --arg s "${prior##*/}" '.job_ledger[$s] | .state=="CLOSED" and .host_drain.drained==true' \
            <<< "$registry" >/dev/null
    done
fi
(set -o noclobber; : > "$job/job.started")
trap finish EXIT
trap on_term TERM
parent_fsize=$(prlimit --pid "$$" --fsize --output=SOFT,HARD --noheadings --raw)
[[ $parent_fsize == 'unlimited unlimited' ]]
temp_parent="/var/tmp/jepa-jr-$session"
[[ $(realpath -e /var/tmp) == /var/tmp ]]
[[ $(git -C /var/tmp rev-parse --is-inside-work-tree 2>/dev/null || :) != true ]]
worktrees=$(git worktree list --porcelain)
while IFS= read -r entry; do
    [[ $entry == 'worktree '* ]] || continue
    repo=$(realpath -m -- "${entry#worktree }")
    [[ $temp_parent != "$repo" && $temp_parent != "$repo/"* ]]
done <<< "$worktrees"
mkdir -m 0700 -- "$temp_parent"
[[ $(realpath -e -- "$temp_parent") == "$temp_parent" && -O $temp_parent && $(stat -c %a -- "$temp_parent") == 700 ]]
basetemp="$temp_parent/pytest"
py_limit=16777216
atomic "$job/job.preflight" "SHA=PASS FD9=HELD BASETEMP=$basetemp PRIVATE_PARENT_MODE=0700 PARENT_FSIZE=unlimited PYTEST_FSIZE_BYTES=$py_limit"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42 MPLBACKEND=Agg
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES=
unset PYTHONPATH PYTHONHOME PYTHONSAFEPATH PYTHONPYCACHEPREFIX
export PYTHONNOUSERSITE=1
if [[ $phase == QUAL || $phase == PROFILE ]]; then
    export JR_SOURCE_VIEW="$temp_parent/sources"
    mkdir -m 0700 -- "$JR_SOURCE_VIEW"
    for entry in "${inventory[@]}"; do
        name=${entry:66}
        install -D -m 0400 -- "$root/$name" "$JR_SOURCE_VIEW/$name"
        [[ $(sha "$JR_SOURCE_VIEW/$name") == "${entry:0:64}" ]]
    done
    export PYTHONPATH="$JR_SOURCE_VIEW" PYTHONSAFEPATH=1
fi
python="$root/.venv/bin/python"
run_payload "$python" -B -c 'import sys, numpy, scipy, torch; found=(sys.version.split()[0], numpy.__version__, scipy.__version__, torch.__version__, torch.cuda.is_available()); print(found); sys.exit(0 if found==("3.12.9","2.4.4","1.17.1","2.14.1",False) else 78)' > "$job/environment.log" 2>&1
case "$phase" in
    LOT4_RED|LOT4_GREEN)
        cmd=(prlimit --fsize="$py_limit:$py_limit" -- "$python" -B -m pytest -q --tb=short -p no:cacheprovider
             --basetemp "$basetemp" --junitxml "$job/junit.xml" tests/test_jr_gaussian_runtime.py)
        if [[ $phase == LOT4_GREEN ]]; then
            cmd+=(tests/test_jr_gaussian_eval.py tests/test_jr_gaussian_models.py tests/test_jr_gaussian_data.py
                  tests/test_jepa_gaussian_adapter.py::test_masked_returns_never_reach_context_and_target_shares_visible_factor)
        fi
        printf '%q ' "${cmd[@]}" > "$job/command.txt"
        printf '\n' >> "$job/command.txt"
        run_payload "${cmd[@]}" > "$job/pytest.log" 2>&1
        ;;
    QUAL|PROFILE)
        export JR_WRAPPER_PID=$$
        JR_FD9_ID=$(stat -Lc '%d:%i' /proc/"$$"/fd/9)
        export JR_FD9_ID
        job_rel=${job#"$root"/}
        cmd=(prlimit --fsize=1073741824:1073741824 -- "$python" -B -m experiments.jr_gaussian_runtime
             "$phase" --job "$job_rel" --reservation-sha "$expected_reservation")
        printf '%q ' "${cmd[@]}" > "$job/command.txt"
        printf '\n' >> "$job/command.txt"
        run_payload "${cmd[@]}" > "$job/runtime.log" 2>&1
        ;;
esac
