#!/usr/bin/bash
set -euo pipefail
umask 077

root=$(pwd -P)
coord=/home/m53/JEPA-Drift-experiments/logs/.jepa-coordination-jr-20261209
registry_sha=746c2b8c36bd3b8c84dc6a469bfd729439b106267c5090f50db3f1d6217f7eb3
go_sha=496d84a54ef0ad71aafd0de8bccbaf99e6c8aa182e87d1ef4e6dfcba7da0dff2
go="$coord/GO-JR04-PREP-AMENDMENT-3.json"
history="$root/logs/jepa-gaussian-repair/jr04-prep"
job=$1
reservation_sha=$2
session=${job##*/}
unit="jepa-jr04-prep-$session.service"
slice="jr04prep${session//-/}.slice"
cg="/sys/fs/cgroup$(sed -n 's/^0:://p' /proc/self/cgroup)"
parent=${cg%/*}
lock=${coord%/*}/.jepa_execution.lock
sha() { sha256sum -- "$1" | cut -d ' ' -f1; }
atomic() { printf '%s\n' "$2" > "$1.tmp" && sync "$1.tmp" && mv -T -- "$1.tmp" "$1" && sync "${1%/*}"; }

[[ $root == /home/m53/JEPA-jepa-gaussian-repair-20261209 && $job == "$history/amendment-3/$session" ]]
[[ $session =~ ^[0-9a-f-]{36}$ && $cg == */"$slice/$unit" && -r $cg/cgroup.procs ]]
[[ $(sha "$coord/coordination.json") == "$registry_sha" && $(sha "$go") == "$go_sha" ]]
[[ $(sha "$job/reservation.json") == "$reservation_sha" && ! -L $job/reservation.json ]]
jq -e --arg thread "$CODEX_THREAD_ID" --arg sid "$session" --arg unit "$unit" --arg go "$go_sha" --arg registry "$registry_sha" '
    .thread==$thread and .session==$sid and .unit==$unit and .go_sha256==$go and .coordination_sha256==$registry
    and .state=="RESERVED" and (.phase=="RED" or .phase=="GREEN" or .phase=="PROFILE")
' "$job/reservation.json" >/dev/null
jq -e --arg thread "$CODEX_THREAD_ID" --arg go "$go_sha" '
    .threads.jr==$thread and .jr04_preparation.authorized_thread==$thread and .jr04_preparation.sha256==$go
    and .jr04_preparation.status=="REGISTERED_JR04_PREP_GO_AMENDMENT_3"
    and .jr04_preparation.active_amendment=="amendment_3" and .jr04_preparation.amendment_3.sha256==$go
    and .jr04_preparation.scientific_authority==false and .jr04_preparation.usage.cpu_jobs==48
    and .jr04_preparation.budget.cpu_jobs==96
' "$coord/coordination.json" >/dev/null
[[ $(sha "$0") == "$(jq -er .worker_sha256 "$job/reservation.json")" ]]
[[ $(sha "$job/sources.sha256") == "$(jq -er .sources_sha256 "$job/reservation.json")" ]]
sha256sum --check --strict --quiet "$job/sources.sha256"
phase=$(jq -er .phase "$job/reservation.json")
workers=$(jq -er .workers "$job/reservation.json")
token=$(jq -er .token "$job/reservation.json")
cpu_list=$(awk '$1=="Cpus_allowed_list:" {print $2}' /proc/self/status)
systemctl --user set-property --runtime "$slice" CPUAccounting=yes MemoryAccounting=yes MemoryMax=64G
[[ -f $lock && ! -L $lock && -O $lock && ! -e /proc/$$/fd/9 ]]
exec 9< "$lock"
flock -xn -E 75 9
[[ $(sha "$coord/coordination.json") == "$registry_sha" ]]
while IFS=$'\t' read -r round previous receipt_digest reservation_digest; do
    previous_dir=$history
    if [[ $round == AMENDMENT_1:* ]]; then previous_dir="$history/amendment-1"; fi
    [[ $(sha "$previous_dir/$previous/job.receipt.json") == "$receipt_digest" ]]
    [[ $(sha "$previous_dir/$previous/reservation.json") == "$reservation_digest" ]]
done < <(jq -r '.prior_prep_usage.closed_jobs | to_entries[] | [.key,.value.session,.value.receipt_sha256,.value.reservation_sha256] | @tsv' "$go")
allocation=$phase
if [[ $phase == PROFILE ]]; then allocation="PROFILE_$workers"; fi
case "$allocation:$workers" in
    RED:0) expected_before=48 ;;
    GREEN:0) expected_before=49 ;;
    PROFILE_1:1) expected_before=56 ;;
    PROFILE_4:4) expected_before=58 ;;
    PROFILE_8:8) expected_before=63 ;;
    *) exit 78 ;;
