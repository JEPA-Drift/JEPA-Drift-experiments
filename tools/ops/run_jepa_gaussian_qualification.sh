#!/usr/bin/bash
set -euo pipefail
umask 077

root=$(pwd -P)
case "$root" in
    /home/m53/JEPA-jepa-gaussian-20261208) ;;
    *) exit 64 ;;
esac
job=${1:?qualification job directory required}
suite=${2:-adapter}
case "$suite" in
    adapter) test_files=(tests/test_jepa_gaussian_adapter.py) ;;
    run) test_files=(tests/test_jepa_gaussian_run.py tests/test_jepa_gaussian_eval.py) ;;
    cli) test_files=(tests/test_jepa_gaussian_cli.py tests/test_jepa_gaussian_state.py) ;;
    profile) test_files=(tests/test_jepa_gaussian_profile.py tests/test_jepa_gaussian_budget.py) ;;
    final)
        test_files=(tests/test_jepa_gaussian*.py
            tests/test_ca_tjepa.py::test_mask_share_bounds
            tests/test_ca_tjepa.py::test_ema_momentum_schedule
            tests/test_ca_tjepa.py::test_parity_exact
            tests/test_ca_tjepa.py::test_checkpoint_integrity
            tests/test_pca_info_online.py::test_online_masks_predictable
            tests/test_pca_info_online.py::test_online_masks_match_scalar_reference
            tests/test_pca_info_online.py::test_masked_scan_bruteforce
            tests/test_pca_info_online.py::test_cp_bounds_and_null_tristate)
        ;;
    *) exit 64 ;;
esac
[[ $job == "$root"/logs/jepa_gaussian/qualification.* && -d $job && $(realpath -e -- "$job") == "$job" ]]
[[ -n ${THREAD_ID:-} && -r $job/sources.sha256 ]]
lock=/home/m53/JEPA-Drift-experiments/logs/.jepa_execution.lock
python=$root/.venv/bin/python
cg=$(sed -n 's/^0:://p' /proc/self/cgroup)
[[ $cg == */jepa-j-*.service && -r /sys/fs/cgroup$cg/cgroup.procs ]]
locked=0

finish() {
    local rc=$? pid callback directory_sha artifact_hashes name value
    local -a members
    trap - EXIT TERM
    set +e
    if (( locked )); then
        if ! mapfile -t members < "/sys/fs/cgroup$cg/cgroup.procs"; then rc=74; fi
        for pid in "${members[@]}"; do
            if [[ $pid != "$$" ]]; then rc=74; fi
        done
        if (( rc == 74 )); then
            printf 'DRAIN_UNVERIFIED\n' > "$job/job.notification"
        else
            printf 'DRAINED\n' >> "$job/job.preflight"
            exec 9>&-
        fi
    fi
    directory_sha=$(sha256sum -- "$job/sources.sha256")
    artifact_hashes=$(
        for name in environment.log pytest.log qualification.json resume.json resource_profile.json profile.stderr; do
            if [[ -f $job/$name ]]; then
                value=$(sha256sum -- "$job/$name")
                printf '%s\t%s\n' "$name" "${value%% *}"
            fi
        done | jq -Rn '[inputs | split("\t") | {key:.[0],value:.[1]}] | from_entries'
    )
    jq -nc --arg job "${job##*/}" --arg source_manifest "${directory_sha%% *}" --argjson exit "$rc" \
        --argjson artifacts "$artifact_hashes" '{schema:1,$job,$source_manifest,$exit,$artifacts}' \
        > "$job/job.receipt.json.tmp" && \
        mv -T -- "$job/job.receipt.json.tmp" "$job/job.receipt.json" || rc=74
    printf '%s\n' "$rc" > "$job/job.exit.tmp" && mv -T -- "$job/job.exit.tmp" "$job/job.exit" || rc=74
    if (( rc != 74 )); then
        timeout 12s codex queue --resume --thread "$THREAD_ID" \
            --message "JEPA qualification ${job##*/} exit=$rc receipt=$job/job.receipt.json" \
            > "$job/job.callback" 2>&1
        callback=$?
        if (( callback == 0 )) && ! rg -qi 'warn|failed|error' "$job/job.callback"; then
            printf 'QUEUE_REQUESTED exit=%s\n' "$callback" > "$job/job.notification"
        else
            printf 'MANUAL_FALLBACK exit=%s\n' "$callback" > "$job/job.notification"
        fi
    fi
    exit "$rc"
}

trap finish EXIT
trap 'exit 143' TERM
sha256sum --status -c "$job/sources.sha256"
[[ -f $lock && ! -L $lock ]]
exec 9<"$lock"
flock -w 120 -x -E 75 9
locked=1
basetemp=$(mktemp -d /var/tmp/jepa-qualification.XXXXXXXX)
printf 'SHA=PASS FD9=HELD basetemp=%s\n' "$basetemp" > "$job/job.preflight"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42 MPLBACKEND=Agg
"$python" -B -c 'import sys,numpy,scipy,torch; print(sys.version.split()[0],numpy.__version__,scipy.__version__,torch.__version__,torch.cuda.is_available(),torch.__file__); sys.exit(0 if torch.__version__=="2.14.1" and not torch.cuda.is_available() else 1)' > "$job/environment.log" 2>&1
"$python" -B -m pytest --basetemp "$basetemp" -p no:cacheprovider -q "${test_files[@]}" > "$job/pytest.log" 2>&1
if [[ $suite == cli || $suite == final ]]; then
    "$python" -B -m experiments.jepa_gaussian --mode qualification --output-dir "$job/stage" \
        > "$job/qualification.json" 2> "$job/qualification.stderr"
    "$python" -B -m experiments.jepa_gaussian --mode qualification --output-dir "$job/stage" --resume \
        > "$job/resume.json" 2> "$job/resume.stderr"
    cmp -- "$job/qualification.json" "$job/resume.json"
fi
if [[ $suite == profile ]]; then
    "$python" -B -m experiments.jepa_gaussian_profile --job "$job" \
        > "$job/resource_profile.json.tmp" 2> "$job/profile.stderr"
    jq -e '.schema == "jepa_gaussian/resource_profile/1" and .status == "MEASURED"' \
        "$job/resource_profile.json.tmp" > /dev/null
    mv -T -- "$job/resource_profile.json.tmp" "$job/resource_profile.json"
fi
