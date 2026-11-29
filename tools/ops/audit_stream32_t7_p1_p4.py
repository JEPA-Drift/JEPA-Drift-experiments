import argparse
import copy
import io
import itertools
import math
import os
import re
import sys
import tempfile
import zlib
from datetime import datetime, timedelta, timezone
from fractions import Fraction
from pathlib import Path, PurePosixPath

import numpy as np
import pandas as pd
from scipy.optimize import brentq
from scipy.stats import beta as beta_law, norm

from tools.ops.audit_stream32_t7 import (ATOL, CAL_RULE, CODE_FILES, PHASES, REPLAY_INDEX, ROOT, RTOL, SUPPORTS,
                                         AuditError, _array_sha, _baselines, _basis_checks, _canon, _close, _cols,
                                         _costs, _deltas, _dev_scans, _directions, _id, _is_sha, _json,
                                         _mask_information, _mask_word, _masks, _need, _null, _plain, _policy_row,
                                         _projection, _quadratic, _read, _report_path, _rho, _same, _scan,
                                         _scan_arrays, _scores, _sha, _top, _weights, calibration, clopper_pearson,
                                         first_crossing)


SCHEMA = "pca_info_online/t7_p1_p4/1"
REPORT_SCHEMA = "stream32-t7-p1-p4-audit/1"
CONVENTION = "B"
SETUP = ("FITTED_LW_T7", 239, 0)
SETUP_NAME = _canon(list(SETUP)).decode()
APPLICATION = "RESIDUAL"
PROXY, ALIGNED, INCONCLUSIVE = "GAUSSIAN_PROXY", "GEOMETRY_ALIGNED", "DESIGN_CONTROL_INCONCLUSIVE"
ALT_BASIS = "ORACLE_DIAGONAL_GAUSSIAN_PROXY"
STATS, TOLERANCE = ("min", "mean", "max"), (5e-10, 1e-11)
FAMILIES = ("F0_ISOTROPIC_RESIDUAL", "F1_TAIL_RESIDUAL", "F2_STRUCTURED_RESIDUAL", "F_HEAD_RESIDUAL")
POLICIES = ("ONLINE_INFO_MIX_W128", "ONLINE_PREFIX_MIX_W128", "FULL_K")
CAL_GROUPS = ("COMMON", "S2_DEV")
VARIANTS = dict(zip(CAL_GROUPS, ("PRIMARY", "S2_DEV")))
S2_ALIAS, S2_DISTINCT = "S2_DEV_EQUALS_COMMON", "S2_DEV_DISTINCT"
ADEQUATE, CAPPED = "PLAN_ADEQUATE", "PLAN_CAPPED_EXPECT_INCONCLUSIVE"
NOT_APPLICABLE = {"status": "NOT_APPLICABLE"}
PROJECTION = frozenset({"status", "n_hold", "plan_id"})
DEV_CELL = frozenset({"applicability", "setup_id", "library", "choices", "s2_status", "dev_calibration_ids",
                      "policies", "dev_id", "s2_common", "multiplier"})
POLICY_ROW = frozenset({"status", "policy_rule_id", "subset", "prior", "s2", "policy_id"})
MAX_HOLD_BLOCK = 1000
MAX_BYTES = 52_428_800
STAGES = PHASES[:-1]
SCRIPT, LEGACY = "tools/ops/audit_stream32_t7_p1_p4.py", "tools/ops/audit_stream32_t7.py"
RECORD = frozenset({"design_id", "phase", "upstream", "partitions", "derived", "phase_digest"})
ROW = frozenset({"key", "sha256", "n_rows"})
SEAL = ("schema", "pass", "verdict", "utc")
CSV_NAMES = ("aggregates.csv", "calibration.csv", "dev_summary.csv", "issues.csv", "null_plan_summary.csv",
             "selection_dynamics.csv", "selections.csv", "trials_summary.csv")
EXCLUDED = ("manifest.json", "summary.md", "telemetry.json")
MANIFEST = frozenset({"status", "design_id", "design_descriptor", "realization_id", "realization_descriptor",
                      "authority", "payloads"})
AUTHORITY = frozenset({"stage", "design_id", "go_reference"})
SOURCES = frozenset(f"source/{name}" for name in (*CODE_FILES, LEGACY, SCRIPT))
STAGED = re.compile(r"staging/(?:design\.json|phases/(?:%s)\.json|partitions/[0-9a-f]{64}\.(?:json|npz))"
                    % "|".join(map(re.escape, STAGES)))
LEGACY_CAMPAIGNS = frozenset({"FULL", "PILOT", "SMOKE"})
ENVELOPE = ("memory_max_gib", "cpu_hours_max", "wall_seconds_per_invocation", "jobs_max")
DESCRIPTOR = frozenset({"schema_version", "mode", "campaign", "science", "sizes", "null_plan", "scope", "envelope",
                        "seed", "seed_plan_sha256", "spectrum_sha", "code", "environment", "setup_seed_convention"})
SCOPE = {"setups": [list(SETUP)], "applications": [APPLICATION], "families": list(FAMILIES),
         "policies": list(POLICIES)}
SIGNED = {"application": APPLICATION, "q": "I_star/4", "signs": "RADEMACHER_PER_AXIS_AND_PATH"}
PLAN_RULE = {"m": 3, "eps": 0.01, "eps_v": 0.01, "eta": 0.10, "beta": 0.20}
NULL_STATES = ("NULL_VALIDATED", "NULL_INCONCLUSIVE", "NULL_FAILED")
TANGO = (("nominal_95", 0.025), ("nominal_tost_90", 0.05), ("historical_parity", 0.05 / 3))
CI_TAILS = (Fraction(1, 40), Fraction(39, 40))
HEAD_TAILS = (("nominal", Fraction(1, 20)), ("historical_parity", Fraction(1, 60)))
BOOT_ROWS = 1024
SIDE_FIELDS = ("calibration_id", "policy_id", "policy_label", "variant", "calibration_family", "null_status")
HOLD_PAIR = frozenset({"n_hold", "candidate_n_hold", "reference_n_hold", "hold_pairing", "candidate_prior",
                       "reference_prior", "candidate_h", "reference_h", "prior_status", "in_null_plan",
                       "fpr_status", "fpr_interval_label", "tail", "fpr_b", "fpr_c", "fpr_delta", "fpr_ci",
                       "tango_intervals", "hold_phase_digest",
                       *(f"{side}_{field}" for side in ("candidate", "reference") for field in SIDE_FIELDS)})
TANGO_ENTRY = frozenset({"tail", "level", "lo", "hi", "method", "coverage_claim", "n_hold", "b", "c", "delta",
                         "candidate_null_status", "reference_null_status"})
NOT_CLAIMABLE = "NULL_FAILED \u2014 NOT_CLAIMABLE"
APPROVED = {
    "T7_P1_P4_FULL": {
        "mode": "full", "seed": 323201, "inference": "DESCRIPTIVE_NOMINAL", "allocated": True,
        "sizes": {"DEV_LIB": 100, "DEV_NULL": 1000, "DEV_ALT": 200, "CAL_NULL": 10000, "HOLD_NULL": 2000, "ALT": 2000},
        "null_plan": {**PLAN_RULE, "n_plan": 2000, "n_min": 2000, "n_cap": 20000}},
    "T7_P1_P4_PILOT": {
        "mode": "pilot", "seed": 323202, "inference": "PILOT_ONLY", "allocated": False,
        "sizes": {"DEV_LIB": 100, "DEV_NULL": 200, "DEV_ALT": 50, "CAL_NULL": 200, "HOLD_NULL": 200, "ALT": 200},
        "null_plan": None},
    "T7_P1_P4_QUAL_CAL10K": {
        "mode": "smoke", "seed": 323203, "inference": "QUALIFICATION_ONLY", "allocated": True,
        "sizes": {"DEV_LIB": 8, "DEV_NULL": 39, "DEV_ALT": 4, "CAL_NULL": 10000, "HOLD_NULL": 0, "ALT": 0},
        "null_plan": None},
    "T7_P1_P4_QUAL_SMOKE": {
        "mode": "smoke", "seed": 323204, "inference": "QUALIFICATION_ONLY", "allocated": True,
        "sizes": {"DEV_LIB": 8, "DEV_NULL": 39, "DEV_ALT": 4, "CAL_NULL": 200, "HOLD_NULL": 200, "ALT": 6},
        "null_plan": {**PLAN_RULE, "n_plan": 200, "n_min": 200, "n_cap": 400}},
}


def _uint32(value):
    return type(value) is int and 0 <= value < 2 ** 32


def _is_json(value):
    if isinstance(value, dict):
        return all(type(key) is str and _is_json(item) for key, item in value.items())
    if type(value) is list:
        return all(_is_json(item) for item in value)
    return value is None or type(value) in (str, int, bool) or (type(value) is float and math.isfinite(value))


def _equal_json(expected, actual):
    try:
        return _canon(expected) == _canon(actual)
    except (TypeError, ValueError):
        return False


def _science(n_lib, inference):
    return {"parameters": {"H": 250, "K": 20, "alpha": 0.05, "T_fit": 1000, "I_star": 0.25, "gamma_M": 504,
                           "windows": [128], "primary_window": 128, "s2_rule": "2*ln(H/alpha)/(H*K)",
                           "affine": "AFF_OLS_1_16", "frame": "QR_FIRST_COLUMN_ONES",
                           "spectrum": {"lambda_1": 16.0, "floor": 0.05, "scale": 6.0, "decay": 8.0}},
            "applications": {APPLICATION: [2, 21]},
            "families": {FAMILIES[0]: {"application": APPLICATION, "support": "UNIFORM_SPHERE"},
                         FAMILIES[1]: {**SIGNED, "support": [18, 19, 20, 21]},
                         FAMILIES[2]: {**SIGNED, "support": [3, 9, 17, 21]},
                         FAMILIES[3]: {**SIGNED, "support": [2, 3, 4, 5]}},
            "policies": {"online": {"orders": ["INFO", "PREFIX"], "costs": ["MIX"], "windows": [128]},
                         "static": ["FULL_K"]},
            "dev": {"families": list(FAMILIES), "n_lib": n_lib, "d_grid": [1, 2, 4, 8, 16, 20],
                    "s2_grid": [1, 4, 16, 64], "select_s2": True,
                    "criterion": "MEAN_RMST_H_EQUAL_POLICY_AND_FAMILY_WEIGHTS", "ties": "SMALLEST"},
            "null_status": {"tail": 0.05, "eps_v": 0.01}, "bootstrap": {"B": 10000},
            "head": {"kappa_geo": 0.80, "kappa_det": 0.80, "delta_NI": 0.10},
            "inference": inference, "fit_scope": "FIT_CONDITIONAL"}


def _admitted(desc):
    _need(isinstance(desc, dict) and desc.get("schema_version") == SCHEMA,
          f"unsupported design schema: only {SCHEMA} is admitted")
    _need(desc.get("setup_seed_convention") == CONVENTION,
          "only the setup seed convention B with fresh domains is admitted")
    campaign = desc.get("campaign")
    run = APPROVED.get(campaign) if type(campaign) is str else None
    _need(run is not None, "the campaign is not an approved T7 P1+P4 Full, Pilot, CAL10K or SMOKE design")
    _need(set(desc) == DESCRIPTOR | ({"allocation"} if run["allocated"] else set()) and _is_json(desc),
          "descriptor fields or JSON types differ from the admitted schema")
    _need(desc["mode"] == run["mode"] and _uint32(desc["seed"]) and desc["seed"] == run["seed"],
          "mode or seed root differs from the approved campaign")
    _need(_equal_json(_science(run["sizes"]["DEV_LIB"], run["inference"]), desc["science"]),
          "science differs from the approved T7 P1+P4 design")
    _need(_equal_json(SCOPE, desc["scope"]),
          "scope is not the FITTED_LW_T7 N=239 fit 0 RESIDUAL setup with the declared families and three policies")
    _need(_equal_json(run["sizes"], desc["sizes"]) and _equal_json(run["null_plan"], desc["null_plan"]),
          "cohort sizes or NULL_PLAN limits differ from the approved campaign")
    if run["allocated"]:
        allocation = desc["allocation"]
        block = allocation.get("hold_block_rows") if isinstance(allocation, dict) else None
        _need(isinstance(allocation, dict) and set(allocation) == {"cal_groups", "hold_block_rows"}
              and _equal_json(list(CAL_GROUPS), allocation["cal_groups"]) and type(block) is int
              and 1 <= block <= MAX_HOLD_BLOCK, "allocation needs COMMON/S2_DEV and hold_block_rows in [1, 1000]")
    envelope, code = desc["envelope"], desc["code"]
    _need(isinstance(envelope, dict) and set(envelope) == set(ENVELOPE) and type(envelope["jobs_max"]) is int
          and all(type(envelope[key]) in (int, float) and envelope[key] > 0 for key in ENVELOPE),
          "envelope needs positive finite limits and an integer jobs_max")
    _need(isinstance(code, dict) and set(code) == CODE_FILES and all(_is_sha(value) for value in code.values())
          and isinstance(desc["environment"], dict), "code SHA-256 inventory or environment differs")
    return run


def _seed_words(seed, key):
    parts = tuple(key) if type(key) in (list, tuple) else ()
    _need(_uint32(seed) and len(parts) >= 2 and type(parts[0]) is str and type(parts[1]) is str
          and all(type(part) is str or _uint32(part) for part in parts[2:]),
          "a seed key needs a uint32 root, a kind, a campaign and label or uint32 parts")
    return [32, seed, zlib.crc32(parts[1].encode()), zlib.crc32(parts[0].encode()),
            *(zlib.crc32(part.encode()) if type(part) is str else part for part in parts[2:])]


def _entropy(words):
    words = tuple(words)
    _need(all(_uint32(word) for word in words), "seed words must be uint32 integers")
    return words + (0,) * (4 - len(words))


def _seed_digest(desc):
    run = _admitted(desc)
    campaign, seed, sizes, rule = desc["campaign"], desc["seed"], run["sizes"], run["null_plan"]
    paths = {role: sizes[role] for role in ("DEV_NULL", "DEV_ALT", "CAL_NULL", "HOLD_NULL", "ALT")}
    if rule is not None:
        paths.update(NULL_PLAN=rule["n_plan"], HOLD_NULL=rule["n_cap"])
    keys = [("frame", campaign, SETUP[1]), ("fit", campaign, *SETUP)]
    keys += [("path", campaign, *SETUP, role, i) for role, n in paths.items() for i in range(n)]
    keys += [("meta", campaign, *SETUP, role, family, i)
             for role in ("DEV_ALT", "ALT") for family in FAMILIES for i in range(sizes[role])]
    keys += [("devlib", campaign, *SETUP, family, i) for family in FAMILIES for i in range(sizes["DEV_LIB"])]
    keys += [("boot", campaign, *SETUP, APPLICATION, family) for family in FAMILIES if sizes["ALT"]]
    labels = {part for key in keys for part in key if type(part) is str} | set(APPROVED) | LEGACY_CAMPAIGNS
    _need(len({zlib.crc32(label.encode()) for label in labels}) == len(labels),
          "CRC32 collision among the seed labels and campaign domains")
    entropies = [_entropy(_seed_words(seed, key)) for key in keys]
    _need(len(set(entropies)) == len(entropies), "SeedSequence entropy collision among the planned seed keys")
    return _sha(_canon(sorted(entropies)))


def _hold_spans(ordinary, block, total):
    return [(start, min(start + block, stop)) for begin, stop in ((0, min(ordinary, total)), (ordinary, total))
            for start in range(begin, stop, block)]


def _ordered(keys):
    ordered = sorted(keys, key=_canon)
    _need(len({_canon(key) for key in ordered}) == len(ordered), "duplicate partition keys in the design plan")
    return ordered


def _design_plan(desc):
    run = _admitted(desc)
    _need(desc["spectrum_sha"] == _sha(_canon(desc["science"]["parameters"]["spectrum"])),
          "design spectrum SHA-256 differs")
    _need(desc["seed_plan_sha256"] == _seed_digest(desc), "design seed plan SHA-256 differs")
    campaign, sizes, rule = desc["campaign"], run["sizes"], run["null_plan"]
    cohort = ["HOLD_NULL", *SETUP, APPLICATION]
    hold = [cohort]
    if run["allocated"]:
        total = sizes["HOLD_NULL"] if rule is None else rule["n_cap"]
        hold = [[*cohort, start]
                for start, _ in _hold_spans(sizes["HOLD_NULL"], desc["allocation"]["hold_block_rows"], total)]
    plan = {"SETUP": [["frame", campaign, SETUP[1]], ["fit", campaign, *SETUP]],
            "DEV": [["DEV_NULL", campaign, *SETUP],
                    *([role, campaign, *SETUP, family] for role in ("DEV_LIB", "DEV_ALT") for family in FAMILIES)],
            "CAL": [["CAL_NULL", campaign, *SETUP, APPLICATION, group] for group in CAL_GROUPS],
            "NULL_PLAN": [] if rule is None else [["NULL_PLAN", *SETUP]],
            "HOLD": hold,
            "ALT": [["ALT", *SETUP, APPLICATION, family] for family in FAMILIES] if sizes["ALT"] else []}
    return {phase: _ordered(plan[phase]) for phase in PHASES}


def _dev_status(records):
    node = records.get("DEV")
    for field in ("derived", "setups", SETUP_NAME, APPLICATION, "s2_status"):
        node = node.get(field) if isinstance(node, dict) else None
    _need(type(node) is str and node in (S2_ALIAS, S2_DISTINCT),
          "CAL needs the verified DEV s2_status S2_DEV_EQUALS_COMMON or S2_DEV_DISTINCT")
    return node


