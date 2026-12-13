# JR03 PREP pytest worker

SHA-256 28565f4a15ee3fb6e15b8680bcff4794e3ac84b2278d46d7d21f604dd3bd8df5

~~~bash
#!/usr/bin/bash
set -euo pipefail
umask 077

job=$1
reservation_sha=$2
root=$(pwd -P)
coord=/home/m53/JEPA-Drift-experiments/logs/.jepa-coordination-jr-20261209
rotation_previous_sha=ad107a1544734f3976a097326c09b3c78ff0216f9250b0eb18f695bcebda5cec
previous_registry_sha=62b99cc803494ceb6bcf17fb7d63428bda501b6dbf5a80cf438e99183ab994ff
registry_sha=ed6b488853a8725ee2347aa4363bded24e1fd5593ce8971f6da72c6b997ed0c3
go_sha=059a02836fedabefccb839b40d012d3b34365f8713ef0780d94ba29771984756
lock=/home/m53/JEPA-Drift-experiments/logs/.jepa_execution.lock
session=${job##*/}
unit="jepa-jr03-prep-$session.service"
slice="jr03prep${session//-/}.slice"
cg="/sys/fs/cgroup$(sed -n 's/^0:://p' /proc/self/cgroup)"
budget_cg=${cg%/*}

sha() { sha256sum -- "$1" | cut -d ' ' -f1; }
atomic() { printf '%s\n' "$2" > "$1.tmp" && sync "$1.tmp" && mv -T -- "$1.tmp" "$1" && sync "${1%/*}"; }

[[ $root == /home/m53/JEPA-jepa-gaussian-repair-20261209 && $job == "$root/logs/jepa-gaussian-repair/jr03-prep/$session" ]]
[[ $session =~ ^[0-9a-f-]{36}$ && $cg == */"$slice/$unit" && -r $cg/cgroup.procs ]]
[[ $(sha "$coord/coordination.json") == "$registry_sha" && $(sha "$coord/GO-JR03-PREP-AMENDMENT-3.json") == "$go_sha" ]]
[[ $(sha "$coord/coordination.jr03-prep-amendment-2.json") == "$previous_registry_sha" ]]
jq -e --arg thread "$CODEX_THREAD_ID" --arg previous "$previous_registry_sha" --arg rotation_previous "$rotation_previous_sha" --arg go "$go_sha" '
    .threads.jr==$thread and (.jr03_preparation | .authorized_thread==$thread and .active_amendment=="amendment_3"
        and (.amendment_3 | .sha256==$go and .previous_coordination_sha256==$previous))
    and (.thread_rotation_history[-1] | .current.jr==$thread and .previous_coordination_sha256==$rotation_previous)
' "$coord/coordination.json" >/dev/null
[[ $(sha "$job/reservation.json") == "$reservation_sha" && ! -L $job/reservation.json ]]
jq -e --arg thread "$CODEX_THREAD_ID" --arg sid "$session" --arg unit "$unit" --arg go "$go_sha" --arg registry "$registry_sha" '
    .thread==$thread and .session==$sid and .unit==$unit and .go_sha256==$go and .coordination_sha256==$registry
    and .state=="RESERVED" and (.phase=="RED" or .phase=="GREEN")
' "$job/reservation.json" >/dev/null
phase=$(jq -er .phase "$job/reservation.json")
token=$(jq -er .token "$job/reservation.json")
[[ $(systemctl --user show "$unit" -p CPUQuotaPerSecUSec --value) == 8s ]]
cpu_enforcement=cgroup_quota
cpu_fallback=
if [[ -r $cg/cpu.max ]]; then
    read -r quota period < "$cg/cpu.max"
    [[ $quota =~ ^[0-9]+$ && $period =~ ^[0-9]+$ ]]
    (( quota == 8 * period ))
else
    [[ $(nproc) == 8 ]]
    cpu_enforcement=eight_cpu_affinity
    cpu_fallback=$(awk '$1=="Cpus_allowed_list:" {print $2}' /proc/self/status)
    [[ $cpu_fallback =~ ^[0-9,-]+$ ]]
fi
[[ $(sha "$0") == "$(jq -er .worker_sha256 "$job/reservation.json")" ]]
[[ $(sha "$job/sources.sha256") == "$(jq -er .sources_sha256 "$job/reservation.json")" ]]
sha256sum --check --strict --quiet "$job/sources.sha256"