esac
reserved=$(jq -er --arg key "$allocation" '.requalification_cpu_jobs[$key]' "$go")
jq -e --argjson before "$expected_before" --argjson reserved "$reserved" '
    .cpu_jobs_consumed_before==$before and .reserved_cpu_jobs==$reserved and ($before+$reserved)<=96
' "$job/reservation.json" >/dev/null
consumed=48
declare -A seen=()
for previous in "$history"/amendment-3/*/reservation.json; do
    [[ $previous != "$job/reservation.json" ]] || continue
    prior_dir=${previous%/*}
    prior_phase=$(jq -er '.phase' "$previous")
    prior_workers=$(jq -er '.workers' "$previous")
    prior_exit=0
    [[ $prior_phase != RED ]] || prior_exit=1
    prior_key=$prior_phase
    [[ $prior_phase != PROFILE ]] || prior_key="PROFILE_$prior_workers"
    [[ $prior_key != "$allocation" && ! -v 'seen[$prior_key]' ]]
    seen[$prior_key]=1
    prior_slots=$(jq -er --arg key "$prior_key" '.requalification_cpu_jobs[$key]' "$go")
    jq -e --arg digest "$(sha "$previous")" --argjson exit "$prior_exit" --argjson children "$((prior_slots-1))" '
        .ledger=="CLOSED" and .drained and .exit==$exit and .children==$children and .reservation_sha256==$digest
    ' "$prior_dir/job.receipt.json" >/dev/null
    [[ $(<"$prior_dir/job.exit") == "$prior_exit" ]]
    consumed=$((consumed + prior_slots))
done
[[ $consumed == "$expected_before" ]]
(set -o noclobber; : > "$job/job.started")
started=$EPOCHSECONDS
scratch="/var/tmp/jepa-jr-prep-$session"
child= sampler= interrupted=0

terminate() {
    interrupted=143
    if [[ -n $child ]]; then kill -TERM "$child" 2>/dev/null || :; fi
}

drained() {
    local peer event value
    local -a members=()
    mapfile -t members < "$cg/cgroup.procs" || return 1
    [[ ${#members[@]} == 1 && ${members[0]} == "$$" ]] || return 1
    for peer in "$parent"/*/cgroup.events "$cg"/*/cgroup.events; do
        [[ -f $peer && $peer != "$cg/cgroup.events" ]] || continue
        while read -r event value; do
            if [[ $event == populated && $value != 0 ]]; then return 1; fi
        done < "$peer"
    done
}

external_bytes() {
    local total=0 path bytes
    while IFS= read -r -d '' path; do
        if bytes=$(du -sb -- "$path" 2>/dev/null | cut -f1); then total=$((total + bytes)); fi
    done < <(find /var/tmp -maxdepth 1 -type d \( -name 'jepa-jr-*' -o -name 'jepa-jr03-*' \) -newer "$job/job.started" -print0)
    printf '%s\n' "$total"
}

finish() {
    local rc=$? cpu ram retained peak nested=0 items name code notification=MANUAL_FALLBACK
    trap - EXIT
    set +e
    if [[ -n $sampler ]]; then kill -TERM "$sampler" 2>/dev/null; wait "$sampler"; fi
    until drained; do sleep .1; done
    if (( interrupted )); then rc=$interrupted; fi
    cpu=$(awk '$1=="usage_usec" {print $2}' "$parent/cpu.stat")
    ram=$(<"$parent/memory.peak")
    retained=$(external_bytes)
    printf '%s\n' "$retained" >> "$job/disk.samples"
    peak=$(awk '$1>peak {peak=$1} END {print peak+0}' "$job/disk.samples")
    if [[ -f $job/fixture-units.log ]]; then nested=$(wc -l < "$job/fixture-units.log"); fi
    if [[ $phase == PROFILE && -f $job/profile-workers.log ]]; then nested=$(wc -l < "$job/profile-workers.log"); fi
    if (( peak < 1 )); then rc=78; fi
    items=$(for name in sources.sha256 environment.log pytest.log junit.xml profile.json profile.stderr profile-workers.log disk.samples fixture-units.log job.preflight; do
        if [[ -f $job/$name ]]; then printf '%s\t%s\n' "$name" "$(sha "$job/$name")"; fi
    done | jq -Rn '[inputs|split("\t")|{key:.[0],value:.[1]}]|from_entries')
    atomic "$job/job.receipt.json" "$(jq -nc --arg session "$session" --arg phase "$phase" --arg token "$token" \
        --arg unit "$unit" --arg reservation_sha256 "$reservation_sha" --arg scratch "$scratch" --arg cpus "$cpu_list" \
        --argjson exit "$rc" --argjson wall_seconds "$((EPOCHSECONDS-started))" --argjson cpu_usage_us "$cpu" \
        --argjson memory_peak_bytes "$ram" --argjson disk_external_peak_bytes "$peak" \
        --argjson disk_external_retained_bytes "$retained" --argjson children "$nested" --argjson sha256 "$items" \
        '{schema:1,$session,$phase,$token,$unit,$reservation_sha256,$scratch,$cpus,$exit,$wall_seconds,$cpu_usage_us,
          $memory_peak_bytes,$disk_external_peak_bytes,$disk_external_retained_bytes,$children,$sha256,
          disk_external_peak_method:"sampled_apparent_bytes_500ms",fd9:"HELD_DURING_RUN",drained:true,ledger:"CLOSED"}')" &&
        atomic "$job/job.exit" "$rc" || exit 74
    exec 9>&-
    timeout --kill-after=3s 30s codex queue --resume --thread "$CODEX_THREAD_ID" \
        --message "JR04 PREP $phase $session token=$token exit=$rc receipt=$job/job.receipt.json" > "$job/job.callback" 2>&1
    code=$?
    if (( code == 0 )) && ! grep -qiE 'warn|failed|error' "$job/job.callback"; then notification=QUEUE_REQUESTED; fi
    atomic "$job/job.notification" "$(jq -nc --arg status "$notification" --argjson queue_exit "$code" '{$status,$queue_exit}')"
    exit "$rc"
}

trap terminate TERM
trap finish EXIT
[[ $(realpath -e /var/tmp) == /var/tmp && $(git -C /var/tmp rev-parse --is-inside-work-tree 2>/dev/null || :) != true ]]
mkdir -m 0700 -- "$scratch"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42 MPLBACKEND=Agg
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 CUDA_VISIBLE_DEVICES=
unset PYTHONPATH PYTHONHOME PYTHONSAFEPATH PYTHONPYCACHEPREFIX
export JR04_PREP_SLICE="$slice" JR04_PREP_JOB="$job" JR04_PREP_CPUS="$cpu_list"
mkdir -m 0700 -- "$scratch/bin"
printf '%s\n' '#!/usr/bin/bash' 'set -euo pipefail' \
    'for arg in "$@"; do if [[ $arg == --unit=* ]]; then printf "%s\n" "${arg#--unit=}" >> "$JR04_PREP_JOB/fixture-units.log"; fi; done' \
    'exec /usr/bin/systemd-run --slice="$JR04_PREP_SLICE" --property="CPUAffinity=$JR04_PREP_CPUS" "$@"' > "$scratch/bin/systemd-run"
chmod 0500 -- "$scratch/bin/systemd-run"
export PATH="$scratch/bin:$PATH"
atomic "$job/job.preflight" "SHA=PASS FD9=HELD BASETEMP=$scratch/pytest PRIVATE_PARENT_MODE=0700 CPUS=$cpu_list"
external_bytes > "$job/disk.samples"
(while sleep .5; do external_bytes || :; done) 9>&- >> "$job/disk.samples" &
sampler=$!
python="$root/.venv/bin/python"
"$python" -B -c 'import sys, numpy, scipy, torch; found=(sys.version.split()[0], numpy.__version__, scipy.__version__, torch.__version__, torch.get_num_threads(), torch.cuda.is_available()); print(found); sys.exit(0 if found==("3.12.9","2.4.4","1.17.1","2.14.1",1,False) else 78)' 9>&- > "$job/environment.log" 2>&1
if [[ $phase == PROFILE ]]; then
    (exec "$python" -B -m experiments.jr04_runner profile --job "$job" --scratch "$scratch" --workers "$workers") \
        9>&- > "$job/profile.json" 2> "$job/profile.stderr" &
else
    tests=(tests/test_jr04_terminal.py)
    if [[ $phase == GREEN ]]; then
        tests+=(tests/test_jr04.py tests/test_jr04_review.py tests/test_jr03_diagnostic.py tests/test_jr_gaussian_runtime.py tests/test_jr_gaussian_eval.py
                tests/test_jr_gaussian_models.py tests/test_jr_gaussian_data.py
                tests/test_jepa_gaussian_adapter.py::test_masked_returns_never_reach_context_and_target_shares_visible_factor)
    fi
    (exec prlimit --fsize=16777216:16777216 -- "$python" -B -m pytest -q --tb=short -p no:cacheprovider \
        --basetemp "$scratch/pytest" --junitxml "$job/junit.xml" "${tests[@]}") 9>&- > "$job/pytest.log" 2>&1 &
fi
child=$!
rc=0
while :; do
    wait "$child" && rc=0 || rc=$?
    if (( !interrupted )) || ! kill -0 "$child" 2>/dev/null; then break; fi
done
exit "$rc"