def _null_plan_n_hold(desc, records):
    record = records.get("NULL_PLAN")
    derived = record.get("derived") if isinstance(record, dict) else None
    rule = desc["null_plan"]
    if rule is None:
        _need(_equal_json(NOT_APPLICABLE, derived), "an inapplicable NULL_PLAN projection is exactly NOT_APPLICABLE")
        return None
    _need(isinstance(derived, dict) and set(derived) == PROJECTION,
          "HOLD needs the verified status, n_hold and plan_id projection of an applicable NULL_PLAN")
    status, n_hold, cap = derived["status"], derived["n_hold"], rule["n_cap"]
    _need(type(n_hold) is int and rule["n_min"] <= n_hold <= cap and type(status) is str and status in (ADEQUATE, CAPPED)
          and (status == ADEQUATE or n_hold == cap) and (desc["mode"] != "full" or n_hold < cap or status == CAPPED)
          and _is_sha(derived["plan_id"]), "NULL_PLAN projection status, n_hold or plan_id is invalid")
    return n_hold


def _realized_hold(desc, reserve, n_hold):
    block, ordinary, cap = desc["allocation"]["hold_block_rows"], desc["sizes"]["HOLD_NULL"], desc["null_plan"]["n_cap"]
    reserved, realized = _hold_spans(ordinary, block, cap), _hold_spans(ordinary, block, n_hold)
    head, tail = realized[:-1], len(realized) - 1
    _need(0 < len(realized) <= len(reserved) and head == reserved[:tail] and realized[0][0] == 0
          and realized[-1][0] == reserved[tail][0] and realized[-1][0] < realized[-1][1] == n_hold <= reserved[tail][1]
          and all(left[1] == right[0] for left, right in zip(realized, realized[1:]))
          and (n_hold < cap or realized == reserved), "realized HOLD blocks are not the final prefix of the n_cap reserve")
    starts = {begin for begin, _ in realized}
    active = [key for key in reserve if key[5] in starts]
    _need(len(active) == len(realized), "the HOLD reserve lacks a realized block start")
    return active


def _scheduled_keys(desc, phase, keys, records):
    if type(phase) is not str or phase not in PHASES:
        raise AuditError(f"unknown phase {phase!r}")
    reserve = _design_plan(desc)[phase]
    _need(type(keys) is list and all(type(key) is list for key in keys) and _equal_json(reserve, keys),
          f"the {phase} candidates differ from the canonical reserve of the design")
    _need(isinstance(records, dict) and set(records) <= set(PHASES), "records may only map known phases")
    if phase == "CAL":
        groups = CAL_GROUPS if _dev_status(records) == S2_DISTINCT else CAL_GROUPS[:1]
        active = [key for key in reserve if key[6] in groups]
        _need(len(active) == len(groups), "the CAL reserve lacks an effective group")
        return active
    if phase != "HOLD":
        return reserve
    n_hold = _null_plan_n_hold(desc, records)
    return reserve if n_hold is None else _realized_hold(desc, reserve, n_hold)


def _record(data, name):
    try:
        return _json(data, name)
    except AuditError:
        raise
    except (ValueError, RecursionError) as exc:
        raise AuditError(f"{name}: malformed canonical JSON") from exc


def _npz(payload, name):
    try:
        with np.load(io.BytesIO(payload), allow_pickle=False) as archive:
            files = archive.files
            size = sum(item.file_size for item in archive.zip.infolist())
            _need(len(set(files)) == len(files) and size < MAX_BYTES, f"{name}: repeated or unbounded NPZ members")
            arrays = {item: archive[item] for item in files}
    except AuditError:
        raise
    except Exception as exc:
        raise AuditError(f"{name}: unreadable NPZ under allow_pickle=False") from exc
    _need(arrays and all(type(value) is np.ndarray for value in arrays.values()),
          f"{name}: NPZ members are not arrays")
    return arrays


def _float(value, shape):
    return value.dtype == np.float64 and value.shape == shape and bool(np.isfinite(value).all())


def _planned_rows(desc, phase, key, records):
    sizes = desc["sizes"]
    if phase == "SETUP":
        return SETUP[1]
    if phase == "NULL_PLAN":
        return desc["null_plan"]["n_plan"]
    if phase != "HOLD":
        return sizes[key[0]]
    if len(key) == 5:
        return sizes["HOLD_NULL"]
    n_hold = _null_plan_n_hold(desc, records)
    total = sizes["HOLD_NULL"] if n_hold is None else n_hold
    stops = dict(_hold_spans(sizes["HOLD_NULL"], desc["allocation"]["hold_block_rows"], total))
    return stops[key[5]] - key[5]


def _payload(desc, phase, key, arrays, n, width):
    horizon, k = desc["science"]["parameters"]["H"], desc["science"]["parameters"]["K"]
    label = f"{phase} partition {_canon(key).decode()}"
    if phase == "SETUP":
        _need(set(arrays) == {"V", "lam", "mean"} and _float(arrays["V"], (n, n)) and _float(arrays["lam"], (n,))
              and _float(arrays["mean"], (n,)), f"{label}: basis arrays differ")
    elif phase == "DEV":
        name, shape = ("q", (n, k)) if key[0] == "DEV_LIB" else ("Y", (n, horizon, k))
        _need(set(arrays) == {name} and _float(arrays[name], shape), f"{label}: {name} array differs")
    elif phase == "CAL":
        _need(len(arrays) == len(POLICIES) and all(re.fullmatch("w_[0-9a-f]{16}", name) and _float(value, (n,))
                                                   for name, value in arrays.items()),
              f"{label}: maxima columns differ")
    elif phase == "NULL_PLAN":
        _need(set(arrays) == {"alarm"} and arrays["alarm"].dtype == np.bool_ and arrays["alarm"].shape == (n, width),
              f"{label}: alarm matrix differs")
    else:
        rest = dict(arrays)
        if phase == "ALT":
            index, joint = rest.pop("path_index", None), rest.pop("I_joint", None)
            _need(index is not None and index.dtype.kind == "i" and np.array_equal(index, np.arange(n))
                  and joint is not None and _float(joint, (n,)) and bool((joint >= 0).all()),
                  f"{label}: signed dense path index from zero or finite nonnegative float64 I_joint differs")
        elif len(key) == 6:
            index = rest.pop("path_index", None)
            dense = np.arange(key[5], key[5] + n)
            _need(index is not None and index.dtype.kind == "i" and np.array_equal(index, dense),
                  f"{label}: signed dense path index differs")
        cells = {name[6:] for name in rest if name.startswith("first_")}
        _need(len(cells) == width and all(re.fullmatch("[0-9a-f]{16}", cell) for cell in cells)
              and set(rest) == {prefix + cell for cell in cells for prefix in ("first_", "mask_")},
              f"{label}: paired cell columns differ")
        for cell in cells:
            first, mask = rest["first_" + cell], rest["mask_" + cell]
            _need(first.dtype.kind == "i" and first.shape == (n,) and mask.dtype == np.uint32
                  and mask.shape == (n, horizon) and np.all((first == -1) | ((first >= 1) & (first <= horizon)))
                  and np.all((mask > 0) & (mask < 1 << k)), f"{label}: first hits or mask words differ for {cell}")
        return cells
    return None


class _Inputs:
    def __init__(self, sealed=None):
        _need(sealed is None or isinstance(sealed, dict) and all(
            type(label) is str and _is_sha(digest) for label, digest in sealed.items()),
              "a sealed ledger maps input labels to lowercase SHA-256 digests")
        self.sha, self.sealed = {}, sealed

    def read(self, group, root, name):
        label = f"{group}/{name}"
        data = _read(root / name, MAX_BYTES - 1)
        digest = _sha(data)
        _need(self.sealed is None or self.sealed.get(label) == digest, f"sealed input differs: {label}")
        self.sha[label] = digest
        return data


class _Stages:
    def __init__(self, staging, inputs):
        self.root, self.inputs = _plain(staging), inputs
        design = _record(self.read("design.json"), "design.json")
        _need(isinstance(design, dict) and set(design) == {"design_id", "descriptor"}, "design.json fields differ")
        self.did, self.desc = design["design_id"], design["descriptor"]
        _need(_is_sha(self.did) and self.did == _sha(_canon(self.desc)) and self.root.name == self.did[:16],
              "design identity or staging tag differs")
        self.plan = _design_plan(self.desc)
        self.records, self.local, self.admitted, self.null_plan_content = {}, {}, None, None
        for name, expected in sorted(self.desc["code"].items()):
            _need(_sha(inputs.read("source", ROOT, name)) == expected, f"producer SHA-256 differs for {name}")
        inputs.read("source", ROOT, LEGACY)
        self.script_sha = _sha(inputs.read("source", ROOT, SCRIPT))

    def read(self, name):
        return self.inputs.read("staging", self.root, name)

    def phase(self, phase):
        _need(type(phase) is str and len(self.records) < len(STAGES) and phase == STAGES[len(self.records)],
              f"{phase!r} is not the next pre-ALT stage; ALT, FINAL and publication wait for the pass-2 seal")
        record, parts, local = self._acquire(phase)
        self.records[phase] = record
        self.local.update(local)
        return record["derived"], parts

    def admitted_alt(self, token):
        """Open ALT once for the token minted by the trusted seal gate; FINAL and publication stay closed."""
        _need(token is not None and token is self.admitted and list(self.records) == list(STAGES),
              "ALT opens once, only through the trusted pre-ALT seal admission of SETUP through HOLD")
        self.admitted = None
        return self._acquire(PHASES[-1])

    def _acquire(self, phase):
        active = _scheduled_keys(self.desc, phase, self.plan[phase], self.records)
        width = None
        if phase in ("NULL_PLAN", "HOLD", "ALT"):
            width = len(POLICIES) * len(_scheduled_keys(self.desc, "CAL", self.plan["CAL"], self.records))
        upstream = {prior: record["phase_digest"] for prior, record in self.records.items()}
        name = f"phases/{phase}.json"
        record = _record(self.read(name), name)
        rows = record.get("partitions") if isinstance(record, dict) and set(record) == RECORD else None
        _need(type(rows) is list and all(isinstance(row, dict) and set(row) == ROW for row in rows)
              and record["design_id"] == self.did and record["phase"] == phase
              and _equal_json(upstream, record["upstream"]) and _is_sha(record["phase_digest"]),
              f"{phase}: phase fields, design identity or predecessor digest chain differ")
        _need(_equal_json(active, [row["key"] for row in rows]),
              f"{phase}: partitions differ from the ordered active schedule")
        if phase == "DEV":
            _dev_status({"DEV": record})
        elif phase == "NULL_PLAN":
            _null_plan_n_hold(self.desc, {"NULL_PLAN": record})
        for row in rows:
            n = _planned_rows(self.desc, phase, row["key"], self.records)
            _need(type(n) is int and n > 0 and type(row["n_rows"]) is int and row["n_rows"] == n
                  and _is_sha(row["sha256"]), f"{phase}: planned row count or partition SHA-256 differs")
        members = [[_canon(row["key"]).decode(), row["sha256"]] for row in rows]
        digest = _sha(_canon({"design_id": self.did, "phase": phase, "upstream": upstream, "partitions": members,
                              "derived": record["derived"]}))
        _need(record["phase_digest"] == digest, f"{phase}: phase digest differs")
        parts, local, common = {}, {}, None
        for row in rows:
            key, n, sha = row["key"], row["n_rows"], row["sha256"]
            fingerprint = _sha(_canon({"design_id": self.did, "key": key, "upstream": upstream}))
            base = f"partitions/{fingerprint}"
            sidecar = _record(self.read(base + ".json"), base + ".json")
            identity = {"design_id": self.did, "key": key, "upstream": upstream, "fingerprint": fingerprint,
                        "payload_sha256": sha, "n_rows": n}
            _need(_equal_json(identity, sidecar), f"{base}.json: sidecar identity differs")
            payload = self.read(base + ".npz")
            _need(_sha(payload) == sha, f"{base}.npz: payload SHA-256 differs")
            arrays = _npz(payload, base + ".npz")
            cells = _payload(self.desc, phase, key, arrays, n, width)
            common = cells if common is None else common
            _need(cells == common, f"{phase}: effective cells differ across blocks")
            local[base + ".npz"] = {"status": "LOCAL_HASHED_ONLY", "sha256": sha}
            parts[tuple(key)] = arrays, sha
        return record, parts, local


def _head(desc, frame, fit):
    family, istar = FAMILIES[-1], desc["science"]["parameters"]["I_star"]
    signs = [list(sign) for sign in itertools.product((-1, 1), repeat=4)]
    deltas = _deltas(desc, frame, family, np.asarray(signs, dtype=np.float64))
    beta, cov = _projection(frame, fit, _cols(APPLICATION), deltas)
    try:
        energy, prefix = _quadratic(beta, cov), _quadratic(beta[:, :4], cov[:4, :4])
    except (np.linalg.LinAlgError, ValueError) as exc:
        raise AuditError("HEAD projected covariance is not finite and positive definite") from exc
    _need(np.isfinite(energy).all() and np.isfinite(prefix).all()
          and np.array_equal(energy > 0, (beta != 0).any(axis=1))
          and np.array_equal(prefix > 0, (beta[:, :4] != 0).any(axis=1)),
          "HEAD information must be finite, positive on each nonzero projection and zero on each null projection")
    I_E, I_P4 = energy.tolist(), prefix.tolist()
    f_E, f_pop = [p / e if e > 0 else None for p, e in zip(I_P4, I_E)], [p / istar for p in I_P4]
    _need(all(math.isfinite(x) for x in (*f_pop, *(x for x in f_E if x is not None))),
          "a HEAD geometry fraction is not finite")
    summary = {name: dict.fromkeys(STATS) if None in values
               else {"min": min(values), "mean": math.fsum(values) / len(values), "max": max(values)}
               for name, values in (("f_E", f_E), ("f_pop", f_pop))}
    return {"support": list(SUPPORTS[family]), "signs": signs, "I_E": I_E, "I_P4": I_P4, "f_E": f_E, "f_pop": f_pop,
            "summary": summary, "all_I_E_positive": all(e > 0 for e in I_E)}


def _setup(stages):
    _need((RTOL, ATOL) == TOLERANCE, "the reused SETUP kernels must compare at rtol 5e-10 and atol 1e-11")
    derived, parts = stages.phase("SETUP")
    desc, did, (arm, n, fit_id) = stages.desc, stages.did, SETUP
    keys = ("frame", desc["campaign"], n), ("fit", desc["campaign"], *SETUP)
    _need(set(parts) == set(keys), "SETUP needs exactly the frame and fit partitions of the admitted setup")
    frame, fit = (parts[key][0] for key in keys)
    _basis_checks(desc, SETUP, frame, fit)
    basis, fit_hash = (_array_sha(record["V"], record["lam"], record["mean"]) for record in (frame, fit))
    universe = (_cols(APPLICATION) + 1).tolist()
    sid = _id({"design_id": did, "arm": arm, "N": n, "fit_id": fit_id, "application": APPLICATION,
               "universe_pcs": universe, "basis_sha": basis, "fit_hash": fit_hash})
    geometry, kappa = _head(desc, frame, fit), desc["science"]["head"]["kappa_geo"]
    aligned = geometry["all_I_E_positive"] and geometry["summary"]["f_E"]["min"] >= kappa
    head = {"status": ALIGNED if aligned else INCONCLUSIVE, "kappa_geo": kappa, "geometry": geometry}
    app = {"universe": universe, "setup_id": sid, "head": head, "baselines": _baselines(fit["lam"], APPLICATION)}
    expected = {"design_id": did, "setup": list(SETUP), "basis_sha": basis, "fit_hash": fit_hash,
                "information_basis": PROXY, "applications": {APPLICATION: app}}
    _same({"setups": {SETUP_NAME: expected}}, derived, "SETUP metadata")
    return {SETUP: (frame, fit)}, {(*SETUP, APPLICATION): app}, {sid: geometry}


def _rmst_row(maxima, scans, alpha, horizon):
    h, r, alarms = calibration(maxima, alpha)
    rmst = {}
    for family, stats in scans.items():
        hits = stats >= h
        rmst[family] = float(np.where(hits.any(axis=1), hits.argmax(axis=1) + 1, horizon).mean())
    return {"h": h, "r": r, "alarms": alarms, "rmst_by_family": rmst}


def _dev_choices(desc, Y_null, Y_alt_by_family):
    run = _admitted(desc)
    params, dev, sizes = desc["science"]["parameters"], desc["science"]["dev"], run["sizes"]
    horizon, k, alpha = params["H"], params["K"], params["alpha"]
    _need(type(Y_null) is np.ndarray and _float(Y_null, (sizes["DEV_NULL"], horizon, k))
          and isinstance(Y_alt_by_family, dict) and set(Y_alt_by_family) == set(FAMILIES)
          and all(type(Y) is np.ndarray and _float(Y, (sizes["DEV_ALT"], horizon, k))
                  for Y in Y_alt_by_family.values()),
          "DEV choices need finite float64 DEV_NULL and per-family DEV_ALT scores of shape (n, H, K)")
    batches = {None: Y_null, **{family: Y_alt_by_family[family] for family in FAMILIES}}
    depths, s2 = sorted(dev["d_grid"]), 2 * math.log(horizon / alpha) / (horizon * k)
    prefix = {family: _dev_scans(Y, depths, s2) for family, Y in batches.items()}
    null = prefix.pop(None).max(axis=1)
    d_candidates = []
    for index, d in enumerate(depths):
        scans = {family: stats[:, :, index] for family, stats in prefix.items()}
        row = _rmst_row(null[:, index], scans, alpha, horizon)
        d_candidates.append({"d": d, "s2": s2, **row, "J": math.fsum(row["rmst_by_family"].values()) / len(scans)})
    *online, full = POLICIES
    costs = _costs(params["gamma_M"])
    masks = {label: {family: np.array([_masks(path, label, None, APPLICATION, costs) for path in Y])
                     for family, Y in batches.items()} for label in online}
    s2_candidates = []
    for m in sorted(dev["s2_grid"]):
        prior, policies = m * s2, {}
        for label in POLICIES:
            if label == full:
                scans = {family: _dev_scans(Y, [k], prior)[:, :, 0] for family, Y in batches.items()}
            else:
                scans = {family: np.array([_scan(path, word, prior) for path, word in zip(Y, masks[label][family])])
                         for family, Y in batches.items()}
            policies[label] = _rmst_row(scans.pop(None).max(axis=1), scans, alpha, horizon)
        values = [v for row in policies.values() for v in row["rmst_by_family"].values()]
        s2_candidates.append({"s2": prior, "policies": policies, "J": math.fsum(values) / len(values)})
    return {"d_dev": min(d_candidates, key=lambda c: (c["J"], c["d"]))["d"],
            "s2_dev": min(s2_candidates, key=lambda c: (c["J"], c["s2"]))["s2"],
            "qualification": "COMMON_NOMINAL_ALPHA_DEV", "d_candidates": d_candidates, "s2_candidates": s2_candidates}