systemctl --user set-property --runtime "$slice" CPUAccounting=yes CPUQuota=800% MemoryAccounting=yes MemoryMax=8G
[[ -f $lock && ! -L $lock && -O $lock && ! -e /proc/$$/fd/9 ]]
exec 9< "$lock"
flock -xn -E 75 9
[[ $(sha "$coord/coordination.json") == "$registry_sha" ]]
(set -o noclobber; : > "$job/job.started")
started=$EPOCHSECONDS
scratch="/var/tmp/jepa-jr-prep-$session"
child=
sampler=
interrupted=0

terminate() {
    interrupted=143
    if [[ -n $child ]]; then kill -TERM "$child" 2>/dev/null || :; fi
}

drained() {
    local peer event value
    local -a members=()
    mapfile -t members < "$cg/cgroup.procs" || return 1
    [[ ${#members[@]} == 1 && ${members[0]} == "$$" ]] || return 1
    for peer in "$budget_cg"/*/cgroup.events "$cg"/*/cgroup.events; do
        [[ -f $peer && $peer != "$cg/cgroup.events" ]] || continue
        while read -r event value; do
            if [[ $event == populated && $value != 0 ]]; then return 1; fi
        done < "$peer"
    done
}

external_bytes() {
    local total=0 external_root bytes
    if [[ -d $scratch ]]; then total=$(du -sb -- "$scratch" | cut -f1); fi
    while IFS= read -r -d '' external_root; do
        if bytes=$(du -sb -- "$external_root" 2>/dev/null | cut -f1); then total=$((total + bytes)); fi
    done < <(find /var/tmp -maxdepth 1 -type d -name 'jepa-jr-*' ! -path "$scratch" -newer "$job/job.started" -print0)
    printf '%s\n' "$total"
}

finish() {
    local rc=$? cpu peak retained external_peak callback notification item digest receipts nested=0
    trap - EXIT
    set +e
    if [[ -n $sampler ]]; then
        kill -TERM "$sampler" 2>/dev/null
        wait "$sampler"
    fi
    until drained; do sleep .1; done
    if (( interrupted )); then rc=$interrupted; fi
    cpu=$(awk '$1=="usage_usec" {print $2}' "$budget_cg/cpu.stat")
    peak=$(<"$budget_cg/memory.peak")
    [[ $cpu =~ ^[0-9]+$ && $peak =~ ^[0-9]+$ ]] || exit 74
    retained=$(external_bytes)
    printf '%s\n' "$retained" >> "$job/disk.samples"
    external_peak=$(awk '$1>peak {peak=$1} END {print peak+0}' "$job/disk.samples")
    if [[ -f $job/fixture-units.log ]]; then nested=$(wc -l < "$job/fixture-units.log"); fi
    if (( external_peak == 0 || external_peak + $(du -sb -- "$job" | cut -f1) > 2147483648 )); then rc=78; fi
    receipts=$(
        for item in sources.sha256 environment.log pytest.log junit.xml job.preflight fixture-units.log disk.samples; do
            if [[ -f $job/$item ]]; then
                digest=$(sha "$job/$item")
                printf '%s\t%s\n' "$item" "$digest"
            fi
        done | jq -Rn '[inputs|split("\t")|{key:.[0],value:.[1]}]|from_entries'
    )
    atomic "$job/job.receipt.json" "$(jq -nc --arg session "$session" --arg token "$token" --arg unit "$unit" \
        --arg phase "$phase" --arg reservation_sha256 "$reservation_sha" --arg scratch "$scratch" \
        --argjson exit "$rc" --argjson cpu_usage_us "$cpu" --argjson memory_peak_bytes "$peak" \
        --argjson wall_seconds "$((EPOCHSECONDS-started))" --argjson disk_external_retained_bytes "$retained" \
        --argjson disk_external_peak_bytes "$external_peak" --argjson isolated_units "$nested" --arg cpu_enforcement "$cpu_enforcement" \
        --argjson sha256 "$receipts" '{schema:1,$session,$token,$unit,$phase,$reservation_sha256,$exit,
          drained:true,ledger:"CLOSED",fd9:"HELD_DURING_RUN",$cpu_usage_us,$memory_peak_bytes,$wall_seconds,
          $scratch,$disk_external_retained_bytes,$disk_external_peak_bytes,disk_external_peak_method:"sampled_apparent_bytes_250ms",
          $isolated_units,cpu_quota_percent:800,$cpu_enforcement,$sha256}')" &&
        atomic "$job/job.exit" "$rc" || exit 74
    exec 9>&-
    timeout --kill-after=3s 30s codex queue --resume --thread "$CODEX_THREAD_ID" \
        --message "JR03 PREP $phase $session token=$token exit=$rc receipt=$job/job.receipt.json" > "$job/job.callback" 2>&1
    callback=$?
    notification=MANUAL_FALLBACK
    if (( callback == 0 )) && ! grep -qiE 'warn|failed|error' "$job/job.callback"; then notification=QUEUE_REQUESTED; fi
    atomic "$job/job.notification" "$(jq -nc --arg status "$notification" --argjson queue_exit "$callback" '{$status,$queue_exit}')"
    exit "$rc"
}

trap terminate TERM
trap finish EXIT
[[ $(realpath -e /var/tmp) == /var/tmp && $(git -C /var/tmp rev-parse --is-inside-work-tree 2>/dev/null || :) != true ]]
mkdir -m 0700 -- "$scratch"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42 MPLBACKEND=Agg
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 CUDA_VISIBLE_DEVICES=
unset PYTHONPATH PYTHONHOME PYTHONSAFEPATH PYTHONPYCACHEPREFIX
export JR03_PREP_SLICE="$slice" JR03_PREP_JOB="$job" JR03_PREP_CPU_FALLBACK="$cpu_fallback"
mkdir -m 0700 -- "$scratch/bin"
printf '%s\n' '#!/usr/bin/bash' 'set -euo pipefail' \
    'for arg in "$@"; do if [[ $arg == --unit=* ]]; then printf "%s\n" "${arg#--unit=}" >> "$JR03_PREP_JOB/fixture-units.log"; fi; done' \
    'properties=()' 'if [[ -n $JR03_PREP_CPU_FALLBACK ]]; then properties+=(--property="CPUAffinity=$JR03_PREP_CPU_FALLBACK"); fi' \
    'exec /usr/bin/systemd-run --slice="$JR03_PREP_SLICE" "${properties[@]}" "$@"' > "$scratch/bin/systemd-run"
chmod 0500 -- "$scratch/bin/systemd-run"
export PATH="$scratch/bin:$PATH"
atomic "$job/job.preflight" "SHA=PASS FD9=HELD BASETEMP=$scratch/pytest PRIVATE_PARENT_MODE=0700 CPU_QUOTA_PERCENT=800 SLICE=$slice"
external_bytes > "$job/disk.samples"
(while sleep .25; do external_bytes || :; done) 9>&- >> "$job/disk.samples" &
sampler=$!
python="$root/.venv/bin/python"
"$python" -B -c 'import sys, numpy, scipy, torch; found=(sys.version.split()[0], numpy.__version__, scipy.__version__, torch.__version__, torch.cuda.is_available()); print(found); sys.exit(0 if found==("3.12.9","2.4.4","1.17.1","2.14.1",False) else 78)' > "$job/environment.log" 2>&1
tests=(tests/test_jr03_diagnostic.py)
if [[ $phase == GREEN ]]; then
    tests+=(tests/test_jr_gaussian_runtime.py tests/test_jr_gaussian_eval.py tests/test_jr_gaussian_models.py
            tests/test_jr_gaussian_data.py tests/test_jepa_gaussian_adapter.py::test_masked_returns_never_reach_context_and_target_shares_visible_factor)
else
    tests+=(-k 'jr03_i1 or jr03_i2')
fi
(exec prlimit --fsize=16777216:16777216 -- "$python" -B -m pytest -q --tb=short -p no:cacheprovider \
    --basetemp "$scratch/pytest" --junitxml "$job/junit.xml" "${tests[@]}") 9>&- > "$job/pytest.log" 2>&1 &
child=$!
rc=0
while :; do
    wait "$child" && rc=0 || rc=$?
    if (( !interrupted )) || ! kill -0 "$child" 2>/dev/null; then break; fi
done
exit "$rc"
~~~
