"""Stream 32-D6 independent PRE_ALT and ALT audit using declared source and replay primitives."""
import argparse
import contextlib
import dataclasses
import datetime
import hashlib
import itertools
import json
import math
import os
import re
import stat
import sys
import uuid
from collections.abc import Mapping
from fractions import Fraction
from pathlib import Path

import numpy as np
from scipy.stats import beta as beta_law

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from experiments import pca_info_online_d6 as d6
from experiments.pca_info_online import tango_interval

SCHEMA = "pca_info_online/d6/1"
AUTHORITY_SCHEMA = "pca_info_online/d6/authority/1"
FREEZE_SCHEMA = "pca_info_online/d6/source-freeze/1"
STREAM = "32-d6"
BASE_GIT = "519eaf5f3e229e0ca02e951955e58c804571f10d"
SELF_REL = "tools/ops/audit_stream32_d6.py"
PRODUCER_REL = "experiments/pca_info_online_d6.py"
CODE_PINS = (
    "experiments/pca_info_online_d6.py", "experiments/pca_info_online.py", "experiments/pca_drift_benchmark.py",
    "jepadrift/__init__.py", "jepadrift/pipelines.py", "jepadrift/data_loader/__init__.py",
    "jepadrift/data_loader/sp500.py", "jepadrift/stats/__init__.py", "jepadrift/stats/covariance.py",
    "tools/ops/stream32_d6_runtime.py", "tools/ops/run_stream32_d6.sh")
D3_PANEL, SYNTHETIC_PANEL = "D3_239", "SYNTHETIC_FIXTURE"
SCOPES = {D3_PANEL: "D6_CAMPAIGN", SYNTHETIC_PANEL: "SYNTHETIC_QUALIFICATION"}
EXECUTION_STAGES = {"D6_RUN_GO": D3_PANEL, "RUNTIME_GO": SYNTHETIC_PANEL}
RESUME_STAGE = "RESUME_GO"
D3_SCOPE = "HASH_ONLY_SEVEN_PRE2020_D3_239_BLOCKS_AFTER_READER_FIXTURE"
FIXTURE_SCOPE = "SYNTHETIC_QUALIFICATION_FIXTURE"
CANONICAL_BYTES = "<f8 C-order"
FIXTURE_CAPSULE = "source_freeze.json"
D3_ROOT, D3_DOMAIN = 323601, 0x44360001
REAL_PROFILES = ("D6_PRIMARY_DESCRIPTIVE", "D6_REDUCED_DESCRIPTIVE")
QUAL_PROFILE = re.compile(r"qual-[a-z0-9]+(?:-[a-z0-9]+)*")
SIGNED_AT = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?Z")
SIGNATURE = re.compile(r"[!-~](?:[ -~]{0,254}[!-~])?")
HEX = re.compile(r"[0-9a-f]{64}")
ENV_VARIABLES = {"OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1",
                 "MKL_CBWR": "COMPATIBLE", "PYTHONHASHSEED": "42", "MPLBACKEND": "Agg"}
STAGES = ("SETUP", "DEV", "CAL", "HOLD", "ALT_NULL", "ALT", "FINAL")
ALT_STAGES = STAGES[:6]
PRE_ALT_STAGES = STAGES[:5]

AUTHORITY_FIELDS = frozenset(("schema_version", "stage", "decision", "state", "stream", "worktree", "base_git",
                              "scope", "profile", "design_id", "envelope_sha256", "input_sha256", "seed_plan_sha256",
                              "phases", "resume", "token", "researcher_signature", "signed_at_utc"))
RESUME_FIELDS = frozenset(("journal_sha256", "journal_entries"))
DESCRIPTOR_FIELDS = frozenset(("schema_version", "profile", "base_git", "source_hashes", "environment",
                               "calendar_sha256", "assets_sha256", "splits_sha256", "input_block_sha256",
                               "seed_plan_sha256", "science", "envelope"))
SOURCE_HASH_FIELDS = frozenset(("config_sha256", "source_freeze_sha256", "panel", "fixture_recipe_sha256", "code"))
SCIENCE_SECTIONS = ("scope", "monitor", "drift", "seed", "inference", "diagnostics")
SIGNED_SOURCE = ("calendar_sha256", "assets_order_sha256", "splits_sha256")
SOURCE_PROVENANCE = (*SIGNED_SOURCE, "manifest_sha256", "calendar_manifest_sha256", "returns_manifest_sha256")
FIXTURE_FREEZE_FIELDS = frozenset(("schema_version", "panel", "base_git", "scope", "canonical_bytes",
                                   "fixture_recipe_sha256", "input_block_sha256", "source"))
D3_FREEZE_FIELDS = frozenset(("schema_version", "base_git", "scope", "canonical_bytes", "config_sha256",
                              "technical_go_sha256", "reader_fixture_log_sha256", "reader_source_sha256",
                              "input_block_sha256", "source"))
JOURNAL_FIELDS = frozenset(("schema_version", "object", "design_id", "index", "previous_sha256", "stage", "kind",
                            "files", "authority_sha256"))
DIGEST_FIELDS = frozenset(("sha256", "bytes"))
REQUEST_FIELDS = frozenset(("schema_version", "object", "design_id", "profile", "phases", "journal_sha256",
                            "journal_entries", "alt_null_prefix_sha256", "n_alt"))
SEAL_FIELDS = frozenset(("schema_version", "object", "design_id", "request_sha256", "phases", "journal_sha256",
                         "alt_null_prefix_sha256", "verdict", "auditor_sha256", "checks"))
PRE_ALT_CHECKS = ("CALENDAR_RECONSTRUCTED", "SEED_DOMAINS_RECONSTRUCTED", "FITS_RECONSTRUCTED", "NOISE_RECONSTRUCTED",
                  "DEV_AND_ALIASES_INDEPENDENT", "CAL_GLOBAL", "NULLS_AND_PAIRINGS", "NULL_STATUSES",
                  "RESOURCE_LIMITS", "UPSTREAM_INVENTORY")
REQUEST_OBJECT, SEAL_OBJECT, VERDICT = "pre_alt_request", "pre_alt_seal", "PASS"
PHASE_FIELDS = frozenset(("schema_version", "design_id", "phase", "upstream_sha256", "partitions", "derived_sha256"))
PARTITION_FIELDS = ("name", "phase", "family", "first", "count", "npz_sha256", "json_sha256")
ALT_NULL_PART = ("name", "first", "count", "npz_sha256", "json_sha256")
SIDECAR_FIELDS = frozenset(("schema_version", "design_id", "phase", "source_block_id", "source_dates_sha256",
                            "seed_role", "family_code", "first_replicate", "count", "fit_sha256", "ref_sha256",
                            "upstream_sha256", "effective_cell_ids", "calibration_ids", "npz_sha256", "arrays",
                            "pairing_sha256"))
FRAME_ARRAYS = ("mean", "center", "sigma", "shrinkage", "lam", "vectors", "whitening")
RECORD_ARRAYS = ("maxima", "first", "mask_bits", "start_abs", "start_stratum", "sign_sha256", "noise_sha256", "delta",
                 "delta_sha256")
DESCRIPTOR_FILE, JOURNAL_DIR, PHASE_FILE, DERIVED_FILE = "descriptor.json", "journal", "PHASE.json", "DERIVED.json"
PRE_ALT_DIR, REQUEST_FILE, SEAL_FILE = "PRE_ALT", "request.json", "seal.json"
SOURCE_DIRECTORY, SOURCE_MANIFEST = "data/derived/d3_239", "data/derived/MANIFEST.json"
SOURCE_FILES = {"calendar_file": "dates.npy", "assets_file": "assets.json", "splits_file": "splits.yaml",
                "returns_file": "ret_wide.npy"}

N_ASSETS, HORIZON, K = 239, 250, 20
FIRST_DISALLOWED_ROW, FIRST_DISALLOWED_DAY, EMBARGO = 5031, "2020-01-01", 65
ROLES = ("REF", "FIT", "DEV_NULL", "DEV_ALT", "CAL", "HOLD", "ALT_BUNDLE")
FRAME_ROLES = ("REF", "FIT")
PATH_ROLES = ("DEV_NULL", "DEV_ALT", "CAL", "HOLD", "ALT_BUNDLE")
SIGNED_CALENDAR = {
    "REF": ("pretrain", 1256, 1756, "2005-01-03", "2006-12-26"),
    "FIT": ("pretrain", 1821, 2571, "2007-04-03", "2010-03-24"),
    "DEV_NULL": ("pretrain", 2636, 2936, "2010-06-28", "2011-09-01"),
    "DEV_ALT": ("pretrain", 3001, 3301, "2011-12-06", "2013-02-15"),
    "CAL": ("pretrain", 3366, 3766, "2013-05-22", "2014-12-19"),
    "HOLD": ("calib", 4090, 4490, "2016-04-07", "2017-11-03"),
    "ALT_BUNDLE": ("calib", 4555, 4955, "2018-02-09", "2019-09-12"),
}
SEED_ROLES = {"DEV_NULL": 1, "DEV_ALT": 2, "CAL": 3, "HOLD": 4, "ALT_BUNDLE": 5, "BOOTSTRAP": 6}
SUBDOMAINS = {"START": 1, "SIGN": 2, "DIRECTION": 3, "RESAMPLE": 4}
FAMILIES = {"F0_ISOTROPIC_RESIDUAL": 1, "F1_TAIL_RESIDUAL": 2, "F2_STRUCTURED_RESIDUAL": 3, "F_HEAD_RESIDUAL": 4}
FAMILY_SUPPORT = {"F0_ISOTROPIC_RESIDUAL": None, "F1_TAIL_RESIDUAL": (18, 19, 20, 21),
                  "F2_STRUCTURED_RESIDUAL": (3, 9, 17, 21), "F_HEAD_RESIDUAL": (2, 3, 4, 5)}
POLICIES = ("ONLINE_INFO_MIX_W128", "ONLINE_PREFIX_MIX_W128", "FULL_K")
SHORT = dict(zip(POLICIES, ("INFO", "PREFIX", "FULL_K")))
MULTIPLIERS = (1, 4, 16, 64)
ALPHA, ALPHA_EXACT = 0.05, Fraction(1, 20)
I_STAR, RTOL, ATOL, EIGENGAP_MIN, HEAD_GEOMETRY_MIN = 0.25, 1e-10, 1e-12, 1e-10, 0.8
WINDOW, GAMMA_M, STRATA = 128, 504, 4
NULL_LIMIT, CP_TAIL = 0.06, 0.05
CAL_RULE, DEV_TIE_RULE = "GE_NEXTAFTER", "EXACT_RMST_NUMERATOR_THEN_SMALLEST_MULTIPLIER"
DEV_READING, RANK_READING = "DEV_SELECTION_ONLY", "MARGINAL_RANK_BOUND_SAME_CAL_BLOCK"
STATUSES = ("NULL_VALIDATED", "NULL_INCONCLUSIVE", "NULL_FAILED")
SIZE_KEYS = {"DEV_NULL": "DEV_NULL", "DEV_ALT": "DEV_ALT_PER_FAMILY", "CAL": "CAL", "HOLD": "HOLD",
             "ALT_NULL": "ALT_NULL", "ALT": "ALT_PER_FAMILY"}
SEED_ROLE_OF = {"DEV_NULL": "DEV_NULL", "DEV_ALT": "DEV_ALT", "CAL": "CAL", "HOLD": "HOLD", "ALT_NULL": "ALT_BUNDLE"}
STAGE_SUBS = {"SETUP": FRAME_ROLES, "DEV": ("DEV_NULL", "DEV_ALT"), "CAL": ("CAL",), "HOLD": ("HOLD",),
              "ALT_NULL": ("ALT_NULL",), "ALT": ("ALT",)}
DERIVED_STAGES = frozenset(("DEV", "CAL"))
NULL_SUBS = ("HOLD", "ALT_NULL")
MASKED_SUBS, DIRECTED_SUBS = (*NULL_SUBS, "ALT"), ("DEV_ALT", "ALT")
LOGICAL_CELLS = tuple((prior, policy) for prior in ("COMMON", "DEV") for policy in POLICIES)
_I, _P, _F = POLICIES
PAIRS = tuple(((a, pa), (b, pb)) for a, pa, b, pb in (
    ("COMMON", _I, "COMMON", _P), ("DEV", _I, "DEV", _P), ("COMMON", _I, "COMMON", _F), ("DEV", _I, "DEV", _F),
    ("DEV", _I, "COMMON", _I), ("DEV", _P, "COMMON", _P), ("DEV", _F, "COMMON", _F),
    ("COMMON", _P, "COMMON", _F), ("DEV", _P, "DEV", _F)))

FILE_MAX = 52_428_800
PARTITION_ROWS_MAX, SCAN_BATCH_MAX, COHORT_MAX = 1000, 128, 10_000
NPZ_MEMBER_OVERHEAD, NPZ_ARCHIVE_OVERHEAD = 2048, 64
JOURNAL_ENTRIES_MAX = 1_000_000
AUTHORITY_MAX = JOURNAL_MAX = 1 << 16
METADATA_MAX, PRE_ALT_MAX = 1 << 24, 1 << 12
FORBIDDEN_OUTPUT_ROOTS = ("results", "figures", "data", "prompts")

REPLAY_PRIMITIVES = {
    "codecs": ("_open_dir", "_dir_at", "_read_at", "_read_regular", "_json_object", "_config", "canonical_json",
               "npz_arrays", "npz_bytes", "read_fair", "fair_bytes"),
    "source_reader": ("validate_spec", "inspect_sources", "role_block"),
    "numeric_kernels": ("fit_frame", "cohort_batch", "path_scores", "scan_cells"),
    "diagnostic_kernels": ("series_stats", "pooled_acf", "abs_tail", "abs_quantiles", "projection", "_qhat_bias"),
    "storage": ("_publish",),
}
HISTORICAL_PRIMITIVES = ("tango_interval",)
NEVER_CALLED = (
    "_drive", "_load", "load_phase", "_compose_candidate", "run_phase", "_derive", "_derive_null", "_produce",
    "_reload_frame", "_reload_record", "_encode", "_encode_frame", "_encode_record", "_sidecar", "_schedule",
    "dev_plan", "dev_thresholds", "dev_choice", "effective_plan", "calibrate_cal", "rank_calibration", "cell_id",
    "common_s2", "null_block", "null_checks", "null_statuses", "fpr_pairs", "fpr_gate", "alt_null_prefix_sha256",
    "alt_prefix", "seed_plan", "seed_words", "draw_paths", "draw_directions", "verify_authority", "describe",
    "inspect_staging", "open_staging", "_inspect", "_read_journal", "_pre_alt_binding", "check_pre_alt_seal",
    "accept_pre_alt_seal", "verify_pre_alt_seal", "write_candidate", "publish", "load_role", "_alt_context",
    "_alt_null_partition", "_alt_pairing_sha256", "_derive_alt", "_check_prefix", "_stored_seal", "alt_family",
    "bootstrap_sums", "alt_inference", "check_candidate", "inspect_candidate", "check_alt_audit", "cal_block",
    "null_reading", "head_geometry", "calibration_rows", "dev_summary_rows", "inference_tables", "pair_label",
    "cell_calibration", "start_strata", "start_stratum", "_logical_map", "_percentile", "_median", "_sides",
    "projection_rows", "geometry_rows", "selection_rows", "_selection_counters", "background_batch",
    "_background_rows", "background_summary", "_moment_rows", "_witness_rows", "_diag", "_tail_keep",
    "_realization_bytes", "export_manifest", "_seal", "_candidate_tree", "_candidate_body", "_file_digests",
    "_published_candidate", "_staged_candidate", "_final_listing", "_check_auditor", "_check_publication",
    "_check_published", "reconcile_publication")
PARITY_CONSTANTS = (
    "SCHEMA_VERSION", "BASE_GIT", "STAGES", "AUDITOR_REL", "CODE_DEPENDENCIES", "SIGNED_BLOCKS", "AUTHORITY_KEYS",
    "DESCRIPTOR_KEYS", "JOURNAL_KEYS", "PRE_ALT_REQUEST_KEYS", "PRE_ALT_SEAL_KEYS", "PRE_ALT_CHECKS",
    "PHASE_RECORD_KEYS", "PARTITION_RECORD_KEYS", "SIDECAR_KEYS", "POLICIES", "FAMILY_CODES", "SEED_ROLES",
    "SUBDOMAINS", "DEV_MULTIPLIERS", "FILE_MAX", "PARTITION_ROWS_MAX", "SCAN_BATCH_MAX", "ALT_NULL_PARTITION_KEYS",
    "WITNESS_PATHS", "ACF_LAGS", "ABS_LEVELS", "BACKGROUND_PHASES", "REPO", "__file__", "ALT_CHECKS",
    "ALT_AUDIT_KEYS", "ALT_AUDIT_OBJECT", "ALT_AUDIT_MAX_BYTES", "ALT_AUDIT_VERDICT", "CANDIDATE_KEYS", "CANDIDATE_FILES",
    "CANDIDATE_NAMES", "CANDIDATE_OBJECT", "CANDIDATE_MAX_BYTES", "REALIZATION_OBJECT", "FAIR_LINEAGE", "TABLES")


class PreAltAuditError(ValueError):
    """Fail-closed refusal of an audit pass; ``check`` names the gate (AUTHORITY, IDENTITY, OUTPUT or a check)."""

    def __init__(self, check, message):
        super().__init__(f"{check}: {message}")
        self.check = check


@dataclasses.dataclass(frozen=True)
class PreAltAudit:
    """A PASS: exact canonical seal bytes, their SHA-256, the raw request SHA-256 and canonical evidence bytes."""
    seal: bytes
    seal_sha256: str
    request_sha256: str
    evidence: bytes = dataclasses.field(repr=False)


_CAUGHT = (ValueError, ArithmeticError, LookupError, TypeError, OSError, np.linalg.LinAlgError)


def _fail(check, message):
    raise PreAltAuditError(check, message)


@contextlib.contextmanager
def _gate(check, what):
    try:
        yield
    except PreAltAuditError:
        raise
    except _CAUGHT as exc:
        raise PreAltAuditError(check, f"{what}: {exc}") from exc


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _hex(value):
    return type(value) is str and HEX.fullmatch(value) is not None


def _int(value):
    return type(value) is int


def _canon(obj):
    return d6.canonical_json(obj)


def _canon_sha(obj):
    return _sha(d6.canonical_json(obj))


def _sealed(body):
    return {**body, "sha256": _canon_sha(body)}


def _json(data, what, limit, check):
    with _gate(check, what):
        return d6._json_object(data, what, limit)


def _utc(value):
    if type(value) is not str or not SIGNED_AT.fullmatch(value):
        return False
    try:
        datetime.datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ" if len(value) == 20 else "%Y-%m-%dT%H:%MZ")
    except ValueError:
        return False
    return True


def _uuid4(value):
    try:
        parsed = uuid.UUID(value) if type(value) is str else None
    except ValueError:
        parsed = None
    return parsed is not None and parsed.version == 4 and str(parsed) == value


def _first_diff(found, expected, path="$"):
    if type(found) is dict and type(expected) is dict:
        for key in sorted(set(found) | set(expected)):
            if key not in found or key not in expected:
                return f"{path}.{key}"
            diff = _first_diff(found[key], expected[key], f"{path}.{key}")
            if diff:
                return diff
        return None
    if type(found) is list and type(expected) is list:
        if len(found) != len(expected):
            return f"{path}[len]"
        for index, (a, b) in enumerate(zip(found, expected)):
            diff = _first_diff(a, b, f"{path}[{index}]")
            if diff:
                return diff
        return None
    return None if type(found) is type(expected) and found == expected else path