def _same_types(expected, actual):
    if isinstance(expected, dict):
        return all(_same_types(value, actual[key]) for key, value in expected.items())
    if isinstance(expected, list):
        return all(_same_types(value, item) for value, item in zip(expected, actual))
    return type(expected) is type(actual)


def _same_exact(expected, actual, label):
    _same(expected, actual, label)
    _need(_equal_json(expected, actual), f"{label}: canonical JSON differs from the exact rebuild")


def _dev_policy(desc, label, baselines, s2, rule=None, depth=None):
    science = desc["science"]
    if rule is not None:
        desc = {**desc, "science": {**science, "parameters": {**science["parameters"], "s2_rule": rule}}}
    row = _policy_row(desc, APPLICATION, label, baselines, depth, None, None)
    _need(row["status"] == "RUNNABLE", f"the DEV policy {label} is not RUNNABLE on {APPLICATION}")
    identity = {"policy_rule_id": row["policy_rule_id"], "subset": row["subset"], "prior": row["prior"], "s2": s2}
    return {"status": "RUNNABLE", **identity, "policy_id": _id(identity)}


def _dev(stages, models, apps):
    _need((RTOL, ATOL) == TOLERANCE, "the reused DEV kernels must compare at rtol 5e-10 and atol 1e-11")
    _need(isinstance(models, dict) and list(models) == [SETUP] and isinstance(apps, dict)
          and list(apps) == [(*SETUP, APPLICATION)], "DEV needs the verified SETUP model and RESIDUAL application")
    derived, parts = stages.phase("DEV")
    desc, (frame, fit), app = stages.desc, models[SETUP], apps[(*SETUP, APPLICATION)]
    params, dev, sizes = desc["science"]["parameters"], desc["science"]["dev"], desc["sizes"]
    setups = derived.get("setups") if isinstance(derived, dict) else None
    residual = setups.get(SETUP_NAME) if isinstance(setups, dict) else None
    cell = residual.get(APPLICATION) if isinstance(residual, dict) else None
    _need(isinstance(cell, dict) and set(cell) == DEV_CELL and set(derived) == {"setups", "dev_ids"}
          and set(setups) == {SETUP_NAME} and set(residual) == {APPLICATION},
          "DEV metadata needs exactly the dev_ids map and one RESIDUAL cell of the admitted setup")
    null_key = ("DEV_NULL", desc["campaign"], *SETUP)
    lib_keys, alt_keys = ({family: (role, desc["campaign"], *SETUP, family) for family in FAMILIES}
                          for role in ("DEV_LIB", "DEV_ALT"))
    _need(set(parts) == {null_key, *lib_keys.values(), *alt_keys.values()},
          "DEV needs exactly the scheduled DEV_LIB, DEV_NULL and DEV_ALT partitions of the admitted setup")
    Y_null, weights, q_means, alts = parts[null_key][0]["Y"], _weights(fit, _cols(APPLICATION)), [], {}
    _close(_scores(desc, SETUP, frame, fit, APPLICATION, "DEV_NULL"), Y_null[REPLAY_INDEX], "DEV_NULL index-0 replay")
    for family in FAMILIES:
        q, Y = parts[lib_keys[family]][0]["q"], parts[alt_keys[family]][0]["Y"]
        _need((q >= 0).all(), f"DEV_LIB {family} holds a negative q")
        lib_delta, alt_delta = (_directions(desc, SETUP, frame, role, family, [REPLAY_INDEX])[0]
                                for role in ("DEV_LIB", "DEV_ALT"))
        _close(np.square(lib_delta @ weights) / 2, q[REPLAY_INDEX], f"DEV_LIB {family} index-0 replay")
        _close(_scores(desc, SETUP, frame, fit, APPLICATION, "DEV_ALT", alt_delta), Y[REPLAY_INDEX],
               f"DEV_ALT {family} index-0 replay")
        q_means.append(q.mean(axis=0))
        alts[family] = Y
    qbar, sid, baselines = np.mean(q_means, axis=0), app["setup_id"], app["baselines"]
    rows = [{"key": list(key), "sha256": parts[key][1], "n_rows": sizes["DEV_LIB"]}
            for key in sorted(lib_keys.values(), key=_canon)]
    pairs = [[_canon(row["key"]).decode(), row["sha256"]] for row in rows]
    library = {"setup_id": sid, "partitions": rows, "qbar": qbar.tolist(), "qbar_sha": _array_sha(qbar),
               "dev_library_id": _id({"setup_id": sid, "partitions": pairs})}
    _same_exact(library, cell["library"], "DEV library")
    replayed, stored = _dev_choices(desc, Y_null, alts), cell["choices"]
    _same(replayed, stored, "DEV choices")
    _need(_same_types(replayed, stored), "DEV choices: JSON number types differ from the replay")
    common = 2 * math.log(params["H"] / params["alpha"]) / (params["H"] * params["K"])
    grid = sorted(dev["s2_grid"])
    multiplier = next((m for m in grid if m * common == replayed["s2_dev"]), None)
    _need(multiplier is not None and stored["s2_dev"] == replayed["s2_dev"]
          and all(c["s2"] == common for c in stored["d_candidates"])
          and [c["s2"] for c in stored["s2_candidates"]] == [m * common for m in grid]
          and stored["d_dev"] == min(stored["d_candidates"], key=lambda c: (c["J"], c["d"]))["d"]
          and stored["s2_dev"] == min(stored["s2_candidates"], key=lambda c: (c["J"], c["s2"]))["s2"],
          "DEV common prior, chosen depth or s2 multiplier differs from the exact replay and tie rule")
    rule = {"kind": "S2_DEV", "common": params["s2_rule"], "s2_grid": grid, "criterion": dev["criterion"],
            "ties": dev["ties"]}
    primary = {label: _dev_policy(desc, label, baselines, common) for label in POLICIES}
    effective = {m: primary if m == 1 else {label: _dev_policy(desc, label, baselines, m * common, rule)
                                            for label in POLICIES} for m in grid}
    cands = [(_dev_policy(desc, "FIXED_DEV_PREFIX", baselines, common, depth=c["d"])["policy_id"], c)
             for c in stored["d_candidates"]]
    cands += [(effective[m][label]["policy_id"], c["policies"][label])
              for m, c in zip(grid, stored["s2_candidates"]) for label in POLICIES]
    ids = sorted(_id({"setup_id": sid, "dev_null_sha": parts[null_key][1], "policy_id": pid, "rule": "GE",
                      "n": sizes["DEV_NULL"], "h": row["h"], "r": row["r"], "alarms": row["alarms"]})
                 for pid, row in cands)
    _need(len(set(ids)) == len(dev["d_grid"]) + len(grid) * len(POLICIES),
          "the DEV calibration IDs of the depth and prior-policy grids are not distinct")
    identity = {"setup_id": sid, "dev_library_id": library["dev_library_id"], "qbar_sha": library["qbar_sha"],
                "d_dev": replayed["d_dev"], "s2_dev": replayed["s2_dev"], "dev_calibration_ids": ids,
                "s2_common": common, "multiplier": multiplier}
    expected = {"applicability": "SELECTED", "setup_id": sid, "library": library, "choices": stored,
                "s2_status": S2_ALIAS if multiplier == 1 else S2_DISTINCT, "dev_calibration_ids": ids,
                "policies": {"PRIMARY": primary, "GAMMA_M": {}, "S2_DEV": effective[multiplier]},
                "dev_id": _id(identity), "s2_common": common, "multiplier": multiplier}
    _same_exact({"setups": {SETUP_NAME: {APPLICATION: expected}},
                 "dev_ids": {_canon([*SETUP, APPLICATION]).decode(): expected["dev_id"]}}, derived, "DEV metadata")
    return expected


def _cal(stages, models, apps, dev):
    _need((RTOL, ATOL) == TOLERANCE, "the reused CAL kernels must compare at rtol 5e-10 and atol 1e-11")
    _need(isinstance(models, dict) and list(models) == [SETUP] and isinstance(apps, dict)
          and list(apps) == [(*SETUP, APPLICATION)], "CAL needs the verified SETUP model and RESIDUAL application")
    verified = stages.records.get("DEV")
    for field in ("derived", "setups", SETUP_NAME, APPLICATION):
        verified = verified.get(field) if isinstance(verified, dict) else None
    _need(isinstance(dev, dict) and set(dev) == DEV_CELL and _equal_json(verified, dev),
          "CAL needs the RESIDUAL handoff of the verified DEV record")
    desc, (frame, fit), app = stages.desc, models[SETUP], apps[(*SETUP, APPLICATION)]
    params, n, sid = desc["science"]["parameters"], desc["sizes"]["CAL_NULL"], app["setup_id"]
    common = 2 * math.log(params["H"] / params["alpha"]) / (params["H"] * params["K"])
    status, multiplier, policies = dev["s2_status"], dev["multiplier"], dev["policies"]
    alias = status == S2_ALIAS
    _need(dev["setup_id"] == sid and dev["s2_common"] == common and type(multiplier) is int
          and multiplier in desc["science"]["dev"]["s2_grid"] and (multiplier == 1) == alias
          and status in (S2_ALIAS, S2_DISTINCT) and isinstance(policies, dict)
          and set(policies) == {"PRIMARY", "GAMMA_M", "S2_DEV"} and policies["GAMMA_M"] == {}
          and _equal_json(policies["PRIMARY"], policies["S2_DEV"]) == alias,
          "the DEV handoff setup, common prior, multiplier or S2 alias differs from the CAL contract")
    effective = CAL_GROUPS[:1] if alias else CAL_GROUPS
    frozen = {"COMMON": ("PRIMARY", common), "S2_DEV": ("S2_DEV", multiplier * common)}
    cells = {}
    for group in effective:
        variant, s2 = frozen[group]
        rows = policies[variant]
        _need(isinstance(rows, dict) and set(rows) == set(POLICIES),
              f"the frozen {variant} policies of CAL {group} differ from the three admitted labels")
        for label in POLICIES:
            row = rows[label]
            _need(isinstance(row, dict) and set(row) == POLICY_ROW and row["status"] == "RUNNABLE"
                  and type(row["s2"]) is float and row["s2"] == s2
                  and row["subset"] == (app["universe"] if label == POLICIES[-1] else None)
                  and row["policy_id"] == _id({key: row[key] for key in ("policy_rule_id", "subset", "prior", "s2")}),
                  f"the frozen {group} {label} policy row differs from its prior, subset or identity")
            cells[group, label] = row
    _need(len({row["policy_id"] for row in cells.values()}) == len(cells),
          "the frozen policy IDs of the effective CAL cells are not distinct")
    derived, parts = stages.phase("CAL")
    keys = [("CAL_NULL", desc["campaign"], *SETUP, APPLICATION, group) for group in effective]
    _need(list(parts) == keys, "CAL needs exactly the ordered effective COMMON/S2_DEV partitions")
    alpha, groups, thresholds, witnesses = params["alpha"], {}, {}, []
    for group, key in zip(effective, keys):
        arrays = parts[key][0]
        columns = {"w_" + _id([cells[group, label]["policy_id"], None]): label for label in POLICIES}
        _need(set(arrays) == set(columns) and all(_float(arrays[name], (n,)) for name in columns),
              f"CAL {group}: maxima columns differ from the three frozen policy digests")
        groups[group] = {}
        for name, label in columns.items():
            row, maxima = cells[group, label], arrays[name]
            h, r, alarms = calibration(maxima, alpha)
            base = {"setup_id": sid, "policy_id": row["policy_id"], "n_cal": n, "maxima_sha256": _array_sha(maxima)}
            cid = _id({**base, "rule": "GE"})
            _need(cid not in thresholds, "the CAL calibration IDs repeat")
            thresholds[cid] = {**base, "h": h, "r": r, "alarms": alarms}
            groups[group][cid] = {**thresholds[cid], "label": label, "s2": row["s2"], "subset": row["subset"]}
            witnesses.append((group, label, row, cid, float(maxima[REPLAY_INDEX])))
    _same_exact({"rule": CAL_RULE, "thresholds": thresholds}, derived, "CAL thresholds")
    scores, costs, replay = _scores(desc, SETUP, frame, fit, APPLICATION, "CAL_NULL"), _costs(params["gamma_M"]), []
    for group, label, row, cid, received in witnesses:
        masks = np.ascontiguousarray(_masks(scores, label, row["subset"], APPLICATION, costs), dtype=np.uint32)
        maximum = float(_scan(scores, masks, row["s2"]).max())
        _close(maximum, received, f"CAL {group} {label} index-0 replay")
        replay.append({"group": group, "role": "CAL_NULL", "index": REPLAY_INDEX, "policy": label,
                       "policy_id": row["policy_id"], "calibration_id": cid, "maximum": maximum,
                       "mask_sha256": _sha(masks.tobytes())})
    return groups, thresholds, replay


def _cp_upper(k, n, tail):
    return 1.0 if k == n else float(beta_law.isf(tail, k + 1, n - k))


def _tango_score(b, c, n, d):
    if b + c == n:
        q = (1.0 - d) / 2.0
    else:
        W, C = -b - c + (2 * n - b + c) * d, c * d * (1.0 - d)
        disc = W * W + 8 * n * C
        _need(disc >= -1e-12 * (W * W + abs(8 * n * C)), "materially negative Tango discriminant")
        s = math.sqrt(max(disc, 0.0))
        q = 2.0 * C / (W + s) if W > 0 else (s - W) / (4.0 * n)
        lo, hi = max(0.0, -d), (1.0 - d) / 2.0
        _need(lo - 1e-12 <= q <= hi + 1e-12, "the constrained Tango MLE leaves its support")
        q = min(max(q, lo), hi)
    v = 2.0 * (q + d) - d * (1.0 + d) if d < 0.0 else 2.0 * q + d * (1.0 - d)
    _need(v >= -1e-12 * (2.0 * q + abs(d * (1.0 - d))), "materially negative Tango variance")
    num = b - c - n * d
    if v <= 0.0:
        return 0.0 if num == 0.0 else math.copysign(math.inf, num)
    return num / math.sqrt(n * v)


def _tango_interval(b, c, n, tail):
    z = float(norm.isf(tail))
    if b == c == 0:
        h = z * z / (n + z * z)
        return -h, h
    dhat, a, e = (b - c) / n, math.nextafter(-1.0, 0.0), math.nextafter(1.0, 0.0)
    lo = -1.0 if dhat == -1.0 or _tango_score(b, c, n, a) <= z else brentq(
        lambda x: _tango_score(b, c, n, x) - z, a, min(dhat, e), xtol=1e-15)
    hi = 1.0 if dhat == 1.0 or _tango_score(b, c, n, e) >= -z else brentq(
        lambda x: _tango_score(b, c, n, x) + z, max(dhat, a), e, xtol=1e-15)
    return lo, hi


def _tango_bound(b, c, n, tail):
    lo, hi = _tango_interval(b, c, n, tail)
    return float(max(abs(lo), abs(hi)))


