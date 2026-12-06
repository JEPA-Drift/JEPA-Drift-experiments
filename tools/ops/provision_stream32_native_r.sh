#!/usr/bin/bash
set -euo pipefail

if [[ ${1-} == --install ]]; then
    printf 'P0_INSTALL_NOT_AUTHORIZED\n' >&2
    exit 2
fi
if [[ $# != 3 || $1 != --dry-run || $2 != --workspace ]]; then
    printf 'usage: %s --dry-run --workspace /tmp/<fixture-directory>\n' "${0##*/}" >&2
    exit 2
fi

workspace=$(realpath -e -- "$3")
if [[ $3 != "$workspace" || $workspace != /tmp/* || ! -d $workspace || ! -O $workspace ]]; then
    printf 'P0_DRY_RUN_REQUIRES_CANONICAL_PRIVATE_TMP_WORKSPACE\n' >&2
    exit 78
fi
prefix=$workspace/stream-32-native-r
if [[ -e $prefix || -L $prefix ]]; then
    printf 'P0_DRY_RUN_PREFIX_ALREADY_PRESENT\n' >&2
    exit 78
fi

/usr/bin/jq -n --arg prefix "$prefix" '{
    stage: "P0_DRY_RUN", state: "PLANNED",
    channel: "https://conda.anaconda.org/conda-forge", network: "OFF", install: "OFF", prefix: $prefix,
    budget: {cpu_s: 1200, wall_s: 2400, memory_bytes: 4294967296, disk_bytes: 4294967296, download_bytes: 1610612736},
    directories: ["env", "pkgs", "lib-official", "lib-p1", "lib-p2", "lib-p1p2", "src", "locks", "attest", "tmp"],
    private_environment: {CONDA_PKGS_DIRS: ($prefix + "/pkgs"), HOME: ($prefix + "/tmp/home"), TMPDIR: ($prefix + "/tmp")},
    package_constraints: {r_base_minimum: "4.3", explicit_build_pins: ["r-base", "r-mass", "libblas", "openblas"]},
    evidence: ["explicit_md5_lock", "local_sysbreak_archive_sha256", "sessionInfo", "La_library", "La_version", "extSoftVersion", "file_and_network_trace"],
    isolation: {provision_trace: ["strace", "-f", "-e", "trace=%file,%network"], subsequent_network: "OFF", subsequent_prefix: "READ_ONLY"}
}'