def _same(data, expected, check, what):
    """Compare staged JSON bytes with the canonical bytes of an independently rebuilt object; name the first diff."""
    with _gate(check, what):
        canonical = _canon(expected)
    if data == canonical:
        return data
    try:
        found = json.loads(data)
    except (ValueError, UnicodeDecodeError):
        _fail(check, f"{what}: unreadable JSON against the independent replay")
    where = _first_diff(found, json.loads(canonical)) or "canonical bytes"
    _fail(check, f"{what}: {where} differs from the independent replay")


def _same_arrays(found, expected, check, what, source="replay"):
    if list(found) != list(expected):
        _fail(check, f"{what}: closed array list or order differs from the independent {source}")
    for name, value in expected.items():
        array = found[name]
        if (not isinstance(value, np.ndarray) or array.dtype.str != value.dtype.str or array.shape != value.shape
                or not np.array_equal(np.ascontiguousarray(array).view(np.uint8),
                                      np.ascontiguousarray(value).view(np.uint8))):
            _fail(check, f"{what}: {name} differs from the independent {source}")


def _hex_rows(values):
    return np.frombuffer(bytes.fromhex("".join(values)), dtype=np.uint8).reshape(len(values), 32)


def _rng(words):
    return np.random.Generator(np.random.PCG64(np.random.SeedSequence(list(words))))


def _blocks(dates):
    return {role: {"segment": segment, "a": a, "b": b, "start": start, "end": end, "n": b - a,
                   "n_starts": b - a - HORIZON + 1 if role in PATH_ROLES else None, "dates_sha256": dates[role]}
            for role, (segment, a, b, start, end) in SIGNED_CALENDAR.items()}


def calendar_sha256(dates):
    """SHA-256 of the signed role calendar rows bound to per-role date digests (compact ASCII JSON)."""
    rows = [[role, blk["segment"], blk["a"], blk["b"], blk["start"], blk["end"], blk["n"], blk["n_starts"],
             blk["dates_sha256"]] for role, blk in _blocks(dates).items()]
    return _sha(json.dumps(rows, ensure_ascii=True, separators=(",", ":")).encode("ascii"))


def _check_layout():
    spans = sorted((a, b, role, segment) for role, (segment, a, b, _, _) in SIGNED_CALENDAR.items())
    if tuple(role for _, _, role, _ in spans) != ROLES:
        raise ValueError("signed role order")
    for (_, b0, r0, s0), (a1, _, r1, s1) in zip(spans, spans[1:]):
        if a1 < b0 or (s0 == s1 and a1 - b0 < EMBARGO):
            raise ValueError(f"{r0}/{r1}: overlapping roles or embargo gap")
    if spans[-1][1] > FIRST_DISALLOWED_ROW or any(end >= FIRST_DISALLOWED_DAY for *_, end in SIGNED_CALENDAR.values()):
        raise ValueError("a role block reaches 2020")
    if any(SIGNED_CALENDAR[role][2] - SIGNED_CALENDAR[role][1] < HORIZON for role in PATH_ROLES):
        raise ValueError("a path role is shorter than H")


def _source_section(dates, source):
    blocks = {role: {"segment": blk["segment"], "rows": [blk["a"], blk["b"]], "dates": [blk["start"], blk["end"]],
                     "n": blk["n"], "n_starts": blk["n_starts"], "dates_sha256": blk["dates_sha256"]}
              for role, blk in _blocks(dates).items()}
    return {"directory": SOURCE_DIRECTORY, "manifest": SOURCE_MANIFEST, **SOURCE_FILES,
            "first_disallowed_date": FIRST_DISALLOWED_DAY, "first_disallowed_row": FIRST_DISALLOWED_ROW,
            "embargo_sessions": EMBARGO, "blocks": blocks, **{key: source[key] for key in SIGNED_SOURCE}}


def _seed_domain(cfg, profile):
    try:
        seed, design = cfg["seed"], cfg["profiles"][profile]
        sizes, n_boot = design["sizes"], cfg["inference"]["bootstrap_replicates"]
        prefix = (seed["stream"], seed["root"], seed["domain"], design["seed_variant"])
        fixed = {name: seed[name] for name in ("sequence", "generator", "zero_family", "roles", "subdomains",
                                               "families")}
    except (KeyError, TypeError) as exc:
        raise ValueError(f"incomplete seed section or profile {profile!r}") from exc
    if _canon(fixed) != _canon({"sequence": "SeedSequence", "generator": "PCG64", "zero_family": 0,
                                "roles": SEED_ROLES, "subdomains": SUBDOMAINS, "families": FAMILIES}):
        raise ValueError("seed sequence, generator or code tables differ from the D6 key scheme")
    if prefix[0] != 32 or not all(_int(word) and 0 < word < 2 ** 32 for word in prefix):
        raise ValueError("seed prefix words")
    if type(sizes) is not dict or set(sizes) != set(SIZE_KEYS.values()):
        raise ValueError("profile sizes keys")
    counts = {role: sizes[SIZE_KEYS[sub]] for sub, role in SEED_ROLE_OF.items()}
    n_alt = sizes["ALT_PER_FAMILY"]
    if (not all(_int(n) and 1 <= n <= COHORT_MAX for n in (*counts.values(), n_alt, n_boot))
            or n_alt > counts["ALT_BUNDLE"]):
        raise ValueError("seed cohort sizes")
    caps = {}
    for role, n in counts.items():
        caps[role, "START", None] = caps[role, "SIGN", None] = n
    for family in FAMILIES:
        caps["DEV_ALT", "DIRECTION", family] = counts["DEV_ALT"]
        caps["ALT_BUNDLE", "DIRECTION", family] = n_alt
        caps["BOOTSTRAP", "RESAMPLE", family] = n_boot
    return prefix, caps


def _words(prefix, role, subdomain, family, index):
    return (*prefix, SEED_ROLES[role], SUBDOMAINS[subdomain], 0 if family is None else FAMILIES[family], index)


def seed_plan(cfg, profile):
    """Independent enumeration of the prospective eight-word key plan: (SHA-256 of sorted keys, key count)."""
    prefix, caps = _seed_domain(cfg, profile)
    keys = sorted(_words(prefix, *key, index) for key, n in caps.items() for index in range(n))
    if len(set(keys)) != len(keys):
        raise ValueError("seed keys collide")
    return _sha(json.dumps(keys, ensure_ascii=True, separators=(",", ":")).encode("ascii")), len(keys)


def rank_threshold(maxima):
    """GE rank rule on complete ordered maxima: r = floor(alpha (n+1)) - 1, b = sort[n-r-1], h = nextafter(b, +inf)."""
    m = np.asarray(maxima)
    if m.dtype != np.float64 or m.ndim != 1 or m.size == 0 or not np.isfinite(m).all():
        raise ValueError("rank calibration needs finite float64 1-D maxima")
    n = int(m.size)
    r = math.floor(ALPHA_EXACT * (n + 1)) - 1
    if r < 0:
        raise ValueError(f"{n} maxima leave no rank at alpha 0.05")
    b = float(np.sort(m, kind="stable")[n - r - 1])
    h = math.nextafter(b, math.inf)
    exceedances = int(np.count_nonzero(m >= h))
    if not (math.isfinite(h) and h > b and exceedances == int(np.count_nonzero(m > b)) and exceedances <= r):
        raise ArithmeticError("the GE nextafter threshold breaks its rank budget")
    return {"rule": CAL_RULE, "alpha": ALPHA, "n": n, "r": r, "b": b, "h": h, "exceedances": exceedances}


def dev_ranking(scores):
    """Order DEV multipliers by exact integer RMST numerator, ties to the smallest multiplier."""
    pairs = [tuple(item) for item in scores]
    if (not pairs or not all(len(p) == 2 and _int(p[0]) and p[0] >= 0 and _int(p[1]) and p[1] in MULTIPLIERS
                             for p in pairs) or len({p[1] for p in pairs}) != len(pairs)):
        raise ValueError("DEV ranking needs exact non-negative integer numerators of distinct grid multipliers")
    return [multiplier for _, multiplier in sorted(pairs)]


def common_s2():
    """COMMON prior 2 ln(H/alpha) / (H K)."""
    return 2.0 * math.log(HORIZON / ALPHA) / (HORIZON * K)


def cell_id(policy, s2):
    """Effective cell identity of a policy and prior variance, free of family and prior label."""
    if policy not in POLICIES or type(s2) is not float or not (math.isfinite(s2) and s2 > 0):
        raise ValueError("a cell needs a D6 policy and a finite positive float prior")
    return _canon_sha({"schema_version": SCHEMA, "object": "effective_cell", "policy": policy, "s2": s2,
                       "application": "RESIDUAL", "H": HORIZON, "K": K, "window": WINDOW, "gamma_M": GAMMA_M,
                       "alarm_rule": CAL_RULE})


def _plan(kind, priors, upstream):
    cells = [{"prior": prior, "policy": policy, "s2": s2, "cell_id": cell_id(policy, s2)}
             for prior, s2 in priors.items() for policy in POLICIES]
    aliases = [] if kind != "EFFECTIVE" or "DEV" in priors else [
        {"prior": "DEV", "policy": policy, "alias_of": "COMMON", "cell_id": cell_id(policy, priors["COMMON"])}
        for policy in POLICIES]
    return _sealed({"schema_version": SCHEMA, "object": "scan_plan", "kind": kind, "priors": dict(priors),
                    "cells": cells, "aliases": aliases, "upstream_sha256": upstream})


def dev_plan():
    """DEV candidate plan: multipliers 1, 4, 16, 64 of the COMMON prior times each policy."""
    s2 = common_s2()
    return _plan("DEV_CANDIDATES", {f"M{m}": float(m) * s2 for m in MULTIPLIERS}, None)


def effective_plan(choice):
    """CAL/HOLD/ALT plan of a sealed DEV choice; multiplier 1 aliases DEV to the COMMON cells."""
    s2, m = common_s2(), choice.get("multiplier")
    body = {key: value for key, value in choice.items() if key != "sha256"}
    if (not _int(m) or m not in MULTIPLIERS or choice.get("alias") is not (m == 1) or choice.get("s2_common") != s2
            or choice.get("s2_dev") != float(m) * s2 or choice.get("sha256") != _canon_sha(body)):
        raise ValueError("the DEV choice is not a sealed point of the multiplier grid")
    return _plan("EFFECTIVE", {"COMMON": s2} if m == 1 else {"COMMON": s2, "DEV": choice["s2_dev"]}, choice["sha256"])


def null_status(k, n):
    """Whole-block one-sided CP 95 % reading at the 0.06 limit: a descriptive outcome, never an audit error."""
    if not (_int(k) and _int(n) and n >= 1 and 0 <= k <= n):
        raise ValueError("a null reading needs integer counts 0 <= k <= n, n >= 1")
    lower = 0.0 if k == 0 else float(beta_law.ppf(CP_TAIL, k, n - k + 1))
    upper = 1.0 if k == n else float(beta_law.isf(CP_TAIL, k + 1, n - k))
    if not (0.0 <= lower <= k / n <= upper <= 1.0):
        raise ArithmeticError("Clopper-Pearson bounds do not bracket k/n")
    status = "NULL_VALIDATED" if upper <= NULL_LIMIT else "NULL_FAILED" if lower > NULL_LIMIT else "NULL_INCONCLUSIVE"
    return {"n": n, "k": k, "fpr": k / n, "cp_lower": lower, "cp_upper": upper, "status": status}


def paired_counts(hit_a, hit_b):
    """Discordant counts (b: A alone, c: B alone) of two paired boolean hit columns."""
    a, b = np.asarray(hit_a), np.asarray(hit_b)
    if a.dtype != np.bool_ or b.dtype != np.bool_ or a.ndim != 1 or a.shape != b.shape:
        raise ValueError("paired counts need two aligned 1-D boolean hit columns")
    return int(np.count_nonzero(a & ~b)), int(np.count_nonzero(~a & b))


def _pair_label(pair):
    return "-".join(f"{prior}/{SHORT[policy]}" for prior, policy in pair)


def _logical(plan):
    columns = {cell["cell_id"]: j for j, cell in enumerate(plan["cells"])}
    named = {(cell["prior"], cell["policy"]): (cell["cell_id"], False) for cell in plan["cells"]}
    named.update({(alias["prior"], alias["policy"]): (alias["cell_id"], True) for alias in plan["aliases"]})
    return {key: (columns[named[key][0]], *named[key]) for key in LOGICAL_CELLS}


def _check_alias(plan, choice, check):
    cells = {(cell["prior"], cell["policy"]): cell["cell_id"] for cell in plan["cells"]}
    if choice["alias"]:
        found = [(a["prior"], a["policy"], a["alias_of"], a["cell_id"]) for a in plan["aliases"]]
        ok = len(cells) == len(POLICIES) and found == [("DEV", p, "COMMON", cells["COMMON", p]) for p in POLICIES]
    else:
        ok = (len(cells) == 2 * len(POLICIES) and not plan["aliases"]
              and all(cells["DEV", p] != cells["COMMON", p] for p in POLICIES))
    if not ok:
        _fail(check, "the effective plan does not encode the DEV alias rule of its chosen multiplier")


def _frame_spec(role):
    shapes = {"mean": (N_ASSETS,), "center": (N_ASSETS,), "sigma": (N_ASSETS, N_ASSETS), "shrinkage": (1,),
              "lam": (N_ASSETS,), "vectors": (N_ASSETS, N_ASSETS), "whitening": (N_ASSETS, K)}
    return {name: ("<f8", shapes[name]) for name in FRAME_ARRAYS if name != "whitening" or role == "FIT"}


def record_spec(sub, count, cells):
    """Closed ordered (dtype, shape) spec of one staged path partition, pre-ALT or ALT."""
    spec = {"maxima": ("<f8", (count, cells))}
    if sub in ("DEV_ALT", *MASKED_SUBS):
        spec["first"] = ("<i2", (count, cells))
    if sub in MASKED_SUBS:
        spec["mask_bits"] = ("<u4", (count, HORIZON, len(POLICIES)))
    spec.update(start_abs=("<i8", (count,)), start_stratum=("|i1", (count,)), sign_sha256=("|u1", (count, 32)),
                noise_sha256=("|u1", (count, 32)))
    if sub in DIRECTED_SUBS:
        spec.update(delta=("<f8", (count, N_ASSETS)), delta_sha256=("|u1", (count, 32)))
    return spec


def _npz_bound(spec):
    return (sum(math.prod(shape) * np.dtype(descr).itemsize for descr, shape in spec.values())
            + len(spec) * NPZ_MEMBER_OVERHEAD + NPZ_ARCHIVE_OVERHEAD)


def partition_bound(sub, rows, cells):
    """Worst-case canonical NPZ bytes of a staged path partition, strictly below the 50 MiB file bound."""
    if (sub not in SIZE_KEYS or not _int(rows) or not 1 <= rows <= PARTITION_ROWS_MAX or not _int(cells)
            or not 1 <= cells <= len(MULTIPLIERS) * len(POLICIES)):
        raise ValueError(f"partition {sub!r} with {rows!r} rows and {cells!r} cells is outside the D6 bounds")
    bound = _npz_bound(record_spec(sub, rows, cells))
    if bound >= FILE_MAX:
        raise ValueError(f"partition {sub} reaches the file bound")
    return bound


def _decode(data, spec, check, rel):
    if len(data) > _npz_bound(spec):
        _fail("RESOURCE_LIMITS", f"{rel}: {len(data)} bytes exceed the worst-case bound of its closed spec")
    with _gate(check, rel):
        return d6.npz_arrays(data, spec)


def _frame_algebra(arrays, role, block, check, rel):
    X = np.asarray(block, dtype=np.float64)
    rows = X.shape[0]
    mean, center, sigma, lam, vectors = (arrays[name] for name in ("mean", "center", "sigma", "lam", "vectors"))
    shrinkage = float(arrays["shrinkage"][0])
    centered = X - X.mean(axis=0)
    sample = centered.T @ centered / rows
    mu = np.trace(sample) / N_ASSETS
    d2 = np.sum((sample - mu * np.eye(N_ASSETS)) ** 2)
    b2 = (np.sum((centered.T ** 2) @ (centered ** 2)) / rows - np.sum(sample ** 2)) / rows
    weight = 0.0 if d2 == 0 else float(min(b2, d2) / d2)
    target = (1.0 - weight) * sample + weight * mu * np.eye(N_ASSETS)

    def close(a, b):
        return np.allclose(a, b, rtol=RTOL, atol=ATOL)

    if center.any():
        _fail(check, f"{rel}: the monitoring center is not the zero vector")
    if not close(mean, X.mean(axis=0)):
        _fail(check, f"{rel}: the frame mean differs from its sealed block")
    if not (0.0 <= shrinkage <= 1.0 and math.isclose(shrinkage, weight, rel_tol=RTOL, abs_tol=ATOL)):
        _fail(check, f"{rel}: the Ledoit-Wolf shrinkage differs from its centered recomputation")
    if not (close(sigma, sigma.T) and close(sigma, target)):
        _fail(check, f"{rel}: the covariance is not the centered Ledoit-Wolf target of its block")
    if not ((lam > 0).all() and (np.diff(lam) <= 0).all()):
        _fail(check, f"{rel}: the spectrum is not positive and decreasing")
    head = lam[:K + 2]
    if ((head[:-1] - head[1:]) / head[:-1] < EIGENGAP_MIN).any():
        _fail(check, f"{rel}: relative eigengap below {EIGENGAP_MIN} among the first {K + 2} axes")
    if not (close(vectors.T @ vectors, np.eye(N_ASSETS)) and close((vectors * lam) @ vectors.T, sigma)
            and (vectors.sum(axis=0) >= 0).all()):
        _fail(check, f"{rel}: invalid eigendecomposition or eigenvector orientation")
    if role == "FIT" and not np.array_equal(arrays["whitening"], vectors[:, 1:K + 1] / np.sqrt(lam[1:K + 1])):
        _fail(check, f"{rel}: W_F differs from V_F[:, 1:21] / sqrt(lambda_F[1:21])")


def _head_geometry(ref, fit):
    axes = np.array(FAMILY_SUPPORT["F_HEAD_RESIDUAL"]) - 1
    signs = np.array(list(itertools.product((-1.0, 1.0), repeat=len(axes))))
    coeff = np.zeros((len(signs), N_ASSETS))
    coeff[:, axes] = signs * math.sqrt(2.0 * I_STAR / len(axes))
    delta = (coeff * np.sqrt(ref["lam"])) @ ref["V"].T
    W = fit["W"]
    beta, C = delta @ W, W.T @ ref["sigma"] @ W

    def joint(width):
        coords = beta[:, :width]
        return 0.5 * np.einsum("bk,kb->b", coords, np.linalg.solve(C[:width, :width], coords.T))

    I_E, I_P4 = joint(K), joint(len(axes))
    f_E = [float(p / e) if e > 0 else None for p, e in zip(I_P4, I_E)]
    positive = bool((I_E > 0).all())
    minimum = min(f_E) if positive else None
    status = "GEOMETRY_ALIGNED" if positive and minimum >= HEAD_GEOMETRY_MIN else "HEAD_DESCRIPTIVE_NOT_ALIGNED"
    return {"signs": signs.astype(int).tolist(), "I_E": I_E.tolist(), "I_P4": I_P4.tolist(),
            "f_E": f_E, "f_REF": (I_P4 / I_STAR).tolist(), "f_E_min": minimum,
            "all_I_E_positive": positive, "status": status}