def _null_plan_sizing(desc, cal_digest, ids, alarm):
    run = _admitted(desc)
    rule, alpha, width = run["null_plan"], desc["science"]["parameters"]["alpha"], len(POLICIES)
    _need(rule is not None, "only the approved Full and SMOKE designs size an applicable NULL_PLAN")
    groups = [group for group in CAL_GROUPS if isinstance(ids, dict) and group in ids]
    _need(groups[:1] == ["COMMON"] and set(ids) == set(groups)
          and all(isinstance(ids[group], dict) and set(ids[group]) == set(POLICIES) for group in groups),
          "NULL_PLAN IDs need COMMON and an optional S2_DEV, each mapping exactly the three admitted policies")
    cols = [[group, label, ids[group][label]] for group in groups for label in POLICIES]
    cids, n = [cid for _, _, cid in cols], rule["n_plan"]
    _need(all(type(cid) is str and re.fullmatch("[0-9a-f]{16}", cid) for cid in cids)
          and len(set(cids)) == len(cids), "NULL_PLAN calibration IDs must be unique lowercase 16-hex strings")
    _need(_is_sha(cal_digest) and type(alarm) is np.ndarray and alarm.dtype == np.bool_
          and alarm.shape == (n, len(cids)),
          f"NULL_PLAN needs a CAL SHA-256 digest and a bool ({n}, {len(cids)}) alarm matrix")
    pairs = {f"{cids[i]}|{cids[j]}": {"b": int(np.count_nonzero(alarm[:, i] & ~alarm[:, j])),
                                      "c": int(np.count_nonzero(~alarm[:, i] & alarm[:, j]))}
             for i in range(0, len(cids), width) for j in range(i + 1, i + width)}
    counts = {"n": n, "pairs": pairs,
              "alarms": {cid: int(np.count_nonzero(alarm[:, j])) for j, cid in enumerate(cids)}}
    za, zeq, zb, zv = (float(norm.isf(p)) for p in (alpha / rule["m"], rule["beta"] / 2, rule["beta"], 0.05))
    eta, eps, bound = rule["eta"], rule["eps"], alpha + rule["eps_v"]
    rows, policies = {}, {}
    for name, pair in pairs.items():
        D, delta = _cp_upper(pair["b"] + pair["c"], n, eta), _tango_bound(pair["b"], pair["c"], n, eta)
        rows[name] = {"D_plus": D, "delta_abs_plus": delta,
                      "n_eq": math.ceil(D * (za + zeq) ** 2 / (eps - delta) ** 2) if delta < eps else None}
    for cid, k in counts["alarms"].items():
        F = _cp_upper(k, n, eta)
        policies[cid] = {"F_plus": F,
                         "n_v": math.ceil(F * (1 - F) * (zv + zb) ** 2 / (bound - F) ** 2) if F < bound else None}
    sizes = [rule["n_min"], *(row["n_eq"] for row in rows.values()), *(row["n_v"] for row in policies.values())]
    n_req = None if None in sizes else max(sizes)
    raw = ADEQUATE if n_req is not None and n_req <= rule["n_cap"] else CAPPED
    n_hold = n_req if raw == ADEQUATE else rule["n_cap"]
    at_cap = n_hold == rule["n_cap"]
    status = CAPPED if run["mode"] == "full" and at_cap else raw
    details = {"z_a": za, "z_eq": zeq, "z_b": zb, "z_v": zv, "n_req": n_req, "pairs": rows, "policies": policies}
    content = {"cal_digest": cal_digest, "calibration_ids": cols, "counts": counts, "details": details,
               "raw_plan_status": raw, "at_cap": at_cap, "status": status, "n_hold": n_hold}
    return {"status": status, "n_hold": n_hold, "plan_id": _sha(_canon(content))}, content


def _walk(node, *fields):
    for field in fields:
        node = node.get(field) if isinstance(node, dict) else None
    return node


def _null_plan(stages, models, groups):
    derived, parts = stages.phase("NULL_PLAN")
    desc = stages.desc
    if _admitted(desc)["null_plan"] is None:
        _need(_equal_json(NOT_APPLICABLE, derived) and isinstance(parts, dict) and not parts,
              "an inapplicable NULL_PLAN is exactly NOT_APPLICABLE without partitions")
        return dict(NOT_APPLICABLE), None, []
    records, key = stages.records, ("NULL_PLAN", *SETUP)
    effective = CAL_GROUPS if _dev_status(records) == S2_DISTINCT else CAL_GROUPS[:1]
    dev = _walk(records, "DEV", "derived", "setups", SETUP_NAME, APPLICATION)
    thresholds, digest = _walk(records, "CAL", "derived", "thresholds"), _walk(records, "CAL", "phase_digest")
    arrays = parts[key][0] if isinstance(parts, dict) and list(parts) == [key] else None
    model = models.get(SETUP) if isinstance(models, dict) and list(models) == [SETUP] else None
    sid, cols, ids = _walk(dev, "setup_id"), [], {}
    _need(type(model) is tuple and len(model) == 2 and isinstance(arrays, dict) and set(arrays) == {"alarm"}
          and isinstance(groups, dict) and list(groups) == list(effective) and isinstance(thresholds, dict)
          and _is_sha(digest) and _walk(records, "NULL_PLAN", "upstream", "CAL") == digest and type(sid) is str,
          "NULL_PLAN needs the SETUP model, one alarm NPZ, the effective CAL groups and the verified CAL digest")
    for group in effective:
        cells, variant = groups[group], "PRIMARY" if group == "COMMON" else "S2_DEV"
        labels = [cell.get("label") if isinstance(cell, dict) else None
                  for cell in (cells.values() if isinstance(cells, dict) else ())]
        _need(labels == list(POLICIES), f"the CAL {group} handoff is not the three admitted policies in order")
        for (cid, cell), label in zip(cells.items(), POLICIES):
            row, policy = thresholds.get(cid), _walk(dev, "policies", variant, label)
            _need(isinstance(row, dict) and isinstance(policy, dict) and set(cell) == {*row, "label", "s2", "subset"}
                  and _equal_json(row, {name: cell[name] for name in row}) and row.get("setup_id") == sid
                  and row.get("policy_id") == policy.get("policy_id")
                  and _equal_json([policy.get("s2"), policy.get("subset")], [cell["s2"], cell["subset"]]),
                  f"the CAL {group} {label} handoff differs from the verified threshold or frozen DEV policy")
            ids.setdefault(group, {})[label] = cid
            cols.append((group, label, cid, cell))
    _need(set(thresholds) == {cid for _, _, cid, _ in cols},
          "the NULL_PLAN cells do not cover exactly the verified CAL threshold table")
    alarm = arrays["alarm"]
    projection, content = _null_plan_sizing(desc, digest, ids, alarm)
    _need(_equal_json(projection, derived), "the committed NULL_PLAN projection differs from its exact rebuild")
    (frame, fit), params = model, desc["science"]["parameters"]
    scores, costs, replay = _scores(desc, SETUP, frame, fit, APPLICATION, "NULL_PLAN"), _costs(params["gamma_M"]), []
    for j, (group, label, cid, cell) in enumerate(cols):
        masks = np.ascontiguousarray(_masks(scores, label, cell["subset"], APPLICATION, costs), dtype=np.uint32)
        first = first_crossing(_scan(scores, masks, cell["s2"]), thresholds[cid]["h"])
        _need((first > 0) == bool(alarm[REPLAY_INDEX, j]), f"NULL_PLAN {group} {label} index-0 alarm differs")
        replay.append({"group": group, "role": "NULL_PLAN", "index": REPLAY_INDEX, "policy": label,
                       "calibration_id": cid, "first_hit": first, "mask_sha256": _sha(masks.tobytes())})
    return projection, content, replay


def _frozen_cells(records, groups):
    effective = CAL_GROUPS if _dev_status(records) == S2_DISTINCT else CAL_GROUPS[:1]
    dev = _walk(records, "DEV", "derived", "setups", SETUP_NAME, APPLICATION)
    thresholds, sid, cols = _walk(records, "CAL", "derived", "thresholds"), _walk(dev, "setup_id"), []
    _need(isinstance(groups, dict) and list(groups) == list(effective) and isinstance(thresholds, dict)
          and type(sid) is str, "HOLD needs the effective CAL groups of the verified DEV and CAL records")
    for group in effective:
        cells, variant = groups[group], "PRIMARY" if group == "COMMON" else "S2_DEV"
        labels = [cell.get("label") if isinstance(cell, dict) else None
                  for cell in (cells.values() if isinstance(cells, dict) else ())]
        _need(labels == list(POLICIES), f"the CAL {group} handoff is not the three admitted policies in order")
        for (cid, cell), label in zip(cells.items(), POLICIES):
            row, policy = thresholds.get(cid), _walk(dev, "policies", variant, label)
            _need(isinstance(row, dict) and isinstance(policy, dict) and set(cell) == {*row, "label", "s2", "subset"}
                  and _equal_json(row, {name: cell[name] for name in row}) and row.get("setup_id") == sid
                  and row.get("policy_id") == policy.get("policy_id")
                  and _equal_json([policy.get("s2"), policy.get("subset")], [cell["s2"], cell["subset"]]),
                  f"the CAL {group} {label} handoff differs from the verified threshold or frozen DEV policy")
            cols.append((group, label, cid, cell))
    _need(set(thresholds) == {cid for _, _, cid, _ in cols},
          "the HOLD cells do not cover exactly the verified CAL threshold table")
    return cols


def _hold_plan(desc, n_hold):
    ordinary, cohort = desc["sizes"]["HOLD_NULL"], ("HOLD_NULL", *SETUP, APPLICATION)
    if not _admitted(desc)["allocated"]:
        return [(cohort, 0, ordinary)]
    total = ordinary if n_hold is None else n_hold
    spans = _hold_spans(ordinary, desc["allocation"]["hold_block_rows"], total)
    bounds = [0, *(stop for _, stop in spans)]
    _need([start for start, _ in spans] == bounds[:-1] and bounds[-1] == total and all(a < b for a, b in spans),
          "the realized HOLD blocks do not tile the planned rows contiguously from index 0")
    return [((*cohort, start), start, stop) for start, stop in spans]


def _null_check(desc, cell, k, n):
    tail, eps = (desc["science"]["null_status"][key] for key in ("tail", "eps_v"))
    lo, hi = clopper_pearson(k, n, tail)
    bound = desc["science"]["parameters"]["alpha"] + eps
    status = "NULL_VALIDATED" if hi <= bound else "NULL_FAILED" if lo > bound else "NULL_INCONCLUSIVE"
    return {"setup_id": cell["setup_id"], "policy_id": cell["policy_id"], "n": n, "k": k, "lo": lo, "hi": hi,
            "status": status}


def _hold(stages, models, groups, null_projection):
    _need((RTOL, ATOL) == TOLERANCE, "the reused HOLD kernels must compare at rtol 5e-10 and atol 1e-11")
    desc, records = stages.desc, stages.records
    model = models.get(SETUP) if isinstance(models, dict) and list(models) == [SETUP] else None
    _need(type(model) is tuple and len(model) == 2
          and _equal_json(_walk(records, "NULL_PLAN", "derived"), null_projection),
          "HOLD needs the SETUP model and the verified projection of the committed NULL_PLAN record")
    planned, cols = _hold_plan(desc, _null_plan_n_hold(desc, records)), _frozen_cells(records, groups)
    frozen, (frame, fit) = {cid: cell for _, _, cid, cell in cols}, model
    derived, parts = stages.phase("HOLD")
    params, schedule = desc["science"]["parameters"], _ordered([list(key) for key, _, _ in planned])
    _need(isinstance(parts, dict) and _equal_json([list(key) for key in parts], schedule),
          "HOLD partitions differ from the realized contiguous block plan")
    rows, blocks = {_canon(row["key"]): row["n_rows"] for row in records["HOLD"]["partitions"]}, []
    for key, start, stop in planned:
        (arrays, sha), n = parts[key], stop - start
        _need(rows.get(_canon(list(key))) == n and _payload(desc, "HOLD", key, arrays, n, len(frozen)) == set(frozen),
              f"HOLD block {start}: planned length or effective cell columns differ")
        _scan_arrays({name: value for name, value in arrays.items() if name != "path_index"}, frozen, n,
                     params["H"], APPLICATION, "HOLD_NULL")
        blocks.append((key, arrays, sha))
    total = sum(stop - start for _, start, stop in planned)
    positives = {cid: sum(int(np.count_nonzero(arrays["first_" + cid] > 0)) for _, arrays, _ in blocks)
                 for cid in frozen}
    checks = {cid: _null_check(desc, frozen[cid], k, total) for cid, k in positives.items()} if total else {}
    _same({"null_checks": checks}, derived, "HOLD null checks")
    _need(_same_types({"null_checks": checks}, derived), "HOLD null checks: JSON number types differ from the rebuild")
    costs, weights, replay = _costs(params["gamma_M"]), _weights(fit, _cols(APPLICATION)), []
    for key, start, _ in planned:
        arrays = parts[key][0]
        path = ("path", desc["campaign"], *SETUP, "HOLD_NULL", start)
        scores = (_null(desc, frame, path, params["H"]) - fit["mean"]) @ weights
        for group, label, cid, cell in cols:
            masks = np.ascontiguousarray(_masks(scores, label, cell["subset"], APPLICATION, costs), dtype=np.uint32)
            first = first_crossing(_scan(scores, masks, cell["s2"]), cell["h"])
            _need(np.array_equal(masks, arrays["mask_" + cid][0]) and first == int(arrays["first_" + cid][0]),
                  f"HOLD {group} {label} block {start}: first-row mask or first hit differs from its replay")
            replay.append({"group": group, "role": "HOLD_NULL", "index": start, "policy": label,
                           "calibration_id": cid, "first_hit": first, "mask_sha256": _sha(masks.tobytes())})
    return checks, blocks, replay


def _hold_diagnostics(stages, groups, checks, blocks):
    _need((RTOL, ATOL) == TOLERANCE, "the HOLD diagnostics must compare at rtol 5e-10 and atol 1e-11")
    desc, records, did = stages.desc, stages.records, stages.did
    _need(isinstance(records, dict) and list(records) == list(STAGES),
          "the HOLD diagnostics need the verified pre-ALT records through HOLD")
    cols, status = _frozen_cells(records, groups), _dev_status(records)
    planned, params = _hold_plan(desc, _null_plan_n_hold(desc, records)), desc["science"]["parameters"]
    horizon, k, total = params["H"], params["K"], sum(stop - start for _, start, stop in planned)
    sid = _walk(records, "DEV", "derived", "setups", SETUP_NAME, APPLICATION, "setup_id")
    null, rows = _walk(records, "HOLD", "derived", "null_checks"), _walk(records, "HOLD", "partitions")
    digests = {phase: _walk(records, phase, "phase_digest") for phase in ("SETUP", "DEV", "CAL", "HOLD")}
    cids = [cid for _, _, cid, _ in cols]
    _need(total > 0 and _is_sha(did) and all(_is_sha(digest) for digest in digests.values())
          and isinstance(null, dict) and isinstance(checks, dict) and set(checks) == set(null) == set(cids)
          and type(rows) is list and type(blocks) is list and len(blocks) == len(planned) == len(rows)
          and all(type(block) is tuple and len(block) == 3 for block in blocks),
          "the HOLD diagnostics need the nonempty verified HOLD blocks, digests and null checks of the effective cells")
    for group, label, cid, cell in cols:
        _same(checks[cid], null[cid], f"HOLD diagnostics {group} {label} null check")
        check = checks[cid]
        _need(isinstance(check, dict) and check.get("status") in NULL_STATES
              and _equal_json([sid, cell["policy_id"], total], [check.get(f) for f in ("setup_id", "policy_id", "n")]),
              f"the HOLD {group} {label} null check is not bound to its frozen effective cell")
    effective = {(group, label): cid for group, label, cid, _ in cols}
    logical = [((group, POLICIES[0]), (group, label)) for group in CAL_GROUPS for label in POLICIES[1:]]
    logical += [((CAL_GROUPS[1], label), (CAL_GROUPS[0], label)) for label in POLICIES]
    pairs = [(cg, rg, effective.get((cg, cp), effective[CAL_GROUPS[0], cp]),
              effective.get((rg, rp), effective[CAL_GROUPS[0], rp])) for (cg, cp), (rg, rp) in logical]
    shas = {_canon(row["key"]): (row["sha256"], row["n_rows"]) for row in rows}
    axes, dims, switches = {cid: [0] * k for cid in cids}, {cid: [0] * (k + 1) for cid in cids}, dict.fromkeys(cids, 0)
    discord, inventory = [[0, 0] for _ in pairs], []
    for (key, arrays, sha), (planned_key, start, stop) in zip(blocks, planned):
        n = stop - start
        _need(type(key) is tuple and key == planned_key and shas.get(_canon(list(key))) == (sha, n)
              and isinstance(arrays, dict) and _payload(desc, "HOLD", key, arrays, n, len(cids)) == set(cids),
              f"HOLD diagnostics block {start}: key, SHA-256, length or cells differ from the verified handoff")
        hits = {cid: arrays["first_" + cid] > 0 for cid in cids}
        for count, (_, _, cand, ref) in zip(discord, pairs):
            count[0] += int(np.count_nonzero(hits[cand] & ~hits[ref]))
            count[1] += int(np.count_nonzero(hits[ref] & ~hits[cand]))
        for cid in cids:
            mask, depth = arrays["mask_" + cid], np.zeros((n, horizon), dtype=np.int64)
            for j in range(k):
                bit = (mask >> np.uint32(j)) & np.uint32(1)
                axes[cid][j] += int(np.count_nonzero(bit))
                depth += bit
            for d, size in enumerate(np.bincount(depth.ravel(), minlength=k + 1).tolist()):
                dims[cid][d] += size
            switches[cid] += int(np.count_nonzero(mask[:, 1:] != mask[:, :-1]))
        inventory.append([list(key), sha])
    area, steps = total * horizon, total * (horizon - 1)
    base = {"design_id": did, "setup_id": sid, "application": APPLICATION, "phase": "HOLD", "family": None,
            "prior_status": status, "setup_phase_digest": digests["SETUP"], "dev_phase_digest": digests["DEV"],
            "cal_phase_digest": digests["CAL"], "phase_digest": digests["HOLD"],
            "partition_inventory_sha256": _sha(_canon(inventory)), "jaccard_status": "NOT_APPLICABLE_H0",
            **dict.fromkeys(("jaccard_counts", "jaccard_sum", "jaccard_denominator", "jaccard_mean"))}
    selection = [{**base, "policy_label": label, "policy_id": cell["policy_id"], "calibration_id": cid,
                  "prior": group, "s2": cell["s2"], "n": total, "H": horizon, "K": k, "h": float(cell["h"]),
                  "pc_axes": list(range(2, k + 2)), "axis_counts": axes[cid],
                  "axis_frequencies": [a / area for a in axes[cid]], "d_counts": dims[cid],
                  "mean_dimension": sum(d * size for d, size in enumerate(dims[cid])) / area,
                  "axis_denominator": area, "switch_count": switches[cid], "switch_denominator": steps,
                  "switch_rate": switches[cid] / steps if horizon > 1 else None}
                 for group, label, cid, cell in cols]
    applies, margin = desc["null_plan"] is not None, PLAN_RULE["eps"]
    cells, paired = {cid: (group, label, cell) for group, label, cid, cell in cols}, []
    for (cg, rg, cand, ref), (b, c) in zip(pairs, discord):
        states, delta = (checks[cand]["status"], checks[ref]["status"]), (b - c) / total
        row = {"n_hold": total, "candidate_n_hold": total, "reference_n_hold": total,
               "hold_pairing": {"path_key_prefix": ["path", desc["campaign"], *SETUP, "HOLD_NULL"], "start": 0,
                                "stop": total},
               "candidate_prior": cg, "reference_prior": rg, "candidate_h": float(cells[cand][2]["h"]),
               "reference_h": float(cells[ref][2]["h"]), "prior_status": status, "in_null_plan": applies and cg == rg}
        for side, cid in (("candidate", cand), ("reference", ref)):
            group, label, cell = cells[cid]
            row.update({side + "_calibration_id": cid, side + "_policy_id": cell["policy_id"],
                        side + "_policy_label": label,
                        side + "_variant": "PRIMARY" if group == CAL_GROUPS[0] else "S2_DEV",
                        side + "_calibration_family": None, side + "_null_status": checks[cid]["status"]})
        intervals = {name: _tango_interval(b, c, total, tail) for name, tail in TANGO}
        row.update(fpr_status="DESCRIPTIVE_NOMINAL", fpr_interval_label="TANGO_SCORE_ASYMPTOTIC", tail=TANGO[0][1],
                   fpr_b=b, fpr_c=c, fpr_delta=delta, fpr_ci=list(intervals[TANGO[0][0]]), tango_intervals={})
        for name, tail in TANGO:
            lo, hi = intervals[name]
            entry = {"tail": tail, "level": 1 - 2 * tail, "lo": lo, "hi": hi, "method": "TANGO_SCORE_ASYMPTOTIC",
                     "coverage_claim": "NONE_FINITE", "n_hold": total, "b": b, "c": c, "delta": delta,
                     "candidate_null_status": states[0], "reference_null_status": states[1]}
            if name != TANGO[0][0]:
                entry["equivalent"] = bool(-margin <= lo and hi <= margin)
            row["tango_intervals"][name] = entry
        if "NULL_FAILED" in states:
            row["claimability"] = NOT_CLAIMABLE
        row["hold_phase_digest"] = digests["HOLD"]
        paired.append(row)
    return selection, paired


def _preflight(staging, inputs):
    return _replay_pre_alt(_Stages(staging, inputs))


def _replay_pre_alt(stages):
    inputs = stages.inputs
    models, apps, heads = _setup(stages)
    dev = _dev(stages, models, apps)
    groups, thresholds, cal_replay = _cal(stages, models, apps, dev)
    projection, stages.null_plan_content, null_replay = _null_plan(stages, models, groups)
    checks, blocks, hold_replay = _hold(stages, models, groups, projection)
    selection, paired = _hold_diagnostics(stages, groups, checks, blocks)
    _need(inputs.sealed is None or inputs.sha == inputs.sealed,
          "the replayed input ledger differs from the complete sealed ledger")
    cols = _frozen_cells(stages.records, groups)
    plan = [{"key": list(key), "index": 0, "group": group, "policy": label, "calibration_id": cid}
            for key in stages.plan["ALT"] for group, label, cid, _ in cols]
    evidence = {"design_id": stages.did, "auditor_sha256": stages.script_sha,
                "seed_plan_sha256": stages.desc["seed_plan_sha256"],
                "phase_digests": {phase: stages.records[phase]["phase_digest"] for phase in STAGES},
                "inputs": dict(inputs.sha),
                "replay_tolerance": {"relative": TOLERANCE[0], "absolute": TOLERANCE[1],
                                     "exact": ["mask", "first_hit", "GE_boundary"]},
                "null_plan": projection, "head": heads, "dev": dev, "calibration": thresholds, "hold": checks,
                "selection": selection, "hold_contrasts": paired, "replay": cal_replay + null_replay + hold_replay,
                "alt_replay_plan": plan}
    return evidence, stages, models, groups


def _unseal(report, kept, folder):
    """Withdraw the report name only while it still names the inode pinned by this attempt."""
    try:
        mine, seen = os.fstat(kept), os.lstat(report)
        if (seen.st_dev, seen.st_ino) == (mine.st_dev, mine.st_ino):
            os.unlink(report)
            os.fsync(folder)
    except OSError:
        pass


def _write_pass(report, evidence, *, stage="pre-alt"):
    data = _canon({**evidence, "schema": REPORT_SCHEMA, "pass": stage, "verdict": "PASS",
                   "utc": datetime.now(timezone.utc).isoformat()}) + b"\n"
    folder, kept, installed = os.open(report.parent, os.O_DIRECTORY), -1, False
    try:
        with tempfile.NamedTemporaryFile(dir=report.parent, prefix=f".{report.name}.") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
            kept = os.dup(handle.fileno())
            os.link(handle.name, report)
            installed = True
        os.fsync(folder)
    except BaseException:
        if installed:
            _unseal(report, kept, folder)
        raise
    finally:
        if kept >= 0:
            os.close(kept)
        os.close(folder)
    return _sha(data)


def _canonical(path):
    """Spell a caller path lexically: absolute from the working directory, under the single POSIX root, no '..'."""
    path = Path(path).absolute()
    _need(path.root == "/" and ".." not in path.parts, f"noncanonical path at {path.name}")
    return path


def _outside(path, staging):
    """Admit a caller-named report or seal path lexically outside staging before any probe of that path."""
    root, path = _canonical(staging), _canonical(path)
    _need(not path.is_relative_to(root), "the pre-ALT report or seal must lie outside staging")
    for target in (root, path):
        _need(not any(component.is_symlink() for component in (*reversed(target.parents), target)),
              f"symbolic link or noncanonical path at {target.name}")
    return path


def pre_alt(staging, report):
    """Replay SETUP through the HOLD diagnostics once and seal one new PASS report outside staging."""
    try:
        report = _report_path(_outside(report, staging), staging)
        return _write_pass(report, _preflight(staging, _Inputs())[0])
    except AuditError:
        raise
    except (ValueError, KeyError, OSError, TypeError, IndexError, ArithmeticError) as exc:
        raise AuditError(f"pre-ALT audit refused: {exc}") from exc


def _ledger(inputs):
    """Shape-check the sealed ledger on the approved layout; no received label is ever resolved or opened."""
    labels = list(inputs) if isinstance(inputs, dict) else None
    _need(labels is not None and SOURCES <= set(labels)
          and all(type(label) is str and (label in SOURCES or STAGED.fullmatch(label)) for label in labels)
          and all(_is_sha(digest) for digest in inputs.values()),
          "the sealed ledger must map approved source and pre-ALT staging labels to lowercase SHA-256 digests")
    return inputs


def _admission(seal_sha256, evidence, groups, records):
    """Bind one trusted seal admission to the exact evidence, frozen CAL cells and pre-ALT records it hands off."""
    try:
        bound = [_sha(_canon(value)) for value in (evidence, groups, records)]
    except (TypeError, ValueError):
        return None
    return dict(zip(("seal_sha256", "evidence_sha256", "groups_sha256", "records_sha256"), (seal_sha256, *bound)))


def _verify_pre_alt(staging, seal, seal_sha256):
    """Admit one trusted external pre-ALT PASS seal by replaying its exact ledger before any ALT intake."""
    try:
        _need(type(seal_sha256) is str and _is_sha(seal_sha256), "the trusted seal digest is not a lowercase SHA-256")
        data = _read(_outside(seal, staging), MAX_BYTES - 1)
        _need(_sha(data) == seal_sha256, "the pre-ALT seal SHA-256 differs from the trusted digest")
        report = _record(data, "pre-ALT seal")
        _need(isinstance(report, dict)
              and [report.get(field) for field in SEAL[:3]] == [REPORT_SCHEMA, "pre-alt", "PASS"],
              "the seal is not a PASS pre-alt report of the dedicated T7 P1+P4 schema")
        utc = report.get("utc")
        stamp = datetime.fromisoformat(utc) if type(utc) is str else None
        _need(stamp is not None and stamp.utcoffset() == timedelta(0) and stamp.isoformat() == utc,
              "the pre-ALT seal timestamp is not a canonical UTC instant")
        inputs = _Inputs(_ledger(report.get("inputs")))
        stages = _Stages(staging, inputs)
        _need(report.get("design_id") == stages.did and report.get("auditor_sha256") == stages.script_sha,
              "the seal names another design or auditor than the staged design and this dedicated auditor")
        handoff = _replay_pre_alt(stages)
        _need(_equal_json({key: value for key, value in report.items() if key not in SEAL}, handoff[0]),
              "the replayed pre-ALT evidence, witness plan or tolerances differ from the sealed report")
        inputs.sealed = None
        stages.admitted = _admission(seal_sha256, handoff[0], handoff[3], stages.records)
        return handoff
    except AuditError:
        raise
    except (ValueError, KeyError, OSError, TypeError, IndexError, ArithmeticError) as exc:
        raise AuditError(f"pre-ALT seal refused: {exc}") from exc


def _alt_handoff(stages, models, groups, evidence):
    """Before any ALT I/O: the seal-admitted handoff, its bound SETUP model, witness plan and producer trial order."""
    token = stages.admitted if isinstance(stages, _Stages) else None
    records = stages.records if isinstance(token, dict) else None
    _need(isinstance(token, dict) and _is_sha(token.get("seal_sha256"))
          and token == _admission(token["seal_sha256"], evidence, groups, records)
          and list(records) == list(STAGES) and stages.inputs.sealed is None and isinstance(evidence, dict)
          and evidence.get("inputs") == stages.inputs.sha,
          "ALT needs the untouched evidence, CAL cells and records of one trusted pre-ALT seal admission")
    setup = _walk(records, "SETUP", "derived", "setups", SETUP_NAME)
    sid = _walk(setup, "applications", APPLICATION, "setup_id")
    model = models.get(SETUP) if isinstance(models, dict) and list(models) == [SETUP] else None
    _need(type(model) is tuple and len(model) == 2 and type(sid) is str
          and sid == _walk(records, "DEV", "derived", "setups", SETUP_NAME, APPLICATION, "setup_id")
          and all(isinstance(part, dict) and set(part) == {"V", "lam", "mean"} for part in model)
          and [_array_sha(part["V"], part["lam"], part["mean"]) for part in model]
          == [setup["basis_sha"], setup["fit_hash"]],
          "ALT needs the SETUP frame and fit whose SHA-256 the verified SETUP record binds")
    cols, keys = _frozen_cells(records, groups), _design_plan(stages.desc)["ALT"]
    plan = [{"key": list(key), "index": REPLAY_INDEX, "group": group, "policy": label, "calibration_id": cid}
            for key in keys for group, label, cid, _ in cols]
    _need(keys and _equal_json(keys, stages.plan["ALT"]) and _equal_json(plan, evidence.get("alt_replay_plan")),
          "the sealed ALT witness plan differs from the approved ordered ALT keys and the frozen effective cells")
    policies = _walk(records, "DEV", "derived", "setups", SETUP_NAME, APPLICATION, "policies")
    cells = {(group, label): cid for group, label, cid, _ in cols}
    ids = [cells[group, label] for group in groups for label in sorted(policies[VARIANTS[group]])]
    _need(len(ids) == len(set(ids)) == len(cols), "the producer calibration-ID order misses or repeats a frozen cell")
    trials = {_canon(key).decode(): {"setup_id": sid, "family": key[5], "calibration_ids": list(ids),
                                     "oracle_basis": ALT_BASIS} for key in keys}
    return token, model, cols, keys, plan, {"trials": trials}


def _alt_replay(stages, model, cols, keys, plan, parts):
    """Rebuild every I_joint row per family, then replay the sealed witnesses on one shared index-0 ALT null path."""
    desc, (frame, fit) = stages.desc, model
    params, n, axes = desc["science"]["parameters"], desc["sizes"]["ALT"], _cols(APPLICATION)
    frozen, drifts = {cid: cell for _, _, cid, cell in cols}, {}
    _need(list(parts) == [tuple(key) for key in keys], "ALT partitions differ from the approved ordered ALT keys")
    for key in keys:
        family, arrays = key[5], parts[tuple(key)][0]
        _need(_payload(desc, "ALT", key, arrays, n, len(frozen)) == set(frozen),
              f"ALT {family}: cell columns differ from the frozen effective CAL cells")
        _scan_arrays({name: value for name, value in arrays.items() if name != "path_index"}, frozen, n,
                     params["H"], APPLICATION, "ALT")
        deltas = _directions(desc, SETUP, frame, "ALT", family, range(n))
        beta, covariance = _projection(frame, fit, axes, deltas)
        try:
            joint = _quadratic(beta, covariance)
        except (np.linalg.LinAlgError, ValueError) as exc:
            raise AuditError(f"ALT {family}: projected covariance is not finite and positive definite") from exc
        _need(np.isfinite(deltas).all() and deltas.any(axis=1).all() and np.isfinite(joint).all(),
              f"ALT {family}: a rebuilt drift row or I_joint is not finite and nonzero")
        _close(joint, arrays["I_joint"], f"ALT {family} I_joint rebuild over all {n} rows")
        drifts[family] = deltas[REPLAY_INDEX]
    weights, costs = _weights(fit, axes), _costs(params["gamma_M"])
    null = _null(desc, frame, ("path", desc["campaign"], *SETUP, "ALT", REPLAY_INDEX), params["H"])
    scores = {family: (null + delta - fit["mean"]) @ weights for family, delta in drifts.items()}
    replay = []
    for item in plan:
        key, group, label, cid = item["key"], item["group"], item["policy"], item["calibration_id"]
        family, cell, arrays = key[5], frozen[cid], parts[tuple(key)][0]
        Y = scores[family]
        masks = np.ascontiguousarray(_masks(Y, label, cell["subset"], APPLICATION, costs), dtype=np.uint32)
        first = first_crossing(_scan(Y, masks, cell["s2"]), cell["h"])
        _need(np.array_equal(masks, arrays["mask_" + cid][REPLAY_INDEX])
              and first == int(arrays["first_" + cid][REPLAY_INDEX]),
              f"ALT {family} {group} {label}: index-0 mask words or first hit differ from the replay")
        replay.append({**item, "key": list(key), "role": "ALT", "family": family, "first_hit": first,
                       "mask_sha256": _sha(masks.tobytes())})
    return replay


def _alt(stages, models, groups, evidence):
    """Open, verify and replay staged ALT once, only from the handoff of a trusted pre-ALT seal admission."""
    _need((RTOL, ATOL) == TOLERANCE, "the reused ALT kernels must compare at rtol 5e-10 and atol 1e-11")
    try:
        token, model, cols, keys, plan, expected = _alt_handoff(stages, models, groups, evidence)
        record, parts, local = stages.admitted_alt(token)
        _same_exact(expected, record["derived"], "ALT trial metadata")
        replay = _alt_replay(stages, model, cols, keys, plan, parts)
    except AuditError:
        raise
    except (ValueError, KeyError, OSError, TypeError, IndexError, AttributeError, ArithmeticError) as exc:
        raise AuditError(f"ALT audit refused: {exc}") from exc
    stages.records[PHASES[-1]] = record
    stages.local.update(local)
    return record["derived"], parts, replay


def _boot_sums(boot, values):
    sums = np.empty(boot.shape[0], dtype=np.int64)
    for start in range(0, boot.shape[0], BOOT_ROWS):
        sums[start:start + BOOT_ROWS] = values[boot[start:start + BOOT_ROWS]].sum(axis=1)
    return sums


def _boot_bounds(sums, levels, scale):
    ordered, last, bounds = np.sort(sums), len(sums) - 1, []
    for p in levels:
        r = last * p
        k = int(r)
        bounds.append(float((int(ordered[k]) + (r - k) * int(ordered[min(k + 1, last)] - ordered[k])) / scale))
    return bounds


def _alt_intake(stages, cols, parts):
    desc, records, did = stages.desc, stages.records, stages.did
    record, keys, n = records.get(PHASES[-1]), _design_plan(desc)[PHASES[-1]], desc["sizes"]["ALT"]
    upstream = {phase: _walk(records, phase, "phase_digest") for phase in STAGES}
    rows = record.get("partitions") if isinstance(record, dict) and set(record) == RECORD else None
    _need(stages.admitted is None and stages.inputs.sealed is None and list(records) == list(PHASES) and keys
          and [key[5] for key in keys] == list(FAMILIES) and _equal_json(keys, stages.plan[PHASES[-1]])
          and all(_is_sha(value) for value in upstream.values()) and type(rows) is list
          and record["design_id"] == did and record["phase"] == PHASES[-1]
          and _equal_json(upstream, record["upstream"]) and _is_sha(record["phase_digest"])
          and all(isinstance(row, dict) and set(row) == ROW for row in rows)
          and _equal_json(keys, [row["key"] for row in rows])
          and all(type(row["n_rows"]) is int and row["n_rows"] == n > 0 and _is_sha(row["sha256"]) for row in rows),
          "the ALT diagnostics need the consumed ALT record of the approved keys chained to the sealed stages")
    members = [[_canon(row["key"]).decode(), row["sha256"]] for row in rows]
    rebuilt = _sha(_canon({"design_id": did, "phase": PHASES[-1], "upstream": record["upstream"],
                           "partitions": members, "derived": record["derived"]}))
    sid = _walk(records, "DEV", "derived", "setups", SETUP_NAME, APPLICATION, "setup_id")
    bound = _walk(records, "SETUP", "derived", "setups", SETUP_NAME, "applications", APPLICATION, "setup_id")
    _need(record["phase_digest"] == rebuilt and type(sid) is str and sid == bound,
          "the ALT phase digest or setup identity differs from its in-memory rebuild")
    effective = {(group, label): cid for group, label, cid, _ in cols}
    ids = [effective[group, label] for group in dict.fromkeys(group for group, _ in effective)
           for label in sorted(POLICIES)]
    trials = {_canon(key).decode(): {"setup_id": sid, "family": key[5], "calibration_ids": list(ids),
                                     "oracle_basis": ALT_BASIS} for key in keys}
    _same_exact({"trials": trials}, record["derived"], "ALT diagnostics trial metadata")
    hashed = {entry.get("sha256") for entry in stages.local.values()
              if isinstance(entry, dict) and entry.get("status") == "LOCAL_HASHED_ONLY"}
    cids = {cid for _, _, cid, _ in cols}
    _need(isinstance(parts, dict) and list(parts) == [tuple(key) for key in keys],
          "the ALT diagnostics parts differ from the approved ordered ALT keys")
    for key, row in zip(keys, rows):
        item = parts[tuple(key)]
        _need(type(item) is tuple and len(item) == 2 and isinstance(item[0], dict) and item[1] == row["sha256"]
              and item[1] in hashed, f"ALT {key[5]}: the in-memory partition differs from its hashed committed row")
        _need(_payload(desc, PHASES[-1], key, item[0], n, len(cids)) == cids,
              f"ALT {key[5]}: cell columns differ from the frozen effective cells")
    return keys, [row["sha256"] for row in rows], record["phase_digest"], sid