def _ge(maxima, first, h, check, rel):
    if not ((first == -1) | ((first >= 1) & (first <= HORIZON))).all():
        _fail(check, f"{rel}: first alarm days leave 1..H, with -1 only for censoring")
    if not np.array_equal(first > 0, maxima >= np.asarray(h, dtype=np.float64)):
        _fail(check, f"{rel}: first alarms disagree with the maxima under the GE nextafter thresholds")


def _mask_algebra(bits, check, rel):
    full = np.uint32((1 << K) - 1)
    info, prefix, every = bits[:, :, 0], bits[:, :, 1], bits[:, :, 2]
    if not ((bits > 0).all() and (bits <= full).all()):
        _fail(check, f"{rel}: mask_bits select no axis or bits beyond PC21")
    if not (every == full).all():
        _fail(check, f"{rel}: mask_bits FULL_K must select the 20 axes on every day")
    if not ((info[:, 0] == 1).all() and (prefix[:, 0] == 1).all()):
        _fail(check, f"{rel}: mask_bits INFO and PREFIX must select PC2 alone on day 1")
    if not ((prefix & (prefix + np.uint32(1))) == 0).all():
        _fail(check, f"{rel}: mask_bits PREFIX words must be PCA-order prefixes")


def _replayed(record, spec):
    lineage = record["lineage"]
    values = {"maxima": record["maxima"], "first": record["first"], "mask_bits": record["mask_bits"],
              "start_abs": lineage["start_abs"], "start_stratum": lineage["start_stratum"],
              "sign_sha256": _hex_rows(lineage["sign_sha256"]), "noise_sha256": _hex_rows(lineage["noise_sha256"]),
              "delta": lineage.get("delta"),
              "delta_sha256": _hex_rows(lineage["delta_sha256"]) if "delta_sha256" in lineage else None}
    return {name: values[name] for name in spec}


def _entry(unit, npz_sha, side_sha):
    return {"name": unit["name"], "phase": unit["phase"], "family": unit["family"], "first": unit["first"],
            "count": unit["count"], "npz_sha256": npz_sha, "json_sha256": side_sha}


def _parity():
    declared = {
        "SCHEMA_VERSION": (d6.SCHEMA_VERSION, SCHEMA), "BASE_GIT": (d6.BASE_GIT, BASE_GIT),
        "STAGES": (d6.STAGES, STAGES), "AUDITOR_REL": (d6.AUDITOR_REL, SELF_REL),
        "CODE_DEPENDENCIES": (d6.CODE_DEPENDENCIES, CODE_PINS), "SIGNED_BLOCKS": (d6.SIGNED_BLOCKS, SIGNED_CALENDAR),
        "AUTHORITY_KEYS": (d6.AUTHORITY_KEYS, AUTHORITY_FIELDS), "DESCRIPTOR_KEYS": (d6.DESCRIPTOR_KEYS,
                                                                                     DESCRIPTOR_FIELDS),
        "JOURNAL_KEYS": (d6.JOURNAL_KEYS, JOURNAL_FIELDS), "PRE_ALT_REQUEST_KEYS": (d6.PRE_ALT_REQUEST_KEYS,
                                                                                   REQUEST_FIELDS),
        "PRE_ALT_SEAL_KEYS": (d6.PRE_ALT_SEAL_KEYS, SEAL_FIELDS), "PRE_ALT_CHECKS": (d6.PRE_ALT_CHECKS,
                                                                                     PRE_ALT_CHECKS),
        "PHASE_RECORD_KEYS": (d6.PHASE_RECORD_KEYS, PHASE_FIELDS),
        "PARTITION_RECORD_KEYS": (d6.PARTITION_RECORD_KEYS, frozenset(PARTITION_FIELDS)),
        "SIDECAR_KEYS": (d6.SIDECAR_KEYS, SIDECAR_FIELDS), "POLICIES": (d6.POLICIES, POLICIES),
        "FAMILY_CODES": (d6.FAMILY_CODES, FAMILIES), "SEED_ROLES": (d6.SEED_ROLES, SEED_ROLES),
        "SUBDOMAINS": (d6.SUBDOMAINS, SUBDOMAINS), "DEV_MULTIPLIERS": (d6.DEV_MULTIPLIERS, MULTIPLIERS),
        "FILE_MAX": (d6.FILE_MAX, FILE_MAX), "PARTITION_ROWS_MAX": (d6.PARTITION_ROWS_MAX, PARTITION_ROWS_MAX),
        "SCAN_BATCH_MAX": (d6.SCAN_BATCH_MAX, SCAN_BATCH_MAX),
        "ALT_NULL_PARTITION_KEYS": (d6.ALT_NULL_PARTITION_KEYS, ALT_NULL_PART),
        "WITNESS_PATHS": (d6.WITNESS_PATHS, ALT_WITNESS_PATHS), "ACF_LAGS": (d6.ACF_LAGS, ACF_LAGS),
        "ABS_LEVELS": (d6.ABS_LEVELS, ABS_LEVELS), "BACKGROUND_PHASES": (d6.BACKGROUND_PHASES, BACKGROUND_SUBS),
        "ALT_CHECKS": (d6.ALT_CHECKS, ALT_CHECKS), "ALT_AUDIT_KEYS": (d6.ALT_AUDIT_KEYS, RECEIPT_FIELDS),
        "ALT_AUDIT_OBJECT": (d6.ALT_AUDIT_OBJECT, RECEIPT_OBJECT),
        "ALT_AUDIT_MAX_BYTES": (d6.ALT_AUDIT_MAX_BYTES, RECEIPT_MAX),
        "ALT_AUDIT_VERDICT": (d6.ALT_AUDIT_VERDICT, VERDICT),
        "CANDIDATE_KEYS": (d6.CANDIDATE_KEYS, CANDIDATE_FIELDS),
        "CANDIDATE_FILES": (d6.CANDIDATE_FILES, CANDIDATE_FILES),
        "CANDIDATE_NAMES": (d6.CANDIDATE_NAMES, frozenset((CANDIDATE_DIR, CANDIDATE_FILE))),
        "CANDIDATE_OBJECT": (d6.CANDIDATE_OBJECT, CANDIDATE_OBJECT),
        "CANDIDATE_MAX_BYTES": (d6.CANDIDATE_MAX_BYTES, CANDIDATE_MAX),
        "REALIZATION_OBJECT": (d6.REALIZATION_OBJECT, REALIZATION_OBJECT), "FAIR_LINEAGE": (d6.FAIR_LINEAGE, LINEAGE),
        "TABLES": (tuple((name, tuple(column for column, _, _ in schema)) for name, schema in d6.TABLES.items()),
                   tuple((name, (*LINEAGE, *columns)) for name, columns in PUBLIC_TABLES.items()))}
    drift = sorted(name for name, (theirs, ours) in declared.items() if theirs != ours)
    if drift:
        _fail("IDENTITY", f"producer contract drifted from the auditor's independent declaration: {drift[0]}")
    if d6.REPO != ROOT or Path(d6.__file__).resolve() != ROOT / PRODUCER_REL:
        _fail("IDENTITY", "the imported producer is not the producer of this checkout")
    if Path(tango_interval.__code__.co_filename).resolve() != ROOT / "experiments/pca_info_online.py":
        _fail("IDENTITY", "the imported Tango arithmetic is not from this checkout")


def _check_go(go, go_sha256, token, pending="ALT"):
    check = "AUTHORITY"
    if type(go) is not bytes or not 0 < len(go) <= AUTHORITY_MAX:
        _fail(check, "the raw signed execution GO is missing, empty or outside its size bound")
    if not _hex(go_sha256) or _sha(go) != go_sha256:
        _fail(check, "the GO bytes differ from the signed GO digest")
    body = _json(go, "GO", AUTHORITY_MAX, check)
    if set(body) != AUTHORITY_FIELDS or body["schema_version"] != AUTHORITY_SCHEMA:
        _fail(check, "the GO is not the closed D6 authority schema")
    signature = body["researcher_signature"]
    if (body["decision"] != "GRANTED" or body["state"] != "SIGNED" or type(signature) is not str
            or not SIGNATURE.fullmatch(signature) or not _utc(body["signed_at_utc"])):
        _fail(check, "the GO is not a signed GRANTED decision with a researcher signature and a UTC time")
    stage = body["stage"]
    if type(stage) is not str or (stage not in EXECUTION_STAGES and stage != RESUME_STAGE):
        _fail(check, f"stage {stage!r} is not an execution GO; only RUNTIME_GO, D6_RUN_GO or RESUME_GO unlock ALT")
    if (body["stream"], body["worktree"], body["base_git"]) != (STREAM, str(ROOT), BASE_GIT):
        _fail(check, "GO stream, worktree or base_git differs from this checkout")
    profile = body["profile"]
    if not (_hex(body["design_id"]) and type(profile) is str
            and (profile in REAL_PROFILES or QUAL_PROFILE.fullmatch(profile))):
        _fail(check, "GO design_id or profile is not a D6 design")
    if not all(_hex(body[key]) for key in ("envelope_sha256", "input_sha256", "seed_plan_sha256")):
        _fail(check, "GO envelope, input or seed plan digests")
    phases = body["phases"]
    if (type(phases) is not list or not phases or not all(type(p) is str and p in STAGES for p in phases)
            or phases != list(STAGES[STAGES.index(phases[0]):STAGES.index(phases[0]) + len(phases)])):
        _fail(check, "GO phases must be a non-empty contiguous run of the D6 stages")
    if pending not in phases:
        _fail(check, f"the GO does not cover the pending {pending} execution this pass unlocks")
    resume = body["resume"]
    if stage == RESUME_STAGE:
        if (type(resume) is not dict or set(resume) != RESUME_FIELDS or not _hex(resume["journal_sha256"])
                or not _int(resume["journal_entries"]) or not 0 <= resume["journal_entries"] <= JOURNAL_ENTRIES_MAX):
            _fail(check, "a RESUME_GO binds a closed {journal_sha256, journal_entries} journal head")
        resume = (resume["journal_sha256"], resume["journal_entries"])
    elif resume is not None or phases[0] != STAGES[0]:
        _fail(check, "a fresh GO carries resume null and an ordered prefix of the stages")
    if not _uuid4(token) or body["token"] != token:
        _fail(check, "the invocation token differs from the signed GO token")
    return body, tuple(phases), resume


def _open_tag(runs, body, stack):
    tag = f"{body['profile']}-{body['design_id'][:16]}"
    with _gate("AUTHORITY", f"no readable staging {tag} of the GO design"):
        runs_fd = d6._open_dir(runs, "staging runs")
        stack.callback(os.close, runs_fd)
        tag_fd = d6._dir_at(runs_fd, tag, f"staging {tag}")
        stack.callback(os.close, tag_fd)
        data = d6._read_at(tag_fd, DESCRIPTOR_FILE, f"{tag}/{DESCRIPTOR_FILE}", METADATA_MAX)
    return tag_fd, data


def _live_environment(variables):
    import pandas
    import scipy
    import statsmodels
    import yaml
    return {"variables": dict(variables), "python": "%d.%d.%d" % sys.version_info[:3], "numpy": np.__version__,
            "pandas": pandas.__version__, "pyyaml": yaml.__version__, "scipy": scipy.__version__,
            "statsmodels": statsmodels.__version__}


def _bind_descriptor(body, data, phases, environ):
    check = "AUTHORITY"
    if _sha(data) != body["design_id"]:
        _fail(check, "descriptor.json is not the descriptor whose SHA-256 the GO signs as design_id")
    descriptor = _json(data, "descriptor", METADATA_MAX, check)
    with _gate(check, "descriptor"):
        if set(descriptor) != DESCRIPTOR_FIELDS:
            raise ValueError("descriptor keys")
        canonical = _canon(descriptor)
        hashes, last = descriptor["source_hashes"], descriptor["science"]["design"]["last_phase"]
        variables, blocks = descriptor["environment"]["variables"], descriptor["input_block_sha256"]
        digests = (_canon_sha(descriptor["envelope"]), _canon_sha(blocks), descriptor["seed_plan_sha256"])
    if (canonical != data or descriptor["schema_version"] != SCHEMA or descriptor["base_git"] != BASE_GIT
            or type(hashes) is not dict or set(hashes) != SOURCE_HASH_FIELDS or type(blocks) is not dict
            or set(blocks) != set(ROLES) or not all(_hex(value) for value in blocks.values())):
        _fail(check, "descriptor is not a canonical closed D6 design")
    if descriptor["profile"] != body["profile"]:
        _fail(check, "GO profile differs from the descriptor")
    panel, stage = hashes["panel"], body["stage"]
    if panel not in SCOPES or body["scope"] != SCOPES[panel] or EXECUTION_STAGES.get(stage, panel) != panel:
        _fail(check, "GO stage or scope differs from the descriptor panel")
    if (body["envelope_sha256"], body["input_sha256"], body["seed_plan_sha256"]) != digests:
        _fail(check, "GO envelope, input or seed plan digest differs from the descriptor")
    if type(last) is not str or last not in STAGES or STAGES.index(phases[-1]) > STAGES.index(last):
        _fail(check, "GO phases run past the profile last_phase")
    if variables != ENV_VARIABLES:
        _fail(check, "descriptor environment is not the closed single-thread variables")
    if not isinstance(environ, Mapping) or any(environ.get(key) != value for key, value in variables.items()):
        _fail(check, "live environment differs from the signed runtime variables")
    if descriptor["environment"] != _live_environment(variables):
        _fail(check, "interpreter or library versions differ from the descriptor environment")
    return descriptor


def _schedule(descriptor):
    check = "RESOURCE_LIMITS"
    with _gate(check, "descriptor sizes and envelope"):
        sizes, envelope = descriptor["science"]["design"]["sizes"], descriptor["envelope"]
        rows = min(envelope["partition_rows_max"], envelope["scan_batch_rows_max"])
    if (type(sizes) is not dict or set(sizes) != set(SIZE_KEYS.values())
            or not all(_int(v) and 1 <= v <= COHORT_MAX for v in sizes.values())
            or sizes["ALT_PER_FAMILY"] > sizes["ALT_NULL"] or not _int(rows)
            or not 1 <= rows <= min(PARTITION_ROWS_MAX, SCAN_BATCH_MAX)):
        _fail(check, "signed sizes or partition rows outside the D6 bounds")
    schedule = {"SETUP": [{"name": role, "phase": "SETUP", "family": None, "first": None, "count": None}
                          for role in FRAME_ROLES]}
    for stage in ALT_STAGES[1:]:
        units = []
        for sub in STAGE_SUBS[stage]:
            n = sizes[SIZE_KEYS[sub]]
            for family in (tuple(FAMILIES) if sub in DIRECTED_SUBS else (None,)):
                code = 0 if family is None else FAMILIES[family]
                for first in range(0, n, rows):
                    count = min(rows, n - first)
                    units.append({"name": f"{sub}-{code}-{first:05d}-{count:04d}", "phase": sub, "family": family,
                                  "first": first, "count": count})
        schedule[stage] = units
    return schedule, rows, dict(sizes)


def _read_journal(tag_fd, design_id, stack):
    check = "UPSTREAM_INVENTORY"
    with _gate(check, "journal"):
        journal = d6._dir_at(tag_fd, JOURNAL_DIR, "journal")
        stack.callback(os.close, journal)
        names = sorted(os.listdir(journal))
    if len(names) > JOURNAL_ENTRIES_MAX or names != [f"{index:06d}.json" for index in range(len(names))]:
        _fail(check, "journal entries are not the contiguous files 000000.json, 000001.json, ...")
    entries, heads = [], [design_id]
    for index, name in enumerate(names):
        rel = f"{JOURNAL_DIR}/{name}"
        with _gate(check, rel):
            data = d6._read_at(journal, name, rel, JOURNAL_MAX)
        entry = _json(data, rel, JOURNAL_MAX, check)
        with _gate(check, rel):
            canonical = _canon(entry)
        files = entry.get("files")
        if (canonical != data or set(entry) != JOURNAL_FIELDS
                or (entry["schema_version"], entry["object"], entry["design_id"]) != (SCHEMA, "journal_entry",
                                                                                     design_id)
                or not _int(entry["index"]) or entry["index"] != index or entry["previous_sha256"] != heads[-1]
                or not _hex(entry["authority_sha256"]) or entry["stage"] not in STAGES
                or entry["kind"] not in ("partition", "phase") or type(files) is not dict or not files
                or not all(type(item) is dict and set(item) == DIGEST_FIELDS and _hex(item["sha256"])
                           and _int(item["bytes"]) and 0 < item["bytes"] < FILE_MAX for item in files.values())):
            _fail(check, f"{rel}: not a canonical closed link of this design's journal chain")
        entries.append(entry)
        heads.append(_sha(data))
    return entries, heads


def _bind_journal(entries, heads, go_sha256, stage, phases, resume):
    """The GO must be the pending execution GO of this journal: signed head, open stage and every later entry."""
    check, start = "AUTHORITY", 0
    if stage == RESUME_STAGE:
        digest, count = resume
        if count > len(entries) or heads[count] != digest:
            _fail(check, "the RESUME_GO journal head is not a link of the committed journal chain")
        start = count
    done = sum(entry["kind"] == "phase" for entry in entries[:start])
    if done >= len(STAGES) or phases[0] != STAGES[done]:
        _fail(check, f"the GO phases do not start at {STAGES[min(done, len(STAGES) - 1)]}, the first stage left "
                     "open at its journal head")
    for entry in entries[start:]:
        if entry["authority_sha256"] != go_sha256 or entry["stage"] not in phases:
            _fail(check, f"journal entry {entry['index']:06d} was not committed under this GO; it is not the pending "
                         "execution GO of this staging")


def _check_sequence(entries, schedule, stages=PRE_ALT_STAGES):
    check, expected = "UPSTREAM_INVENTORY", []
    for stage in stages:
        for unit in schedule[stage]:
            expected.append((stage, "partition", {f"{stage}/{unit['name']}.{ext}" for ext in ("json", "npz")}))
        files = {f"{stage}/{PHASE_FILE}"} | ({f"{stage}/{DERIVED_FILE}"} if stage in DERIVED_STAGES else set())
        expected.append((stage, "phase", files))
    if len(entries) != len(expected):
        _fail(check, f"journal holds {len(entries)} entries where the {len(stages)} closed phases schedule "
                     f"{len(expected)}; {STAGES[len(stages)]} must still be pending")
    for entry, (stage, kind, files) in zip(entries, expected):
        if (entry["stage"], entry["kind"], set(entry["files"])) != (stage, kind, files):
            _fail(check, f"journal entry {entry['index']:06d} differs from the ordered signed partition schedule")
    return {rel: (item["sha256"], item["bytes"]) for entry in entries for rel, item in entry["files"].items()}


def _check_code(code):
    check, pins = "IDENTITY", {*CODE_PINS, SELF_REL}
    if type(code) is not dict or set(code) != pins or not all(_hex(value) for value in code.values()):
        _fail(check, "pinned code is not exactly the producer dependencies and this independent auditor")
    if Path(__file__).resolve() != ROOT / SELF_REL:
        _fail(check, f"this auditor does not run from its pinned path {SELF_REL}")
    for rel in sorted(pins):
        with _gate(check, rel):
            data = d6._read_regular(ROOT / rel, rel, METADATA_MAX)
        if _sha(data) != code[rel]:
            _fail(check, f"live {rel} differs from its pinned digest")
    if code[SELF_REL] in {code[rel] for rel in CODE_PINS}:
        _fail(check, "the pinned auditor digest is a producer digest, not the independent auditor")
    return code[SELF_REL]