def _alt_pairs(desc, records, cols, hold_contrasts):
    status, applies, margin = _dev_status(records), desc["null_plan"] is not None, PLAN_RULE["eps"]
    total = sum(stop - start for _, start, stop in _hold_plan(desc, _null_plan_n_hold(desc, records)))
    null, digest = _walk(records, "HOLD", "derived", "null_checks"), _walk(records, "HOLD", "phase_digest")
    effective = {(group, label): cid for group, label, cid, _ in cols}
    cells = {cid: (group, cell) for group, _, cid, cell in cols}
    logical = [((group, POLICIES[0]), (group, label)) for group in CAL_GROUPS for label in POLICIES[1:]]
    logical += [((CAL_GROUPS[1], label), (CAL_GROUPS[0], label)) for label in POLICIES]
    _need(total > 0 and _is_sha(digest) and isinstance(null, dict) and set(null) == set(cells)
          and all(isinstance(null[cid], dict) and null[cid].get("status") in NULL_STATES
                  and null[cid].get("policy_id") == cell["policy_id"] and null[cid].get("n") == total
                  for cid, (_, cell) in cells.items())
          and type(hold_contrasts) is list and len(hold_contrasts) == len(logical)
          and all(isinstance(row, dict) and set(row) - {"claimability"} == HOLD_PAIR for row in hold_contrasts),
          "the ALT diagnostics need the seven verified logical HOLD pair rows of the frozen effective cells")
    prefix, pairs = ["path", desc["campaign"], *SETUP, "HOLD_NULL"], []
    for i, (row, ((cg, cp), (rg, rp))) in enumerate(zip(hold_contrasts, logical)):
        cand = effective.get((cg, cp), effective[CAL_GROUPS[0], cp])
        ref = effective.get((rg, rp), effective[CAL_GROUPS[0], rp])
        states, b, c, delta = (null[cand]["status"], null[ref]["status"]), row["fpr_b"], row["fpr_c"], row["fpr_delta"]
        expected = {"n_hold": total, "candidate_n_hold": total, "reference_n_hold": total,
                    "hold_pairing": {"path_key_prefix": prefix, "start": 0, "stop": total},
                    "candidate_prior": cg, "reference_prior": rg, "prior_status": status,
                    "in_null_plan": applies and cg == rg, "hold_phase_digest": digest,
                    "fpr_status": "DESCRIPTIVE_NOMINAL", "fpr_interval_label": "TANGO_SCORE_ASYMPTOTIC",
                    "tail": TANGO[0][1]}
        for side, cid, label in (("candidate", cand, cp), ("reference", ref, rp)):
            group, cell = cells[cid]
            expected.update({side + "_calibration_id": cid, side + "_policy_id": cell["policy_id"],
                             side + "_policy_label": label, side + "_variant": VARIANTS[group],
                             side + "_calibration_family": None, side + "_null_status": null[cid]["status"],
                             side + "_h": float(cell["h"])})
        _need(_equal_json(expected, {name: row[name] for name in expected}) and type(b) is int and type(c) is int
              and 0 <= b and 0 <= c and b + c <= total and (cand != ref or b == c == 0)
              and type(delta) is float and delta == (b - c) / total
              and ("claimability" in row) == ("NULL_FAILED" in states)
              and row.get("claimability", NOT_CLAIMABLE) == NOT_CLAIMABLE,
              f"HOLD pair {i}: identity, discordances or claimability differ from its frozen logical pair")
        readings = row["tango_intervals"]
        _need(isinstance(readings, dict) and set(readings) == {name for name, _ in TANGO},
              f"HOLD pair {i}: the three Tango readings differ")
        for name, tail in TANGO:
            entry, nominal = readings[name], name == TANGO[0][0]
            fixed = {"tail": tail, "level": 1 - 2 * tail, "method": "TANGO_SCORE_ASYMPTOTIC",
                     "coverage_claim": "NONE_FINITE", "n_hold": total, "b": b, "c": c, "delta": delta,
                     "candidate_null_status": states[0], "reference_null_status": states[1]}
            _need(isinstance(entry, dict) and set(entry) == TANGO_ENTRY | (set() if nominal else {"equivalent"})
                  and _equal_json(fixed, {key: entry[key] for key in fixed}),
                  f"HOLD pair {i} {name}: the Tango reading differs from its sealed pair evidence")
            lo, hi = entry["lo"], entry["hi"]
            _need(type(lo) is float and type(hi) is float and -1.0 <= lo <= delta <= hi <= 1.0
                  and (_equal_json([lo, hi], row["fpr_ci"]) if nominal
                       else entry["equivalent"] is bool(-margin <= lo and hi <= margin)),
                  f"HOLD pair {i} {name}: the Tango bounds or margin reading differ")
        pairs.append((row, cand, ref, (cg, cp), (rg, rp)))
    return pairs


def _alt_geometry(desc, records):
    head = _walk(records, "SETUP", "derived", "setups", SETUP_NAME, "applications", APPLICATION, "head")
    geometry, science = _walk(head, "geometry"), desc["science"]
    istar, kappa = science["parameters"]["I_star"], science["head"]["kappa_geo"]
    signs = [list(sign) for sign in itertools.product((-1, 1), repeat=4)]
    fields = ("support", "signs", "I_E", "I_P4", "f_E", "f_pop", "summary", "all_I_E_positive")
    _need(isinstance(head, dict) and set(head) == {"status", "kappa_geo", "geometry"} and isinstance(geometry, dict)
          and set(geometry) == set(fields) and _equal_json(list(SUPPORTS[FAMILIES[-1]]), geometry["support"])
          and _equal_json(signs, geometry["signs"])
          and all(type(geometry[name]) is list and len(geometry[name]) == len(signs) for name in fields[2:6])
          and all(type(x) in (int, float) and math.isfinite(x) and x >= 0 for name in fields[2:4]
                  for x in geometry[name]),
          "the HEAD rows need the declared 16-profile SETUP geometry with finite nonnegative I_E and I_P4")
    I_E, I_P4 = geometry["I_E"], geometry["I_P4"]
    f_E, f_pop = [p / e if e > 0 else None for p, e in zip(I_P4, I_E)], [p / istar for p in I_P4]
    summary = {name: dict.fromkeys(STATS) if None in values
               else {"min": min(values), "mean": math.fsum(values) / len(values), "max": max(values)}
               for name, values in (("f_E", f_E), ("f_pop", f_pop))}
    positive, low = all(e > 0 for e in I_E), summary["f_E"]["min"]
    aligned = bool(positive and low is not None and low >= kappa)
    _need(_equal_json([f_E, f_pop, summary, positive], [geometry[name] for name in fields[4:]])
          and type(head["kappa_geo"]) is float and head["kappa_geo"] == kappa
          and head["status"] == (ALIGNED if aligned else INCONCLUSIVE),
          "the declared HEAD fractions, kappa_geo or geometry status differ from their frozen rebuild")
    return {"summary": summary, "positive": positive, "low": low, "aligned": aligned, "profiles": len(signs)}


def _alt_head(desc, geometry, info, prefix, totals, n):
    horizon, head, (sa, sc) = desc["science"]["parameters"]["H"], desc["science"]["head"], totals
    ni, bounds = 10 * info - 11 * prefix, {}
    for name, tail in HEAD_TAILS:
        (u,), (upper,) = _boot_bounds(prefix, [1 - tail], n), _boot_bounds(ni, [1 - tail], 10 * n)
        _need(1 <= u <= horizon, f"HEAD {name}: U_PREFIX leaves [1, H]")
        detectable = bool(u <= head["kappa_det"] * horizon)
        control = {"geometry_status": ALIGNED if geometry["aligned"] else INCONCLUSIVE,
                   "prefix_status": "PREFIX_DETECTABLE" if detectable else "PREFIX_DETECTABILITY_NOT_ESTABLISHED",
                   "valid": geometry["aligned"] and detectable, "kappa_det": head["kappa_det"],
                   "kappa_geo": head["kappa_geo"], "H": horizon, "all_I_E_positive": geometry["positive"],
                   "f_E_min": geometry["low"]}
        bounds[name] = {"tail": float(tail), "d_ni_upper": upper, "u_prefix": u, "control": control}
    return {"rmst_info": sa / n, "rmst_prefix": sc / n, "d_ni": (10 * sa - 11 * sc) / (10 * n), "n_alt": n,
            "B": desc["science"]["bootstrap"]["B"], "method": "BOOTSTRAP_PERCENTILE_APPROX", "bounds": bounds,
            "geometry_summary": copy.deepcopy(geometry["summary"]), "all_I_E_positive": geometry["positive"],
            "n_profiles": geometry["profiles"]}


def _alt_diagnostics(stages, groups, parts, hold_contrasts):
    _need((RTOL, ATOL) == TOLERANCE, "the ALT diagnostics must compare at rtol 5e-10 and atol 1e-11")
    try:
        _need(isinstance(stages, _Stages) and isinstance(stages.records, dict) and isinstance(stages.local, dict),
              "the ALT diagnostics need the stages of one consumed ALT intake")
        desc, records, did = stages.desc, stages.records, stages.did
        _admitted(desc)
        cols = _frozen_cells(records, groups)
        keys, shas, digest, sid = _alt_intake(stages, cols, parts)
        pairs, geometry = _alt_pairs(desc, records, cols, hold_contrasts), _alt_geometry(desc, records)
        n, B, horizon = desc["sizes"]["ALT"], desc["science"]["bootstrap"]["B"], desc["science"]["parameters"]["H"]
        status = "PILOT_ONLY" if desc["mode"] == "pilot" else "DESCRIPTIVE_NOMINAL"
        trials, contrasts = [], []
        for key, sha in zip(keys, shas):
            family, arrays = key[5], parts[tuple(key)][0]
            durations, totals, detected = {}, {}, {}
            for group, label, cid, cell in cols:
                first = arrays["first_" + cid]
                hits = first > 0
                k = int(np.count_nonzero(hits))
                durations[cid] = np.where(hits, first, horizon).astype(np.int64)
                totals[cid] = int(durations[cid].sum())
                detected[cid] = (k, float(np.median(first[hits])) if k else None)
                trials.append({"design_id": did, "setup_id": sid, "application": APPLICATION, "family": family,
                               "alt_phase_digest": digest, "partition_key": list(key), "partition_sha256": sha,
                               "prior": group, "policy_label": label, "policy_id": cell["policy_id"],
                               "calibration_id": cid, "horizon": horizon, "n": n, "k": k, "n_censored": n - k,
                               "alarm_rate": k / n, "rmst_h": totals[cid] / n,
                               "median_detected_h": detected[cid][1]})
            boot_key = ("boot", desc["campaign"], *SETUP, APPLICATION, family)
            rng = np.random.default_rng(np.random.SeedSequence(_seed_words(desc["seed"], boot_key)))
            boot = rng.integers(0, n, size=(B, n), dtype=np.int64)
            _need(boot.dtype == np.int64 and boot.shape == (B, n) and boot.flags["C_CONTIGUOUS"]
                  and 0 <= int(boot.min()) and int(boot.max()) < n,
                  f"ALT {family}: the bootstrap is not one C-order int64 (B, n_alt) matrix of in-range indices")
            sums = {cid: _boot_sums(boot, values) for cid, values in durations.items()}
            base = {"design_id": did, "setup_id": sid, "application": APPLICATION, "alt_phase_digest": digest,
                    "bootstrap_sha256": _sha(boot.tobytes())}
            del boot, rng, durations
            for pair, cand, ref, (cg, cp), (rg, rp) in pairs:
                sa, sr = totals[cand], totals[ref]
                row = {"family": family, "status": status, "deff": 1, "coverage_claim": "NONE_FINITE",
                       "rmst_interval_label": "BOOTSTRAP_PERCENTILE_APPROX", "n_alt": n, "B": B,
                       "rmst_candidate": sa / n, "rmst_reference": sr / n, "rmst_difference": (sa - sr) / n,
                       "rmst_ci": _boot_bounds(sums[cand] - sums[ref], CI_TAILS, n),
                       "rmst_ratio_candidate_over_reference": sa / sr, **copy.deepcopy(pair)}
                for side, cid in (("candidate", cand), ("reference", ref)):
                    k, median = detected[cid]
                    row.update({side + "_detected_fraction": k / n, side + "_censored_fraction": (n - k) / n,
                                side + "_median_given_detection": median})
                if family == FAMILIES[-1] and cg == rg and (cp, rp) == POLICIES[:2]:
                    row["head"] = _alt_head(desc, geometry, sums[cand], sums[ref], (sa, sr), n)
                    if "claimability" in pair:
                        row["head"]["claimability"] = pair["claimability"]
                contrasts.append({**row, **base, "bootstrap_key": list(boot_key)})
    except AuditError:
        raise
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, ArithmeticError) as exc:
        raise AuditError(f"ALT diagnostics refused: {exc}") from exc
    return trials, contrasts


def _alt_model(records, models, label):
    setup = _walk(records, "SETUP", "derived", "setups", SETUP_NAME)
    model = models.get(SETUP) if isinstance(models, dict) and list(models) == [SETUP] else None
    _need(type(model) is tuple and len(model) == 2
          and all(isinstance(part, dict) and set(part) == {"V", "lam", "mean"} for part in model)
          and [_array_sha(part["V"], part["lam"], part["mean"]) for part in model]
          == [_walk(setup, "basis_sha"), _walk(setup, "fit_hash")],
          f"the {label} need the SETUP frame and fit whose SHA-256 the verified SETUP record binds")
    return model


def _alt_selection(stages, models, groups, parts):
    try:
        _need(isinstance(stages, _Stages) and isinstance(stages.records, dict) and isinstance(stages.local, dict),
              "the ALT selection rows need the stages of one consumed ALT intake")
        desc, records, did = stages.desc, stages.records, stages.did
        cols = _frozen_cells(records, groups)
        keys, shas, digest, sid = _alt_intake(stages, cols, parts)
        (frame, fit), status = _alt_model(records, models, "ALT selection rows"), _dev_status(records)
        params, n = desc["science"]["parameters"], desc["sizes"]["ALT"]
        horizon, k, mix, rows = params["H"], params["K"], _costs(504)["MIX"], []
        area, steps = n * horizon, n * (horizon - 1)
        digests = {phase: _walk(records, phase, "phase_digest") for phase in ("SETUP", "DEV", "CAL")}
        for key, sha in zip(keys, shas):
            family, arrays = key[5], parts[tuple(key)][0]
            deltas = _directions(desc, SETUP, frame, "ALT", family, range(n))
            q = np.square(_projection(frame, fit, _cols(APPLICATION), deltas)[0]) / 2
            _need(q.shape == (n, k) and bool(np.isfinite(q).all()),
                  f"ALT {family}: the rebuilt surrogate q is not a finite (n_alt, K) array")
            target = np.array([_mask_word(_top(row, mix, "INFO")) for row in q], dtype=np.uint32)[:, None]
            base = {"design_id": did, "setup_id": sid, "application": APPLICATION, "phase": "ALT", "family": family,
                    "prior_status": status, "setup_phase_digest": digests["SETUP"], "dev_phase_digest": digests["DEV"],
                    "cal_phase_digest": digests["CAL"], "phase_digest": digest,
                    "partition_inventory_sha256": _sha(_canon([[list(key), sha]])), "jaccard_status": "COMPUTED"}
            for group, label, cid, cell in cols:
                mask = arrays["mask_" + cid]
                axes = [int(np.count_nonzero(mask & np.uint32(1 << j))) for j in range(k)]
                dims = np.bincount(np.bitwise_count(mask).ravel(), minlength=k + 1).tolist()
                switches = int(np.count_nonzero(mask[:, 1:] != mask[:, :-1]))
                codes = np.bitwise_count(mask & target).astype(np.int64) * (k + 1) + np.bitwise_count(mask | target)
                grid = np.bincount(codes.ravel(), minlength=(k + 1) ** 2)
                bins = [[*divmod(code, k + 1), int(grid[code])] for code in np.flatnonzero(grid).tolist()]
                total = sum((Fraction(i * c, u) for i, u, c in bins), Fraction(0))
                rows.append({**base, "policy_label": label, "policy_id": cell["policy_id"], "calibration_id": cid,
                             "prior": group, "s2": cell["s2"], "n": n, "H": horizon, "K": k, "h": float(cell["h"]),
                             "pc_axes": list(range(2, k + 2)), "axis_counts": axes,
                             "axis_frequencies": [a / area for a in axes], "d_counts": dims,
                             "mean_dimension": sum(d * size for d, size in enumerate(dims)) / area,
                             "axis_denominator": area, "switch_count": switches, "switch_denominator": steps,
                             "switch_rate": switches / steps if horizon > 1 else None, "jaccard_counts": bins,
                             "jaccard_sum": float(total), "jaccard_denominator": area,
                             "jaccard_mean": float(total / area)})
    except AuditError:
        raise
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, ArithmeticError) as exc:
        raise AuditError(f"ALT selection refused: {exc}") from exc
    return rows


def _alt_information(stages, models, groups, parts):
    _need((RTOL, ATOL) == TOLERANCE, "the ALT information rows must compare at rtol 5e-10 and atol 1e-11")
    try:
        _need(isinstance(stages, _Stages) and isinstance(stages.records, dict) and isinstance(stages.local, dict),
              "the ALT information rows need the stages of one consumed ALT intake")
        desc, records, did = stages.desc, stages.records, stages.did
        _admitted(desc)
        cols = _frozen_cells(records, groups)
        keys, shas, _, sid = _alt_intake(stages, cols, parts)
        frame, fit = _alt_model(records, models, "ALT information rows")
        params, n, axes, rows = desc["science"]["parameters"], desc["sizes"]["ALT"], _cols(APPLICATION), []
        gamma, horizon = float(params["gamma_M"]), params["H"]
        costs = _costs(gamma)["MIX"]
        for key, sha in zip(keys, shas):
            family, arrays = key[5], parts[tuple(key)][0]
            deltas = _directions(desc, SETUP, frame, "ALT", family, range(n))
            beta, covariance = _projection(frame, fit, axes, deltas)
            _close(_quadratic(beta, covariance), arrays["I_joint"], f"ALT {family} I_joint rebuild over all {n} rows")
            for group, label, cid, cell in cols:
                info = _mask_information(arrays["mask_" + cid], beta, covariance, costs)
                _need(all(math.isfinite(value) and value >= 0 for value in info.values()),
                      f"ALT {family} {group} {label}: per-mask information means are not finite and nonnegative")
                rows.append({"design_id": did, "setup_id": sid, "application": APPLICATION, "policy": label,
                             "policy_id": cell["policy_id"], "calibration_id": cid, "family": family,
                             "info_basis": ALT_BASIS, "metric_basis": "ANALYTIC_PROXY", "gamma_M": gamma,
                             "horizon": horizon, "n_alt": n, "alt_payload_sha256": sha, **info})
        rows.sort(key=lambda row: (row["setup_id"], row["application"], row["family"], row["calibration_id"]))
    except AuditError:
        raise
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, ArithmeticError,
            np.linalg.LinAlgError) as exc:
        raise AuditError(f"ALT information refused: {exc}") from exc
    return rows


def _completed(stages):
    records = stages.records if isinstance(stages, _Stages) else None
    _need(isinstance(records, dict) and list(records) == list(PHASES) and stages.admitted is None
          and stages.inputs.sealed is None and isinstance(stages.local, dict)
          and all(f"staging/phases/{phase}.json" in stages.inputs.sha for phase in PHASES),
          "publication opens only after the verified ALT intake of one trusted pre-ALT seal admission")
    did, local, count = stages.did, {}, 0
    _need(_is_sha(did) and did == _sha(_canon(stages.desc)), "the completed handoff design identity differs")
    for index, phase in enumerate(PHASES):
        record = records[phase]
        upstream = {prior: _walk(records, prior, "phase_digest") for prior in PHASES[:index]}
        rows = record.get("partitions") if isinstance(record, dict) and set(record) == RECORD else None
        _need(type(rows) is list
              and all(isinstance(row, dict) and set(row) == ROW and _is_sha(row["sha256"]) for row in rows)
              and record["design_id"] == did and record["phase"] == phase
              and all(_is_sha(digest) for digest in upstream.values())
              and _equal_json(upstream, record["upstream"]),
              f"{phase}: the completed record leaves the verified lineage of the staged design")
        members = [[_canon(row["key"]).decode(), row["sha256"]] for row in rows]
        digest = _sha(_canon({"design_id": did, "phase": phase, "upstream": upstream, "partitions": members,
                              "derived": record["derived"]}))
        _need(record["phase_digest"] == digest, f"{phase}: the completed phase digest differs from its rebuild")
        for row in rows:
            fingerprint = _sha(_canon({"design_id": did, "key": row["key"], "upstream": upstream}))
            local[f"partitions/{fingerprint}.npz"] = {"status": "LOCAL_HASHED_ONLY", "sha256": row["sha256"]}
        count += len(rows)
    _need(len(local) == count and _equal_json(local, stages.local),
          "the LOCAL_HASHED_ONLY ledger differs from the partitions of the completed records")
    return local


def _authority(stages, authority, root):
    ref = authority.get("go_reference") if isinstance(authority, dict) else None
    path = ref.get("path") if isinstance(ref, dict) else None
    posix = PurePosixPath(path) if type(path) is str and "\x00" not in path else None
    _need(isinstance(authority, dict) and set(authority) == AUTHORITY
          and authority["stage"] == stages.desc["mode"] and authority["design_id"] == stages.did,
          "the publication authority differs from the staged stage or the full design ID")
    _need(isinstance(ref, dict) and set(ref) == {"path", "sha256"} and _is_sha(ref["sha256"])
          and posix is not None and bool(posix.parts) and not posix.is_absolute()
          and ".." not in posix.parts and str(posix) == path,
          "the GO reference needs a canonical relative POSIX path and a lowercase SHA-256")
    data = stages.inputs.read("authority", _plain(root), path)
    _need(_sha(data) == ref["sha256"] and stages.did.encode() in data,
          "the GO file under the authority root differs from its SHA-256 or does not cite the full design ID")
    return {"stage": stages.desc["mode"], "design_id": stages.did,
            "go_reference": {"path": path, "sha256": ref["sha256"]}}


def _realization(stages, shas):
    desc, records = stages.desc, stages.records
    n_hold = _null_plan_n_hold(desc, records)
    dev_ids = _walk(records, "DEV", "derived", "dev_ids")
    dev_id = _walk(records, "DEV", "derived", "setups", SETUP_NAME, APPLICATION, "dev_id")
    thresholds = _walk(records, "CAL", "derived", "thresholds")
    _need(type(dev_id) is str and re.fullmatch("[0-9a-f]{16}", dev_id) is not None
          and _equal_json({_canon([*SETUP, APPLICATION]).decode(): dev_id}, dev_ids)
          and isinstance(thresholds, dict) and bool(thresholds),
          "the realization needs the verified DEV ids and the CAL threshold table")
    digests = {phase: records[phase]["phase_digest"] for phase in PHASES}
    if n_hold is None:
        digests["NULL_PLAN"], plan_id = "NOT_APPLICABLE", None
    else:
        plan_id = records["NULL_PLAN"]["derived"]["plan_id"]
    real = {"design_id": stages.did, "phase_digests": digests, "dev_ids": dev_ids,
            "thresholds_sha": _sha(_canon(thresholds)), "plan_id": plan_id, "n_hold": n_hold,
            "payloads": dict(shas)}
    return _sha(_canon(real)), real


def _publication(stages, publication, authority_root):
    try:
        local, inputs = _completed(stages), stages.inputs
        did, desc, root = stages.did, stages.desc, _plain(publication)
        _need(root.is_dir() and sorted(item.name for item in root.iterdir()) == sorted((*CSV_NAMES, *EXCLUDED)),
              "the publication inventory is not the eight CSVs plus manifest.json, summary.md and telemetry.json")
        pub = {name: inputs.read("publication", root, name) for name in CSV_NAMES}
        shas = {name: _sha(data) for name, data in pub.items()}
        manifest_data = inputs.read("publication", root, "manifest.json")
        manifest = _record(manifest_data, "manifest.json")
        _need(isinstance(manifest, dict) and set(manifest) == MANIFEST,
              "manifest.json fields differ from the producer manifest")
        authority = _authority(stages, manifest["authority"], authority_root)
        rid, real = _realization(stages, shas)
        payloads = {**local, **{name: {"status": "PUBLISHED", "sha256": sha} for name, sha in shas.items()}}
        expected = {"status": "COMPLETE", "design_id": did, "design_descriptor": desc, "realization_id": rid,
                    "realization_descriptor": real, "authority": authority, "payloads": payloads}
        _need(manifest_data == _canon(expected) + b"\n",
              "manifest.json differs from the canonical COMPLETE manifest of the exact CSV bytes and staged ledger")
        summary = (f"# pca_info_online publication\n\ndesign_id: {did}\nstage: {authority['stage']}\n"
                   f"payloads: {', '.join(sorted(shas))}\n").encode()
        _need(inputs.read("publication", root, "summary.md") == summary,
              "summary.md differs from the producer summary")
        telemetry = _record(inputs.read("publication", root, "telemetry.json"), "telemetry.json")
        _need(isinstance(telemetry, dict), "telemetry.json is not one canonical JSON object")
        final_data = stages.read("phases/FINAL.json")
        final = _record(final_data, "phases/FINAL.json")
        _need(final_data == _canon({"status": "PUBLISHED", "design_id": did, "realization_id": rid,
                                    "manifest_sha256": _sha(manifest_data)}) + b"\n",
              "phases/FINAL.json does not bind the exact manifest bytes and realization of the staged design")
        status = {"status": "PUBLISHED", "design_id": did, "last_complete_phase": PHASES[-1],
                  "missing_partitions": []}
        _need(stages.read("status.json") == _canon(status) + b"\n",
              "the staging status is not the PUBLISHED status of the completed design")
    except AuditError:
        raise
    except (ValueError, KeyError, OSError, TypeError, IndexError, AttributeError, ArithmeticError) as exc:
        raise AuditError(f"publication refused: {exc}") from exc
    return pub, shas, final


CSV_INTEGER = re.compile("0|-?[1-9][0-9]*")
CSV_REAL = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][-+]?[0-9]+)?")
CSV_PRIVATE = ("design_id", "setup_id", "application", "alt_phase_digest", "bootstrap_key", "bootstrap_sha256")


def _kinds(ints="", reals="", encoded="", flags=""):
    return {**dict.fromkeys(ints.split(), int), **dict.fromkeys(reals.split(), float),
            **dict.fromkeys(encoded.split(), list), **dict.fromkeys(flags.split(), bool)}


CSV_TABLES = {
    "aggregates.csv": (
        "NaN", "design_id setup_id application n_cells spearman_rho spearman_joint_rho status "
               "selections_sha256 trials_sha256 record_kind hypothesis family alt_phase_digest bootstrap_key "
               "inference_json",
        _kinds("n_cells", "spearman_rho spearman_joint_rho", "bootstrap_key inference_json")),
    "calibration.csv": (
        "NaN", "design_id calibration_id setup_id policy_id family qualification rule n_cal maxima_sha256 "
               "h r alarms",
        _kinds("n_cal r alarms", "h")),
    "dev_summary.csv": (
        "", "design_id setup_id application dev_id prior_status candidate_kind d multiplier policy_label "
            "policy_rule_id policy_id dev_calibration_id calibration_id family J RMST h_dev r_dev cal_alarms "
            "n_dev_null n_dev_alt s2_common s2_candidate s2_dev selected dev_null_key dev_null_sha256 "
            "dev_alt_key dev_alt_sha256 setup_phase_digest dev_phase_digest cal_phase_digest",
        _kinds("d multiplier r_dev cal_alarms n_dev_null n_dev_alt",
               "J RMST h_dev s2_common s2_candidate s2_dev", flags="selected")),
    "issues.csv": ("NaN", "design_id phase setup_id policy_id calibration_id family status qualification", {}),
    "null_plan_summary.csv": (
        "", "design_id setup_id application record_kind prior prior_status policy_label policy_id "
            "calibration_id peer_policy_label peer_policy_id peer_calibration_id plan_id n_plan m alpha "
            "eps eps_v eta beta k b c D_plus delta_abs_plus F_plus n_eq n_eq_status n_v n_v_status n_req "
            "n_req_status n_hold n_min n_cap at_cap status raw_plan_status z_a z_eq z_b z_v null_plan_key "
            "null_plan_sha256 setup_phase_digest dev_phase_digest cal_phase_digest null_plan_phase_digest",
        _kinds("n_plan m k b c n_eq n_v n_req n_hold n_min n_cap",
               "alpha eps eps_v eta beta D_plus delta_abs_plus F_plus z_a z_eq z_b z_v", flags="at_cap")),
    "selection_dynamics.csv": (
        "", "design_id setup_id application phase family policy_label policy_id calibration_id prior "
            "prior_status s2 h setup_phase_digest dev_phase_digest cal_phase_digest phase_digest "
            "partition_inventory_sha256 n H K axis_denominator pc_axes axis_counts axis_frequencies d_counts "
            "mean_dimension switch_count switch_denominator switch_rate jaccard_status jaccard_counts "
            "jaccard_sum jaccard_denominator jaccard_mean",
        _kinds("n H K axis_denominator switch_count switch_denominator jaccard_denominator",
               "s2 h mean_dimension switch_rate jaccard_sum jaccard_mean",
               "pc_axes axis_counts axis_frequencies d_counts jaccard_counts")),
    "selections.csv": (
        "NaN", "design_id setup_id application policy policy_id calibration_id family info_basis metric_basis "
               "gamma_M horizon n_alt alt_payload_sha256 d_mean I_mean M_mean V_bar I_joint_mean V_joint_bar",
        _kinds("horizon n_alt", "gamma_M d_mean I_mean M_mean V_bar I_joint_mean V_joint_bar")),
    "trials_summary.csv": (
        "NaN", "design_id role setup_id application family policy_id calibration_id qualification "
               "partition_key partition_sha256 horizon n k n_censored alarm_rate rmst_h median_detected_h "
               "null_lo null_hi null_status",
        _kinds("horizon n k n_censored", "alarm_rate rmst_h median_detected_h null_lo null_hi")),
}


def _csv_rows(data, name):
    missing, header, kinds = CSV_TABLES[name]
    header = header.split()
    try:
        frame = pd.read_csv(io.BytesIO(data), dtype=str, keep_default_na=False, float_precision="round_trip",
                            index_col=False)
        rendered = io.StringIO()
        frame.to_csv(rendered, float_format="%.17g", na_rep="NaN", lineterminator="\n", index=False)
        cells = frame.to_dict("records")
    except ValueError as exc:
        raise AuditError(f"{name}: unreadable FAIR CSV") from exc
    _need(list(frame.columns) == header and rendered.getvalue().encode() == data,
          f"{name}: the header, field order or bytes differ from the FAIR CSV rendering of the producer schema")
    rows = []
    for index, cell in enumerate(cells):
        row = {}
        for column in header:
            text, kind, label = cell[column], kinds.get(column, str), f"{name} row {index} {column}"
            _need(type(text) is str, f"{label}: missing CSV field")
            if text == missing:
                row[column] = None
            elif kind is int:
                _need(CSV_INTEGER.fullmatch(text) is not None, f"{label}: malformed integer {text!r}")
                row[column] = int(text)
            elif kind is float:
                _need(CSV_REAL.fullmatch(text) is not None and math.isfinite(float(text)),
                      f"{label}: malformed or non-finite real {text!r}")
                row[column] = float(text)
            elif kind is bool:
                _need(text in ("True", "False"), f"{label}: malformed flag {text!r}")
                row[column] = text == "True"
            else:
                row[column] = _record(text.encode() + b"\n", label) if kind is list else text
        rows.append(row)
    return rows


def _verify_table(pub, name, expected, exact):
    actual = _csv_rows(pub[name], name)
    _need(len(actual) == len(expected),
          f"{name}: {len(actual)} rows instead of the {len(expected)} independent rows")
    for index, (want, got) in enumerate(zip(expected, actual)):
        label = f"{name} row {index}"
        _same(want, got, label)
        _need(_same_types(want, got) and (not exact or _equal_json(want, got)),
              f"{label}: scalar types or exact values differ from the independent row")


def _dev_summary(desc, records, did, digests, thresholds):
    dev, science = _walk(records, "DEV", "derived", "setups", SETUP_NAME, APPLICATION), desc["science"]["dev"]
    choices, common, sid, sizes = dev["choices"], dev["s2_common"], dev["setup_id"], desc["sizes"]
    grid, campaign = sorted(science["s2_grid"]), desc["campaign"]
    baselines = _walk(records, "SETUP", "derived", "setups", SETUP_NAME, "applications", APPLICATION, "baselines")
    rule = {"kind": "S2_DEV", "common": desc["science"]["parameters"]["s2_rule"], "s2_grid": grid,
            "criterion": science["criterion"], "ties": science["ties"]}
    frozen = {m: {label: _dev_policy(desc, label, baselines, m * common, None if m == 1 else rule)
                  for label in POLICIES} for m in grid}
    policies = [dev["policies"][variant] for variant in ("PRIMARY", "S2_DEV")]
    _need(_equal_json([frozen[1], frozen[dev["multiplier"]]], policies),
          "the rebuilt DEV prior-grid policies differ from the verified PRIMARY and S2_DEV rows")
    shas = {_canon(row["key"]).decode(): row["sha256"] for row in records["DEV"]["partitions"]}
    null_key = _canon(["DEV_NULL", campaign, *SETUP]).decode()
    joined = {row["policy_id"]: cid for cid, row in thresholds.items()}
    candidates = [("DEPTH", c["d"], None, "FIXED_DEV_PREFIX", c, c, c["d"] == choices["d_dev"],
                   _dev_policy(desc, "FIXED_DEV_PREFIX", baselines, common, depth=c["d"]))
                  for c in choices["d_candidates"]]
    candidates += [("S2_MULTIPLIER", None, m, label, c, c["policies"][label], c["s2"] == choices["s2_dev"],
                    frozen[m][label]) for m, c in zip(grid, choices["s2_candidates"]) for label in POLICIES]
    lineage = {f"{phase.lower()}_phase_digest": digests[phase] for phase in PHASES[:3]}
    rows, provisional = [], []
    for kind, depth, m, label, c, scored, chosen, policy in candidates:
        pid = policy["policy_id"]
        provisional.append(_id({"setup_id": sid, "dev_null_sha": shas[null_key], "policy_id": pid, "rule": "GE",
                                "n": sizes["DEV_NULL"], "h": scored["h"], "r": scored["r"],
                                "alarms": scored["alarms"]}))
        head = {"design_id": did, "setup_id": sid, "application": APPLICATION, "dev_id": dev["dev_id"],
                "prior_status": dev["s2_status"], "candidate_kind": kind, "d": depth, "multiplier": m,
                "policy_label": label, "policy_rule_id": policy["policy_rule_id"], "policy_id": pid,
                "dev_calibration_id": provisional[-1],
                "calibration_id": joined.get(pid) if kind == "S2_MULTIPLIER" else None,
                "J": c["J"], "h_dev": scored["h"], "r_dev": scored["r"], "cal_alarms": scored["alarms"],
                "n_dev_null": sizes["DEV_NULL"], "n_dev_alt": sizes["DEV_ALT"], "s2_common": common,
                "s2_candidate": c["s2"], "s2_dev": choices["s2_dev"], "selected": chosen, "dev_null_key": null_key,
                "dev_null_sha256": shas[null_key], **lineage}
        for family in FAMILIES:
            key = _canon(["DEV_ALT", campaign, *SETUP, family]).decode()
            rows.append({**head, "family": family, "RMST": scored["rmst_by_family"][family], "dev_alt_key": key,
                         "dev_alt_sha256": shas[key]})
    _need(sorted(provisional) == dev["dev_calibration_ids"]
          and {row["calibration_id"] for row in rows} - {None} == set(thresholds),
          "the rebuilt DEV calibration IDs or CAL joins differ from the verified DEV and CAL records")
    return rows