def _identities(descriptor, config, source_freeze, root):
    """Bind config, source-freeze capsule, signed calendar and seed domain to the descriptor (metadata only)."""
    check, hashes, profile = "IDENTITY", descriptor["source_hashes"], descriptor["profile"]
    synthetic = hashes["panel"] == SYNTHETIC_PANEL
    if type(config) is not bytes or _sha(config) != hashes["config_sha256"]:
        _fail(check, "config bytes differ from the descriptor config_sha256")
    if not synthetic and hashes["config_sha256"] != D3_CONFIG_SHA256:
        _fail(check, "the D3 campaign config differs from the signed draft")
    if type(source_freeze) is not bytes or _sha(source_freeze) != hashes["source_freeze_sha256"]:
        _fail(check, "source-freeze bytes differ from the descriptor source_freeze_sha256")
    if not isinstance(root, (str, os.PathLike)) or not Path(root).is_absolute():
        _fail(check, "the source root must be an explicit absolute path")
    with _gate(check, "config"):
        cfg = d6._config(config)
        profiles, runtime, science, inference = cfg["profiles"], cfg["runtime"], descriptor["science"], cfg["inference"]
        design = profiles[profile]
        if (set(cfg) != {*CONFIG_FIELDS, "qualification" if synthetic else "source"} or cfg["schema_version"] != SCHEMA
                or cfg["base_git"] != BASE_GIT or cfg["authorization"] is not None or cfg["design_id"] is not None):
            _fail(check, "config keys, schema, base, panel, authorization or design_id")
        closed = ((all(QUAL_PROFILE.fullmatch(name) for name in profiles) and set(design) == {*PROFILE_FIELDS, "last_phase"})
                  if synthetic else (set(profiles) == {"proposed", *REAL_PROFILES}
                                     and profiles["proposed"] in REAL_PROFILES and set(design) == PROFILE_FIELDS))
        if not closed:
            _fail(check, f"profile {profile} is not a closed profile of its panel")
        expected = {"seed_variant": design["seed_variant"], "sizes": design["sizes"],
                    "last_phase": design["last_phase"] if synthetic else STAGES[-1]}
        if (set(science) != {*SCIENCE_SECTIONS, "design"} or _canon(science["design"]) != _canon(expected)
                or any(_canon(science[key]) != _canon(cfg[key]) for key in SCIENCE_SECTIONS)):
            _fail(check, "descriptor science differs from the config sections or the profile design")
        if (runtime["environment"] != ENV_VARIABLES
                or _canon(descriptor["envelope"]) != _canon({k: v for k, v in runtime.items() if k != "environment"})):
            _fail(check, "descriptor envelope or runtime environment differs from the config runtime")
        if (_canon({key: cfg["monitor"][key] for key in MONITOR_CONTRACT}) != _canon(MONITOR_CONTRACT)
                or _canon([inference["null_limit"], inference["cp_tail"]]) != _canon([NULL_LIMIT, CP_TAIL])):
            _fail(check, "monitor, calibration or null-reading parameters differ from the D6 contract")
    seeds = "SEED_DOMAINS_RECONSTRUCTED"
    with _gate(seeds, "seed domain"):
        prefix = _seed_domain(cfg, profile)[0]
        seed_sha, n_keys = seed_plan(cfg, profile)
        declared = design["seed_plan_sha256"]
    if seed_sha != descriptor["seed_plan_sha256"] or not (declared == seed_sha or (synthetic and declared is None)):
        _fail(seeds, "the enumerated eight-word key plan differs from the descriptor or the profile seed_plan_sha256")
    domain = (prefix[2] != D3_DOMAIN if synthetic
              else prefix[1:3] == (D3_ROOT, D3_DOMAIN) and n_keys == PLAN_KEYS[profile])
    if not domain:
        _fail(seeds, "seed root, domain or key count is not the signed D6 campaign or a separate synthetic domain")
    capsule = _json(source_freeze, "source-freeze", METADATA_MAX, check)
    source = capsule.get("source")
    keys = (*SOURCE_PROVENANCE, "dates_sha256") if synthetic else SOURCE_PROVENANCE
    if (set(capsule) != (FIXTURE_FREEZE_FIELDS if synthetic else D3_FREEZE_FIELDS)
            or (capsule["schema_version"], capsule["base_git"], capsule["canonical_bytes"])
            != (FREEZE_SCHEMA, BASE_GIT, CANONICAL_BYTES)
            or capsule["scope"] != (FIXTURE_SCOPE if synthetic else D3_SCOPE)
            or type(source) is not dict or set(source) != set(keys)
            or not all(_hex(source[key]) for key in SOURCE_PROVENANCE)
            or capsule["input_block_sha256"] != descriptor["input_block_sha256"]):
        _fail(check, "source-freeze is not the closed capsule of this descriptor")
    if synthetic:
        dates = source["dates_sha256"]
        with _gate(check, "qualification recipe"):
            recipe, panel = _canon_sha(cfg["qualification"]), cfg["qualification"]["panel"]
        if (panel != SYNTHETIC_PANEL or capsule["panel"] != SYNTHETIC_PANEL
                or not capsule["fixture_recipe_sha256"] == hashes["fixture_recipe_sha256"] == recipe
                or type(dates) is not dict or set(dates) != set(ROLES) or not all(_hex(v) for v in dates.values())):
            _fail(check, "synthetic capsule panel, fixture recipe or role dates")
        with _gate(check, FIXTURE_CAPSULE):
            stored = d6._read_regular(Path(root) / FIXTURE_CAPSULE, FIXTURE_CAPSULE, METADATA_MAX)
        if stored != source_freeze:
            _fail(check, "the source root holds another source-freeze capsule")
        section = _source_section(dates, source)
        src_cfg = {**cfg, "source": section}
    else:
        with _gate(check, "D3 source section"):
            dates = {role: cfg["source"]["blocks"][role]["dates_sha256"] for role in ROLES}
            section = _source_section(dates, cfg["source"])
            if (_canon(cfg["source"]) != _canon(section) or not all(_hex(v) for v in dates.values())
                    or capsule["config_sha256"] != hashes["config_sha256"] or hashes["fixture_recipe_sha256"] is not None
                    or any(source[key] != section[key] for key in SIGNED_SOURCE)
                    or not all(_hex(capsule[key]) for key in ("technical_go_sha256", "reader_fixture_log_sha256",
                                                              "reader_source_sha256"))):
                _fail(check, "D3 source section, capsule config binding, GO or reader digests")
        src_cfg = cfg
    calendar_check = "CALENDAR_RECONSTRUCTED"
    with _gate(calendar_check, "signed calendar"):
        _check_layout()
        calendar = calendar_sha256(dates)
        spec = d6.validate_spec(src_cfg)
        signed = {role: spec["blocks"][role]["dates_sha256"] for role in ROLES}
    if (signed != dates or not calendar == section["calendar_sha256"] == descriptor["calendar_sha256"]
            or (section["assets_order_sha256"], section["splits_sha256"])
            != (descriptor["assets_sha256"], descriptor["splits_sha256"])):
        _fail(calendar_check, "the signed role calendar, assets order or splits digest differs from the descriptor")
    return {"cfg": cfg, "src_cfg": src_cfg, "profile": profile, "prefix": prefix, "dates": dict(dates),
            "source": dict(source), "calendar": calendar, "root": Path(root).absolute(), "seed_plan": [seed_sha, n_keys]}


D3_CONFIG_SHA256 = "425fbd19a8e9893dd97737acbf29f17bb662206116214343afc583dbccaea101"
CONFIG_FIELDS = frozenset(("schema_version", "status", "authorization", "design_id", "base_git", "scope", "monitor",
                           "drift", "profiles", "seed", "inference", "diagnostics", "runtime"))
PROFILE_FIELDS = frozenset(("seed_variant", "seed_plan_sha256", "sizes"))
MONITOR_CONTRACT = {"alpha": ALPHA, "common_prior_rule": "2*ln(H/alpha)/(H*K)", "dev_multipliers": list(MULTIPLIERS),
                    "alarm_rule": CAL_RULE, "dev_tie_rule": DEV_TIE_RULE, "priors": ["COMMON", "DEV"], "H": HORIZON,
                    "K": K, "W": WINDOW, "gamma_M": GAMMA_M, "policies": list(POLICIES)}
PLAN_KEYS = {"D6_PRIMARY_DESCRIPTIVE": 111_200, "D6_REDUCED_DESCRIPTIVE": 71_200}
SCAN_ARRAYS = ("maxima", "first", "mask_bits")
SCAN_CHECKS = {"DEV_NULL": "DEV_AND_ALIASES_INDEPENDENT", "DEV_ALT": "DEV_AND_ALIASES_INDEPENDENT", "CAL": "CAL_GLOBAL",
               "HOLD": "NULLS_AND_PAIRINGS", "ALT_NULL": "NULLS_AND_PAIRINGS"}
FRAME_KEYS = {"vectors": "V", "whitening": "W"}
EVIDENCE_OBJECT = "pre_alt_evidence"


@dataclasses.dataclass(eq=False)
class _Context:
    """Verified identities of one pass and the objects it rebuilds; never a producer run or staging handle."""
    design_id: str
    inputs: dict
    sizes: dict
    rows: int
    read: object
    cfg: dict
    src_cfg: dict
    profile: str
    prefix: tuple
    dates: dict
    source: dict
    calendar: str
    root: Path
    seed_plan: list
    src: dict = None
    dev_plan: dict = None
    thresholds: dict = None
    plan: dict = None
    cal: dict = None
    npz_max: int = 0
    blocks: dict = dataclasses.field(default_factory=dict)
    frames: dict = dataclasses.field(default_factory=dict)
    shas: dict = dataclasses.field(default_factory=dict)
    phases: dict = dataclasses.field(default_factory=dict)
    found: dict = dataclasses.field(default_factory=dict)


def _check_tree(tag_fd, stages=PRE_ALT_STAGES):
    check, final = "UPSTREAM_INVENTORY", STAGES[-1]
    with _gate(check, "staging tree"):
        names = set(os.listdir(tag_fd))
        candidate = stages == ALT_STAGES and final in names and stat.S_ISDIR(
            os.stat(final, dir_fd=tag_fd, follow_symlinks=False).st_mode)
    optional = {final} if candidate else set()
    later = (names & set(STAGES[len(stages):])) - optional
    if later:
        _fail(check, f"{min(later)} exists past the audited stages; this pass never opens it")
    if names - optional != {DESCRIPTOR_FILE, JOURNAL_DIR, *stages, PRE_ALT_DIR}:
        _fail(check, f"the staging tree is not exactly descriptor.json, journal, PRE_ALT and {'/'.join(stages)}")


def _read_request(tag_fd, design_id, profile, committed, heads, n_alt, stack, sealed=False):
    check, rel = "UPSTREAM_INVENTORY", f"{PRE_ALT_DIR}/{REQUEST_FILE}"
    with _gate(check, PRE_ALT_DIR):
        directory = d6._dir_at(tag_fd, PRE_ALT_DIR, PRE_ALT_DIR)
        stack.callback(os.close, directory)
        names = sorted(os.listdir(directory))
    expected = [REQUEST_FILE, SEAL_FILE] if sealed else [REQUEST_FILE]
    if names != expected:
        _fail(check, f"{PRE_ALT_DIR} must hold exactly {expected}; a committed seal is never re-sealed or skipped")
    with _gate(check, rel):
        data = d6._read_at(directory, REQUEST_FILE, rel, PRE_ALT_MAX)
    request = _json(data, rel, PRE_ALT_MAX, check)
    if set(request) != REQUEST_FIELDS or not _hex(request["alt_null_prefix_sha256"]):
        _fail(check, f"{rel}: not the closed pre-ALT request with a data-only prefix digest")
    _same(data, {"schema_version": SCHEMA, "object": REQUEST_OBJECT, "design_id": design_id, "profile": profile,
                 "phases": {stage: committed[f"{stage}/{PHASE_FILE}"][0] for stage in PRE_ALT_STAGES},
                 "journal_sha256": heads[-1], "journal_entries": len(heads) - 1, "n_alt": n_alt,
                 "alt_null_prefix_sha256": request["alt_null_prefix_sha256"]}, check, rel)
    if not sealed:
        return data, request, None
    with _gate(check, f"{PRE_ALT_DIR}/{SEAL_FILE}"):
        return data, request, d6._read_at(directory, SEAL_FILE, f"{PRE_ALT_DIR}/{SEAL_FILE}", PRE_ALT_MAX)


def _stage_reader(tag_fd, committed, stack, stages=PRE_ALT_STAGES):
    check, fds = "UPSTREAM_INVENTORY", {}
    for stage in stages:
        with _gate(check, stage):
            fds[stage] = d6._dir_at(tag_fd, stage, stage)
            stack.callback(os.close, fds[stage])
            listed = set(os.listdir(fds[stage]))
        if listed != {rel.partition("/")[2] for rel in committed if rel.partition("/")[0] == stage}:
            _fail(check, f"{stage}: directory differs from its committed files (orphan, missing or foreign path)")

    def read(rel):
        stage, _, name = rel.partition("/")
        if rel not in committed or stage not in fds:
            _fail(check, f"{rel}: not a committed file of the opened {'/'.join(stages)} scope")
        with _gate(check, rel):
            data = d6._read_at(fds[stage], name, rel, FILE_MAX)
        if (_sha(data), len(data)) != committed[rel]:
            _fail(check, f"{rel}: sha256 or size differs from the journal")
        return data
    return read


def _calendar(ctx):
    check = "CALENDAR_RECONSTRUCTED"
    with _gate(check, "source inspection"):
        ctx.src = d6.inspect_sources(ctx.src_cfg, ctx.root)
        days, found = ctx.src["days"], ctx.src["provenance"]
        dates = {role: _sha("".join(f"{day}\n" for day in days[a:b]).encode("ascii"))
                 for role, (_, a, b, _, _) in SIGNED_CALENDAR.items()}
        ends = all((str(days[a]), str(days[b - 1])) == (start, end) for _, a, b, start, end in SIGNED_CALENDAR.values())
        provenance = {key: found[key] for key in SOURCE_PROVENANCE}
    if not ends or dates != ctx.dates or calendar_sha256(dates) != ctx.calendar:
        _fail(check, "the authorized calendar does not reproduce the signed role dates and calendar digest")
    if provenance != {key: ctx.source[key] for key in SOURCE_PROVENANCE}:
        _fail(check, "inspected source provenance differs from the sealed source-freeze capsule")
    return {"calendar_sha256": ctx.calendar, "dates_sha256": dates}


def _block(ctx, role):
    if role not in ctx.blocks:
        check, (_, a, b, start, end) = "CALENDAR_RECONSTRUCTED", SIGNED_CALENDAR[role]
        with _gate(check, f"{role} block"):
            block, provenance = d6.role_block(ctx.src, role, ctx.inputs[role])
            digest = _sha(np.ascontiguousarray(block, dtype="<f8").tobytes())
            signed = (provenance["role"], provenance["rows"], provenance["dates"], provenance["dates_sha256"],
                      provenance["block_sha256"])
        if (digest != ctx.inputs[role] or block.shape != (b - a, N_ASSETS)
                or signed != (role, [a, b], [start, end], ctx.dates[role], digest)):
            _fail(check, f"{role}: the read block differs from its sealed bytes, signed rows or dates")
        ctx.blocks[role] = block, provenance
    return ctx.blocks[role]