def _null_plan_summary(stages, cols, status, digests, sid):
    desc, records, content = stages.desc, stages.records, stages.null_plan_content
    rule, projection, rows = desc["null_plan"], records["NULL_PLAN"]["derived"], records["NULL_PLAN"]["partitions"]
    base = {**dict.fromkeys(CSV_TABLES["null_plan_summary.csv"][1].split()), "design_id": stages.did,
            "setup_id": sid, "application": APPLICATION,
            **{f"{phase.lower()}_phase_digest": digests[phase] for phase in PHASES[:4]}}
    if rule is None:
        _need(content is None and not rows and _equal_json(NOT_APPLICABLE, projection),
              "an inapplicable NULL_PLAN retains no sized content or partition and projects only NOT_APPLICABLE")
        return [{**base, "record_kind": "NOT_APPLICABLE", "status": "NOT_APPLICABLE"}]
    _need(isinstance(content, dict) and content.get("cal_digest") == digests["CAL"]
          and _equal_json(projection, {"status": content.get("status"), "n_hold": content.get("n_hold"),
                                       "plan_id": _sha(_canon(content))})
          and _equal_json([[group, label, cid] for group, label, cid, _ in cols], content.get("calibration_ids"))
          and len(rows) == 1 and _equal_json(["NULL_PLAN", *SETUP], rows[0]["key"])
          and rows[0]["n_rows"] == rule["n_plan"] == _walk(content, "counts", "n"),
          "the retained NULL_PLAN content is not the sized plan bound to the verified plan_id, CAL and partition")
    counts, details = content["counts"], content["details"]
    shared = {**base, "prior_status": status, "plan_id": projection["plan_id"], "n_plan": rule["n_plan"],
              "alpha": desc["science"]["parameters"]["alpha"], "n_req": details["n_req"],
              "n_req_status": "INFINITE" if details["n_req"] is None else "FINITE",
              **{field: rule[field] for field in ("m", "eps", "eps_v", "eta", "beta", "n_min", "n_cap")},
              **{field: content[field] for field in ("n_hold", "at_cap", "status", "raw_plan_status")},
              **{field: details[field] for field in ("z_a", "z_eq", "z_b", "z_v")},
              "null_plan_key": _canon(rows[0]["key"]).decode(), "null_plan_sha256": rows[0]["sha256"]}
    out = []
    for group in dict.fromkeys(group for group, _, _, _ in cols):
        cells = [(label, cid, cell) for prior, label, cid, cell in cols if prior == group]
        _, info, lead = cells[0]
        for label, cid, cell in cells:
            sized = details["policies"][cid]
            out.append({**shared, "record_kind": "POLICY", "prior": group, "policy_label": label,
                        "policy_id": cell["policy_id"], "calibration_id": cid, "k": counts["alarms"][cid],
                        "F_plus": sized["F_plus"], "n_v": sized["n_v"],
                        "n_v_status": "INFINITE" if sized["n_v"] is None else "FINITE"})
        for label, cid, cell in cells[1:]:
            pair, sized = counts["pairs"][f"{info}|{cid}"], details["pairs"][f"{info}|{cid}"]
            out.append({**shared, "record_kind": "PAIR", "prior": group, "policy_label": POLICIES[0],
                        "policy_id": lead["policy_id"], "calibration_id": info, "peer_policy_label": label,
                        "peer_policy_id": cell["policy_id"], "peer_calibration_id": cid, "b": pair["b"],
                        "c": pair["c"], "D_plus": sized["D_plus"], "delta_abs_plus": sized["delta_abs_plus"],
                        "n_eq": sized["n_eq"], "n_eq_status": "INFINITE" if sized["n_eq"] is None else "FINITE"})
    return out


def _verify_csvs(stages, pub, shas, pre, models, groups, parts):
    _need((RTOL, ATOL) == TOLERANCE, "the publication CSVs must compare at rtol 5e-10 and atol 1e-11")
    try:
        _completed(stages)
        desc, records, did = stages.desc, stages.records, stages.did
        run, cols, status = _admitted(desc), _frozen_cells(records, groups), _dev_status(records)
        _need(isinstance(pub, dict) and isinstance(shas, dict) and sorted(pub) == sorted(shas) == sorted(CSV_NAMES)
              and all(type(pub[name]) is bytes and shas[name] == _sha(pub[name]) for name in CSV_NAMES)
              and isinstance(pre, dict) and isinstance(pre.get("hold"), dict),
              "the CSV audit needs the eight published bytes, their SHA-256 and one pre-ALT evidence mapping")
        horizon, k = desc["science"]["parameters"]["H"], desc["science"]["parameters"]["K"]
        digests = {phase: records[phase]["phase_digest"] for phase in PHASES}
        dev = _walk(records, "DEV", "derived", "setups", SETUP_NAME, APPLICATION)
        thresholds = _walk(records, "CAL", "derived", "thresholds")
        projection = _walk(records, "NULL_PLAN", "derived")
        null, checks, sid = _walk(records, "HOLD", "derived", "null_checks"), pre["hold"], dev["setup_id"]
        _need(pre.get("design_id") == did and records["CAL"]["derived"].get("rule") == CAL_RULE
              and _equal_json([dev, thresholds, projection, {phase: digests[phase] for phase in STAGES}],
                              [pre.get(key) for key in ("dev", "calibration", "null_plan", "phase_digests")]),
              "the pre-ALT evidence is not bound to the verified DEV, CAL, NULL_PLAN and phase records")
        _same(null, checks, "pre-ALT HOLD null checks")
        _need(_same_types(null, checks), "pre-ALT HOLD null checks: JSON number types differ from the HOLD record")
        held = {_canon(row["key"]): row["sha256"] for row in records["HOLD"]["partitions"]}
        planned = _hold_plan(desc, _null_plan_n_hold(desc, records))
        inventory = [[list(key), held[_canon(list(key))]] for key, _, _ in planned]
        total = sum(stop - start for _, start, stop in planned)
        area, steps, bound = total * horizon, total * (horizon - 1), _sha(_canon(inventory))
        _need(total > 0 and len(inventory) == len(held) and (run["allocated"] or len(inventory) == 1),
              "the HOLD inventory is not the realized block plan of the verified HOLD record")
        fields = {"setup_id", "policy_id", "n_cal", "maxima_sha256", "h", "r", "alarms"}
        _need(all(isinstance(row, dict) and set(row) == fields for row in thresholds.values()),
              "a CAL threshold row is not one family-free GE row of the verified record")
        _verify_table(pub, "calibration.csv", [{**row, "design_id": did, "calibration_id": cid, "family": None,
                                                "qualification": None, "rule": CAL_RULE}
                                               for cid, row in sorted(thresholds.items())], True)
        issues = [{"design_id": did, "phase": "HOLD", "setup_id": check["setup_id"],
                   "policy_id": check["policy_id"], "calibration_id": cid, "family": None,
                   "status": check["status"], "qualification": None}
                  for cid, check in sorted(checks.items()) if check["status"] in NULL_STATES[1:]]
        if projection["status"] == CAPPED:
            issues.append({"design_id": did, "phase": "NULL_PLAN", "status": CAPPED,
                           **dict.fromkeys(("setup_id", "policy_id", "calibration_id", "family", "qualification"))})
        _verify_table(pub, "issues.csv", issues, True)
        information = _alt_information(stages, models, groups, parts)
        _verify_table(pub, "selections.csv", information, False)
        alt_trials, contrasts = _alt_diagnostics(stages, groups, parts, pre.get("hold_contrasts"))
        copied = ("setup_id", "application", "family", "policy_id", "calibration_id", "partition_sha256", "horizon",
                  "n", "k", "n_censored", "alarm_rate", "rmst_h", "median_detected_h")
        trials = [{"design_id": did, "role": "ALT", "qualification": None, "null_lo": None, "null_hi": None,
                   "null_status": None, "partition_key": _canon(row["partition_key"]).decode(),
                   **{field: row[field] for field in copied}} for row in alt_trials]
        hold_key = _canon([key for key, _ in inventory] if run["allocated"] else inventory[0][0]).decode()
        for _, _, cid, _ in cols:
            check = checks[cid]
            trials.append({"design_id": did, "role": "HOLD_NULL", "setup_id": check["setup_id"],
                           "application": APPLICATION, "family": None, "policy_id": thresholds[cid]["policy_id"],
                           "calibration_id": cid, "qualification": None, "partition_key": hold_key,
                           "partition_sha256": bound if run["allocated"] else inventory[0][1], "horizon": horizon,
                           "n": check["n"], "k": check["k"], "n_censored": check["n"] - check["k"],
                           "alarm_rate": check["k"] / check["n"], "rmst_h": None, "median_detected_h": None,
                           "null_lo": check["lo"], "null_hi": check["hi"], "null_status": check["status"]})
        trials.sort(key=lambda row: (row["role"], row["partition_key"], row["calibration_id"]))
        _verify_table(pub, "trials_summary.csv", trials, False)
        joined, cells = {(row["family"], row["calibration_id"]): row for row in information}, []
        for row in alt_trials:
            match = joined.pop((row["family"], row["calibration_id"]), {})
            _need([match.get(name) for name in ("setup_id", "application", "policy_id", "alt_payload_sha256")]
                  == [row[name] for name in ("setup_id", "application", "policy_id", "partition_sha256")],
                  f"ALT {row['family']} {row['calibration_id']}: the selection and trial rows do not join")
            cells.append((match["V_bar"], match["V_joint_bar"], row["rmst_h"]))
        _need(cells and not joined, "the ALT selection and trial rows do not join one-to-one")
        values, joint, times = zip(*cells)
        empty = ("hypothesis", "family", "alt_phase_digest", "bootstrap_key", "inference_json")
        aggregates = [{"design_id": did, "setup_id": sid, "application": APPLICATION, "n_cells": len(cells),
                       "spearman_rho": _rho(values, times), "spearman_joint_rho": _rho(joint, times),
                       "status": "DESCRIPTIVE_V_RMST", "selections_sha256": shas["selections.csv"],
                       "trials_sha256": shas["trials_summary.csv"], "record_kind": "DESCRIPTIVE_V_RMST",
                       **dict.fromkeys(empty)}]
        empty = ("n_cells", "spearman_rho", "spearman_joint_rho", "selections_sha256", "trials_sha256")
        for row in contrasts:
            inference = {name: value for name, value in row.items() if name not in CSV_PRIVATE}
            aggregates.append({**{name: row[name] for name in CSV_PRIVATE[:5]}, **dict.fromkeys(empty),
                               "status": row["status"], "family": row["family"], "hypothesis": "",
                               "record_kind": "DESCRIPTIVE_CONTRAST", "inference_json": inference})
        _verify_table(pub, "aggregates.csv", aggregates, False)
        selection = pre.get("selection")
        _need(type(selection) is list and len(selection) == len(cols),
              "the sealed HOLD selection rows do not cover the frozen effective cells")
        base = {"design_id": did, "setup_id": sid, "application": APPLICATION, "phase": "HOLD", "family": None,
                "prior_status": status, "setup_phase_digest": digests["SETUP"], "dev_phase_digest": digests["DEV"],
                "cal_phase_digest": digests["CAL"], "phase_digest": digests["HOLD"],
                "partition_inventory_sha256": bound, "jaccard_status": "NOT_APPLICABLE_H0",
                **dict.fromkeys(("jaccard_counts", "jaccard_sum", "jaccard_denominator", "jaccard_mean"))}
        dynamics = []
        for (group, label, cid, cell), row in zip(cols, selection):
            axes, dims, switches = (_walk(row, name) for name in ("axis_counts", "d_counts", "switch_count"))
            _need(type(axes) is list and len(axes) == k and type(dims) is list and len(dims) == k + 1
                  and all(type(x) is int and x >= 0 for x in (*axes, *dims, switches)) and dims[0] == 0
                  and sum(dims) == area and sum(axes) == sum(d * c for d, c in enumerate(dims))
                  and switches <= steps,
                  f"the sealed HOLD selection of {group} {label} is not one census of nonzero mask words")
            rebuilt = {**base, "policy_label": label, "policy_id": cell["policy_id"], "calibration_id": cid,
                       "prior": group, "s2": cell["s2"], "n": total, "H": horizon, "K": k, "h": float(cell["h"]),
                       "pc_axes": list(range(2, k + 2)), "axis_counts": axes, "d_counts": dims,
                       "axis_frequencies": [a / area for a in axes], "axis_denominator": area,
                       "mean_dimension": sum(d * c for d, c in enumerate(dims)) / area, "switch_count": switches,
                       "switch_denominator": steps, "switch_rate": switches / steps if horizon > 1 else None}
            _need(_equal_json(rebuilt, row), f"the sealed HOLD selection of {group} {label} differs from its rebuild")
            dynamics.append(rebuilt)
        dynamics += _alt_selection(stages, models, groups, parts)
        _verify_table(pub, "selection_dynamics.csv", dynamics, True)
        _verify_table(pub, "dev_summary.csv", _dev_summary(desc, records, did, digests, thresholds), True)
        _verify_table(pub, "null_plan_summary.csv", _null_plan_summary(stages, cols, status, digests, sid), True)
    except AuditError:
        raise
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, ArithmeticError) as exc:
        raise AuditError(f"publication CSV audit refused: {exc}") from exc


def audit_alt(staging, publication, seal, seal_sha256, report, *, authority_root=None):
    """Admit the trusted pre-ALT seal before any ALT or publication probe, then seal one new ALT PASS report."""
    try:
        staging, publication, seal, report = map(_canonical, (staging, publication, seal, report))
        _need(not staging.is_relative_to(publication) and not publication.is_relative_to(staging)
              and not any(path.is_relative_to(tree) for path in (seal, report) for tree in (staging, publication))
              and seal != report,
              "staging and publication must be disjoint, and the seal and report distinct and outside both trees")
        report = _report_path(_outside(report, staging))
        pre, stages, models, groups = _verify_pre_alt(staging, seal, seal_sha256)
        _, parts, replay = _alt(stages, models, groups, pre)
        pub, shas, final = _publication(stages, publication, ROOT if authority_root is None else authority_root)
        _verify_csvs(stages, pub, shas, pre, models, groups, parts)
        evidence = {"design_id": stages.did, "manifest_sha256": final["manifest_sha256"],
                    "realization_id": final["realization_id"], "auditor_sha256": stages.script_sha,
                    "pre_alt_sha256": seal_sha256, "alt_replay": replay, "csv_sha256": shas,
                    "inputs": dict(stages.inputs.sha)}
        return _write_pass(report, evidence, stage="alt")
    except AuditError:
        raise
    except (ValueError, KeyError, OSError, TypeError, IndexError, ArithmeticError) as exc:
        raise AuditError(f"ALT audit refused: {exc}") from exc


def main(argv=None):
    """Run one explicit audit pass and print the lowercase SHA-256 of its new PASS report."""
    parser = argparse.ArgumentParser(description="Independent two-pass audit of Student-t7 Stream 32 P1+P4.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--pre-alt", action="store_true")
    group.add_argument("--alt", action="store_true")
    parser.add_argument("--staging", required=True, type=Path)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--publication", type=Path)
    parser.add_argument("--seal", type=Path)
    parser.add_argument("--seal-sha256")
    args = parser.parse_args(argv)
    if [value is not None for value in (args.publication, args.seal, args.seal_sha256)] != [args.alt] * 3:
        parser.error("--publication, --seal and --seal-sha256 are required together, solely for --alt")
    try:
        root = _canonical(ROOT)
        _need(all(_canonical(path).is_relative_to(root)
                  for path in (args.staging, args.report, args.publication, args.seal) if path is not None),
              "audit paths must lie inside the worktree")
        digest = (pre_alt(args.staging, args.report) if args.pre_alt else
                  audit_alt(args.staging, args.publication, args.seal, args.seal_sha256, args.report))
    except (ValueError, KeyError, OSError, TypeError, IndexError, ArithmeticError) as exc:
        print(f"DESIGN_REFUSED: {exc}", file=sys.stderr)
        return 2
    print(digest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