def _noise(prefix, role, indices, block):
    """Independent START/SIGN draws of the eight-word keys, day-sign and signed-noise digests, strata and pairing."""
    a, span = SIGNED_CALENDAR[role][1], block.shape[0] - HORIZON + 1
    rel, signs_hex, noise_hex = np.empty(len(indices), dtype=np.int64), [], []
    for row, index in enumerate(indices):
        rel[row] = _rng(_words(prefix, role, "START", None, index)).integers(0, span, dtype=np.int64)
        signs = _rng(_words(prefix, role, "SIGN", None, index)).choice((-1.0, 1.0), size=HORIZON)
        window = block[rel[row]:rel[row] + HORIZON]
        signs_hex.append(_sha(np.ascontiguousarray(signs, dtype="<f8").tobytes()))
        noise_hex.append(_sha(np.ascontiguousarray(signs[:, None] * window, dtype="<f8").tobytes()))
    lineage = {"start_abs": a + rel, "start_stratum": (STRATA * rel // span).astype(np.int8),
               "sign_sha256": _hex_rows(signs_hex), "noise_sha256": _hex_rows(noise_hex)}
    return lineage, [[index, a + int(r), s, z] for index, r, s, z in zip(indices, rel, signs_hex, noise_hex)]


def _direction(arrays, replay, ref, family, rel, check="NOISE_RECONSTRUCTED"):
    """DEV_ALT/ALT translations: exact replay, row digests, REF family support, sign amplitude and proxy I* = 0.25."""
    delta, fixed = arrays["delta"], FAMILY_SUPPORT[family]
    digests = _hex_rows([_sha(np.ascontiguousarray(row, dtype="<f8").tobytes()) for row in delta])
    _same_arrays({"delta": delta, "delta_sha256": arrays["delta_sha256"]},
                 {"delta": replay["delta"], "delta_sha256": digests}, check, rel, "direction replay")
    support = np.zeros(N_ASSETS, dtype=bool)
    support[[pc - 1 for pc in (range(2, K + 2) if fixed is None else fixed)]] = True
    with _gate(check, f"{rel} direction geometry"):
        coords = delta @ ref["V"]
        proxy = 0.5 * np.einsum("bn,nb->b", delta, np.linalg.solve(ref["sigma"], delta.T))
        scale = np.linalg.norm(delta, axis=1)[:, None]
        ok = bool((np.abs(coords[:, ~support]) <= RTOL * scale).all()
                  and np.allclose(proxy, I_STAR, rtol=RTOL, atol=ATOL))
        if fixed is not None:
            ok = ok and bool(np.allclose(np.abs(coords[:, support]) / np.sqrt(ref["lam"][support]),
                                         math.sqrt(2.0 * I_STAR / len(fixed)), rtol=RTOL, atol=0.0))
    if not ok:
        _fail(check, f"{rel}: a REF translation leaves its family support, sign amplitude or proxy I* = 0.25")


def _sidecar(ctx, rel, data, chain, npz, spec, names, **fields):
    expected = {"schema_version": SCHEMA, "design_id": ctx.design_id, "upstream_sha256": chain, "npz_sha256": _sha(npz),
                "arrays": {name: [spec[name][0], list(spec[name][1])] if name in spec else None for name in names},
                **fields}
    if set(expected) != SIDECAR_FIELDS:
        _fail("IDENTITY", f"{rel}: the replayed sidecar is not the closed D6 sidecar schema")
    _same(data, expected, "UPSTREAM_INVENTORY", rel)


def _frame_unit(ctx, stage, unit, chain):
    role, check = unit["name"], "FITS_RECONSTRUCTED"
    rel, spec = f"{stage}/{role}", _frame_spec(role)
    if _npz_bound(spec) >= FILE_MAX:
        _fail("RESOURCE_LIMITS", f"{rel}: the closed frame spec reaches the file bound")
    side, npz = ctx.read(f"{rel}.json"), ctx.read(f"{rel}.npz")
    arrays = _decode(npz, spec, check, f"{rel}.npz")
    block, provenance = _block(ctx, role)
    _frame_algebra(arrays, role, block, check, rel)
    with _gate(check, f"{rel} replay"):
        frame = d6.fit_frame(block, provenance, role)
        replay = {name: np.array([frame["shrinkage"]], dtype=np.float64) if name == "shrinkage"
                  else frame[FRAME_KEYS.get(name, name)] for name in spec}
        digest = _canon_sha(frame)
    _same_arrays(arrays, replay, check, rel)
    if role == "FIT" and (ctx.inputs["FIT"] == ctx.inputs["REF"] or ctx.dates["FIT"] == ctx.dates["REF"]):
        _fail(check, "REF and FIT do not come from distinct signed blocks")
    ctx.frames[role], ctx.shas[role], ctx.npz_max = frame, digest, max(ctx.npz_max, len(npz))
    _sidecar(ctx, f"{rel}.json", side, chain, npz, spec, FRAME_ARRAYS, phase=stage, source_block_id=role,
             source_dates_sha256=ctx.dates[role], seed_role=None, family_code=None, first_replicate=None, count=None,
             fit_sha256=digest if role == "FIT" else None, ref_sha256=digest if role == "REF" else None,
             effective_cell_ids=None, calibration_ids=None, pairing_sha256=None)
    return _sha(npz), _sha(side)


def _path_unit(ctx, stage, unit, chain):
    sub, family, first, count = (unit[key] for key in ("phase", "family", "first", "count"))
    role, rel, scan = SEED_ROLE_OF[sub], f"{stage}/{unit['name']}", SCAN_CHECKS[sub]
    plan = ctx.dev_plan if stage == "DEV" else ctx.plan
    calibration = {"DEV_ALT": ctx.thresholds, "HOLD": ctx.cal, "ALT_NULL": ctx.cal}.get(sub)
    cells, indices = len(plan["cells"]), tuple(range(first, first + count))
    with _gate("RESOURCE_LIMITS", rel):
        partition_bound(sub, count, cells)
    if count > ctx.rows:
        _fail("RESOURCE_LIMITS", f"{rel}: {count} rows exceed the signed partition and scan batch bound")
    side, npz = ctx.read(f"{rel}.json"), ctx.read(f"{rel}.npz")
    spec = record_spec(sub, count, cells)
    arrays = _decode(npz, spec, scan, f"{rel}.npz")
    ctx.npz_max = max(ctx.npz_max, len(npz))
    block, provenance = _block(ctx, role)
    lineage, pairing = _noise(ctx.prefix, role, indices, block)
    _same_arrays({name: arrays[name] for name in lineage}, lineage, "NOISE_RECONSTRUCTED", rel, "seed reconstruction")
    ref = ctx.frames["REF"] if sub == "DEV_ALT" else None
    with _gate(scan, f"{rel} replay"):
        record = d6.cohort_batch(block, provenance, ctx.frames["FIT"], ctx.cfg, ctx.profile, sub, indices, plan,
                                 calibration=calibration, ref=ref, family=family)
        replay = _replayed(record, spec)
    if ref is not None:
        _direction(arrays, replay, ref, family, rel)
    scanned = [name for name in spec if name in SCAN_ARRAYS]
    _same_arrays({n: arrays[n] for n in scanned}, {n: replay[n] for n in scanned}, scan, rel)
    if calibration is not None:
        _ge(arrays["maxima"], arrays["first"], [row["h"] for row in calibration["calibrations"]], scan, rel)
    if "mask_bits" in spec:
        _mask_algebra(arrays["mask_bits"], scan, rel)
    _sidecar(ctx, f"{rel}.json", side, chain, npz, spec, RECORD_ARRAYS, phase=sub, source_block_id=role,
             source_dates_sha256=ctx.dates[role], seed_role=role,
             family_code=0 if family is None else FAMILIES[family], first_replicate=first, count=count,
             fit_sha256=ctx.shas["FIT"], ref_sha256=ctx.shas["REF"] if ref is not None else None,
             effective_cell_ids=[cell["cell_id"] for cell in plan["cells"]],
             calibration_ids=None if calibration is None else [row["calibration_id"]
                                                               for row in calibration["calibrations"]],
             pairing_sha256=_canon_sha(pairing) if ref is not None else None)
    ctx.found.setdefault((sub, family), []).append({"maxima": replay["maxima"], "first": replay.get("first"),
                                                    "pairing": pairing})
    return _sha(npz), _sha(side)


def _joined(ctx, sub, family=None):
    parts = ctx.found[sub, family]
    first = None if parts[0]["first"] is None else np.concatenate([part["first"] for part in parts])
    return np.concatenate([part["maxima"] for part in parts]), first, [row for part in parts for row in part["pairing"]]


def _source(ctx, role):
    return {"source_block_id": role, "source_block_sha256": ctx.inputs[role], "source_dates_sha256": ctx.dates[role],
            "fit_sha256": ctx.shas["FIT"], "seed_prefix": ctx.prefix}


def _calibration(kind, plan, maxima, source):
    """Global per-cell GE nextafter rank thresholds over the complete ordered maxima, with their identities."""
    rows = []
    for j, cell in enumerate(plan["cells"]):
        column = np.ascontiguousarray(maxima[:, j], dtype=np.float64)
        row = {**rank_threshold(column), "prior": cell["prior"], "policy": cell["policy"], "cell_id": cell["cell_id"],
               "input_maxima_sha256": _sha(column.tobytes())}
        identity = {key: row[key] for key in ("rule", "alpha", "n", "r", "b", "h", "exceedances", "cell_id",
                                              "input_maxima_sha256")}
        row["calibration_id"] = _canon_sha({"schema_version": SCHEMA, "object": "calibration", "kind": kind,
                                            "plan_sha256": plan["sha256"], **source, **identity})
        rows.append(row)
    return _sealed({"schema_version": SCHEMA, "object": kind, "plan_sha256": plan["sha256"], **source,
                    "n": int(maxima.shape[0]), "reading": RANK_READING if kind == "cal_thresholds" else DEV_READING,
                    "calibrations": rows})


def _claim(found, expected, check, what):
    with _gate(check, what):
        canonical = json.loads(_canon(expected))
    where = _first_diff(found, canonical)
    if where:
        _fail(check, f"{what}: {where} differs from the independent replay")


def _claimed(ctx, stage):
    if stage not in DERIVED_STAGES:
        return None, {}
    rel = f"{stage}/{DERIVED_FILE}"
    data = ctx.read(rel)
    return data, _json(data, rel, FILE_MAX, "UPSTREAM_INVENTORY")


def _dev_choice(ctx):
    """Exact integer RMST numerators of the 12 DEV_ALT cells per multiplier, ranked with the smallest-multiplier tie."""
    check, plan, thresholds = "DEV_AND_ALIASES_INDEPENDENT", ctx.dev_plan, ctx.thresholds
    n, column = ctx.sizes["DEV_ALT_PER_FAMILY"], {(c["prior"], c["policy"]): j for j, c in enumerate(plan["cells"])}
    joined = {family: _joined(ctx, "DEV_ALT", family) for family in FAMILIES}
    pairing = joined[next(iter(FAMILIES))][2]
    if any(item[2] != pairing for item in joined.values()) or len(pairing) != n:
        _fail(check, "DEV_ALT families do not share one complete start, sign and noise pairing")
    delays = {family: np.where(item[1] < 0, HORIZON, item[1]).astype(np.int64) for family, item in joined.items()}
    candidates = []
    for m in MULTIPLIERS:
        prior = f"M{m}"
        rows = [[family, policy, int(delays[family][:, column[prior, policy]].sum())]
                for family in FAMILIES for policy in POLICIES]
        cals = [row for row in thresholds["calibrations"] if row["prior"] == prior]
        numerator = sum(row[2] for row in rows)
        candidates.append({"multiplier": m, "prior": prior, "s2": plan["priors"][prior],
                           "thresholds": [row["h"] for row in cals],
                           "calibration_ids": [row["calibration_id"] for row in cals], "contributions": rows,
                           "numerator": numerator, "J": numerator / (len(rows) * n)})
    with _gate(check, "DEV ranking"):
        ranking = dev_ranking([(row["numerator"], row["multiplier"]) for row in candidates])
    best = ranking[0]
    choice = _sealed({"schema_version": SCHEMA, "object": "dev_choice", "plan_sha256": plan["sha256"],
                      "thresholds_sha256": thresholds["sha256"], "tie_rule": DEV_TIE_RULE, "n_null": thresholds["n"],
                      "n_alt": n, "pairing_sha256": _canon_sha(pairing), "s2_common": plan["priors"]["M1"],
                      "candidates": candidates, "multiplier": best, "s2_dev": plan["priors"][f"M{best}"],
                      "alias": best == 1})
    return choice, ranking


def _derive_stage(ctx, stage, data, evidence):
    if stage == "DEV":
        check = "DEV_AND_ALIASES_INDEPENDENT"
        choice, ranking = _dev_choice(ctx)
        with _gate(check, "effective plan"):
            ctx.plan = effective_plan(choice)
        _check_alias(ctx.plan, choice, check)
        body = {"thresholds": ctx.thresholds, "choice": choice, "plan": ctx.plan}
        evidence["dev"] = {"ranking": ranking, "numerators": {c["prior"]: c["numerator"] for c in choice["candidates"]},
                           "multiplier": choice["multiplier"], "alias": choice["alias"],
                           "choice_sha256": choice["sha256"], "plan_sha256": ctx.plan["sha256"]}
    elif stage == "CAL":
        check = "CAL_GLOBAL"
        with _gate(check, "global CAL thresholds"):
            ctx.cal = _calibration("cal_thresholds", ctx.plan, _joined(ctx, "CAL")[0], _source(ctx, "CAL"))
        body = {"plan": ctx.plan, "calibration": ctx.cal}
        evidence["cal"] = [{key: row[key] for key in ("prior", "policy", "cell_id", "calibration_id", "n", "r", "b", "h",
                                                       "exceedances")} for row in ctx.cal["calibrations"]]
    else:
        return None
    _same(data, {"schema_version": SCHEMA, "object": f"{stage.lower()}_derived", "design_id": ctx.design_id, **body},
          check, f"{stage}/{DERIVED_FILE}")
    return _sha(data)


def _nulls(ctx, request):
    """Distinct HOLD and ALT_NULL blocks: paired counts, whole-block CP statuses and the data-only ALT_NULL prefix."""
    check, roles = "NULLS_AND_PAIRINGS", ("CAL", "HOLD", "ALT_BUNDLE")
    if len({ctx.dates[role] for role in roles}) != 3 or len({ctx.inputs[role] for role in roles}) != 3:
        _fail(check, "CAL, HOLD and ALT_BUNDLE must keep three distinct signed blocks and dates")
    logical, pairs, statuses = _logical(ctx.plan), {}, {}
    for sub in NULL_SUBS:
        hit = _joined(ctx, sub)[1] > 0
        n, pairs[sub], statuses[sub] = int(hit.shape[0]), [], []
        for pair in PAIRS:
            (ja, cell_a, _), (jb, cell_b, _) = logical[pair[0]], logical[pair[1]]
            with _gate(check, f"{sub} {_pair_label(pair)}"):
                b, c = paired_counts(hit[:, ja], hit[:, jb])
            if cell_a == cell_b and (b, c) != (0, 0):
                _fail(check, f"{sub} {_pair_label(pair)}: an alias pair is not a structural zero")
            pairs[sub].append({"pair": _pair_label(pair), "cell_id_a": cell_a, "cell_id_b": cell_b, "n": n, "b": b,
                               "c": c, "structural_zero": cell_a == cell_b})
        for prior, policy in LOGICAL_CELLS:
            j, cell, alias = logical[prior, policy]
            with _gate("NULL_STATUSES", f"{sub} {prior}/{SHORT[policy]}"):
                reading = null_status(int(np.count_nonzero(hit[:, j])), n)
            statuses[sub].append({"prior": prior, "policy": policy, "cell_id": cell,
                                  "alias_of": "COMMON" if alias else None, **reading})
    pairing = _joined(ctx, "ALT_NULL")[2][:request["n_alt"]]
    prefix = _canon_sha({"seed_role": "ALT_BUNDLE", "source_block_sha256": ctx.inputs["ALT_BUNDLE"],
                         "pairing": pairing})
    if len(pairing) != request["n_alt"] or prefix != request["alt_null_prefix_sha256"]:
        _fail(check, "the request's data-only ALT_NULL prefix is not the first n_alt independently rebuilt pairings")
    return {"null_pairs": pairs, "null_statuses": statuses, "alt_null_prefix_sha256": prefix}


def _replay(ctx, schedule, request):
    """Data phase: rebuild each pre-ALT artifact from the authorized sources, then compare the claimed bytes."""
    evidence, upstream = {"calendar": _calendar(ctx)}, ctx.design_id
    with _gate("DEV_AND_ALIASES_INDEPENDENT", "DEV candidate plan"):
        ctx.dev_plan = dev_plan()
    for stage in PRE_ALT_STAGES:
        derived, claimed = _claimed(ctx, stage)
        chain, entries = upstream, []
        for unit in schedule[stage]:
            if unit["phase"] == "DEV_ALT" and ctx.thresholds is None:
                with _gate("DEV_AND_ALIASES_INDEPENDENT", "DEV_NULL thresholds"):
                    ctx.thresholds = _calibration("dev_thresholds", ctx.dev_plan, _joined(ctx, "DEV_NULL")[0],
                                                  _source(ctx, "DEV_NULL"))
                _claim(claimed.get("thresholds"), ctx.thresholds, "DEV_AND_ALIASES_INDEPENDENT",
                       f"{stage}/{DERIVED_FILE} thresholds")
            digests = (_frame_unit if stage == "SETUP" else _path_unit)(ctx, stage, unit, chain)
            entries.append(_entry(unit, *digests))
            chain = digests[1]
        phase = {"schema_version": SCHEMA, "design_id": ctx.design_id, "phase": stage, "upstream_sha256": upstream,
                 "partitions": entries, "derived_sha256": _derive_stage(ctx, stage, derived, evidence)}
        data = _same(ctx.read(f"{stage}/{PHASE_FILE}"), phase, "UPSTREAM_INVENTORY", f"{stage}/{PHASE_FILE}")
        upstream, ctx.phases[stage] = _sha(data), (data, entries)
        if stage == "SETUP":
            with _gate("FITS_RECONSTRUCTED", "REF/FIT geometry"):
                evidence["geometry"] = _head_geometry(ctx.frames["REF"], ctx.frames["FIT"])
    evidence.update(_nulls(ctx, request), fits=dict(ctx.shas),
                    resources={"partition_rows": ctx.rows, "npz_bytes_max": ctx.npz_max, "file_max": FILE_MAX})
    return evidence


def _seal_bytes(design_id, raw, request, auditor):
    body = {"schema_version": SCHEMA, "object": SEAL_OBJECT, "design_id": design_id, "request_sha256": _sha(raw),
            "phases": request["phases"], "journal_sha256": request["journal_sha256"],
            "alt_null_prefix_sha256": request["alt_null_prefix_sha256"], "verdict": VERDICT,
            "auditor_sha256": auditor, "checks": list(PRE_ALT_CHECKS)}
    data = _canon(body)
    if set(body) != SEAL_FIELDS or not 0 < len(data) < PRE_ALT_MAX:
        _fail("RESOURCE_LIMITS", "the seal is not a closed PRE_ALT seal below its size bound")
    return data


def audit_pre_alt(*, go, go_sha256, token, runs, config, source_freeze, source_root, environ):
    """Read-only first pass: authenticate, bind, replay the five sealed stages and return the exact PASS seal."""
    _parity()
    body, phases, resume = _check_go(go, go_sha256, token)
    if not all(isinstance(path, (str, os.PathLike)) for path in (runs, source_root)):
        _fail("AUTHORITY", "staging runs and the source root must be explicit paths")
    design_id = body["design_id"]
    with contextlib.ExitStack() as stack:
        tag_fd, data = _open_tag(runs, body, stack)
        descriptor = _bind_descriptor(body, data, phases, environ)
        schedule, rows, sizes = _schedule(descriptor)
        _check_tree(tag_fd)
        entries, heads = _read_journal(tag_fd, design_id, stack)
        _bind_journal(entries, heads, go_sha256, body["stage"], phases, resume)
        committed = _check_sequence(entries, schedule)
        auditor = _check_code(descriptor["source_hashes"]["code"])
        raw, request, _ = _read_request(tag_fd, design_id, descriptor["profile"], committed, heads,
                                        sizes["ALT_PER_FAMILY"], stack)
        ident = _identities(descriptor, config, source_freeze, source_root)
        ctx = _Context(design_id=design_id, inputs=dict(descriptor["input_block_sha256"]), sizes=sizes, rows=rows,
                       read=_stage_reader(tag_fd, committed, stack), **ident)
        evidence = _replay(ctx, schedule, request)
    seal = _seal_bytes(design_id, raw, request, auditor)
    with _gate("IDENTITY", "evidence"):
        encoded = _canon({"schema_version": SCHEMA, "object": EVIDENCE_OBJECT, "design_id": design_id,
                          "request_sha256": _sha(raw), "seal_sha256": _sha(seal), "seed_plan": ident["seed_plan"],
                          **evidence})
    return PreAltAudit(seal=seal, seal_sha256=_sha(seal), request_sha256=_sha(raw), evidence=encoded)


ALT_ROLE, ALT_ROWS = "ALT_BUNDLE", ("maxima", "first", "mask_bits", "delta", "delta_sha256")
ALT_WITNESS_PATHS = 32


@dataclasses.dataclass(frozen=True, eq=False)
class _AltReplay:
    """Verified second-pass evidence and staged inputs with a tag descriptor scoped to the audit."""

    seal: bytes
    seal_sha256: str
    request: bytes
    auditor_sha256: str
    journal_sha256: str
    evidence: dict
    prefix: dict
    phases: dict
    sample: dict
    alt: dict
    context: _Context = dataclasses.field(repr=False)
    tag_fd: int = dataclasses.field(repr=False)


def _alt_delta(prefix, ref, family, indices):
    fixed = FAMILY_SUPPORT[family]
    columns = np.array(range(2, K + 2) if fixed is None else fixed) - 1
    rngs = [_rng(_words(prefix, ALT_ROLE, "DIRECTION", family, index)) for index in indices]
    draws = np.stack([rng.standard_normal(K) if fixed is None else rng.choice((-1.0, 1.0), size=len(fixed))
                      for rng in rngs])
    b = np.zeros((len(indices), N_ASSETS))
    if fixed is None:
        b[:, columns] = math.sqrt(2.0 * I_STAR) * draws / np.sqrt((draws * draws).sum(axis=1))[:, None]
    else:
        b[:, columns] = draws * math.sqrt(2.0 * I_STAR / len(fixed))
    return (b * np.sqrt(ref["lam"])) @ ref["V"].T


def _alt_prefix(ctx, request, seal_sha256):
    return _sealed({"schema_version": SCHEMA, "object": "alt_prefix", "plan_sha256": ctx.plan["sha256"],
                    "calibration_sha256": ctx.cal["sha256"], "source_block_sha256": ctx.inputs[ALT_ROLE],
                    "source_dates_sha256": ctx.dates[ALT_ROLE], "fit_sha256": ctx.shas["FIT"],
                    "seed_prefix": ctx.prefix, "n_null": ctx.sizes["ALT_NULL"], "n_alt": request["n_alt"],
                    "pairing": _joined(ctx, "ALT_NULL")[2][:request["n_alt"]], "seal_sha256": seal_sha256,
                    "prefix_sha256": request["alt_null_prefix_sha256"]})


def _alt_null_part(ctx, unit, n_alt):
    parts = [entry for entry in ctx.phases["ALT_NULL"][1] if entry["first"] == unit["first"]]
    end = unit["first"] + unit["count"]
    if len(parts) != 1 or not (unit["count"] == parts[0]["count"]
                               or (end == n_alt and unit["count"] < parts[0]["count"])):
        _fail("PREFIX_IDENTITY", f"ALT/{unit['name']}: the slice is not aligned on one sealed ALT_NULL partition")
    return {key: parts[0][key] for key in ALT_NULL_PART}


def _alt_unit(ctx, unit, chain, prefix):
    family, first, count = unit["family"], unit["first"], unit["count"]
    rel, cells, indices = f"ALT/{unit['name']}", len(ctx.plan["cells"]), tuple(range(first, first + count))
    with _gate("RESOURCE_LIMITS", rel):
        partition_bound("ALT", count, cells)
    if count > ctx.rows:
        _fail("RESOURCE_LIMITS", f"{rel}: {count} rows exceed the signed partition and scan batch bound")
    side, npz = ctx.read(f"{rel}.json"), ctx.read(f"{rel}.npz")
    spec = record_spec("ALT", count, cells)
    arrays = _decode(npz, spec, "ALT_REPLAYED", f"{rel}.npz")
    ctx.npz_max = max(ctx.npz_max, len(npz))
    block, _ = _block(ctx, ALT_ROLE)
    lineage, pairing = _noise(ctx.prefix, ALT_ROLE, indices, block)
    _same_arrays({name: arrays[name] for name in lineage}, lineage, "ALT_REPLAYED", rel, "seed reconstruction")
    if pairing != prefix["pairing"][first:first + count]:
        _fail("PREFIX_IDENTITY", f"{rel}: starts, signs or noise leave the sealed ALT_NULL prefix")
    with _gate("GEOMETRY", f"{rel} directions"):
        delta = _alt_delta(ctx.prefix, ctx.frames["REF"], family, indices)
    _direction(arrays, {"delta": delta}, ctx.frames["REF"], family, rel, "GEOMETRY")
    thresholds = tuple(row["h"] for row in ctx.cal["calibrations"])
    _ge(arrays["maxima"], arrays["first"], thresholds, "CENSORING", rel)
    _mask_algebra(arrays["mask_bits"], "ALT_REPLAYED", rel)
    sample = tuple(sorted({first, first + count - 1}))
    rows = [index - first for index in sample]
    what = f"{rel} sample {list(sample)}"
    with _gate("ALT_REPLAYED", what):
        starts = lineage["start_abs"][rows] - SIGNED_CALENDAR[ALT_ROLE][1]
        windows = block[starts[:, None] + np.arange(HORIZON)]
        signs = np.stack([_rng(_words(ctx.prefix, ALT_ROLE, "SIGN", None, index)).choice((-1.0, 1.0), size=HORIZON)
                          for index in sample])
        fit = ctx.frames["FIT"]
        scores = d6.path_scores(windows, signs, fit)
        projected_partition_delta = delta @ fit["W"]
        scores += projected_partition_delta[rows, None, :]
        witness = int(np.searchsorted(sample, ALT_WITNESS_PATHS))
        if witness:
            direct = (signs[:witness, :, None] * windows[:witness] + delta[rows[:witness], None, :]) @ fit["W"]
            if not np.allclose(scores[:witness], direct, rtol=RTOL, atol=ATOL):
                _fail("ALT_REPLAYED", f"{what}: preprojection differs from the return-space witness")
        scan = d6.scan_cells(scores, ctx.plan, thresholds)
    _same_arrays({name: arrays[name][rows] for name in SCAN_ARRAYS}, {name: scan[name] for name in SCAN_ARRAYS},
                 "ALT_REPLAYED", what)
    digests = [_sha(np.ascontiguousarray(row, dtype="<f8").tobytes()) for row in delta]
    linked = _canon_sha({"alt_null_partition": _alt_null_part(ctx, unit, prefix["n_alt"]),
                         "prefix_sha256": prefix["prefix_sha256"], "delta_sha256": _canon_sha(digests),
                         "pairing_sha256": _canon_sha(pairing)})
    _sidecar(ctx, f"{rel}.json", side, chain, npz, spec, RECORD_ARRAYS, phase="ALT", source_block_id=ALT_ROLE,
             source_dates_sha256=ctx.dates[ALT_ROLE], seed_role=ALT_ROLE, family_code=FAMILIES[family],
             first_replicate=first, count=count, fit_sha256=ctx.shas["FIT"], ref_sha256=ctx.shas["REF"],
             effective_cell_ids=[cell["cell_id"] for cell in ctx.plan["cells"]],
             calibration_ids=[row["calibration_id"] for row in ctx.cal["calibrations"]], pairing_sha256=linked)
    return _sha(npz), _sha(side), {**{name: arrays[name] for name in ALT_ROWS}, "pairing": pairing, "sample": sample}


def _alt_phase(ctx, units, prefix):
    upstream = chain = _sha(ctx.phases["ALT_NULL"][0])
    entries, parts, sample = [], {family: [] for family in FAMILIES}, {}
    for unit in units:
        npz_sha, side_sha, part = _alt_unit(ctx, unit, chain, prefix)
        entries.append(_entry(unit, npz_sha, side_sha))
        parts[unit["family"]].append(part)
        sample[unit["name"]], chain = part["sample"], side_sha
    rel = f"ALT/{PHASE_FILE}"
    phase = {"schema_version": SCHEMA, "design_id": ctx.design_id, "phase": "ALT", "upstream_sha256": upstream,
             "partitions": entries, "derived_sha256": None}
    ctx.phases["ALT"] = _same(ctx.read(rel), phase, "UPSTREAM_INVENTORY", rel), entries
    alt = {}
    for family, items in parts.items():
        alt[family] = {name: np.concatenate([item[name] for item in items]) for name in ALT_ROWS}
        alt[family].update(pairing=[row for item in items for row in item["pairing"]],
                           partitions=[entry for entry in entries if entry["family"] == family])
        if alt[family]["pairing"] != prefix["pairing"]:
            _fail("PREFIX_IDENTITY", f"ALT {family} does not pair every replicate with the sealed ALT_NULL prefix")
    return alt, sample


@contextlib.contextmanager
def _alt_replay(*, go, go_sha256, token, runs, config, source_freeze, source_root, environ):
    """Yield the six independently verified stages while their descriptors stay open."""
    _parity()
    body, phases, resume = _check_go(go, go_sha256, token, pending=STAGES[-1])
    if not all(isinstance(path, (str, os.PathLike)) for path in (runs, source_root)):
        _fail("AUTHORITY", "staging runs and the source root must be explicit paths")
    design_id = body["design_id"]
    with contextlib.ExitStack() as stack:
        tag_fd, data = _open_tag(runs, body, stack)
        descriptor = _bind_descriptor(body, data, phases, environ)
        schedule, rows, sizes = _schedule(descriptor)
        _check_tree(tag_fd, ALT_STAGES)
        entries, heads = _read_journal(tag_fd, design_id, stack)
        _bind_journal(entries, heads, go_sha256, body["stage"], phases, resume)
        committed = _check_sequence(entries, schedule, ALT_STAGES)
        auditor = _check_code(descriptor["source_hashes"]["code"])
        closed = sum(entry["stage"] in PRE_ALT_STAGES for entry in entries)
        raw, request, seal = _read_request(tag_fd, design_id, descriptor["profile"], committed, heads[:closed + 1],
                                           sizes["ALT_PER_FAMILY"], stack, sealed=True)
        if seal != _seal_bytes(design_id, raw, request, auditor):
            _fail("PRE_ALT_SEAL_REVALIDATED", f"{PRE_ALT_DIR}/{SEAL_FILE} is not the exact canonical PASS seal "
                                              "of this request, pinned auditor and ALT_NULL completion head")
        ident = _identities(descriptor, config, source_freeze, source_root)
        ctx = _Context(design_id=design_id, inputs=dict(descriptor["input_block_sha256"]), sizes=sizes, rows=rows,
                       read=_stage_reader(tag_fd, committed, stack), **ident)
        evidence = _replay(ctx, schedule, request)
        prefix = _alt_prefix(ctx, request, _sha(seal))
        pre_reader, ctx.read = ctx.read, _stage_reader(tag_fd, committed, stack, ("ALT",))
        alt, sample = _alt_phase(ctx, schedule["ALT"], prefix)
        ctx.read = pre_reader
        yield _AltReplay(seal=seal, seal_sha256=_sha(seal), request=raw, auditor_sha256=auditor,
                         journal_sha256=heads[-1], evidence=evidence, prefix=prefix,
                         phases={stage: (_sha(phase), phase) for stage, (phase, _) in ctx.phases.items()},
                         sample=sample, alt=alt, context=ctx, tag_fd=tag_fd)


TRANSPORT_READING = "CALENDAR_TRANSPORT_DESCRIPTIVE"
NULL_SOURCES = {"CAL": "CAL", "HOLD": "HOLD", "ALT_NULL": ALT_ROLE}
TOST_MARGIN, HEAD_PREFIX_MAX, HEAD_FAMILY, PRIORITY_FAMILY = 0.01, 200, "F_HEAD_RESIDUAL", "F2_STRUCTURED_RESIDUAL"
TANGO_TAILS = (("0_025", 0.025), ("0_05", 0.05), ("0_05_3", 0.05 / 3))
CI_PROBS, HEAD_TAIL = (Fraction(1, 40), Fraction(39, 40)), Fraction(1, 60)
FPR_READINGS = ("DESCRIPTIVE_AT_OBSERVED_COMPARABLE_FPR_IN_BOTH_BLOCKS", "DESCRIPTIVE_AT_ATTAINED_FPR_ONLY",
                "NULL_FAILED_NO_GAIN_CLAIM")
PREFIX_READINGS = ("PREFIX_DETECTABLE", "PREFIX_DETECTABILITY_NOT_ESTABLISHED")
INTERACTION = "INTERACTION_DEV_MINUS_COMMON_OF_INFO_MINUS_FULL_K"
INTERACTION_PAIRS, SECONDARY_PAIRS = (PAIRS[2], PAIRS[3], PAIRS[4], PAIRS[6]), PAIRS[7:]
INFERENCE_CONTRACT = {
    "inference": {"tango_tails": [0.025, 0.05, "0.05/3"], "tost_margin": TOST_MARGIN,
                  "bootstrap_interval": "PERCENTILE_LINEAR_0_025_0_975", "secondary_prefix_full_comparison": True},
    "drift": {"head_geometry_min": HEAD_GEOMETRY_MIN, "head_max_prefix_rmst_fraction": HEAD_PREFIX_MAX / HORIZON,
              "head_ni_multiplier": 1.1, "head_tail": "0.05/3"}}
INFERENCE_COLUMNS = {name: tuple(columns.split()) for name, columns in (
    ("calibration.csv", "source_block_id kind reading prior policy cell_id alias_of calibration_id s2 n r b h "
                        "exceedances rule"),
    ("dev_summary.csv", "multiplier prior s2 family policy contribution numerator j_dev h calibration_id chosen "
                        "alias n_null n_alt tie_rule"),
    ("null_checks.csv", "null_role source_block_id reading prior policy cell_id alias_of calibration_id scope "
                        "stratum start_row_first start_row_last start_levels n k fpr cp_lower cp_upper cp_tail "
                        "null_limit status"),
    ("null_pairs.csv", "null_role source_block_id pair secondary prior_a policy_a cell_id_a prior_b policy_b "
                       "cell_id_b n b c delta structural_zero tango_lo_0_025 tango_hi_0_025 tango_lo_0_05 "
                       "tango_hi_0_05 tango_lo_0_05_3 tango_hi_0_05_3 tost_90 parity_0_05_3"),
    ("alt_metrics.csv", "family prior policy cell_id alias_of n B hits hits_at_horizon censored detected_fraction "
                        "censored_fraction restricted_time_sum rmst rmst_lo rmst_hi median_given_detection"),
    ("alt_contrasts.csv", "family kind contrast prior_a policy_a cell_id_a prior_b policy_b cell_id_b n B "
                          "numerator scale estimate ci_lo ci_hi upper upper_tail structural_zero priority "
                          "fpr_reading fpr_reason inconclusive_cells geometry_status prefix_upper prefix_status"),
    ("detection_curves.csv", "family kind prior_a policy_a prior_b policy_b day count n value"))}


def _inference_contract(cfg):
    check = "IDENTITY"
    with _gate(check, "inference contract"):
        declared = {section: {key: cfg[section][key] for key in keys} for section, keys in INFERENCE_CONTRACT.items()}
        n_boot = cfg["inference"]["bootstrap_replicates"]
    if _canon(declared) != _canon(INFERENCE_CONTRACT) or not (_int(n_boot) and 1 <= n_boot <= COHORT_MAX):
        _fail(check, "Tango tails, TOST margin, bootstrap interval or HEAD parameters differ from the D6 contract")
    return n_boot


def _cal_row(calibration, row, s2, prior, alias_of):
    return {"source_block_id": calibration["source_block_id"], "kind": calibration["object"].upper(),
            "reading": calibration["reading"], "prior": prior, "policy": row["policy"], "cell_id": row["cell_id"],
            "alias_of": alias_of, "calibration_id": row["calibration_id"], "s2": s2,
            **{key: row[key] for key in ("n", "r", "b", "h", "exceedances", "rule")}}


def _calibration_rows(ctx):
    """DEV_NULL candidate cells, effective CAL cells, then each DEV alias read on its COMMON cell and prior."""
    rows = []
    for plan, calibration in ((ctx.dev_plan, ctx.thresholds), (ctx.plan, ctx.cal)):
        if [row["cell_id"] for row in calibration["calibrations"]] != [cell["cell_id"] for cell in plan["cells"]]:
            _fail("CAL_GLOBAL", f"{calibration['object']}: calibrations leave the order of their plan cells")
        rows += [_cal_row(calibration, row, cell["s2"], cell["prior"], None)
                 for cell, row in zip(plan["cells"], calibration["calibrations"])]
    by_cell = {row["cell_id"]: row for row in ctx.cal["calibrations"]}
    for alias in ctx.plan["aliases"]:
        rows.append(_cal_row(ctx.cal, by_cell[alias["cell_id"]], ctx.plan["priors"][alias["alias_of"]],
                             alias["prior"], alias["alias_of"]))
    return rows


def _dev_rows(ctx, evidence):
    """Per candidate multiplier, its 12 family-policy delay sums rebuilt from the in-memory verified DEV_ALT rows."""
    choice, _ = _dev_choice(ctx)
    if choice["sha256"] != evidence["dev"]["choice_sha256"] or ctx.plan["upstream_sha256"] != choice["sha256"]:
        _fail("DEV_AND_ALIASES_INDEPENDENT", "the verified DEV records no longer rebuild the sealed DEV choice")
    cals = {(row["prior"], row["policy"]): row for row in ctx.thresholds["calibrations"]}
    return [{"multiplier": cand["multiplier"], "prior": cand["prior"], "s2": cand["s2"], "family": family,
             "policy": policy, "contribution": contribution, "numerator": cand["numerator"], "j_dev": cand["J"],
             "h": cals[cand["prior"], policy]["h"], "calibration_id": cals[cand["prior"], policy]["calibration_id"],
             "chosen": cand["multiplier"] == choice["multiplier"], "alias": choice["alias"],
             "n_null": choice["n_null"], "n_alt": choice["n_alt"], "tie_rule": choice["tie_rule"]}
            for cand in choice["candidates"] for family, policy, contribution in cand["contributions"]]


def _null_hits(ctx, role):
    """Hits and signed start strata of CAL (in-sample GE exceedances), HOLD or ALT_NULL (first alarms)."""
    maxima, first, pairing = _joined(ctx, role)
    _, a, b, _, _ = SIGNED_CALENDAR[NULL_SOURCES[role]]
    n_starts, cal = b - a - HORIZON + 1, ctx.cal["calibrations"]
    if role == "CAL":
        hit = maxima >= np.array([row["h"] for row in cal])
        if hit.sum(axis=0).tolist() != [row["exceedances"] for row in cal]:
            _fail("CAL_GLOBAL", "in-sample CAL exceedances differ from the verified global thresholds")
    else:
        hit = first > 0
    rel = np.array([row[1] for row in pairing], dtype=np.int64) - a
    if n_starts < STRATA or rel.shape != hit.shape[:1] or ((rel < 0) | (rel >= n_starts)).any():
        _fail("NULLS_AND_PAIRINGS", f"{role}: replicate starts leave the signed start levels of their block")
    return hit, STRATA * rel // n_starts, a, n_starts


def _null_check_rows(ctx, logical, cal_ids, statuses):
    """CAL, HOLD then ALT_NULL per logical cell: whole block, then the four signed start strata, empty ones kept."""
    rows = []
    for role in ("CAL", *NULL_SUBS):
        hit, strata, a, n_starts = _null_hits(ctx, role)
        levels, null = STRATA * np.arange(n_starts, dtype=np.int64) // n_starts, role != "CAL"
        scopes = [(None, 0, n_starts), *((s, int(np.argmax(levels == s)), int(np.count_nonzero(levels <= s)))
                                         for s in range(STRATA))]
        for prior, policy in LOGICAL_CELLS:
            (j, cell, alias), what = logical[prior, policy], f"{role} {prior}/{SHORT[policy]}"
            for stratum, lo, hi in scopes:
                column = hit[:, j] if stratum is None else hit[strata == stratum, j]
                n, k = int(column.size), int(np.count_nonzero(column))
                with _gate("NULL_STATUSES", f"{what} stratum {stratum}"):
                    reading = null_status(k, n) if n and null else {}
                if null and stratum is None and reading["status"] != statuses[role, prior, policy]:
                    _fail("NULL_STATUSES", f"{what}: the whole-block status differs from the first pass")
                rows.append({"null_role": role, "source_block_id": NULL_SOURCES[role],
                             "reading": TRANSPORT_READING if null else RANK_READING, "prior": prior,
                             "policy": policy, "cell_id": cell, "alias_of": "COMMON" if alias else None,
                             "calibration_id": cal_ids[cell], "scope": "BLOCK" if stratum is None else "START_STRATUM",
                             "stratum": stratum, "start_row_first": a + lo, "start_row_last": a + hi - 1,
                             "start_levels": hi - lo, "n": n, "k": k, "fpr": k / n if n else None,
                             "cp_lower": reading.get("cp_lower"), "cp_upper": reading.get("cp_upper"),
                             "cp_tail": CP_TAIL if null else None, "null_limit": NULL_LIMIT if null else None,
                             "status": reading.get("status") if stratum is None else None})
    return rows


def _pair_rows(evidence):
    """Nine signed pairs of HOLD, then ALT_NULL, on first-pass discordances; Tango, strict TOST, inclusive parity."""
    rows = []
    for role in NULL_SUBS:
        found = evidence["null_pairs"][role]
        if [row["pair"] for row in found] != [_pair_label(pair) for pair in PAIRS]:
            _fail("NULLS_AND_PAIRINGS", f"{role}: first-pass discordances leave the nine declared pairs in order")
        for pair, counts in zip(PAIRS, found):
            n, b, c, label = counts["n"], counts["b"], counts["c"], counts["pair"]
            row = {"null_role": role, "source_block_id": NULL_SOURCES[role], "pair": label,
                   "secondary": pair in SECONDARY_PAIRS, "prior_a": pair[0][0], "policy_a": pair[0][1],
                   "cell_id_a": counts["cell_id_a"], "prior_b": pair[1][0], "policy_b": pair[1][1],
                   "cell_id_b": counts["cell_id_b"], "n": n, "b": b, "c": c, "delta": (b - c) / n,
                   "structural_zero": counts["structural_zero"]}
            for suffix, tail in TANGO_TAILS:
                with _gate("CONTRASTS", f"{role} {label} Tango tail {suffix}"):
                    lo, hi = tango_interval(b, c, n, tail)
                row[f"tango_lo_{suffix}"], row[f"tango_hi_{suffix}"] = float(lo), float(hi)
            row["tost_90"] = row["tango_lo_0_05"] > -TOST_MARGIN and row["tango_hi_0_05"] < TOST_MARGIN
            row["parity_0_05_3"] = -TOST_MARGIN <= row["tango_lo_0_05_3"] and row["tango_hi_0_05_3"] <= TOST_MARGIN
            rows.append(row)
    return rows


def _fpr_gate(pair_rows, statuses, gated):
    """An involved NULL_FAILED bars gain claims, else both TOSTs decide; INCONCLUSIVE cells stay visible."""
    labels = [_pair_label(pair) for pair in gated]
    tost = {(row["null_role"], row["pair"]): row["tost_90"] for row in pair_rows}
    named = [(f"{role}:{prior}/{SHORT[policy]}", statuses[role, prior, policy]) for role in NULL_SUBS
             for prior, policy in LOGICAL_CELLS if any((prior, policy) in pair for pair in gated)]
    if any(status not in STATUSES for _, status in named):
        _fail("NULL_STATUSES", "an involved logical cell carries no known whole-block null status")
    failed = [name for name, status in named if status == "NULL_FAILED"]
    inconclusive = [name for name, status in named if status == "NULL_INCONCLUSIVE"]
    still_open = [f"{role}:{label}" for role in NULL_SUBS for label in labels if tost[role, label] is not True]
    if failed:
        reading, reason = FPR_READINGS[2], "NULL_FAILED:" + "|".join(failed)
    elif still_open:
        reading, reason = FPR_READINGS[1], "TOST_NOT_PASSED:" + "|".join(still_open)
    else:
        reading, reason = FPR_READINGS[0], None
    return {"fpr_reading": reading, "fpr_reason": reason, "inconclusive_cells": "|".join(inconclusive) or None}


def _bootstrap(prefix, family, values, n_boot):
    """Family-keyed whole-row resampling: one index draw per replicate, shared by every column, summed in int64."""
    n, sums = values.shape[0], np.empty((n_boot, values.shape[1]), dtype=np.int64)
    for index in range(n_boot):
        rng = _rng(_words(prefix, "BOOTSTRAP", "RESAMPLE", family, index))
        indices = rng.integers(0, n, size=n, dtype=np.int64)
        sums[index] = np.bincount(indices, minlength=n) @ values
    return sums


def _percentile(ordered, p, scale):
    rank = (ordered.size - 1) * p
    lower = math.floor(rank)
    lo, hi = int(ordered[lower]), int(ordered[min(lower + 1, ordered.size - 1)])
    return float((lo + (rank - lower) * (hi - lo)) / scale)


def _contrast_sides(logical, pair):
    if pair is None:
        return dict.fromkeys(("prior_a", "policy_a", "cell_id_a", "prior_b", "policy_b", "cell_id_b"))
    (prior_a, policy_a), (prior_b, policy_b) = pair
    return {"prior_a": prior_a, "policy_a": policy_a, "cell_id_a": logical[pair[0]][1], "prior_b": prior_b,
            "policy_b": policy_b, "cell_id_b": logical[pair[1]][1]}


def _alt_rows(ctx, family, first, n_boot, logical, gate, geometry):
    """Metrics, signed detection curves and paired bootstrap contrasts of one verified ALT family."""
    n = ctx.sizes["ALT_PER_FAMILY"]
    if (first.dtype != np.int16 or first.shape != (n, len(ctx.plan["cells"]))
            or not ((first == -1) | ((first >= 1) & (first <= HORIZON))).all()):
        _fail("CENSORING", f"ALT {family}: first alarms are not the planned 1..H days with -1 for censoring")
    T = np.where(first > 0, first, HORIZON).astype(np.int64)
    t = {cell: T[:, logical[cell][0]] for cell in LOGICAL_CELLS}
    stats = [("CELL", cell, t[cell]) for cell in LOGICAL_CELLS] + [("PAIR", p, t[p[0]] - t[p[1]]) for p in PAIRS]
    stats.append(("INTERACTION", INTERACTION_PAIRS,
                  (t["DEV", _I] - t["DEV", _F]) - (t["COMMON", _I] - t["COMMON", _F])))
    stats += [("NI", prior, 10 * t[prior, _I] - 11 * t[prior, _P]) for prior in ("COMMON", "DEV")]
    values = np.stack([column for *_, column in stats], axis=1)
    total = values.sum(axis=0, dtype=np.int64)
    with _gate("BOOTSTRAP", f"ALT {family} resampling"):
        boot = np.sort(_bootstrap(ctx.prefix, family, values, n_boot), axis=0)
    out, curves = {"alt_metrics.csv": [], "alt_contrasts.csv": [], "detection_curves.csv": []}, {}
    for i, cell in enumerate(LOGICAL_CELLS):
        j, cell_id, alias = logical[cell]
        alarms = first[:, j]
        hits, censored = np.sort(alarms[alarms > 0].astype(np.int64)), int(np.count_nonzero(alarms < 0))
        curves[cell] = np.searchsorted(hits, np.arange(1, HORIZON + 1), side="right")
        out["alt_metrics.csv"].append({
            "family": family, "prior": cell[0], "policy": cell[1], "cell_id": cell_id,
            "alias_of": "COMMON" if alias else None, "n": n, "B": n_boot, "hits": int(hits.size),
            "hits_at_horizon": int(np.count_nonzero(alarms == HORIZON)), "censored": censored,
            "detected_fraction": hits.size / n, "censored_fraction": censored / n,
            "restricted_time_sum": int(total[i]), "rmst": int(total[i]) / n,
            "rmst_lo": _percentile(boot[:, i], CI_PROBS[0], n), "rmst_hi": _percentile(boot[:, i], CI_PROBS[1], n),
            "median_given_detection": float(np.median(hits)) if hits.size else None})
    for a, b in [(cell, None) for cell in LOGICAL_CELLS] + list(PAIRS):
        counts = curves[a] if b is None else curves[a] - curves[b]
        out["detection_curves.csv"] += [
            {"family": family, "kind": "CELL" if b is None else "PAIR", "prior_a": a[0], "policy_a": a[1],
             "prior_b": None if b is None else b[0], "policy_b": None if b is None else b[1], "day": day,
             "count": count, "n": n, "value": count / n} for day, count in enumerate(counts.tolist(), start=1)]
    for i, (kind, key, _) in enumerate(stats):
        if kind == "CELL" or (kind == "NI" and family != HEAD_FAMILY):
            continue
        numerator = int(total[i])
        if kind == "NI":
            prefix_upper = _percentile(boot[:, LOGICAL_CELLS.index((key, _P))], 1 - HEAD_TAIL, n)
            row = {"family": family, "kind": "NON_INFERIORITY", "contrast": f"{key}/INFO-1.10x{key}/PREFIX",
                   **_contrast_sides(logical, ((key, _I), (key, _P))), "n": n, "B": n_boot,
                   "numerator": numerator, "scale": 10 * n, "estimate": numerator / (10 * n), "ci_lo": None,
                   "ci_hi": None, "upper": _percentile(boot[:, i], 1 - HEAD_TAIL, 10 * n), "upper_tail": "0.05/3",
                   "structural_zero": False, "priority": False,
                   **gate((PAIRS[0] if key == "COMMON" else PAIRS[1],)), "geometry_status": geometry,
                   "prefix_upper": prefix_upper,
                   "prefix_status": PREFIX_READINGS[0] if prefix_upper <= HEAD_PREFIX_MAX else PREFIX_READINGS[1]}
        else:
            pair = key if kind == "PAIR" else None
            label = _pair_label(pair) if pair else INTERACTION
            structural = all(logical[a][1] == logical[b][1] for a, b in ((pair,) if pair else INTERACTION_PAIRS[2:]))
            if structural and (numerator or boot[:, i].any()):
                _fail("CONTRASTS", f"ALT {family} {label}: an aliased contrast is not an exact structural zero")
            row = {"family": family, "kind": kind, "contrast": label, **_contrast_sides(logical, pair), "n": n,
                   "B": n_boot, "numerator": numerator, "scale": n, "estimate": numerator / n,
                   "ci_lo": _percentile(boot[:, i], CI_PROBS[0], n), "ci_hi": _percentile(boot[:, i], CI_PROBS[1], n),
                   "upper": None, "upper_tail": None, "structural_zero": structural,
                   "priority": family == PRIORITY_FAMILY and (pair is None or pair in INTERACTION_PAIRS[:2]),
                   **gate((pair,) if pair else INTERACTION_PAIRS), "geometry_status": None, "prefix_upper": None,
                   "prefix_status": None}
        out["alt_contrasts.csv"].append(row)
    return out


def _inference_rows(replay):
    """Ordered rows of the seven non-diagnostic FAIR tables, rebuilt from one verified replay only."""
    ctx, evidence = replay.context, replay.evidence
    n_boot, logical = _inference_contract(ctx.cfg), _logical(ctx.plan)
    cal_ids = {row["cell_id"]: row["calibration_id"] for row in ctx.cal["calibrations"]}
    statuses = {(role, row["prior"], row["policy"]): row["status"]
                for role in NULL_SUBS for row in evidence["null_statuses"][role]}
    pairs = _pair_rows(evidence)
    tables = {"calibration.csv": _calibration_rows(ctx), "dev_summary.csv": _dev_rows(ctx, evidence),
              "null_checks.csv": _null_check_rows(ctx, logical, cal_ids, statuses), "null_pairs.csv": pairs,
              "alt_metrics.csv": [], "alt_contrasts.csv": [], "detection_curves.csv": []}

    def gate(gated):
        return _fpr_gate(pairs, statuses, gated)

    for family in FAMILIES:
        geometry = evidence["geometry"]["status"] if family == HEAD_FAMILY else None
        out = _alt_rows(ctx, family, replay.alt[family]["first"], n_boot, logical, gate, geometry)
        for name, rows in out.items():
            tables[name] += rows
    if tuple(tables) != tuple(INFERENCE_COLUMNS) or any(
            not rows or any(tuple(row) != INFERENCE_COLUMNS[name] for row in rows) for name, rows in tables.items()):
        _fail("PUBLIC_PAYLOADS_CLOSED", "rebuilt inference rows leave their closed tables, order or columns")
    return tables


DIAGNOSTIC_COLUMNS = tuple("role source_block_id family policy stratum metric statistic axis_a axis_b lag level index "
                           "unit value count denominator".split())
BACKGROUND_SUBS, ACF_LAGS, TRIU = ("DEV_NULL", "CAL", *NULL_SUBS), (1, 5, 20), np.triu_indices(K)
ABS_LEVELS = (Fraction(19, 20), Fraction(99, 100), Fraction(999, 1000), Fraction(1))
DIAGNOSTICS_CONTRACT = {"acf_lags": list(ACF_LAGS), "signed_acf_first_paths_per_null_role": ALT_WITNESS_PATHS,
                        "source_start_bins": STRATA, "absolute_score_quantiles": [float(p) for p in ABS_LEVELS]}
HEAD_ROWS = (("head_I_joint_E", "PROXY", "I_E"), ("head_I_joint_P4", "PROXY", "I_P4"), ("head_f_E", "RATIO", "f_E"),
             ("head_f_REF", "RATIO", "f_REF"))


def _diagnostics_contract(cfg):
    check = "IDENTITY"
    with _gate(check, "diagnostics contract"):
        declared = {key: cfg["diagnostics"][key] for key in DIAGNOSTICS_CONTRACT}
    if _canon(declared) != _canon(DIAGNOSTICS_CONTRACT):
        _fail(check, "ACF lags, witness paths, start strata or |score| levels differ from the D6 contract")


def _drow(role, metric, unit, value=None, **fields):
    row = dict.fromkeys(DIAGNOSTIC_COLUMNS)
    row.update(fields, role=role, metric=metric, unit=unit, value=None if value is None else float(value))
    return row


def _finite(value):
    return float(value) if math.isfinite(value) else None


def _c_order(frame):
    """A verified frame with its arrays in the C order of their staged NPZ bytes, as the producer reloads them."""
    return {k: np.ascontiguousarray(v) if isinstance(v, np.ndarray) else v for k, v in frame.items()}


def _geometry_diag(geometry):
    signs, common = geometry["signs"], {"source_block_id": "REF", "family": HEAD_FAMILY}
    if len(signs) != 2 ** len(FAMILY_SUPPORT[HEAD_FAMILY]):
        _fail("GEOMETRY", "the sealed HEAD geometry does not enumerate the 16 REF sign profiles")
    rows = [_drow("REF_FIT", metric, unit, geometry[key][p], index=p, **common)
            for p in range(len(signs)) for metric, unit, key in HEAD_ROWS]
    return rows + [_drow("REF_FIT", "head_f_E_min", "RATIO", geometry["f_E_min"], statistic="MIN", count=len(signs),
                         **common)]


def _projection_diag(ref, fit, family, delta, n):
    """MIN, MEAN and MAX of one ALT family's monitor image: I_joint and q sums over I*, retention, PC1, beta, q."""
    if delta.shape != (n, N_ASSETS):
        _fail("GEOMETRY", f"ALT {family}: translations are not the planned {n} REF rows")
    with _gate("GEOMETRY", f"ALT {family} projection"):
        proj = d6.projection(ref, fit, delta)
    common, rows = {"source_block_id": ALT_ROLE, "family": family, "count": n}, []
    for metric, values in (("I_joint_E_over_I_star", proj["I_E"] / I_STAR),
                           ("I_joint_P4_over_I_star", proj["I_P4"] / I_STAR),
                           ("q_sum_over_I_star", proj["q"].sum(axis=1) / I_STAR),
                           ("retention_euclidean", proj["retention"]), ("pc1_leakage", proj["pc1"])):
        rows += [_drow("ALT", metric, "RATIO", value, statistic=statistic, **common)
                 for statistic, value in (("MIN", values.min()), ("MEAN", values.mean()), ("MAX", values.max()))]
    for metric, unit, values in (("beta", "SCORE", proj["beta"]), ("q", "PROXY", proj["q"])):
        for statistic, summary in (("MIN", values.min(axis=0)), ("MEAN", values.mean(axis=0)),
                                   ("MAX", values.max(axis=0))):
            rows += [_drow("ALT", metric, unit, summary[k], statistic=statistic, axis_a=k + 2, **common)
                     for k in range(K)]
    return rows


def _selection_diag(role, source, family, chunks, n):
    """Exact whole-horizon mask counters on bounded slices: daily dimension, axis use and within-path switches."""
    dims, axes = np.zeros((len(POLICIES), K + 1), dtype=np.int64), np.zeros((len(POLICIES), K), dtype=np.int64)
    switches, paths, what = np.zeros(len(POLICIES), dtype=np.int64), 0, f"{role} {family or source} masks"
    for words in chunks:
        if words.dtype != np.uint32 or words.shape[1:] != (HORIZON, len(POLICIES)):
            _fail("DIAGNOSTICS", f"{what}: words are not uint32 (paths, H, policies)")
        bits = (words[..., None] >> np.arange(K, dtype=np.uint32)) & np.uint32(1)
        dims += (bits.sum(axis=-1, dtype=np.int64)[..., None] == np.arange(K + 1)).sum(axis=(0, 1), dtype=np.int64)
        axes += bits.sum(axis=(0, 1), dtype=np.int64)
        switches += (words[:, 1:] != words[:, :-1]).sum(axis=(0, 1), dtype=np.int64)
        paths += words.shape[0]
    if paths != n or dims[:, 0].any():
        _fail("DIAGNOSTICS", f"{what}: {paths} of {n} planned paths, or a day selecting no axis")
    days, transitions, rows = paths * HORIZON, paths * (HORIZON - 1), []
    for p, policy in enumerate(POLICIES):
        common = {"source_block_id": source, "family": family, "policy": policy}
        rows += [_drow(role, "selection_dimension", "PATH_DAYS", int(dims[p, d]) / days, index=d,
                       count=int(dims[p, d]), denominator=days, **common) for d in range(1, K + 1)]
        rows += [_drow(role, "selection_axis", "PATH_DAYS", int(axes[p, k]) / days, axis_a=k + 2,
                       count=int(axes[p, k]), denominator=days, **common) for k in range(K)]
        rows.append(_drow(role, "mask_switches", "TRANSITIONS", int(switches[p]) / transitions,
                          count=int(switches[p]), denominator=transitions, **common))
    return rows


def _staged_masks(ctx, sub):
    """Reread one committed HOLD or ALT_NULL partition at a time through the restored pre-ALT reader."""
    cells = len(ctx.plan["cells"])
    for entry in ctx.phases[sub][1]:
        rel = f"{sub}/{entry['name']}.npz"
        yield _decode(ctx.read(rel), record_spec(sub, entry["count"], cells), "DIAGNOSTICS", rel)["mask_bits"]


def _moment_diag(role, source, stratum, paths):
    count = int(paths["score_sum"].shape[0])
    rows = [_drow(role, "paths", "PATHS", source_block_id=source, stratum=stratum, count=count)]
    if not count:
        return rows
    days, cross = count * HORIZON, np.zeros((K, K))
    cross[TRIU] = paths["score_cross"].sum(axis=0)
    cross = np.triu(cross) + np.triu(cross, 1).T
    mean = paths["score_sum"].sum(axis=0) / days
    cov = cross / days - np.outer(mean, mean)
    varying = paths["score_hi"].max(axis=0) > paths["score_lo"].min(axis=0)
    var = np.where(varying, np.maximum(np.diag(cov), 0.0), 0.0)
    common = {"source_block_id": source, "stratum": stratum, "count": days}
    for k in range(K):
        rows += [_drow(role, "score_second_moment", "SCORE_SQ", cross[k, k] / days, axis_a=k + 2, **common),
                 _drow(role, "score_variance", "SCORE_SQ", var[k], axis_a=k + 2, **common)]
    for i, j in zip(*np.triu_indices(K, 1)):
        value = cov[i, j] / math.sqrt(var[i] * var[j]) if var[i] > 0 and var[j] > 0 else None
        rows.append(_drow(role, "score_correlation", "RATIO", value, axis_a=int(i) + 2, axis_b=int(j) + 2, **common))
    for name, metric in (("raw", "acf_raw_energy"), ("res", "acf_residual_energy")):
        acf = d6.pooled_acf(paths[name])
        rows += [_drow(role, metric, "RATIO", _finite(acf[i]), lag=lag, **common) for i, lag in enumerate(ACF_LAGS)]
    return rows


def _witness_diag(role, source, parts, expected):
    count = sum(part["signed"].shape[0] for part in parts)
    if count != expected:
        _fail("DIAGNOSTICS", f"{role}: background witnesses are not its first {expected} paths")
    rows = [_drow(role, "witness_paths", "PATHS", source_block_id=source, count=count)]
    for name in ("unsigned", "signed"):
        acf = d6.pooled_acf(np.concatenate([part[name] for part in parts]))
        rows += [_drow(role, f"acf_score_{name}", "RATIO", _finite(acf[k, i]), source_block_id=source, axis_a=k + 2,
                       lag=lag, count=count) for k in range(K) for i, lag in enumerate(ACF_LAGS)]
    cells, days, lagged = count * HORIZON * K * K, count * HORIZON, count * (HORIZON - 1)
    mismatch, raw = sum(part["outer"] for part in parts), sum(part["raw"] for part in parts)
    rows += [_drow(role, "outer_product_mismatch", "CELLS", mismatch / cells, source_block_id=source, count=mismatch,
                   denominator=cells),
             _drow(role, "raw_outer_product_mismatch", "DAYS", raw / days, source_block_id=source, count=raw,
                   denominator=days)]
    for name, metric in (("qhat_gap", "qhat_variance_gap_mean"), ("qhat_preclip", "qhat_preclip_mean")):
        sums = np.concatenate([part[name] for part in parts]).sum(axis=0)
        rows += [_drow(role, metric, "PROXY", sums[k] / lagged, source_block_id=source, statistic="MEAN",
                       axis_a=k + 2, denominator=lagged) for k in range(K)]
    return rows


def _background_diag(ctx, sub, fit):
    """Rebuild null moments, lagged sums, score tails and witnesses in signed partition order."""
    role, n = SEED_ROLE_OF[sub], ctx.sizes[SIZE_KEYS[sub]]
    (block, _), (_, a, b, _, _) = _block(ctx, role), SIGNED_CALENDAR[role]
    span, total = b - a - HORIZON + 1, n * HORIZON * K
    keep = total - (total - 1) * ABS_LEVELS[0].numerator // ABS_LEVELS[0].denominator
    paths, witness, strata, tail, done = [], [], [], np.empty(0, dtype=np.float64), 0
    for part in ctx.found[sub, None]:
        indices = [row[0] for row in part["pairing"]]
        starts = np.array([row[1] for row in part["pairing"]], dtype=np.int64) - a
        signs = np.stack([_rng(_words(ctx.prefix, role, "SIGN", None, i)).choice((-1.0, 1.0), size=HORIZON)
                          for i in indices])
        if (indices != list(range(done, done + len(indices)))
                or [_sha(np.ascontiguousarray(s, dtype="<f8").tobytes()) for s in signs]
                != [row[2] for row in part["pairing"]]):
            _fail("DIAGNOSTICS", f"{sub}: background redraws leave the verified ordered pairing")
        done += len(indices)
        with _gate("DIAGNOSTICS", f"{sub} background"):
            windows = block[starts[:, None] + np.arange(HORIZON)]
            Y = d6.path_scores(windows, signs, fit)
            U, inside = signs[:, :, None] * Y, windows @ fit["V"][:, 1:K + 1]
            paths.append({"score_lo": Y.min(axis=1), "score_hi": Y.max(axis=1), "score_sum": Y.sum(axis=1),
                          "score_cross": np.einsum("bti,btj->bij", Y, Y)[:, TRIU[0], TRIU[1]],
                          "raw": d6.series_stats(np.einsum("btn,btn->bt", windows, windows)),
                          "res": d6.series_stats(np.einsum("btk,btk->bt", inside, inside))})
            w = int(np.searchsorted(indices, ALT_WITNESS_PATHS))
            if w:
                outer = np.einsum("bti,btj->btij", Y[:w], Y[:w]) != np.einsum("bti,btj->btij", U[:w], U[:w])
                witness.append({"signed": d6.series_stats(Y[:w]), "unsigned": d6.series_stats(U[:w]),
                                "outer": int(np.count_nonzero(outer)),
                                "raw": int(np.count_nonzero(signs[:w] ** 2 != 1)), **d6._qhat_bias(Y[:w])})
            tail = d6.abs_tail(np.concatenate([tail, np.abs(Y).ravel()]), keep)
        strata.append(STRATA * starts // span)
    if done != n:
        _fail("DIAGNOSTICS", f"{sub}: background holds {done} paths instead of the planned {n}")
    with _gate("DIAGNOSTICS", f"{sub} background summary"):
        merged, strata = {key: np.concatenate([p[key] for p in paths]) for key in paths[0]}, np.concatenate(strata)
        rows = []
        for stratum in (None, *range(STRATA)):
            chosen = slice(None) if stratum is None else strata == stratum
            rows += _moment_diag(sub, role, stratum, {key: value[chosen] for key, value in merged.items()})
        rows += [_drow(sub, "abs_score_quantile", "SCORE", value, source_block_id=role, level=float(level),
                       count=total) for level, value in zip(ABS_LEVELS, d6.abs_quantiles(tail, total))]
        return rows + _witness_diag(sub, role, witness, min(n, ALT_WITNESS_PATHS))


def _diagnostics_rows(replay):
    """Ordered closed aggregate rows of diagnostics.csv, rebuilt from one verified replay and its signed sources."""
    ctx, evidence = replay.context, replay.evidence
    _diagnostics_contract(ctx.cfg)
    ref, fit = _c_order(ctx.frames["REF"]), _c_order(ctx.frames["FIT"])
    C = fit["W"].T @ ref["sigma"] @ fit["W"]
    rows = [_drow("REF_FIT", "C_R", "SCORE_SQ", C[i, j], source_block_id="REF", axis_a=i + 2, axis_b=j + 2)
            for i in range(K) for j in range(i, K)] + _geometry_diag(evidence["geometry"])
    n_alt, step = ctx.sizes["ALT_PER_FAMILY"], ctx.rows
    for family in FAMILIES:
        delta, words = replay.alt[family]["delta"], replay.alt[family]["mask_bits"]
        rows += _projection_diag(ref, fit, family, delta, n_alt)
        rows += _selection_diag("ALT", ALT_ROLE, family, (words[i:i + step] for i in range(0, n_alt, step)), n_alt)
    for sub in NULL_SUBS:
        rows += _selection_diag(sub, SEED_ROLE_OF[sub], None, _staged_masks(ctx, sub), ctx.sizes[SIZE_KEYS[sub]])
    for sub in BACKGROUND_SUBS:
        rows += _background_diag(ctx, sub, fit)
    if any(tuple(row) != DIAGNOSTIC_COLUMNS or (row["value"] is not None and not math.isfinite(row["value"]))
           for row in rows):
        _fail("PUBLIC_PAYLOADS_CLOSED", "rebuilt diagnostics rows leave their closed columns or finite values")
    return rows


DIAGNOSTICS_TABLE, LINEAGE = "diagnostics.csv", ("schema_version", "design_id", "realization_id")
PUBLIC_TABLES = {**INFERENCE_COLUMNS, DIAGNOSTICS_TABLE: DIAGNOSTIC_COLUMNS}
FINAL_DIR, CANDIDATE_DIR, CANDIDATE_FILE = STAGES[-1], "candidate", "candidate.json"
MANIFEST_FILE, REALIZATION_FILE = "manifest.json", "realization.json"
CANDIDATE_FILES = (*PUBLIC_TABLES, MANIFEST_FILE, REALIZATION_FILE)
CANDIDATE_OBJECT, REALIZATION_OBJECT, MANIFEST_OBJECT, RECEIPT_OBJECT = (
    "fair_candidate", "realization", "fair_manifest", "alt_audit_receipt")
CANDIDATE_FIELDS = frozenset(("schema_version", "object", "design_id", "realization_id", "manifest_sha256", "files"))
RECEIPT_FIELDS = frozenset(("schema_version", "object", "design_id", "realization_id", "candidate_sha256",
                            "pre_alt_seal_sha256", "manifest_sha256", "files", "verdict", "auditor_sha256", "checks"))
ALT_CHECKS = ("PRE_ALT_SEAL_REVALIDATED", "ALT_REPLAYED", "PREFIX_IDENTITY", "GEOMETRY", "CENSORING", "CONTRASTS",
              "BOOTSTRAP", "DIAGNOSTICS", "CSV_ROUND_TRIP", "PUBLIC_PAYLOADS_CLOSED", "FILE_HASHES",
              "REALIZATION_RECONSTRUCTED")
CANDIDATE_MAX = RECEIPT_MAX = 1 << 12


@dataclasses.dataclass(frozen=True)
class AltAudit:
    """A PASS: exact canonical ALT receipt bytes, their SHA-256, the raw candidate.json SHA-256 and realization_id."""
    receipt: bytes
    receipt_sha256: str
    candidate_sha256: str
    realization_id: str


def _realization(ctx):
    """Canonical realization of the six verified SETUP..ALT phase records and their raw, NPZ and derived digests."""
    phases = []
    for stage in ALT_STAGES:
        data, entries = ctx.phases[stage]
        record = _json(data, f"{stage}/{PHASE_FILE}", FILE_MAX, "REALIZATION_RECONSTRUCTED")
        phases.append({"phase": stage, "phase_sha256": _sha(data),
                       "payload_sha256": [entry["npz_sha256"] for entry in entries],
                       "derived_sha256": record["derived_sha256"]})
    return {"schema_version": SCHEMA, "object": REALIZATION_OBJECT, "design_id": ctx.design_id, "phases": phases}


def _read_candidate(tag_fd, stack):
    """Nofollow, bounded, single-link reads of the exact private FINAL listing and its closed candidate tree."""
    check, rel = "UPSTREAM_INVENTORY", f"{FINAL_DIR}/{CANDIDATE_DIR}"
    with _gate(check, FINAL_DIR):
        final = d6._dir_at(tag_fd, FINAL_DIR, FINAL_DIR)
        stack.callback(os.close, final)
        listed = sorted(os.listdir(final))
    if listed != sorted((CANDIDATE_DIR, CANDIDATE_FILE)):
        _fail(check, f"{FINAL_DIR} must hold exactly the unpublished {CANDIDATE_FILE} and {CANDIDATE_DIR}; a partial "
                     "publication or an incomplete candidate is never audited")
    check = "PUBLIC_PAYLOADS_CLOSED"
    with _gate(check, rel):
        tree = d6._dir_at(final, CANDIDATE_DIR, rel)
        stack.callback(os.close, tree)
        names = sorted(os.listdir(tree))
    if names != sorted(CANDIDATE_FILES):
        _fail(check, f"{rel} must hold exactly the eight FAIR tables, {MANIFEST_FILE} and {REALIZATION_FILE}")
    with _gate(check, rel):
        files = {name: d6._read_at(tree, name, f"{rel}/{name}", FILE_MAX, single_link=True)
                 for name in CANDIDATE_FILES}
        candidate = d6._read_at(final, CANDIDATE_FILE, f"{FINAL_DIR}/{CANDIDATE_FILE}", CANDIDATE_MAX,
                                single_link=True)
    return candidate, files


def _public_table(name, data, rows, design_id, realization_id):
    """Closed typed FAIR round trip of one table against its freshly rebuilt rows; return its manifest entry."""
    rel = f"{CANDIDATE_DIR}/{name}"
    with _gate("PUBLIC_PAYLOADS_CLOSED", f"{rel} closed aggregate schema"):
        parsed = d6.read_fair(name, data)
    if any(tuple(row[key] for key in LINEAGE) != (SCHEMA, design_id, realization_id) for row in parsed):
        _fail("REALIZATION_RECONSTRUCTED", f"{rel}: a row's lineage is not this design and realization")
    _claim([{key: value for key, value in row.items() if key not in LINEAGE} for row in parsed], rows,
           "DIAGNOSTICS" if name == DIAGNOSTICS_TABLE else "CONTRASTS", rel)
    with _gate("CSV_ROUND_TRIP", rel):
        expected = d6.fair_bytes(name, rows, design_id=design_id, realization_id=realization_id)
    if data != expected:
        _fail("CSV_ROUND_TRIP", f"{rel}: bytes differ from the canonical FAIR rendering of the rebuilt rows")
    return {"name": name, "sha256": _sha(data), "bytes": len(data), "rows": len(parsed),
            "columns": [*LINEAGE, *PUBLIC_TABLES[name]]}


def audit_alt(*, go, go_sha256, token, runs, config, source_freeze, source_root, environ):
    """Read-only second pass: rebuild the public payloads from the verified ALT replay, then bind the private FINAL."""
    with contextlib.ExitStack() as stack:
        replay = stack.enter_context(_alt_replay(go=go, go_sha256=go_sha256, token=token, runs=runs, config=config,
                                                 source_freeze=source_freeze, source_root=source_root,
                                                 environ=environ))
        candidate, files = _read_candidate(replay.tag_fd, stack)
        ctx = replay.context
        tables = {**_inference_rows(replay), DIAGNOSTICS_TABLE: _diagnostics_rows(replay)}
        realization = _realization(ctx)
    lineage, rel = {"schema_version": SCHEMA, "design_id": ctx.design_id}, f"{CANDIDATE_DIR}/{REALIZATION_FILE}"
    realization_id = _sha(_same(files[REALIZATION_FILE], realization, "REALIZATION_RECONSTRUCTED", rel))
    entries = [_public_table(name, files[name], rows, ctx.design_id, realization_id) for name, rows in tables.items()]
    manifest = _sealed({**lineage, "object": MANIFEST_OBJECT, "realization_id": realization_id, "tables": entries})
    manifest = _same(files[MANIFEST_FILE], manifest, "FILE_HASHES", f"{CANDIDATE_DIR}/{MANIFEST_FILE}")
    digests = {name: {"sha256": _sha(files[name]), "bytes": len(files[name])} for name in CANDIDATE_FILES}
    binding = {**lineage, "object": CANDIDATE_OBJECT, "realization_id": realization_id,
               "manifest_sha256": _sha(manifest), "files": digests}
    _same(candidate, binding, "FILE_HASHES", f"{FINAL_DIR}/{CANDIDATE_FILE}")
    private = (token, go_sha256, replay.seal_sha256, _sha(replay.request), replay.journal_sha256,
               json.loads(replay.request)["journal_sha256"], replay.prefix["prefix_sha256"], *ctx.inputs.values())
    if any(secret.encode("ascii") in data for secret in private for data in (candidate, *files.values())):
        _fail("PUBLIC_PAYLOADS_CLOSED", "a private token, authority, seal, request, journal, prefix or source digest "
                                        "reaches the candidate bytes")
    body = {**binding, "object": RECEIPT_OBJECT, "candidate_sha256": _sha(candidate),
            "pre_alt_seal_sha256": replay.seal_sha256, "verdict": VERDICT, "auditor_sha256": replay.auditor_sha256,
            "checks": list(ALT_CHECKS)}
    receipt = _canon(body)
    if set(body) != RECEIPT_FIELDS or not 0 < len(receipt) < RECEIPT_MAX:
        _fail("RESOURCE_LIMITS", "the ALT receipt is not the closed receipt schema below its size bound")
    return AltAudit(receipt=receipt, receipt_sha256=_sha(receipt), candidate_sha256=_sha(candidate),
                    realization_id=realization_id)


def _output_target(path, runs, source_root=None):
    check = "OUTPUT"
    if (not isinstance(path, (str, os.PathLike)) or not isinstance(runs, (str, os.PathLike))
            or not (source_root is None or isinstance(source_root, (str, os.PathLike)))):
        _fail(check, "output path, staging runs and source root must be explicit paths")
    target = Path(path)
    if not target.is_absolute() or ".." in target.parts or target.suffix != ".json" or target.name.startswith("."):
        _fail(check, "the output path must be an absolute canonical *.json path")
    try:
        protected = [ROOT / name for name in FORBIDDEN_OUTPUT_ROOTS] + [Path(runs).resolve()]
        if source_root is not None:
            protected.append(Path(source_root).resolve() / "data")
    except (OSError, RuntimeError) as exc:
        raise PreAltAuditError(check, f"invalid staging or source path ({exc})") from exc
    if any(root == target or root in target.parents for root in protected):
        _fail(check, "the output path lies in staging, results, figures, data, prompts or the source data tree")
    with _gate(check, str(target.parent)):
        os.close(d6._open_dir(target.parent, "output directory"))
    if os.path.lexists(target):
        _fail(check, "the audit output path already exists")
    return target


def write_seal(path, data, *, runs, source_root=None):
    """Write the exact canonical PASS seal once: same-directory scratch, fsync, no-replace link, directory fsync."""
    check = "OUTPUT"
    target = _output_target(path, runs, source_root)
    seal = _json(data, "seal", PRE_ALT_MAX, check) if type(data) is bytes and 0 < len(data) < PRE_ALT_MAX else None
    if (seal is None or set(seal) != SEAL_FIELDS or _canon(seal) != data
            or (seal["schema_version"], seal["object"], seal["verdict"], seal["checks"])
            != (SCHEMA, SEAL_OBJECT, VERDICT, list(PRE_ALT_CHECKS))):
        _fail(check, "only one exact canonical PRE_ALT PASS seal is ever written")
    return _write_once(target, data)


def write_receipt(path, data, *, runs, source_root=None):
    """Write the exact canonical ALT PASS receipt once, as a private file, through the seal's exclusive writer."""
    check = "OUTPUT"
    target = _output_target(path, runs, source_root)
    receipt = (_json(data, "receipt", RECEIPT_MAX, check)
               if type(data) is bytes and 0 < len(data) < RECEIPT_MAX else None)
    if (receipt is None or set(receipt) != RECEIPT_FIELDS or _canon(receipt) != data
            or (receipt["schema_version"], receipt["object"], receipt["verdict"], receipt["checks"])
            != (SCHEMA, RECEIPT_OBJECT, VERDICT, list(ALT_CHECKS))):
        _fail(check, "only one exact canonical ALT PASS receipt is ever written")
    return _write_once(target, data)


def _write_once(target, data):
    """Same-directory scratch, fsync, no-replace link, directory fsync: one private 0600 file or none."""
    scratch = f".{target.name}.{uuid.uuid4().hex}.part"
    with _gate("OUTPUT", str(target)):
        directory = d6._open_dir(target.parent, "output directory")
        try:
            d6._publish(directory, scratch, directory, target.name, data)
        finally:
            os.close(directory)
    return _sha(data)


def main(argv=None):
    """CLI ``--pre-alt`` or ``--alt``: authenticate the pending GO, audit read-only, write one exact private JSON."""
    parser = argparse.ArgumentParser(prog="audit_stream32_d6", allow_abbrev=False,
                                     description="Stream 32-D6 independent audit: PRE_ALT seal or ALT receipt.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pre-alt", action="store_true")
    mode.add_argument("--alt", action="store_true")
    for flag in ("--go", "--go-sha256", "--token", "--runs", "--config", "--source-freeze", "--source-root",
                 "--output"):
        parser.add_argument(flag, required=True)
    args = parser.parse_args(argv)
    try:
        output = _output_target(Path(args.output).absolute(), args.runs, args.source_root)
        with _gate("AUTHORITY", "GO"):
            go = d6._read_regular(Path(args.go).absolute(), "GO", AUTHORITY_MAX + 1)
        _check_go(go, args.go_sha256, args.token, pending=STAGES[-1] if args.alt else "ALT")
        with _gate("IDENTITY", "config or source-freeze"):
            config = d6._read_regular(Path(args.config).absolute(), "config", METADATA_MAX)
            capsule = d6._read_regular(Path(args.source_freeze).absolute(), "source-freeze", METADATA_MAX)
        audit = audit_alt if args.alt else audit_pre_alt
        result = audit(go=go, go_sha256=args.go_sha256, token=args.token, runs=Path(args.runs).absolute(),
                       config=config, source_freeze=capsule, source_root=Path(args.source_root).absolute(),
                       environ=os.environ)
        writer, data = (write_receipt, result.receipt) if args.alt else (write_seal, result.seal)
        digest = writer(output, data, runs=args.runs, source_root=args.source_root)
    except PreAltAuditError as exc:
        print(f"audit_stream32_d6: {exc}", file=sys.stderr)
        return 2
    report = ({"receipt": str(output), "receipt_sha256": digest, "candidate_sha256": result.candidate_sha256,
               "realization_id": result.realization_id} if args.alt
              else {"seal": str(output), "seal_sha256": digest, "request_sha256": result.request_sha256})
    sys.stdout.write(_canon(report).decode("ascii") + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
