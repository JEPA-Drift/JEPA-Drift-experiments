import ast
import builtins
import contextlib
import copy
import errno
import functools
import hashlib
import importlib
import inspect
import io
import itertools
import json
import math
import os
import pickle
import shutil
import stat
import zlib
from collections import Counter
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest
import yaml
from scipy.stats import norm

from experiments import pca_info_online as pio

ROOT = Path(__file__).resolve().parents[1]
AUDIT = "tools.ops.audit_stream32_t7_p1_p4"
SCHEMA = "pca_info_online/t7_p1_p4/1"
PHASES = ("SETUP", "DEV", "CAL", "NULL_PLAN", "HOLD", "ALT")
ARM = "FITTED_LW_T7"
SETUP = (ARM, 239, 0)
SETUP_NAME = json.dumps(list(SETUP), separators=(",", ":"))
FAMILIES = ("F0_ISOTROPIC_RESIDUAL", "F1_TAIL_RESIDUAL", "F2_STRUCTURED_RESIDUAL", "F_HEAD_RESIDUAL")
GROUPS = ("COMMON", "S2_DEV")
ALIAS, DISTINCT = "S2_DEV_EQUALS_COMMON", "S2_DEV_DISTINCT"
ADEQUATE, CAPPED = "PLAN_ADEQUATE", "PLAN_CAPPED_EXPECT_INCONCLUSIVE"
PLAN_ID = "9" * 64
CAMPAIGNS = {"full": ("T7_P1_P4_FULL", 323201), "pilot": ("T7_P1_P4_PILOT", 323202),
             "cal10k": ("T7_P1_P4_QUAL_CAL10K", 323203)}
TOTALS = {"full": 44406, "pilot": 2256, "cal10k": 10093}
SEED_HEADS = {
    "full": {"frame": 1, "fit": 1, "devlib": 400, "boot": 4, "path:DEV_NULL": 1000, "path:DEV_ALT": 200,
             "path:CAL_NULL": 10000, "path:NULL_PLAN": 2000, "path:HOLD_NULL": 20000, "path:ALT": 2000,
             "meta:DEV_ALT": 800, "meta:ALT": 8000},
    "pilot": {"frame": 1, "fit": 1, "devlib": 400, "boot": 4, "path:DEV_NULL": 200, "path:DEV_ALT": 50,
              "path:CAL_NULL": 200, "path:HOLD_NULL": 200, "path:ALT": 200, "meta:DEV_ALT": 200, "meta:ALT": 800},
    "cal10k": {"frame": 1, "fit": 1, "devlib": 32, "path:DEV_NULL": 39, "path:DEV_ALT": 4, "path:CAL_NULL": 10000,
               "meta:DEV_ALT": 16}}
PLAN_COUNTS = {"full": [2, 9, 2, 1, 20, 4], "pilot": [2, 9, 2, 0, 1, 4], "cal10k": [2, 9, 2, 0, 0, 0]}
HOLD_COHORT = ["HOLD_NULL", *SETUP, "RESIDUAL"]
RESERVE = {1000: list(range(0, 20000, 1000)), 768: [0, 768, 1536, *range(2000, 20000, 768)]}
NOT_APPLICABLE = {"NULL_PLAN": {"derived": {"status": "NOT_APPLICABLE"}}}
PRODUCER = ("design_descriptor", "design_id", "seed_plan", "_primitive_seed_words", "partition_plan", "_cal_keys",
            "_hold_plan_keys", "_hold_spans", "_scheduled_keys", "_plan_applies", "_check_plan", "_expected_rows",
            "_state_limits", "_load_phase", "_verify_partition")


def _audit():
    return importlib.import_module(AUDIT)


def _canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _crc(label):
    return zlib.crc32(label.encode())


def _words(seed, key):
    return [32, seed, _crc(key[1]), _crc(key[0]), *(_crc(p) if isinstance(p, str) else p for p in key[2:])]


def _heads(keys):
    return dict(Counter(f"{key[0]}:{key[5]}" if key[0] in ("path", "meta") else key[0] for key in keys))


def _planned_seed_keys(desc):
    campaign, sizes, plan, scope = desc["campaign"], desc["sizes"], desc["null_plan"], desc["scope"]
    counts = {role: sizes[role] for role in ("DEV_NULL", "DEV_ALT", "CAL_NULL", "HOLD_NULL", "ALT")}
    if plan is not None:
        counts.update(NULL_PLAN=plan["n_plan"], HOLD_NULL=plan["n_cap"])
    keys = []
    for setup in map(tuple, scope["setups"]):
        keys += [("frame", campaign, setup[1]), ("fit", campaign, *setup)]
        keys += [("path", campaign, *setup, role, i) for role, n in counts.items() for i in range(n)]
        keys += [("meta", campaign, *setup, "DEV_ALT", f, i) for f in FAMILIES for i in range(sizes["DEV_ALT"])]
        keys += [("meta", campaign, *setup, "ALT", f, i) for f in scope["families"] for i in range(sizes["ALT"])]
        keys += [("devlib", campaign, *setup, f, i) for f in FAMILIES for i in range(sizes["DEV_LIB"])]
        keys += [("boot", campaign, *setup, app, f) for app in scope["applications"] for f in scope["families"]
                 if sizes["ALT"]]
    return keys


def _digest(desc):
    words = sorted(_words(desc["seed"], key) for key in _planned_seed_keys(desc))
    return hashlib.sha256(_canon(words)).hexdigest()


def _probes(kind):
    campaign = CAMPAIGNS[kind][0]

    def path(role, i):
        return ("path", campaign, *SETUP, role, i)

    def meta(role, i):
        return ("meta", campaign, *SETUP, role, FAMILIES[-1], i)

    def lib(i):
        return ("devlib", campaign, *SETUP, FAMILIES[0], i)

    boot = ("boot", campaign, *SETUP, "RESIDUAL", FAMILIES[-1])
    present = {("frame", campaign, 239), ("fit", campaign, *SETUP), path("DEV_NULL", 0), meta("DEV_ALT", 0)}
    absent = {("frame", "FULL", 239), ("fit", "PILOT", *SETUP),
              *(meta(role, 0) for role in ("DEV_NULL", "CAL_NULL", "NULL_PLAN", "HOLD_NULL"))}
    if kind == "full":
        present |= {path("CAL_NULL", 9999), path("NULL_PLAN", 1999), path("HOLD_NULL", 19999), meta("ALT", 1999),
                    lib(99), boot}
        absent |= {path("CAL_NULL", 10000), path("NULL_PLAN", 2000), path("HOLD_NULL", 20000), meta("ALT", 2000),
                   lib(100)}
    elif kind == "pilot":
        present |= {path("CAL_NULL", 199), path("HOLD_NULL", 199), meta("ALT", 199), lib(99), boot}
        absent |= {path("CAL_NULL", 200), path("HOLD_NULL", 200), path("NULL_PLAN", 0), lib(100)}
    else:
        present |= {path("CAL_NULL", 9999), meta("DEV_ALT", 3), lib(7)}
        absent |= {path("CAL_NULL", 10000), path("HOLD_NULL", 0), path("NULL_PLAN", 0), path("ALT", 0),
                   meta("ALT", 0), boot, lib(8)}
    return present, absent


@functools.lru_cache(maxsize=None)
def _accepted(kind, block):
    name = "pilot" if kind == "pilot" else "full"
    cfg = yaml.safe_load((ROOT / "configs" / f"pca_info_online_t7_p1_p4_{name}.yaml").read_text(encoding="utf-8"))
    mode = kind
    if kind == "full":
        cfg["modes"]["full"]["allocation"]["hold_block_rows"] = block
    elif kind == "cal10k":
        campaign, seed = CAMPAIGNS[kind]
        sizes = {"DEV_LIB": 8, "DEV_NULL": 39, "DEV_ALT": 4, "CAL_NULL": 10000, "HOLD_NULL": 0, "ALT": 0}
        run = {"sizes": sizes, "allocation": {"cal_groups": list(GROUPS), "hold_block_rows": block}, "null_plan": None}
        cfg.update(campaign=campaign, seed=seed, inference="QUALIFICATION_ONLY", dev={**cfg["dev"], "n_lib": 8},
                   modes={"smoke": run})
        mode = "smoke"
    return json.dumps(pio.design_descriptor(cfg, mode))


def _desc(kind, block=1000):
    return json.loads(_accepted(kind, block))


def _cal_key(campaign, group):
    return ["CAL_NULL", campaign, *SETUP, "RESIDUAL", group]


def _hold_keys(starts):
    return sorted(([*HOLD_COHORT, start] for start in starts), key=_canon)


def _expected_plan(kind, block=1000):
    campaign = CAMPAIGNS[kind][0]
    hold = ([[*HOLD_COHORT, start] for start in RESERVE[block]] if kind == "full"
            else [HOLD_COHORT] if kind == "pilot" else [])
    plan = {"SETUP": [["frame", campaign, 239], ["fit", campaign, *SETUP]],
            "DEV": [["DEV_NULL", campaign, *SETUP]] + [[role, campaign, *SETUP, f]
                                                        for role in ("DEV_LIB", "DEV_ALT") for f in FAMILIES],
            "CAL": [_cal_key(campaign, group) for group in GROUPS],
            "NULL_PLAN": [["NULL_PLAN", *SETUP]] if kind == "full" else [],
            "HOLD": hold,
            "ALT": [] if kind == "cal10k" else [["ALT", *SETUP, "RESIDUAL", f] for f in FAMILIES]}
    return {phase: sorted(plan[phase], key=_canon) for phase in PHASES}


def _dev(status):
    return {"DEV": {"derived": {"setups": {SETUP_NAME: {"RESIDUAL": {"s2_status": status}}}}}}


def _signed(status, n_hold, plan_id=PLAN_ID, **extra):
    return {"NULL_PLAN": {"derived": {"status": status, "n_hold": n_hold, "plan_id": plan_id, **extra}}}


def _flip(sha):
    return format(int(sha, 16) ^ 1, "064x")


@contextlib.contextmanager
def _isolated(monkeypatch):
    touched = []

    def trap(label):
        def refuse(*args, **kwargs):
            touched.append(label)
            raise AssertionError(f"the auditor reached {label}")
        return refuse

    with monkeypatch.context() as m:
        for name in PRODUCER:
            m.setattr(pio, name, trap(f"producer.{name}"))
        for owner, name in ((np.random, "SeedSequence"), (np.random, "default_rng"), (np, "load"),
                            (builtins, "open"), (io, "open"), (os, "open"), (os, "scandir"), (os, "listdir")):
            m.setattr(owner, name, trap(f"{owner.__name__}.{name}"))
        yield touched


TAMPERS = {
    "draft_schema": ("full", lambda d: d.update(schema_version=SCHEMA + "-draft")),
    "legacy_schema": ("pilot", lambda d: d.update(schema_version="pca_info_online/1")),
    "convention_a": ("full", lambda d: d.update(setup_seed_convention="A")),
    "convention_null": ("cal10k", lambda d: d.update(setup_seed_convention=None)),
    "science_phi": ("full", lambda d: d["science"].update(phi={"setup": list(SETUP), "application": "RESIDUAL"})),
    "pilot_allocation": ("pilot", lambda d: d.update(allocation={"cal_groups": list(GROUPS),
                                                                 "hold_block_rows": 1000})),
    "full_without_allocation": ("full", lambda d: d.pop("allocation")),
    "scope_setup": ("full", lambda d: d["scope"].update(setups=[[ARM, 240, 0]])),
    "scope_policy": ("pilot", lambda d: d["scope"]["policies"].append("ONLINE_INFO_AFF_W128")),
    "scope_family": ("full", lambda d: d["scope"]["families"].pop()),
    "single_cal_group": ("full", lambda d: d["allocation"].update(cal_groups=["COMMON"])),
    "hold_block_1001": ("full", lambda d: d["allocation"].update(hold_block_rows=1001)),
    "null_plan_m2": ("full", lambda d: d["null_plan"].update(m=2)),
    "probe_hold_rows": ("cal10k", lambda d: d["sizes"].update(HOLD_NULL=200)),
    "campaign_seed": ("full", lambda d: d.update(seed=CAMPAIGNS["pilot"][1])),
    "seed_hash": ("full", lambda d: d.update(seed_plan_sha256=_flip(d["seed_plan_sha256"]))),
}
SEED_REFUSALS = {"draft_schema", "legacy_schema", "convention_a", "convention_null"}


def _tampered(case):
    kind, edit = TAMPERS[case]
    desc = _desc(kind)
    edit(desc)
    if case != "seed_hash":
        desc["seed_plan_sha256"] = _digest(desc)
    return desc


FULL_CAL = [_cal_key(CAMPAIGNS["full"][0], group) for group in GROUPS]
PILOT_CAL = [_cal_key(CAMPAIGNS["pilot"][0], group) for group in GROUPS]
FULL_HOLD = _hold_keys(RESERVE[1000])
VALID_PLAN = _signed(ADEQUATE, 2000)
INVALID = {
    "cal_without_dev": ("full", "CAL", FULL_CAL, {}),
    "cal_unknown_status": ("full", "CAL", FULL_CAL, _dev("S2_DEV_PENDING")),
    "cal_missing_status": ("pilot", "CAL", PILOT_CAL,
                           {"DEV": {"derived": {"setups": {SETUP_NAME: {"RESIDUAL": {}}}}}}),
    "cal_foreign_group": ("full", "CAL", sorted([*FULL_CAL, _cal_key(CAMPAIGNS["full"][0], "P_CONF")], key=_canon),
                          _dev(DISTINCT)),
    "cal_foreign_campaign": ("full", "CAL", PILOT_CAL, _dev(DISTINCT)),
    "cal_reordered": ("full", "CAL", FULL_CAL[::-1], _dev(DISTINCT)),
    "cal_prefiltered": ("pilot", "CAL", PILOT_CAL[:1], _dev(ALIAS)),
    "hold_without_null_plan": ("full", "HOLD", FULL_HOLD, {}),
    "hold_inapplicable_in_full": ("full", "HOLD", FULL_HOLD, NOT_APPLICABLE),
    "hold_adequate_at_cap": ("full", "HOLD", FULL_HOLD, _signed(ADEQUATE, 20000)),
    "hold_capped_below_cap": ("full", "HOLD", FULL_HOLD, _signed(CAPPED, 19999)),
    "hold_below_n_min": ("full", "HOLD", FULL_HOLD, _signed(ADEQUATE, 1999)),
    "hold_above_n_cap": ("full", "HOLD", FULL_HOLD, _signed(CAPPED, 20001)),
    "hold_float_n_hold": ("full", "HOLD", FULL_HOLD, _signed(ADEQUATE, 2000.0)),
    "hold_text_n_hold": ("full", "HOLD", FULL_HOLD, _signed(ADEQUATE, "2000")),
    "hold_short_plan_id": ("full", "HOLD", FULL_HOLD, _signed(ADEQUATE, 2000, "9" * 63)),
    "hold_upper_plan_id": ("full", "HOLD", FULL_HOLD, _signed(ADEQUATE, 2000, "A" * 64)),
    "hold_extra_projection_field": ("full", "HOLD", FULL_HOLD, _signed(ADEQUATE, 2000, raw_plan_status=ADEQUATE)),
    "hold_foreign_start": ("full", "HOLD", _hold_keys([*RESERVE[1000], 500]), VALID_PLAN),
    "hold_missing_reserve_block": ("full", "HOLD", FULL_HOLD[:-1], VALID_PLAN),
    "hold_numeric_not_canonical_order": ("full", "HOLD", [[*HOLD_COHORT, s] for s in RESERVE[1000]], VALID_PLAN),
    "hold_float_start": ("full", "HOLD", [[*key[:5], 0.0] if key[5] == 0 else key for key in FULL_HOLD],
                         VALID_PLAN),
    "pilot_signed_plan": ("pilot", "HOLD", [HOLD_COHORT], _signed(ADEQUATE, 200)),
    "pilot_block_key": ("pilot", "HOLD", [[*HOLD_COHORT, 0]], NOT_APPLICABLE),
    "unknown_phase": ("full", "FINAL", [], {**_dev(DISTINCT), **VALID_PLAN}),
}
HOLD_CASES = [(1000, 2000, ADEQUATE, [0, 1000]),
              (1000, 2001, ADEQUATE, [0, 1000, 2000]),
              (1000, 20000, CAPPED, RESERVE[1000]),
              (768, 2000, ADEQUATE, [0, 768, 1536]),
              (768, 5000, ADEQUATE, [0, 768, 1536, 2000, 2768, 3536, 4304]),
              (768, 20000, CAPPED, RESERVE[768])]
HOLD_IDS = ["b1000-ordinary", "b1000-one-row-tail", "b1000-cap", "b768-partial-ordinary-span",
            "b768-boundary-restart-partial-tail", "b768-cap"]


def test_dedicated_auditor_never_imports_or_spawns_the_producer():
    audit = _audit()
    path = Path(audit.__file__).resolve()
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    modules = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    modules |= {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.module}
    assert path == ROOT / "tools" / "ops" / "audit_stream32_t7_p1_p4.py"
    assert not {name.split(".")[0] for name in modules} & {"experiments", "jepadrift", "importlib", "runpy",
                                                            "subprocess"}, sorted(modules)


@pytest.mark.parametrize("kind", ["full", "pilot", "cal10k"])
def test_seed_digest_resolves_the_convention_b_inventory_of_the_accepted_descriptor(monkeypatch, kind):
    audit, desc = _audit(), _desc(kind)
    campaign, seed = CAMPAIGNS[kind]
    planned = _planned_seed_keys(desc)
    assert len(planned) == len(set(planned)) == TOTALS[kind] and _heads(planned) == SEED_HEADS[kind]
    assert desc["setup_seed_convention"] == "B" and desc["seed_plan_sha256"] == _digest(desc)
    resolve, seen = audit._seed_words, []

    def spy(root, key):
        seen.append((root, tuple(key)))
        return resolve(root, key)

    monkeypatch.setattr(audit, "_seed_words", spy)
    with _isolated(monkeypatch) as touched:
        digest = audit._seed_digest(desc)
    keys = {key for _, key in seen}
    assert touched == [] and digest == desc["seed_plan_sha256"]
    assert {root for root, _ in seen} == {seed} and keys == set(planned) and _heads(keys) == SEED_HEADS[kind]
    present, absent = _probes(kind)
    assert present <= keys and not absent & keys
    labels = {part for key in keys for part in key if isinstance(part, str)}
    cal = {key for key in keys if key[:6] == ("path", campaign, *SETUP, "CAL_NULL")}
    assert not {"COMMON", "S2_DEV", "P_CONF", "OTHER", "PRIOR"} & labels
    assert cal == {("path", campaign, *SETUP, "CAL_NULL", i) for i in range(200 if kind == "pilot" else 10000)}
    assert {tuple(resolve(seed, key)[:3]) for key in keys} == {(32, seed, _crc(campaign))}
    assert _crc(campaign) not in {_crc("FULL"), _crc("PILOT"), _crc("SMOKE")}
    assert list(resolve(seed, ("frame", campaign, 239))) == [32, seed, _crc(campaign), _crc("frame"), 239]


@pytest.mark.parametrize("kind", ["full", "pilot", "cal10k"])
def test_design_plan_lists_six_ordered_phases_of_canonical_keys(monkeypatch, kind):
    audit, desc, expected = _audit(), _desc(kind), _expected_plan(kind)
    assert pio.partition_plan(desc) == expected
    with _isolated(monkeypatch) as touched:
        plan = audit._design_plan(desc)
    assert touched == [] and list(plan) == list(PHASES)
    assert plan == expected and [len(plan[phase]) for phase in PHASES] == PLAN_COUNTS[kind]
    assert json.loads(_canon(plan)) == plan


@pytest.mark.parametrize("case", sorted(TAMPERS))
def test_design_plan_refuses_tampered_schema_scope_convention_or_seed_hash(monkeypatch, case):
    audit, desc = _audit(), _tampered(case)
    with _isolated(monkeypatch) as touched:
        with pytest.raises(audit.AuditError):
            audit._design_plan(desc)
        if case in SEED_REFUSALS:
            with pytest.raises(audit.AuditError):
                audit._seed_digest(desc)
    assert touched == []


@pytest.mark.parametrize("kind", ["full", "pilot", "cal10k"])
@pytest.mark.parametrize("status, groups", [(ALIAS, GROUPS[:1]), (DISTINCT, GROUPS)], ids=["alias", "distinct"])
def test_cal_schedule_keeps_common_only_under_a_verified_dev_alias(monkeypatch, kind, status, groups):
    audit, desc, records = _audit(), _desc(kind), _dev(status)
    reserve = _expected_plan(kind)["CAL"]
    expected = [_cal_key(CAMPAIGNS[kind][0], group) for group in groups]
    assert pio._scheduled_keys(desc, "CAL", copy.deepcopy(reserve), records) == expected
    with _isolated(monkeypatch) as touched:
        plan = audit._design_plan(desc)
        active = audit._scheduled_keys(desc, "CAL", plan["CAL"], copy.deepcopy(records))
    assert touched == [] and plan["CAL"] == reserve and active == expected


@pytest.mark.parametrize("block, n_hold, status, starts", HOLD_CASES, ids=HOLD_IDS)
def test_full_hold_reserves_n_cap_and_schedules_the_blocks_realized_by_the_signed_null_plan(
        monkeypatch, block, n_hold, status, starts):
    audit, desc, records = _audit(), _desc("full", block), _signed(status, n_hold)
    reserve, expected = _hold_keys(RESERVE[block]), _hold_keys(starts)
    assert desc["allocation"]["hold_block_rows"] == block
    assert pio._scheduled_keys(desc, "HOLD", copy.deepcopy(reserve), records) == expected
    with _isolated(monkeypatch) as touched:
        plan = audit._design_plan(desc)
        active = audit._scheduled_keys(desc, "HOLD", plan["HOLD"], copy.deepcopy(records))
    assert touched == [] and plan["NULL_PLAN"] == [["NULL_PLAN", *SETUP]]
    assert plan["HOLD"] == reserve and active == expected and sorted(key[5] for key in active) == starts


def test_pilot_hold_keeps_its_single_ordinary_cohort_under_the_inapplicable_null_plan(monkeypatch):
    audit, desc = _audit(), _desc("pilot")
    assert pio._scheduled_keys(desc, "HOLD", [list(HOLD_COHORT)], NOT_APPLICABLE) == [HOLD_COHORT]
    with _isolated(monkeypatch) as touched:
        plan = audit._design_plan(desc)
        active = audit._scheduled_keys(desc, "HOLD", plan["HOLD"], copy.deepcopy(NOT_APPLICABLE))
    assert touched == [] and plan["NULL_PLAN"] == [] and plan["HOLD"] == active == [HOLD_COHORT]


@pytest.mark.parametrize("case", sorted(INVALID))
def test_scheduled_keys_refuse_unverified_controls_and_off_plan_inputs(monkeypatch, case):
    audit = _audit()
    kind, phase, keys, records = copy.deepcopy(INVALID[case])
    desc = _desc(kind)
    with _isolated(monkeypatch) as touched:
        with pytest.raises(audit.AuditError):
            audit._scheduled_keys(desc, phase, keys, records)
    assert touched == []


SMOKE = ("T7_P1_P4_QUAL_SMOKE", 323204)
SMOKE_BLOCK, SMOKE_N_HOLD, SMOKE_SPANS = 150, 260, ((0, 150), (150, 200), (200, 260))
P_CONF = ("ONLINE_INFO_MIX_W128", "ONLINE_PREFIX_MIX_W128", "FULL_K")
PRE_ALT = PHASES[:-1]
MAX_BYTES = 52_428_800
AUDIT_FILE = "tools/ops/audit_stream32_t7_p1_p4.py"
LEGACY_SOURCE = {"source/tools/ops/audit_stream32_t7.py"}
CANARIES = ((os, "stat", "stat"), (os, "lstat", "stat"), (os, "open", "open"), (io, "open", "open"),
            (builtins, "open", "open"), (os, "scandir", "list"), (os, "listdir", "list"),
            (pickle, "load", "pickle"), (pickle, "loads", "pickle"))
ORDER = ((None, ("ALT", "DEV", "HOLD", "FINAL", "setup", None)), ("SETUP", ("SETUP", "CAL", "ALT")),
         ("DEV", ("SETUP", "NULL_PLAN", "ALT")), ("CAL", ("DEV", "HOLD", "ALT")), ("NULL_PLAN", ("CAL", "ALT")),
         ("HOLD", ("NULL_PLAN", "HOLD", "ALT", "FINAL")))


def _smoke_cfg():
    cfg = yaml.safe_load((ROOT / "configs" / "pca_info_online_t7_p1_p4_full.yaml").read_text(encoding="utf-8"))
    plan = {**cfg["modes"]["full"]["null_plan"], "n_plan": 200, "n_min": 200, "n_cap": 400}
    sizes = {"DEV_LIB": 8, "DEV_NULL": 39, "DEV_ALT": 4, "CAL_NULL": 200, "HOLD_NULL": 200, "ALT": 6}
    run = {"sizes": sizes, "allocation": {"cal_groups": list(GROUPS), "hold_block_rows": SMOKE_BLOCK},
           "null_plan": plan}
    cfg.update(campaign=SMOKE[0], seed=SMOKE[1], inference="QUALIFICATION_ONLY", dev={**cfg["dev"], "n_lib": 8},
               modes={"smoke": run})
    return cfg


@functools.lru_cache(maxsize=None)
def _smoke_json():
    return json.dumps(pio.design_descriptor(_smoke_cfg(), "smoke"))


def _smoke_desc():
    return json.loads(_smoke_json())


def _hex(*parts):
    return hashlib.sha256(_canon(list(parts))).hexdigest()[:16]


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _npz(arrays):
    buffer = io.BytesIO()
    np.savez(buffer, **arrays)
    return buffer.getvalue()


def _put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def _phase_sha(record):
    body = {key: record[key] for key in ("design_id", "phase", "upstream", "derived")}
    body["partitions"] = [[_canon(row["key"]).decode(), row["sha256"]] for row in record["partitions"]]
    return hashlib.sha256(_canon(body)).hexdigest()


def _seal(fx, phase, derived, parts, upstream):
    staging, did, rows = fx["staging"], fx["did"], []
    for key, arrays in parts:
        fp = hashlib.sha256(_canon({"design_id": did, "key": key, "upstream": upstream})).hexdigest()
        sha, n = _put(staging / "partitions" / f"{fp}.npz", _npz(arrays)), len(next(iter(arrays.values())))
        sidecar = {"design_id": did, "key": key, "upstream": upstream, "fingerprint": fp,
                   "payload_sha256": sha, "n_rows": n}
        _put(staging / "partitions" / f"{fp}.json", _canon(sidecar) + b"\n")
        fx["fp"][_canon(key)] = fp
        rows.append({"key": key, "sha256": sha, "n_rows": n})
    record = {"design_id": did, "phase": phase, "upstream": upstream, "derived": derived,
              "partitions": sorted(rows, key=lambda row: _canon(row["key"]))}
    record["phase_digest"] = _phase_sha(record)
    _put(staging / "phases" / f"{phase}.json", _canon(record) + b"\n")
    return record


def _smoke_spec(status=DISTINCT):
    campaign, groups = SMOKE[0], GROUPS if status == DISTINCT else GROUPS[:1]
    cells = [_hex("cell", group, label) for group in groups for label in P_CONF]
    basis = {"V": np.eye(239), "lam": np.linspace(2.0, 1.0, 239), "mean": np.zeros(239)}
    dev = [[["DEV_NULL", campaign, *SETUP], {"Y": np.zeros((39, 250, 20))}]]
    dev += [[[role, campaign, *SETUP, family],
             {"q": np.full((8, 20), 0.5)} if role == "DEV_LIB" else {"Y": np.full((4, 250, 20), 0.25)}]
            for role in ("DEV_LIB", "DEV_ALT") for family in FAMILIES]
    cal = [[_cal_key(campaign, group), {f"w_{_hex('w', group, label)}": np.linspace(0.0, 1.0, 200)
                                        for label in P_CONF}] for group in groups]
    hold = []
    for start, stop in SMOKE_SPANS:
        index = np.arange(start, stop)
        arrays = {"path_index": index, **{f"first_{cell}": np.where(index % 9, -1, 250) for cell in cells}}
        arrays.update({f"mask_{cell}": np.ones((stop - start, 250), dtype=np.uint32) for cell in cells})
        hold.append([[*HOLD_COHORT, start], arrays])
    alarm = np.arange(200 * len(cells)).reshape(200, len(cells)) % 7 == 0
    alt = [[["ALT", *SETUP, "RESIDUAL", family], {"first": np.zeros(6, dtype=np.int64)}] for family in FAMILIES]
    return {"SETUP": [{"setups": {SETUP_NAME: {"N": 239}}},
                      [[["frame", campaign, 239], dict(basis)], [["fit", campaign, *SETUP], dict(basis)]]],
            "DEV": [_dev(status)["DEV"]["derived"], dev],
            "CAL": [{"rule": "predictive_exchangeable_rank_v2", "thresholds": {}}, cal],
            "NULL_PLAN": [_signed(ADEQUATE, SMOKE_N_HOLD)["NULL_PLAN"]["derived"],
                          [[["NULL_PLAN", *SETUP], {"alarm": alarm}]]],
            "HOLD": [{"null_checks": {}}, hold],
            "ALT": [{"setups": {}}, alt]}


def _smoke_staging(root, spec, desc=None):
    desc = _smoke_desc() if desc is None else desc
    did = hashlib.sha256(_canon(desc)).hexdigest()
    staging, pub = root / "logs" / "staging" / did[:16], root / f"publication-{did[:16]}"
    fx = {"desc": desc, "did": did, "spec": spec, "staging": staging, "fp": {}, "dirs": {pub, ROOT / "results"}}
    _put(staging / "design.json", _canon({"design_id": did, "descriptor": desc}) + b"\n")
    upstream = {}
    for phase, (derived, parts) in spec.items():
        record = _seal(fx, phase, derived, parts, upstream)
        upstream = {**upstream, phase: record["phase_digest"]}
    _put(staging / "phases" / "FINAL.json", _canon({"design_id": did, "status": "PUBLISHED"}) + b"\n")
    _put(pub / "manifest.json", _canon({"design_id": did, "status": "COMPLETE"}) + b"\n")
    alt = [fx["fp"][_canon(key)] for key, _ in spec["ALT"][1]] if "ALT" in spec else []
    fx["decoys"] = {"ALT.json", "FINAL.json", pub.name, *(fp + ext for fp in alt for ext in (".json", ".npz"))}
    return fx


def _stem(fx, key, ext):
    return fx["staging"] / "partitions" / f"{fx['fp'][_canon(key)]}{ext}"


def _files(fx, phases):
    staging, keys = fx["staging"], [key for phase in phases for key, _ in fx["spec"][phase][1]]
    return [staging / "design.json", *(staging / "phases" / f"{phase}.json" for phase in phases),
            *(_stem(fx, key, ext) for key in keys for ext in (".json", ".npz"))]


def _ledger(fx, phases):
    sources = {**fx["desc"]["code"], AUDIT_FILE: _sha256(ROOT / AUDIT_FILE)}
    staged = {"staging/" + path.relative_to(fx["staging"]).as_posix(): _sha256(path) for path in _files(fx, phases)}
    return {**staged, **{f"source/{name}": digest for name, digest in sources.items()}}


def _strays(seen, staging, files):
    near = {*files, *(parent for path in files for parent in path.parents)}
    return {path for path in (Path(label) for _, label in seen) if staging in (path, *path.parents)} - near


def _same_arrays(got, expected):
    return set(got) == set(expected) and all(
        got[name].dtype == value.dtype and got[name].shape == value.shape and np.array_equal(got[name], value)
        for name, value in expected.items())


def _arrays(spec, phase, index):
    return spec[phase][1][index][1]


@contextlib.contextmanager
def _canaries(monkeypatch, fx):
    log = {"seen": [], "refused": []}

    def guard(original, kind):
        def probe(*args, **kwargs):
            target = args[0] if args else kwargs.get("file", kwargs.get("path"))
            named = kind != "pickle" and isinstance(target, (str, bytes, os.PathLike))
            label = os.fsdecode(os.fspath(target)) if named else f"<{kind}>"
            path = Path(label)
            log["seen"].append((kind, label))
            if (kind in ("list", "pickle") or fx["decoys"] & set(path.parts)
                    or any(folder in (path, *path.parents) for folder in fx["dirs"])):
                log["refused"].append((kind, label))
                raise AssertionError(f"a pre-ALT stage reached {kind} {label}")
            return original(*args, **kwargs)
        return probe

    with monkeypatch.context() as m:
        for owner, name, kind in CANARIES:
            m.setattr(owner, name, guard(getattr(owner, name), kind))
        yield log


def _stale_payload(fx):
    _stem(fx, ["DEV_LIB", SMOKE[0], *SETUP, FAMILIES[0]], ".npz").write_bytes(_npz({"q": np.full((8, 20), 0.25)}))


def _foreign_lineage(fx):
    path = _stem(fx, [*HOLD_COHORT, 200], ".json")
    path.write_bytes(_canon({**json.loads(path.read_bytes()), "upstream": {}}) + b"\n")


def _foreign_upstream(fx):
    path = fx["staging"] / "phases" / "CAL.json"
    record = json.loads(path.read_bytes())
    record["upstream"]["DEV"] = _flip(record["upstream"]["DEV"])
    path.write_bytes(_canon({**record, "phase_digest": _phase_sha(record)}) + b"\n")


SMOKE_TAMPERS = {
    "setup_object_lam": (DISTINCT, "SETUP", lambda s: _arrays(s, "SETUP", 0).update(
        lam=np.linspace(2.0, 1.0, 239).astype(object)), None),
    "dev_alt_extra_row": (DISTINCT, "DEV", lambda s: _arrays(s, "DEV", -1).update(Y=np.zeros((5, 250, 20))), None),
    "dev_stale_payload": (DISTINCT, "DEV", None, _stale_payload),
    "cal_alias_extra_group": (ALIAS, "CAL", lambda s: s["CAL"][1].append(
        [_cal_key(SMOKE[0], "S2_DEV"), dict(_arrays(s, "CAL", 0))]), None),
    "cal_foreign_upstream": (DISTINCT, "CAL", None, _foreign_upstream),
    "null_plan_integer_alarm": (DISTINCT, "NULL_PLAN", lambda s: _arrays(s, "NULL_PLAN", 0).update(
        alarm=_arrays(s, "NULL_PLAN", 0)["alarm"].astype(np.int8)), None),
    "hold_shifted_signed_index": (DISTINCT, "HOLD", lambda s: _arrays(s, "HOLD", -1).update(
        path_index=np.arange(201, 261)), None),
    "hold_missing_partial_tail": (DISTINCT, "HOLD", lambda s: s["HOLD"][1].pop(), None),
    "hold_sidecar_foreign_lineage": (DISTINCT, "HOLD", None, _foreign_lineage),
}


@pytest.mark.parametrize("status", [ALIAS, DISTINCT], ids=["alias", "distinct"])
def test_stages_acquire_pre_alt_phases_in_order_from_a_hashed_smoke_staging(tmp_path, monkeypatch, status):
    audit = _audit()
    inputs = audit._Inputs(sealed=None)
    fx = _smoke_staging(tmp_path, _smoke_spec(status))
    desc, spec, staging = fx["desc"], fx["spec"], fx["staging"]
    plan = pio.partition_plan(desc)
    assert plan["HOLD"] == _hold_keys([0, 150, 200, 350]) and len(plan["ALT"]) == len(FAMILIES)
    assert pio._scheduled_keys(desc, "CAL", plan["CAL"], _dev(status)) == [key for key, _ in spec["CAL"][1]]
    signed = {"NULL_PLAN": {"derived": spec["NULL_PLAN"][0]}}
    assert pio._scheduled_keys(desc, "HOLD", plan["HOLD"], signed) == [key for key, _ in spec["HOLD"][1]]
    base, ledger = _ledger(fx, ()), _ledger(fx, PRE_ALT)
    with _canaries(monkeypatch, fx) as probes:
        stages, got, marks = audit._Stages(staging, inputs), {}, [0]
        built = dict(inputs.sha)
        for phase in PRE_ALT:
            marks.append(len(probes["seen"]))
            got[phase] = stages.phase(phase)
        marks.append(len(probes["seen"]))
        with pytest.raises(audit.AuditError):
            stages.phase("ALT")
        assert len(probes["seen"]) == marks[-1]
    assert probes["refused"] == [] and inputs.sealed is None
    for done in range(len(PRE_ALT) + 1):
        assert not _strays(probes["seen"][marks[done]:marks[done + 1]], staging, _files(fx, PRE_ALT[:done]))
    assert {label: built.get(label) for label in base} == base and set(built) - set(base) <= LEGACY_SOURCE
    assert {label: inputs.sha.get(label) for label in ledger} == ledger
    assert set(inputs.sha) - set(ledger) <= LEGACY_SOURCE
    assert stages.did == fx["did"] and stages.desc == desc and stages.script_sha == ledger["source/" + AUDIT_FILE]
    assert stages.records == {phase: json.loads((staging / "phases" / f"{phase}.json").read_bytes())
                              for phase in PRE_ALT}
    assert stages.local == {label[8:]: {"status": "LOCAL_HASHED_ONLY", "sha256": digest}
                            for label, digest in ledger.items() if label.endswith(".npz")}
    for phase in PRE_ALT:
        derived, parts = got[phase]
        expected = {tuple(key): arrays for key, arrays in spec[phase][1]}
        assert derived == spec[phase][0] and parts.keys() == expected.keys(), phase
        assert all(parts[key][1] == _sha256(_stem(fx, key, ".npz")) and _same_arrays(parts[key][0], arrays)
                   for key, arrays in expected.items()), phase
    alarm = got["NULL_PLAN"][1][("NULL_PLAN", *SETUP)][0]["alarm"]
    tail = got["HOLD"][1][(*HOLD_COHORT, 200)][0]["path_index"]
    assert alarm.dtype == np.bool_ and alarm.shape == (200, 3 * (1 + (status == DISTINCT)))
    assert tail.dtype.kind == "i" and tail.tolist() == list(range(200, 260)) and len(got["HOLD"][1]) == 3


def test_stages_refuse_alt_and_out_of_order_phases_before_any_file_probe(tmp_path, monkeypatch):
    audit = _audit()
    inputs = audit._Inputs(sealed=None)
    fx = _smoke_staging(tmp_path, _smoke_spec(ALIAS))
    with _canaries(monkeypatch, fx) as probes:
        stages = audit._Stages(fx["staging"], inputs)
        for accepted, refused in ORDER:
            if accepted is not None:
                stages.phase(accepted)
            state = len(probes["seen"]), dict(inputs.sha), copy.deepcopy(stages.records), dict(stages.local)
            for phase in refused:
                with pytest.raises(audit.AuditError):
                    stages.phase(phase)
                assert (len(probes["seen"]), inputs.sha, stages.records, stages.local) == state, phase
    assert probes["refused"] == [] and list(stages.records) == list(PRE_ALT)


@pytest.mark.parametrize("target", ["design", "record", "sidecar", "payload"])
def test_stages_refuse_a_t7_artifact_at_the_byte_bound_before_opening_it(tmp_path, monkeypatch, target):
    audit = _audit()
    inputs = audit._Inputs(sealed=None)
    fx, key = _smoke_staging(tmp_path, _smoke_spec(ALIAS)), ["DEV_NULL", SMOKE[0], *SETUP]
    path = {"design": fx["staging"] / "design.json", "record": fx["staging"] / "phases" / "DEV.json",
            "sidecar": _stem(fx, key, ".json"), "payload": _stem(fx, key, ".npz")}[target]
    os.truncate(path, MAX_BYTES)
    assert path.stat().st_size == MAX_BYTES
    with _canaries(monkeypatch, fx) as probes:
        if target == "design":
            with pytest.raises(audit.AuditError):
                audit._Stages(fx["staging"], inputs)
        else:
            stages = audit._Stages(fx["staging"], inputs)
            stages.phase("SETUP")
            with pytest.raises(audit.AuditError):
                stages.phase("DEV")
            assert list(stages.records) == ["SETUP"]
    assert probes["refused"] == [] and "staging/" + path.relative_to(fx["staging"]).as_posix() not in inputs.sha
    assert not [label for kind, label in probes["seen"] if kind == "open" and Path(label).name == path.name]


@pytest.mark.parametrize("case", ["tag", "schema", "source"])
def test_stages_refuse_a_foreign_tag_schema_or_stale_source_at_construction(tmp_path, monkeypatch, case):
    audit, desc = _audit(), _smoke_desc()
    inputs = audit._Inputs(sealed=None)
    name = "experiments/pca_info_online.py"
    if case == "schema":
        desc["schema_version"] = "pca_info_online/1"
    elif case == "source":
        desc["code"][name] = _flip(desc["code"][name])
    fx = _smoke_staging(tmp_path, {}, desc)
    staging = fx["staging"].rename(fx["staging"].with_name("0" * 16)) if case == "tag" else fx["staging"]
    with _canaries(monkeypatch, fx) as probes:
        with pytest.raises(audit.AuditError):
            audit._Stages(staging, inputs)
    assert probes["refused"] == []
    assert not any(label.startswith(("staging/phases/", "staging/partitions/")) for label in inputs.sha)


@pytest.mark.parametrize("case", sorted(SMOKE_TAMPERS))
def test_stages_refuse_rehashed_stale_or_off_inventory_inputs_at_their_phase(tmp_path, monkeypatch, case):
    audit = _audit()
    inputs = audit._Inputs(sealed=None)
    status, phase, edit_spec, edit_files = SMOKE_TAMPERS[case]
    spec = _smoke_spec(status)
    if edit_spec is not None:
        edit_spec(spec)
    fx = _smoke_staging(tmp_path, spec)
    if edit_files is not None:
        edit_files(fx)
    before = PRE_ALT[:PRE_ALT.index(phase)]
    with _canaries(monkeypatch, fx) as probes:
        stages = audit._Stages(fx["staging"], inputs)
        for prior in before:
            stages.phase(prior)
        with pytest.raises(audit.AuditError):
            stages.phase(phase)
    assert probes["refused"] == [] and list(stages.records) == list(before)


SETUP_RTOL, SETUP_ATOL = 5e-10, 1e-11
SETUP_ONLY = ("SETUP",)
SETUP_KEY = (*SETUP, "RESIDUAL")
UNIVERSE = list(range(2, 22))
SIGNS = [list(signs) for signs in itertools.product((-1, 1), repeat=4)]
STATS = ("min", "mean", "max")
ALIGNED, INCONCLUSIVE = "GEOMETRY_ALIGNED", "DESIGN_CONTROL_INCONCLUSIVE"
SETUP_PRODUCER = ((pio, ("population_frame", "null_returns", "fit_record", "setup_bundle", "setup_phase",
                         "_setup_metadata", "_setup_parameters", "_setup_cache", "_frozen_record", "head_geometry",
                         "_head_fractions", "projection_diagnostics", "population_drift", "spectral_baselines",
                         "design_id")),
                  (pio.pdb, ("fit_basis", "cpv90", "kl_mean", "q_plugin", "array_sha256", "sha16", "canon")),
                  (pio.pdb.sim, ("t_innov",)))


@functools.lru_cache(maxsize=None)
def _setup_source():
    cfg, desc = _smoke_cfg(), _smoke_desc()
    V, lam = pio.population_frame(cfg, "smoke", SETUP[1])
    frame = {"V": V, "lam": lam, "mean": np.zeros(SETUP[1])}
    rows = pio.null_returns(desc, frame, ("fit", SMOKE[0], *SETUP))
    fit = pio.fit_record(rows, desc["science"]["parameters"]["K"])
    fit = {name: fit[name] for name in ("V", "lam", "mean")}
    return frame, rows, fit, pio._setup_metadata(desc, frame, fit, list(SETUP))


def _setup_inputs():
    frame, rows, fit, meta = copy.deepcopy(_setup_source())
    return frame, rows, fit, json.loads(_canon(meta))


def _setup_spec(frame, fit, meta):
    keys = (["frame", SMOKE[0], SETUP[1]], ["fit", SMOKE[0], *SETUP])
    return {"SETUP": [{"setups": {SETUP_NAME: meta}}, [[keys[0], dict(frame)], [keys[1], dict(fit)]]]}


def _array_sha(record):
    digest = hashlib.sha256()
    for name in ("V", "lam", "mean"):
        array = np.ascontiguousarray(record[name], dtype=np.float64)
        digest.update(f"{array.shape}|".encode())
        digest.update(array.tobytes())
    return digest.hexdigest()


def _setup_id(did, frame, fit):
    identity = {"design_id": did, "arm": ARM, "N": SETUP[1], "fit_id": SETUP[2], "application": "RESIDUAL",
                "universe_pcs": UNIVERSE, "basis_sha": _array_sha(frame), "fit_hash": _array_sha(fit)}
    return hashlib.sha256(_canon(identity)).hexdigest()[:16]


def _classified(geometry, kappa):
    aligned = geometry["all_I_E_positive"] and geometry["summary"]["f_E"]["min"] >= kappa
    return ALIGNED if aligned else INCONCLUSIVE


def _close(got, expected):
    return np.shape(got) == np.shape(expected) and np.allclose(got, expected, rtol=SETUP_RTOL, atol=SETUP_ATOL)


def _assert_head(got, expected):
    assert set(got) == set(expected) and got["support"] == expected["support"] == [2, 3, 4, 5]
    assert got["signs"] == expected["signs"] == SIGNS and got["all_I_E_positive"] is True
    for name in ("I_E", "I_P4", "f_E", "f_pop"):
        assert len(got[name]) == len(SIGNS) and _close(got[name], expected[name]), name
    for name in ("f_E", "f_pop"):
        assert _close([got["summary"][name][s] for s in STATS], [expected["summary"][name][s] for s in STATS]), name


def _phase_spy(monkeypatch, audit):
    calls, phase = [], audit._Stages.phase

    def spy(self, name):
        calls.append([name, False])
        result = phase(self, name)
        calls[-1][1] = True
        return result

    monkeypatch.setattr(audit._Stages, "phase", spy)
    return calls


@contextlib.contextmanager
def _setup_producer_trapped(monkeypatch):
    touched = []

    def trap(label):
        def refuse(*args, **kwargs):
            touched.append(label)
            raise AssertionError(f"the SETUP replay reached {label}")
        return refuse

    with monkeypatch.context() as m:
        for owner, names in SETUP_PRODUCER:
            for name in names:
                m.setattr(owner, name, trap(f"{owner.__name__}.{name}"))
        yield touched


def _false_center(desc, frame, fit, meta):
    fit = {**fit, "mean": fit["mean"].copy()}
    fit["mean"][7] += 1e-6
    return fit, json.loads(_canon(pio._setup_metadata(desc, frame, fit, list(SETUP))))


def _false_label(desc, frame, fit, meta):
    meta["information_basis"] = "EXACT_ADDITIVE_KL"
    return fit, meta


def _false_profile(desc, frame, fit, meta):
    head = meta["applications"]["RESIDUAL"]["head"]
    geometry, istar = head["geometry"], desc["science"]["parameters"]["I_star"]
    geometry["I_P4"][5] *= 1 + 1e-6
    geometry.update(zip(("f_E", "f_pop", "summary"), pio._head_fractions(geometry["I_E"], geometry["I_P4"], istar)))
    head["status"] = _classified(geometry, head["kappa_geo"])
    return fit, json.loads(_canon(meta))


def _false_status(desc, frame, fit, meta):
    head = meta["applications"]["RESIDUAL"]["head"]
    head["status"] = INCONCLUSIVE if head["status"] == ALIGNED else ALIGNED
    return fit, meta


SETUP_FALSE = {"fit_null_center": _false_center, "proxy_label": _false_label, "head_profile": _false_profile,
               "head_status": _false_status}


def test_setup_replays_the_producer_t7_smoke_setup_read_through_the_staged_setup_phase(tmp_path, monkeypatch):
    audit = _audit()
    replay, desc = audit._setup, _smoke_desc()
    frame, rows, fit, meta = _setup_inputs()
    params, kappa = desc["science"]["parameters"], desc["science"]["head"]["kappa_geo"]
    app = meta["applications"]["RESIDUAL"]
    head, geometry = app["head"], app["head"]["geometry"]
    assert rows.shape == (params["T_fit"], SETUP[1]) and not frame["mean"].any() and meta["setup"] == list(SETUP)
    assert meta["information_basis"] == "GAUSSIAN_PROXY" and list(meta["applications"]) == ["RESIDUAL"]
    assert head["kappa_geo"] == kappa and head["status"] in (ALIGNED, INCONCLUSIVE)
    assert head["status"] == _classified(geometry, kappa) and geometry["signs"] == SIGNS
    fx = _smoke_staging(tmp_path, _setup_spec(frame, fit, meta))
    did, staging = fx["did"], fx["staging"]
    sid = _setup_id(did, frame, fit)
    staged = json.loads((staging / "phases" / "SETUP.json").read_bytes())
    assert meta["design_id"] == did and (meta["basis_sha"], meta["fit_hash"], app["setup_id"]) == (
        _array_sha(frame), _array_sha(fit), sid)
    assert staged["derived"] == {"setups": {SETUP_NAME: meta}}
    assert staged["derived"]["setups"][SETUP_NAME]["information_basis"] == "GAUSSIAN_PROXY"
    inputs, calls = audit._Inputs(sealed=None), _phase_spy(monkeypatch, audit)
    with _canaries(monkeypatch, fx) as probes, _setup_producer_trapped(monkeypatch) as touched:
        stages = audit._Stages(staging, inputs)
        result = replay(stages)
    ledger = _ledger(fx, SETUP_ONLY)
    assert touched == [] and probes["refused"] == [] and calls == [["SETUP", True]]
    assert not _strays(probes["seen"], staging, _files(fx, SETUP_ONLY))
    assert {label: inputs.sha.get(label) for label in ledger} == ledger
    assert set(inputs.sha) - set(ledger) <= LEGACY_SOURCE
    assert stages.records == {"SETUP": staged} and stages.local == {
        label[8:]: {"status": "LOCAL_HASHED_ONLY", "sha256": digest}
        for label, digest in ledger.items() if label.endswith(".npz")}
    assert type(result) is tuple and len(result) == 3
    models, by_app, heads = result
    assert list(models) == [SETUP] and len(models[SETUP]) == 2
    assert _same_arrays(models[SETUP][0], frame) and _same_arrays(models[SETUP][1], fit)
    assert list(by_app) == [SETUP_KEY] and list(heads) == [sid]
    got = by_app[SETUP_KEY]
    assert got["universe"] == UNIVERSE and got["setup_id"] == sid and got["baselines"] == app["baselines"]
    assert got["head"]["status"] == head["status"] and got["head"]["kappa_geo"] == kappa
    _assert_head(heads[sid], geometry)
    _assert_head(got["head"]["geometry"], geometry)


@pytest.mark.parametrize("case", sorted(SETUP_FALSE))
def test_setup_refuses_rehashed_false_center_or_metadata_after_structural_admission(tmp_path, monkeypatch, case):
    audit = _audit()
    replay, desc = audit._setup, _smoke_desc()
    frame, _, fit, meta = _setup_inputs()
    true_meta = _setup_inputs()[3]
    fit, meta = SETUP_FALSE[case](desc, frame, fit, meta)
    fx = _smoke_staging(tmp_path, _setup_spec(frame, fit, meta))
    staged = json.loads((fx["staging"] / "phases" / "SETUP.json").read_bytes())
    app = meta["applications"]["RESIDUAL"]
    assert meta != true_meta and staged["derived"] == {"setups": {SETUP_NAME: meta}}
    assert staged["phase_digest"] == _phase_sha(staged) and meta["design_id"] == fx["did"]
    assert (meta["basis_sha"], meta["fit_hash"], app["setup_id"]) == (
        _array_sha(frame), _array_sha(fit), _setup_id(fx["did"], frame, fit))
    assert (meta["fit_hash"] != true_meta["fit_hash"]) == (case == "fit_null_center")
    inputs, calls = audit._Inputs(sealed=None), _phase_spy(monkeypatch, audit)
    with _canaries(monkeypatch, fx) as probes, _setup_producer_trapped(monkeypatch) as touched:
        stages = audit._Stages(fx["staging"], inputs)
        with pytest.raises(audit.AuditError):
            replay(stages)
    assert touched == [] and probes["refused"] == [] and calls == [["SETUP", True]]
    assert list(stages.records) == ["SETUP"] and stages.records["SETUP"] == staged


DEV_GRID, PRIOR_GRID = [1, 2, 4, 8, 16, 20], [1, 4, 16, 64]
DEV_CHOICES = {"d_dev", "s2_dev", "qualification", "d_candidates", "s2_candidates"}
DEPTH_ROW, POLICY_ROW = {"d", "s2", "h", "r", "alarms", "rmst_by_family", "J"}, {"h", "r", "alarms", "rmst_by_family"}
STRONG, WEAK, NOISE2 = 3.0, 0.08, 0.0101
SUPPORTS = {"F0_ISOTROPIC_RESIDUAL": list(range(20)), "F1_TAIL_RESIDUAL": [16, 17, 18, 19],
            "F2_STRUCTURED_RESIDUAL": [1, 7, 15, 19]}
DEV_PRODUCER = ((pio, ("dev_choices", "_dev_candidate", "_dev_grid", "_s2_dev_setup", "_dev_choice_check",
                       "common_prior", "frozen_policy", "gamma_sensitivity_policy", "nonoracle_scan", "oracle_scan",
                       "nonoracle_masks", "online_masks", "best_sets", "masked_scan", "cost_vectors", "affine_ols",
                       "mixture_cost")),
                (pio.pdb, ("rank_threshold", "predictive_rank", "mixture_cost", "canon", "sha16", "array_sha256")))


def _tie_batches():
    dev = _smoke_spec()["DEV"][1]
    return dev[0][1]["Y"], {key[-1]: arrays["Y"] for key, arrays in dev if key[0] == "DEV_ALT"}


def _sine_batches():
    i, t, k = np.ogrid[:39, :250, :20]
    alts = {family: np.zeros((4, 250, 20)) for family in FAMILIES}
    for family, axes in SUPPORTS.items():
        alts[family][:, :, axes] = STRONG
    alts["F_HEAD_RESIDUAL"][:, :, 0] = WEAK
    return np.sin(i + 3 * t + 7 * k) / 10, alts


def _fresh(null, alts):
    return null.copy(), {family: Y.copy() for family, Y in alts.items()}


def _band(width, s2):
    floor = -0.5 * width * np.log1p(s2)
    return floor, floor + width * s2 * NOISE2 / (2.0 * (1.0 + s2)) + 1e-12


def _scored(row, fields):
    rmst = row["rmst_by_family"]
    assert set(row) == fields and set(rmst) == set(FAMILIES) and type(row["h"]) is float and np.isfinite(row["h"])
    assert type(row["r"]) is int and row["r"] == 1 and type(row["alarms"]) is int and 0 <= row["alarms"] <= 1
    assert all(type(v) is float and 1.0 <= v <= 250.0 for v in rmst.values())
    return [rmst[family] for family in FAMILIES]


def _assert_choices(choices, s2):
    assert set(choices) == DEV_CHOICES and choices["qualification"] == "COMMON_NOMINAL_ALPHA_DEV"
    d_rows, s2_rows = choices["d_candidates"], choices["s2_candidates"]
    assert [c["d"] for c in d_rows] == DEV_GRID and all(type(c["d"]) is int for c in d_rows)
    assert _close([c["s2"] for c in d_rows], [s2] * len(DEV_GRID))
    assert _close([c["s2"] for c in s2_rows], [m * s2 for m in PRIOR_GRID])
    for c in d_rows:
        assert _close(c["J"], sum(_scored(c, DEPTH_ROW)) / len(FAMILIES)), c["d"]
    for c in s2_rows:
        assert set(c) == {"s2", "policies", "J"} and set(c["policies"]) == set(P_CONF)
        values = [v for label in P_CONF for v in _scored(c["policies"][label], POLICY_ROW)]
        assert len(values) == len(P_CONF) * len(FAMILIES) and _close(c["J"], sum(values) / len(values)), c["s2"]
    assert type(choices["d_dev"]) is int and type(choices["s2_dev"]) is float
    assert choices["d_dev"] == min(d_rows, key=lambda c: (c["J"], c["d"]))["d"]
    assert choices["s2_dev"] == min(s2_rows, key=lambda c: (c["J"], c["s2"]))["s2"]


def _tie_expect(choices, s2):
    _assert_choices(choices, s2)
    assert choices["d_dev"] == DEV_GRID[0] and choices["s2_dev"] == choices["s2_candidates"][0]["s2"]
    for c in choices["d_candidates"]:
        assert c["alarms"] == 0 and _close(c["h"], -0.5 * c["d"] * np.log1p(s2)) and _close(c["J"], 1.0)
        assert _close(list(c["rmst_by_family"].values()), [1.0] * len(FAMILIES)), c["d"]
    for m, c in zip(PRIOR_GRID, choices["s2_candidates"]):
        assert _close(c["J"], 1.0), m
        for label in P_CONF:
            row = c["policies"][label]
            assert row["alarms"] == 0 and _close(row["h"], -0.5 * (20 if label == "FULL_K" else 1) * np.log1p(m * s2))
            assert _close(list(row["rmst_by_family"].values()), [1.0] * len(FAMILIES)), (m, label)


def _sine_expect(choices, s2):
    _assert_choices(choices, s2)
    assert choices["d_dev"] == 20
    for c in choices["d_candidates"]:
        d, rmst = c["d"], c["rmst_by_family"]
        low, high = _band(d, s2)
        want = {"F0_ISOTROPIC_RESIDUAL": 1.0, "F1_TAIL_RESIDUAL": 1.0 if d == 20 else 250.0,
                "F2_STRUCTURED_RESIDUAL": 1.0 if d >= 2 else 250.0}
        assert low < c["h"] <= high and all(_close(rmst[f], v) for f, v in want.items()), d
        if d >= 2:
            assert _close(rmst["F_HEAD_RESIDUAL"], 250.0) and _close(c["J"], 63.25 if d == 20 else 125.5), d
    for m, c in zip(PRIOR_GRID, choices["s2_candidates"]):
        rows = c["policies"]
        assert _close(rows["ONLINE_INFO_MIX_W128"]["h"], rows["ONLINE_PREFIX_MIX_W128"]["h"]), m
        assert _close(rows["FULL_K"]["rmst_by_family"]["F_HEAD_RESIDUAL"], 250.0), m
        for label in P_CONF:
            low, high = _band(20 if label == "FULL_K" else 1, m * s2)
            assert low < rows[label]["h"] <= high, (m, label)
            assert _close(rows[label]["rmst_by_family"]["F0_ISOTROPIC_RESIDUAL"], 1.0), (m, label)
    for label in P_CONF:
        assert len({c["policies"][label]["h"] for c in choices["s2_candidates"]}) == len(PRIOR_GRID), label
    assert len({c["J"] for c in choices["s2_candidates"]}) > 1


def _assert_parity(got, ref):
    assert (got["d_dev"], got["s2_dev"], got["qualification"]) == (ref["d_dev"], ref["s2_dev"], ref["qualification"])
    assert len(got["d_candidates"]) == len(ref["d_candidates"]) and len(got["s2_candidates"]) == len(
        ref["s2_candidates"])
    tops = list(zip(got["d_candidates"], ref["d_candidates"])) + list(zip(got["s2_candidates"],
                                                                          ref["s2_candidates"]))
    rows = list(zip(got["d_candidates"], ref["d_candidates"])) + [
        (g["policies"][label], r["policies"][label]) for g, r in zip(got["s2_candidates"], ref["s2_candidates"])
        for label in P_CONF]
    for g, r in tops:
        assert (g.get("d"), g["s2"]) == (r.get("d"), r["s2"]) and _close(g["J"], r["J"]), r["s2"]
    for g, r in rows:
        assert (g["r"], g["alarms"]) == (r["r"], r["alarms"]) and _close(g["h"], r["h"])
        assert _close([g["rmst_by_family"][f] for f in FAMILIES], [r["rmst_by_family"][f] for f in FAMILIES])


@contextlib.contextmanager
def _dev_producer_trapped(monkeypatch):
    touched = []

    def trap(label):
        def refuse(*args, **kwargs):
            touched.append(label)
            raise AssertionError(f"the DEV choice replay reached {label}")
        return refuse

    with monkeypatch.context() as m:
        for owner, names in DEV_PRODUCER:
            for name in names:
                m.setattr(owner, name, trap(f"{owner.__name__}.{name}"))
        yield touched


DEV_CASES = {"all_tied": (_tie_batches, _tie_expect), "sine_discriminating": (_sine_batches, _sine_expect)}


@pytest.mark.parametrize("case", sorted(DEV_CASES))
def test_dev_choices_replays_the_t7_depth_and_prior_grids_under_the_smallest_tie_rule(monkeypatch, case):
    audit, desc = _audit(), _smoke_desc()
    params, dev, sizes = desc["science"]["parameters"], desc["science"]["dev"], desc["sizes"]
    assert desc["schema_version"] == SCHEMA and (sizes["DEV_NULL"], sizes["DEV_ALT"]) == (39, 4)
    assert (params["H"], params["K"], params["alpha"]) == (250, 20, 0.05) and dev["select_s2"] is True
    assert sorted(dev["d_grid"]) == DEV_GRID and sorted(dev["s2_grid"]) == PRIOR_GRID
    build, expect = DEV_CASES[case]
    null, alts = build()
    assert null.shape == (39, 250, 20) and list(alts) == list(FAMILIES)
    assert all(Y.dtype == np.float64 and np.isfinite(Y).all() for Y in (null, *alts.values()))
    assert all(Y.shape == (4, 250, 20) for Y in alts.values())
    s2 = 2.0 * np.log(250 / 0.05) / (250 * 20)
    ref = pio.dev_choices(desc, *_fresh(null, alts))
    expect(ref, s2)
    kernel = audit._dev_choices
    with _isolated(monkeypatch) as io_touched, _dev_producer_trapped(monkeypatch) as touched:
        got = kernel(copy.deepcopy(desc), *_fresh(null, alts))
    assert touched == [] and io_touched == []
    expect(got, s2)
    _assert_parity(got, ref)


DEV_PHASES = ("SETUP", "DEV")
DEV_NAME = json.dumps([*SETUP, "RESIDUAL"], separators=(",", ":"))
DEV_CELL = {"applicability", "setup_id", "library", "choices", "s2_status", "dev_calibration_ids", "policies", "dev_id",
            "s2_common", "multiplier"}
LATER_DECOYS = {"CAL.json", "NULL_PLAN.json", "HOLD.json"}
FORGED_FAMILY = FAMILIES[1]
DEV_STAGE_PRODUCER = ((pio, ("dev_phase", "dev_library_cache", "dev_library_block", "dev_qbar", "_dev_derived",
                             "_dev_reload", "_dev_row", "_dev_calibration_id", "_dev_scores", "_library_q",
                             "policy_rule", "direction_information", "direction_draws", "path_scores",
                             "score_path_batch", "_score_requests", "exact_scores", "_partition_rows",
                             "_verify_partition", "_load_phase", "phase_record")),)


@functools.lru_cache(maxsize=None)
def _dev_source():
    desc, (frame, _, fit, _) = _smoke_desc(), _setup_inputs()
    campaign, setup, sizes = SMOKE[0], list(SETUP), desc["sizes"]
    lib = {family: pio.dev_library_block(desc, frame, fit, setup, family)["q"] for family in FAMILIES}

    def path(role, i, delta=None):
        return pio.path_scores(desc, frame, fit, "RESIDUAL", ("path", campaign, *SETUP, role, i), delta)

    null, alts = np.stack([path("DEV_NULL", i) for i in range(sizes["DEV_NULL"])]), {}
    for family in FAMILIES:
        rows = []
        for i in range(sizes["DEV_ALT"]):
            meta = ("meta", campaign, *SETUP, "DEV_ALT", family, i)
            info = pio.direction_information(desc, frame, fit, setup, "RESIDUAL", meta)
            assert info["status"] == "SUPPORTED", meta
            rows.append(path("DEV_ALT", i, info["delta"]))
        alts[family] = np.stack(rows)
    return lib, null, alts, _canon(pio.dev_choices(desc, *_fresh(null, alts)))


def _dev_inputs():
    lib, null, alts, choices = _dev_source()
    return {f: q.copy() for f, q in lib.items()}, null.copy(), {f: Y.copy() for f, Y in alts.items()}, json.loads(choices)


def _dev_parts(lib, null, alts):
    campaign = SMOKE[0]
    return [[["DEV_NULL", campaign, *SETUP], {"Y": null}]] + [
        [[role, campaign, *SETUP, family], {"q": lib[family]} if role == "DEV_LIB" else {"Y": alts[family]}]
        for role in ("DEV_LIB", "DEV_ALT") for family in FAMILIES]


def _sha16(obj):
    return hashlib.sha256(_canon(obj)).hexdigest()[:16]


def _qbar_sha(values):
    qbar = np.ascontiguousarray(values, dtype=np.float64)
    return hashlib.sha256(f"{qbar.shape}|".encode() + qbar.tobytes()).hexdigest()


def _dev_identity(cell):
    library, choices = cell["library"], cell["choices"]
    return _sha16({"setup_id": cell["setup_id"], "dev_library_id": library["dev_library_id"],
                   "qbar_sha": library["qbar_sha"], "d_dev": choices["d_dev"], "s2_dev": choices["s2_dev"],
                   "dev_calibration_ids": cell["dev_calibration_ids"], "s2_common": cell["s2_common"],
                   "multiplier": cell["multiplier"]})


def _producer_dev_derived(fx, meta, lib, choices):
    desc, did, staging = fx["desc"], fx["did"], fx["staging"]
    upstream = {"SETUP": json.loads((staging / "phases" / "SETUP.json").read_bytes())["phase_digest"]}
    batch = sorted((["DEV_LIB", SMOKE[0], *SETUP, family] for family in FAMILIES), key=_canon)
    rows, sid = pio._partition_rows(staging, did, upstream, batch), meta["applications"]["RESIDUAL"]["setup_id"]
    qbar, pairs = pio.dev_qbar(desc, lib), [[pio.pdb.canon(row["key"]), row["sha256"]] for row in rows]
    handoff = {"setup_id": sid, "partitions": rows, "qbar": qbar.tolist(), "qbar_sha": pio.pdb.array_sha256(qbar),
               "dev_library_id": pio.pdb.sha16({"setup_id": sid, "partitions": pairs})}
    derived = pio._dev_derived(desc, staging, did, upstream, {SETUP_NAME: list(SETUP)},
                               {SETUP_NAME: meta["applications"]}, {SETUP_NAME: handoff}, {SETUP_NAME: choices})
    return json.loads(_canon(derived))


def _forge_row0(lib):
    q = lib[FORGED_FAMILY]
    assert q[0].max() > 0
    q[0, int(q[0].argmax())] *= 1 + 1e-6


def _flip_s2_status(desc, cell):
    cell["s2_status"] = DISTINCT if cell["s2_status"] == ALIAS else ALIAS


def _other_s2_branch(desc, cell):
    primary = cell["policies"]["PRIMARY"]
    if cell["s2_status"] == DISTINCT:
        forged = copy.deepcopy(primary)
    else:
        forged = {label: pio._dev_row(pio.policy_rule(desc, label, s2_sensitivity=True)["policy_rule_id"], "RUNNABLE",
                                      row["subset"], cell["s2_common"]) for label, row in primary.items()}
    forged = json.loads(_canon(forged))
    assert forged != cell["policies"]["S2_DEV"]
    cell["policies"]["S2_DEV"] = forged


DEV_FALSE = {"library_row0_seed": (_forge_row0, None), "s2_status_alias_flip": (None, _flip_s2_status),
             "s2_policy_identity_branch": (None, _other_s2_branch)}


def _dev_fixture(root, case=None):
    frame, _, fit, meta = _setup_inputs()
    lib, null, alts, choices = _dev_inputs()
    edit_lib, edit_cell = DEV_FALSE[case] if case is not None else (None, None)
    if edit_lib is not None:
        edit_lib(lib)
    spec = {**_setup_spec(frame, fit, meta), "DEV": [_dev(DISTINCT)["DEV"]["derived"], _dev_parts(lib, null, alts)]}
    fx = _smoke_staging(root, spec)
    derived = _producer_dev_derived(fx, meta, lib, choices)
    if edit_cell is not None:
        edit_cell(fx["desc"], derived["setups"][SETUP_NAME]["RESIDUAL"])
    path = fx["staging"] / "phases" / "DEV.json"
    record = {**json.loads(path.read_bytes()), "derived": derived}
    record["phase_digest"] = _phase_sha(record)
    path.write_bytes(_canon(record) + b"\n")
    spec["DEV"][0] = derived
    fx["decoys"] |= LATER_DECOYS
    return fx, record, {"meta": meta, "lib": lib, "null": null, "alts": alts, "choices": choices}


def _structurally_admitted(audit, fx, record):
    stages = audit._Stages(fx["staging"], audit._Inputs(sealed=None))
    stages.phase("SETUP")
    derived, parts = stages.phase("DEV")
    assert derived == record["derived"] and stages.records["DEV"] == record
    assert set(parts) == {tuple(key) for key, _ in fx["spec"]["DEV"][1]}


def _assert_dev_cell(record, cell, sid, lib):
    derived, choices, library, policies = record["derived"], cell["choices"], cell["library"], cell["policies"]
    prior, m = 2.0 * np.log(250 / 0.05) / (250 * 20), cell["multiplier"]
    rows = [row for row in record["partitions"] if row["key"][0] == "DEV_LIB"]
    pairs = [[_canon(row["key"]).decode(), row["sha256"]] for row in rows]
    assert derived == {"setups": {SETUP_NAME: {"RESIDUAL": cell}}, "dev_ids": {DEV_NAME: cell["dev_id"]}}
    assert set(cell) == DEV_CELL and cell["applicability"] == "SELECTED" and cell["setup_id"] == sid
    assert set(library) == {"setup_id", "partitions", "qbar", "qbar_sha", "dev_library_id"} and len(rows) == 4
    assert library["setup_id"] == sid and library["partitions"] == rows and library["qbar_sha"] == _qbar_sha(
        library["qbar"]) and library["dev_library_id"] == _sha16({"setup_id": sid, "partitions": pairs})
    assert _close(library["qbar"], np.mean([lib[family].mean(axis=0) for family in FAMILIES], axis=0))
    _assert_choices(choices, prior)
    assert type(m) is int and m in PRIOR_GRID and _close(cell["s2_common"], prior)
    assert m * cell["s2_common"] == choices["s2_dev"] and cell["s2_status"] == (ALIAS if m == 1 else DISTINCT)
    assert set(policies) == {"PRIMARY", "GAMMA_M", "S2_DEV"} and policies["GAMMA_M"] == {}
    assert set(policies["PRIMARY"]) == set(policies["S2_DEV"]) == set(P_CONF)
    for label in P_CONF:
        base, chosen = policies["PRIMARY"][label], policies["S2_DEV"][label]
        assert (base["s2"], chosen["s2"], chosen["subset"]) == (cell["s2_common"], choices["s2_dev"], base["subset"])
        assert (chosen == base) == (m == 1), label
        for row in (base, chosen):
            identity = {key: row[key] for key in ("policy_rule_id", "subset", "prior", "s2")}
            assert row["status"] == "RUNNABLE" and row["policy_id"] == _sha16(identity), label
    ids = cell["dev_calibration_ids"]
    assert ids == sorted(set(ids)) and len(ids) == len(DEV_GRID) + len(PRIOR_GRID) * len(P_CONF)
    assert cell["dev_id"] == _dev_identity(cell)


def _assert_forged(case, desc, cell, lib):
    true_lib, _, _, true_choices = _dev_inputs()
    implied = ALIAS if cell["multiplier"] == 1 else DISTINCT
    aliased = cell["policies"]["S2_DEV"] == cell["policies"]["PRIMARY"]
    assert cell["choices"] == true_choices and cell["dev_id"] == _dev_identity(cell)
    if case == "library_row0_seed":
        forged, true = lib[FORGED_FAMILY], true_lib[FORGED_FAMILY]
        assert np.array_equal(forged[1:], true[1:]) and not np.array_equal(forged[0], true[0])
        assert cell["library"]["qbar_sha"] == _qbar_sha(cell["library"]["qbar"]) != _qbar_sha(
            pio.dev_qbar(desc, true_lib))
        assert cell["s2_status"] == implied and aliased == (implied == ALIAS)
    else:
        assert (cell["s2_status"] == implied) == (case != "s2_status_alias_flip")
        assert (aliased == (implied == ALIAS)) == (case != "s2_policy_identity_branch")


def _choice_spy(monkeypatch, audit):
    calls, kernel = [], audit._dev_choices
    signature = inspect.signature(kernel)

    def spy(*args, **kwargs):
        bound = copy.deepcopy(dict(signature.bind(*args, **kwargs).arguments))
        result = kernel(*args, **kwargs)
        calls.append((bound, result))
        return result

    monkeypatch.setattr(audit, "_dev_choices", spy)
    return calls


@contextlib.contextmanager
def _dev_replay_trapped(monkeypatch):
    touched = []

    def trap(label):
        def refuse(*args, **kwargs):
            touched.append(label)
            raise AssertionError(f"the staged DEV replay reached {label}")
        return refuse

    with monkeypatch.context() as m:
        for owner, names in (*SETUP_PRODUCER, *DEV_PRODUCER, *DEV_STAGE_PRODUCER):
            for name in names:
                m.setattr(owner, name, trap(f"{owner.__name__}.{name}"))
        yield touched


def test_dev_replays_the_staged_t7_smoke_dev_phase_into_its_independently_verified_residual_cell(
        tmp_path, monkeypatch):
    audit = _audit()
    fx, record, fixture = _dev_fixture(tmp_path)
    desc, staging, cell = fx["desc"], fx["staging"], record["derived"]["setups"][SETUP_NAME]["RESIDUAL"]
    setup = json.loads((staging / "phases" / "SETUP.json").read_bytes())
    sid = fixture["meta"]["applications"]["RESIDUAL"]["setup_id"]
    assert record["upstream"] == {"SETUP": setup["phase_digest"]} and record["phase_digest"] == _phase_sha(record)
    assert cell["choices"] == fixture["choices"]
    _assert_dev_cell(record, cell, sid, fixture["lib"])
    _structurally_admitted(audit, fx, record)
    inputs, calls = audit._Inputs(sealed=None), _phase_spy(monkeypatch, audit)
    kernel = _choice_spy(monkeypatch, audit)
    with _canaries(monkeypatch, fx) as probes, _dev_replay_trapped(monkeypatch) as touched:
        stages = audit._Stages(staging, inputs)
        models, apps, _ = audit._setup(stages)
        result = audit._dev(stages, models, apps)
    ledger = _ledger(fx, DEV_PHASES)
    assert touched == [] and probes["refused"] == [] and calls == [["SETUP", True], ["DEV", True]]
    assert not _strays(probes["seen"], staging, _files(fx, DEV_PHASES))
    assert {label: inputs.sha.get(label) for label in ledger} == ledger
    assert set(inputs.sha) - set(ledger) <= LEGACY_SOURCE
    assert stages.records == {"SETUP": setup, "DEV": record} and stages.local == {
        label[8:]: {"status": "LOCAL_HASHED_ONLY", "sha256": digest}
        for label, digest in ledger.items() if label.endswith(".npz")}
    assert len(kernel) == 1
    bound, replayed = kernel[0]
    alts = bound["Y_alt_by_family"]
    assert bound["desc"] == desc and np.array_equal(bound["Y_null"], fixture["null"]) and set(alts) == set(FAMILIES)
    assert all(np.array_equal(alts[family], fixture["alts"][family]) for family in FAMILIES)
    _assert_parity(replayed, cell["choices"])
    exact = sorted(DEV_CELL - {"choices"})
    assert type(result) is dict and set(result) == DEV_CELL
    assert _canon({key: result[key] for key in exact}) == _canon({key: cell[key] for key in exact})
    _assert_parity(result["choices"], cell["choices"])
    assert list(models) == [SETUP] and result["setup_id"] == result["library"]["setup_id"] == apps[SETUP_KEY][
        "setup_id"] == sid


@pytest.mark.parametrize("case", sorted(DEV_FALSE))
def test_dev_refuses_a_rehashed_row0_seed_or_s2_policy_forgery_after_structural_admission(tmp_path, monkeypatch, case):
    audit = _audit()
    fx, record, fixture = _dev_fixture(tmp_path, case)
    cell = record["derived"]["setups"][SETUP_NAME]["RESIDUAL"]
    assert record["phase_digest"] == _phase_sha(record) and record["derived"]["dev_ids"] == {DEV_NAME: cell["dev_id"]}
    _assert_forged(case, fx["desc"], cell, fixture["lib"])
    _structurally_admitted(audit, fx, record)
    inputs, calls = audit._Inputs(sealed=None), _phase_spy(monkeypatch, audit)
    with _canaries(monkeypatch, fx) as probes, _dev_replay_trapped(monkeypatch) as touched:
        stages = audit._Stages(fx["staging"], inputs)
        models, apps, _ = audit._setup(stages)
        with pytest.raises(audit.AuditError):
            audit._dev(stages, models, apps)
    assert touched == [] and probes["refused"] == [] and calls == [["SETUP", True], ["DEV", True]]
    assert list(stages.records) == list(DEV_PHASES) and stages.records["DEV"] == record


CAL_PHASES = ("SETUP", "DEV", "CAL")
CAL_N, CAL_RANK, CAL_ALARMS = 200, 9, 9
CAL_PATH0 = ("path", SMOKE[0], *SETUP, "CAL_NULL", 0)
CAL_TARGET = ("S2_DEV", P_CONF[0])
CAL_WITNESS = frozenset({"group", "role", "index", "policy", "policy_id", "calibration_id", "maximum", "mask_sha256"})
CAL_FALSE = ("index0_maximum_rebuilt", "threshold_one_ulp")
CAL_PRODUCER = ((pio, ("cal_phase", "_cal_cells", "_cal_present", "_cal_row", "_cal_table", "_calibrate_ge",
                       "calibrate_nonoracle", "calibrate_oracle", "oracle_masks", "_scan_inputs", "_scan_result",
                       "export_calibration", "null_plan_phase", "hold_phase", "alt_phase", "publish")),
                (pio.pdb, ("min_calibration_n",)))


@functools.lru_cache(maxsize=None)
def _cal_source():
    desc, (frame, _, fit, _) = _smoke_desc(), _setup_inputs()
    return pio.path_scores(desc, frame, fit, "RESIDUAL", CAL_PATH0)


def _cal_column(m0, offset):
    boundary = m0 + 50.0 + offset
    top, low = m0 + 100.0 + offset + 0.25 * np.arange(9), m0 - 1.0 - 0.125 * np.arange(188)
    rest = np.concatenate([top, np.full(2, boundary), low])[(7 * np.arange(199)) % 199]
    return np.concatenate([[m0], rest]), boundary


def _ge_row(sid, pid, m, boundary):
    base = {"setup_id": sid, "policy_id": pid, "n_cal": CAL_N, "maxima_sha256": _qbar_sha(m)}
    return _sha16({**base, "rule": "GE"}), {**base, "h": float(np.nextafter(boundary, np.inf)), "r": CAL_RANK,
                                            "alarms": CAL_ALARMS}


def _cal_fixture(root, case=None):
    fx, dev, _ = _dev_fixture(root)
    desc, staging, cell = fx["desc"], fx["staging"], dev["derived"]["setups"][SETUP_NAME]["RESIDUAL"]
    sid, alpha, Y0 = cell["setup_id"], desc["science"]["parameters"]["alpha"], _cal_source().copy()
    assert cell["s2_status"] == DISTINCT and alpha == 0.05 and desc["sizes"]["CAL_NULL"] == CAL_N
    assert Y0.dtype == np.float64 and Y0.shape == (250, 20) and np.isfinite(Y0).all()
    cells, parts, true_rows, rows = pio._cal_cells(desc, "RESIDUAL", cell), [], {}, {}
    info = {"dev": cell, "dev_record": dev, "sid": sid, "groups": {}, "witness": {}, "boundary": {}, "staged": {},
            "true": {}, "target": None}
    for g, group in enumerate(GROUPS):
        key, arrays = _cal_key(SMOKE[0], group), {}
        frozen, info["groups"][group] = cell["policies"]["PRIMARY" if group == "COMMON" else "S2_DEV"], {}
        for p, label in enumerate(P_CONF):
            policy = frozen[label]
            pid = policy["policy_id"]
            (name, _, family, bundle), = [c for c in cells if c[1] == pid]
            assert name == "w_" + _sha16([pid, None]) and family is None and bundle["label"] == label
            scan = pio.nonoracle_scan(Y0[None], bundle)
            m0 = float(scan["W"][0].max())
            bits = np.ascontiguousarray(scan["mask_bits"][0], dtype=np.uint32)
            m, boundary = _cal_column(m0, 3 * g + p)
            cid, row = _ge_row(sid, pid, m, boundary)
            staged = m.copy()
            if (group, label) == CAL_TARGET:
                info["target"] = cid
                if case == "index0_maximum_rebuilt":
                    staged[0] = m0 + 1e-6 * (1.0 + abs(m0))
            scid, srow = _ge_row(sid, pid, staged, boundary)
            true_rows[cid], rows[scid], arrays[name] = row, srow, staged
            info["true"][cid], info["staged"][scid], info["boundary"][scid] = m, staged, boundary
            info["groups"][group][scid] = {**srow, "label": label, "s2": policy["s2"], "subset": policy["subset"]}
            info["witness"][scid] = {"group": group, "role": "CAL_NULL", "index": 0, "policy": label,
                                     "policy_id": pid, "calibration_id": scid, "maximum": m0,
                                     "mask_sha256": hashlib.sha256(bits.tobytes()).hexdigest()}
        parts.append([key, arrays])
    loaded = {_canon(key).decode(): arrays for key, arrays in parts}
    table = pio._cal_table({k: [c for c in cells if c[0] in arrays] for k, arrays in loaded.items()}, loaded,
                           dict.fromkeys(loaded, sid), dict.fromkeys(loaded, CAL_N), alpha,
                           lambda k, c, m: pio.pdb.rank_threshold(m, alpha, "GE"))
    assert _canon(table) == _canon({"rule": pio.CAL_RULE, "thresholds": rows})
    derived = json.loads(_canon(table))
    if case == "threshold_one_ulp":
        forged = derived["thresholds"][info["target"]]
        forged["h"] = float(np.nextafter(forged["h"], np.inf))
    setup = json.loads((staging / "phases" / "SETUP.json").read_bytes())
    record = _seal(fx, "CAL", derived, parts, {"SETUP": setup["phase_digest"], "DEV": dev["phase_digest"]})
    fx["spec"]["CAL"] = [derived, parts]
    for name in ("NULL_PLAN", "HOLD"):
        _put(staging / "phases" / f"{name}.json", _canon({"design_id": fx["did"], "phase": name}) + b"\n")
    fx["decoys"] = fx["decoys"] - {"CAL.json"}
    return fx, record, {**info, "true_rows": true_rows, "rows": rows, "table": table, "setup": setup}


def _cal_admitted(audit, fx, record):
    stages = audit._Stages(fx["staging"], audit._Inputs(sealed=None))
    stages.phase("SETUP")
    stages.phase("DEV")
    derived, parts = stages.phase("CAL")
    expected = fx["spec"]["CAL"][1]
    assert derived == record["derived"] and stages.records["CAL"] == record
    assert list(parts) == [tuple(key) for key, _ in expected]
    assert all(_same_arrays(parts[tuple(key)][0], arrays) for key, arrays in expected)


def _assert_cal_forged(case, record, info):
    true, staged, target = info["true_rows"], record["derived"]["thresholds"], info["target"]
    assert record["phase_digest"] == _phase_sha(record) and target in true
    if case == "threshold_one_ulp":
        row, forged = true[target], staged[target]
        assert set(staged) == set(true) and {cid for cid in true if staged[cid] != true[cid]} == {target}
        assert forged["h"] == float(np.nextafter(row["h"], np.inf)) and {**forged, "h": row["h"]} == row
        assert int((info["true"][target] >= forged["h"]).sum()) == row["alarms"]
    else:
        (moved,) = set(staged) - set(true)
        m, m_true = info["staged"][moved], info["true"][target]
        assert set(true) - set(staged) == {target} and record["derived"] == json.loads(_canon(info["table"]))
        assert np.array_equal(m[1:], m_true[1:]) and not _close(m[0], m_true[0])
        fields = ("policy_id", "h", "r", "alarms")
        assert {k: staged[moved][k] for k in fields} == {k: true[target][k] for k in fields}


@contextlib.contextmanager
def _cal_replay_trapped(monkeypatch, extra=()):
    touched, seeds, seed_sequence = [], [], np.random.SeedSequence

    def trap(label):
        def refuse(*args, **kwargs):
            touched.append(label)
            raise AssertionError(f"the independent CAL replay reached {label}")
        return refuse

    def spy(entropy=None, *args, **kwargs):
        seeds.append(tuple(entropy) if isinstance(entropy, (list, tuple)) else entropy)
        return seed_sequence(entropy, *args, **kwargs)

    with monkeypatch.context() as m:
        for owner, names in (*SETUP_PRODUCER, *DEV_PRODUCER, *DEV_STAGE_PRODUCER, *CAL_PRODUCER, *extra):
            for name in names:
                m.setattr(owner, name, trap(f"{owner.__name__}.{name}"))
        m.setattr(np.random, "SeedSequence", spy)
        yield touched, seeds


def test_cal_replays_both_effective_groups_into_exact_ge_thresholds_and_one_common_index0_witness_per_cell(
        tmp_path, monkeypatch):
    audit = _audit()
    fx, record, info = _cal_fixture(tmp_path)
    desc, staging, rows, sid, dev = fx["desc"], fx["staging"], info["rows"], info["sid"], info["dev_record"]
    keys = [_cal_key(SMOKE[0], group) for group in GROUPS]
    assert pio._scheduled_keys(desc, "CAL", pio.partition_plan(desc)["CAL"], {"DEV": dev}) == keys
    assert record["upstream"] == {"SETUP": info["setup"]["phase_digest"], "DEV": dev["phase_digest"]}
    assert record["phase_digest"] == _phase_sha(record) and [row["key"] for row in record["partitions"]] == keys
    assert sid == info["setup"]["derived"]["setups"][SETUP_NAME]["applications"]["RESIDUAL"]["setup_id"]
    assert pio.pdb.predictive_rank(CAL_N, 0.05) == CAL_RANK and (CAL_RANK + 1) * 20 <= CAL_N + 1 < (CAL_RANK + 2) * 20
    assert pio.pdb.min_calibration_n(0.05) <= CAL_N
    assert record["derived"] == {"rule": pio.CAL_RULE, "thresholds": rows} and rows == info["true_rows"]
    assert len(rows) == 2 * len(P_CONF) and len({row["policy_id"] for row in rows.values()}) == len(rows)
    for cid, m in info["staged"].items():
        row, boundary, h = rows[cid], info["boundary"][cid], rows[cid]["h"]
        base = {k: row[k] for k in ("setup_id", "policy_id", "n_cal", "maxima_sha256")}
        assert cid == _sha16({**base, "rule": "GE"}) and base["maxima_sha256"] == _qbar_sha(m)
        assert base["setup_id"] == sid and base["n_cal"] == CAL_N and m[0] == info["witness"][cid]["maximum"]
        assert type(h) is float and h > boundary and float(np.nextafter(h, -np.inf)) == boundary
        assert np.sort(m)[CAL_N - CAL_RANK - 1] == boundary and int((m == boundary).sum()) == 2
        assert int((m >= h).sum()) == row["alarms"] == CAL_ALARMS and row["r"] == CAL_RANK < int((m >= boundary).sum())
    _cal_admitted(audit, fx, record)
    inputs, calls = audit._Inputs(sealed=None), _phase_spy(monkeypatch, audit)
    with _canaries(monkeypatch, fx) as probes, _cal_replay_trapped(monkeypatch) as (touched, seeds):
        stages = audit._Stages(staging, inputs)
        models, apps, _ = audit._setup(stages)
        cell = stages.phase("DEV")[0]["setups"][SETUP_NAME]["RESIDUAL"]
        result = audit._cal(stages, models, apps, cell)
    ledger = _ledger(fx, CAL_PHASES)
    assert touched == [] and probes["refused"] == []
    assert calls == [["SETUP", True], ["DEV", True], ["CAL", True]]
    assert not _strays(probes["seen"], staging, _files(fx, CAL_PHASES))
    assert {label: inputs.sha.get(label) for label in ledger} == ledger
    assert set(inputs.sha) - set(ledger) <= LEGACY_SOURCE
    assert stages.records == {"SETUP": info["setup"], "DEV": dev, "CAL": record} and cell == info["dev"]
    cal_seeds = [words for words in seeds if type(words) is tuple and len(words) > 7 and words[7] == _crc("CAL_NULL")]
    assert cal_seeds == [tuple(_words(SMOKE[1], CAL_PATH0))]
    assert type(result) is tuple and len(result) == 3
    groups, thresholds, replay = result
    assert list(groups) == list(GROUPS) and _canon(groups) == _canon(info["groups"])
    assert _canon(thresholds) == _canon(rows)
    assert _canon({"rule": pio.CAL_RULE, "thresholds": thresholds}) == _canon(record["derived"])
    assert type(replay) is list and [w["group"] for w in replay] == [group for group in GROUPS for _ in P_CONF]
    by_id = {w["calibration_id"]: w for w in replay}
    assert set(by_id) == set(rows) == set(info["witness"])
    exact = sorted(CAL_WITNESS - {"maximum"})
    for cid, want in info["witness"].items():
        got = by_id[cid]
        assert CAL_WITNESS <= set(got) and {k: got[k] for k in exact} == {k: want[k] for k in exact}, cid
        assert type(got["maximum"]) is float and _close(got["maximum"], want["maximum"]), cid


@pytest.mark.parametrize("case", CAL_FALSE)
def test_cal_refuses_a_rehashed_one_ulp_threshold_or_rebuilt_index0_maximum_after_structural_admission(
        tmp_path, monkeypatch, case):
    audit = _audit()
    fx, record, info = _cal_fixture(tmp_path, case)
    _assert_cal_forged(case, record, info)
    _cal_admitted(audit, fx, record)
    inputs, calls = audit._Inputs(sealed=None), _phase_spy(monkeypatch, audit)
    with _canaries(monkeypatch, fx) as probes, _cal_replay_trapped(monkeypatch) as (touched, _):
        stages = audit._Stages(fx["staging"], inputs)
        models, apps, _ = audit._setup(stages)
        cell = stages.phase("DEV")[0]["setups"][SETUP_NAME]["RESIDUAL"]
        with pytest.raises(audit.AuditError):
            audit._cal(stages, models, apps, cell)
    assert touched == [] and probes["refused"] == []
    assert calls == [["SETUP", True], ["DEV", True], ["CAL", True]]
    assert list(stages.records) == list(CAL_PHASES) and stages.records["CAL"] == record


NP_N, NP_CAP, NP_ALPHA = 2000, 20000, 0.05
NP_RULE = {"m": 3, "eps": 0.01, "eps_v": 0.01, "eta": 0.10, "beta": 0.20, "n_plan": NP_N, "n_min": NP_N,
           "n_cap": NP_CAP}
NP_ZS, NP_TAILS = ("z_a", "z_eq", "z_b", "z_v"), (NP_ALPHA / 3, 0.10, 0.20, 0.05)
NP_CONTENT = frozenset({"cal_digest", "calibration_ids", "counts", "details", "raw_plan_status", "at_cap", "status",
                        "n_hold"})
NP_DETAILS = frozenset({*NP_ZS, "n_req", "pairs", "policies"})
NP_PROJECTION = frozenset({"status", "n_hold", "plan_id"})
NP_DIGEST = "9" * 64
NP_CIDS = {"COMMON": dict(zip(P_CONF, ("f" * 16, "e" * 16, "d" * 16))),
           "S2_DEV": dict(zip(P_CONF, ("c" * 16, "b" * 16, "a" * 16)))}
NP_SPANS = {0: [(0, 40)], 1: [(4, 43)], 2: [(0, 35), (100, 102)],
            3: [(1000, 1050)], 4: [(1000, 1047), (1900, 1906)], 5: [(1001, 1050)]}
NP_MARGINS = {"COMMON": (40, 39, 37), "S2_DEV": (50, 53, 49)}
NP_DISCORDANT = {"COMMON": ((4, 3), (5, 2)), "S2_DEV": ((3, 6), (1, 0))}
NP_DEV_DRIVER = [(0, 2000, 2000, ADEQUATE), (90, 4217, 4217, ADEQUATE), (100, 33077, NP_CAP, CAPPED),
                 (130, None, NP_CAP, CAPPED)]
NP_DEV_IDS = ["minimum", "intermediate", "capped", "infinite"]
NP_PROBE_DIGEST = "a" * 64
NP_PROBE_IDS = {g: {label: format(3 * i + j + 1, "016x") for j, label in enumerate(P_CONF)}
                for i, g in enumerate(GROUPS)}
NP_PROBE_N_HOLD, NP_PROBE_LEGACY_DIFFS = 4847, 10
NP_PROBE_PLAN_ID = "44e886918e89756b6e184943e8a207a24cf1b47ecc038e15b0cc7558e796d1b6"
NP_PRODUCER = ((pio, ("_t7_null_plan", "_null_plan_derived", "plan_holdout", "_null_plan_counts", "cp_bounds",
                      "tango_interval", "_tango_score", "_tango_qtilde", "_discordances", "_tail", "_count",
                      "null_status", "_null_plan_alarms", "null_plan_phase")),
               (pio.pdb, ("canon", "sha16", "array_sha256")))


def _np_alarm(width, spans):
    alarm = np.zeros((NP_N, width), dtype=bool)
    for j, rows in spans.items():
        for start, stop in rows:
            alarm[start:stop, j] = True
    return alarm


def _np_counts(ids, margins, discordant):
    groups = [g for g in GROUPS if g in ids]
    alarms = {ids[g][label]: k for g in groups for label, k in zip(P_CONF, margins[g])}
    pairs = {f"{ids[g][P_CONF[0]]}|{ids[g][label]}": {"b": b, "c": c}
             for g in groups for label, (b, c) in zip(P_CONF[1:], discordant[g])}
    return {"n": NP_N, "pairs": pairs, "alarms": alarms}


def _np_full():
    desc = _desc("full")
    assert desc["mode"] == "full" and desc["schema_version"] == SCHEMA and desc["null_plan"] == NP_RULE
    assert desc["science"]["parameters"]["alpha"] == NP_ALPHA
    return desc


def _np_reference(desc, digest, ids, alarm):
    projection, content = pio._t7_null_plan(copy.deepcopy(desc), digest, copy.deepcopy(ids), alarm.copy())
    data = pio.pdb.canon(content).encode()
    assert set(projection) == NP_PROJECTION and projection["plan_id"] == hashlib.sha256(data).hexdigest()
    assert _canon(json.loads(data)) == data
    return projection, data


@contextlib.contextmanager
def _np_producer_trapped(monkeypatch):
    touched = []

    def trap(label):
        def refuse(*args, **kwargs):
            touched.append(label)
            raise AssertionError(f"the independent NULL_PLAN sizing reached {label}")
        return refuse

    with monkeypatch.context() as m:
        for owner, names in NP_PRODUCER:
            for name in names:
                m.setattr(owner, name, trap(f"{owner.__name__}.{name}"))
        yield touched


def _np_sizing(monkeypatch, desc, digest, ids, alarm):
    kernel = _audit()._null_plan_sizing
    args = (copy.deepcopy(desc), digest, copy.deepcopy(ids), alarm.copy())
    with _isolated(monkeypatch) as io_touched, _np_producer_trapped(monkeypatch) as touched:
        result = kernel(*args)
    assert touched == [] and io_touched == []
    assert args[0] == desc and args[2] == ids and args[3].dtype == np.bool_ and np.array_equal(args[3], alarm)
    assert type(result) is tuple and len(result) == 2
    projection, content = result
    data = _canon(content)
    assert type(projection) is dict and set(projection) == NP_PROJECTION and type(projection["n_hold"]) is int
    assert json.loads(data) == content
    assert projection == {"status": content["status"], "n_hold": content["n_hold"],
                          "plan_id": hashlib.sha256(data).hexdigest()}
    return projection, content, data


def _np_assert_sizing(content, digest, ids, counts):
    groups, rule, details = [g for g in GROUPS if g in ids], NP_RULE, content["details"]
    zs = [float(norm.isf(p)) for p in NP_TAILS]
    za, zeq, zb, zv = zs
    assert set(content) == NP_CONTENT and set(details) == NP_DETAILS and content["cal_digest"] == digest
    assert content["calibration_ids"] == [[g, label, ids[g][label]] for g in groups for label in P_CONF]
    assert content["counts"] == counts
    assert len(counts["alarms"]) == 3 * len(groups) and len(counts["pairs"]) == 2 * len(groups)
    assert [details[z] for z in NP_ZS] == zs and all(type(details[z]) is float for z in NP_ZS)
    assert za not in {float(norm.isf(NP_ALPHA / m)) for m in (1, 2, 4, 6)}
    assert set(details["pairs"]) == set(counts["pairs"]) and set(details["policies"]) == set(counts["alarms"])
    eta, bound = rule["eta"], NP_ALPHA + rule["eps_v"]
    for name, row in details["pairs"].items():
        b, c = counts["pairs"][name]["b"], counts["pairs"][name]["c"]
        D, delta = row["D_plus"], row["delta_abs_plus"]
        assert set(row) == {"D_plus", "delta_abs_plus", "n_eq"} and type(D) is float and type(delta) is float
        assert D == pio.cp_bounds(b + c, NP_N, eta)[1], name
        assert delta == max(abs(x) for x in pio.tango_interval(b, c, NP_N, eta)), name
        for tail in (0.05, 0.20):
            assert D != pio.cp_bounds(b + c, NP_N, tail)[1], (name, tail)
            assert delta != max(abs(x) for x in pio.tango_interval(b, c, NP_N, tail)), (name, tail)
        n_eq = math.ceil(D * (za + zeq) ** 2 / (rule["eps"] - delta) ** 2) if delta < rule["eps"] else None
        assert row["n_eq"] == n_eq and (n_eq is None or type(row["n_eq"]) is int), name
    for cid, row in details["policies"].items():
        k, F = counts["alarms"][cid], row["F_plus"]
        assert set(row) == {"F_plus", "n_v"} and type(F) is float and F == pio.cp_bounds(k, NP_N, eta)[1], cid
        assert all(F != pio.cp_bounds(k, NP_N, tail)[1] for tail in (0.05, 0.20)), cid
        n_v = math.ceil(F * (1 - F) * (zv + zb) ** 2 / (bound - F) ** 2) if F < bound else None
        assert row["n_v"] == n_v and (n_v is None or type(row["n_v"]) is int), cid
    sizes = [rule["n_min"], *(row["n_eq"] for row in details["pairs"].values()),
             *(row["n_v"] for row in details["policies"].values())]
    n_req = None if None in sizes else max(sizes)
    raw = ADEQUATE if n_req is not None and n_req <= rule["n_cap"] else CAPPED
    n_hold = n_req if raw == ADEQUATE else rule["n_cap"]
    at_cap = n_hold == rule["n_cap"]
    assert details["n_req"] == n_req and content["raw_plan_status"] == raw
    assert type(content["n_hold"]) is int and content["n_hold"] == n_hold
    assert content["at_cap"] is at_cap and content["status"] == (CAPPED if at_cap else raw)
    return n_req, raw


@pytest.mark.parametrize("groups", [GROUPS[:1], GROUPS], ids=["common_only_alias", "distinct_dev"])
def test_null_plan_sizing_counts_each_cal_cohort_within_prior_at_m3_and_matches_the_producer_bytes(
        monkeypatch, groups):
    desc, width = _np_full(), 3 * len(groups)
    ids = {g: NP_CIDS[g] for g in groups}
    alarm = _np_alarm(width, {j: NP_SPANS[j] for j in range(width)})
    counts = _np_counts(ids, NP_MARGINS, NP_DISCORDANT)
    assert all(row["b"] + row["c"] > 0 for row in counts["pairs"].values())
    ref, ref_data = _np_reference(desc, NP_DIGEST, ids, alarm)
    projection, content, data = _np_sizing(monkeypatch, desc, NP_DIGEST, ids, alarm)
    n_req, raw = _np_assert_sizing(content, NP_DIGEST, ids, counts)
    assert raw == content["status"] == ADEQUATE and NP_N <= n_req == content["n_hold"] < NP_CAP
    assert content["at_cap"] is False and data == ref_data and projection == ref


@pytest.mark.parametrize("k, n_req, n_hold, status", NP_DEV_DRIVER, ids=NP_DEV_IDS)
def test_null_plan_sizing_lets_a_distinct_dev_prior_alone_drive_min_intermediate_capped_or_infinite_plans(
        monkeypatch, k, n_req, n_hold, status):
    desc = _np_full()
    alarm = _np_alarm(6, {j: [(0, k)] for j in (3, 4, 5)})
    counts = _np_counts(NP_CIDS, {"COMMON": (0, 0, 0), "S2_DEV": (k, k, k)}, {g: ((0, 0), (0, 0)) for g in GROUPS})
    ref, ref_data = _np_reference(desc, NP_DIGEST, NP_CIDS, alarm)
    projection, content, data = _np_sizing(monkeypatch, desc, NP_DIGEST, NP_CIDS, alarm)
    got, raw = _np_assert_sizing(content, NP_DIGEST, NP_CIDS, counts)
    details = content["details"]
    dev = {details["policies"][cid]["n_v"] for cid in NP_CIDS["S2_DEV"].values()}
    common = [details["policies"][cid]["n_v"] for cid in NP_CIDS["COMMON"].values()]
    assert (got, raw) == (n_req, status) and len(dev) == 1 and (k == 0 or dev == {n_req})
    assert max(common) < NP_N and all(row["n_eq"] < NP_N for row in details["pairs"].values())
    assert (projection["n_hold"], projection["status"], content["at_cap"]) == (n_hold, status, n_hold == NP_CAP)
    assert data == ref_data and projection == ref


def test_null_plan_sizing_binds_the_cal_digest_role_order_and_alarm_columns_into_the_canonical_plan_id(monkeypatch):
    desc, alarm = _np_full(), _np_alarm(6, NP_SPANS)
    reordered = {g: {label: NP_CIDS[g][label] for label in reversed(P_CONF)} for g in reversed(GROUPS)}
    swapped = {"COMMON": NP_CIDS["S2_DEV"], "S2_DEV": NP_CIDS["COMMON"]}
    within = ({"COMMON": (40, 37, 39), "S2_DEV": NP_MARGINS["S2_DEV"]},
              {"COMMON": ((5, 2), (4, 3)), "S2_DEV": NP_DISCORDANT["S2_DEV"]})
    across = ({"COMMON": NP_MARGINS["S2_DEV"], "S2_DEV": NP_MARGINS["COMMON"]},
              {"COMMON": NP_DISCORDANT["S2_DEV"], "S2_DEV": NP_DISCORDANT["COMMON"]})
    same = (NP_MARGINS, NP_DISCORDANT)
    cases = {"base": (NP_DIGEST, NP_CIDS, alarm, same), "dict_order": (NP_DIGEST, reordered, alarm, same),
             "cal_digest": ("d" * 64, NP_CIDS, alarm, same), "swapped_roles": (NP_DIGEST, swapped, alarm, same),
             "within_prior_columns": (NP_DIGEST, NP_CIDS, alarm[:, [0, 2, 1, 3, 4, 5]], within),
             "cross_prior_columns": (NP_DIGEST, NP_CIDS, alarm[:, [3, 4, 5, 0, 1, 2]], across)}
    plans = {}
    for case, (digest, ids, columns, (margins, discordant)) in cases.items():
        ref, ref_data = _np_reference(desc, digest, ids, columns)
        projection, content, data = _np_sizing(monkeypatch, desc, digest, ids, columns)
        _np_assert_sizing(content, digest, ids, _np_counts(ids, margins, discordant))
        assert data == ref_data and projection == ref, case
        plans[case] = projection
    assert plans["dict_order"] == plans["base"] and len({plan["plan_id"] for plan in plans.values()}) == 5
    assert (plans["cal_digest"]["status"], plans["cal_digest"]["n_hold"]) == (plans["base"]["status"],
                                                                              plans["base"]["n_hold"])


def test_null_plan_sizing_serializes_the_exact_producer_plug_ins_where_legacy_tolerance_twins_change_the_sha(
        monkeypatch):
    desc, legacy = _np_full(), importlib.import_module("tools.ops.audit_stream32_t7")
    alarm = _np_alarm(6, {3: [(0, 91)], 4: [(0, 90)], 5: [(0, 90)]})
    counts = _np_counts(NP_PROBE_IDS, {"COMMON": (0, 0, 0), "S2_DEV": (91, 90, 90)},
                        {"COMMON": ((0, 0), (0, 0)), "S2_DEV": ((1, 0), (1, 0))})
    assert [NP_PROBE_IDS[g][label] for g in GROUPS for label in P_CONF] == [f"{i:016x}" for i in range(1, 7)]
    assert int(alarm[:, :3].sum()) == 0 and int(alarm[:, 3:].all(axis=1).sum()) == 90
    ref, ref_data = _np_reference(desc, NP_PROBE_DIGEST, NP_PROBE_IDS, alarm)
    assert ref == {"status": ADEQUATE, "n_hold": NP_PROBE_N_HOLD, "plan_id": NP_PROBE_PLAN_ID}
    twin = json.loads(ref_data)
    pairs, policies = twin["details"]["pairs"], twin["details"]["policies"]
    plug = [(pairs[name], "D_plus", legacy.clopper_pearson(r["b"] + r["c"], NP_N, 0.10)[1])
            for name, r in counts["pairs"].items()]
    plug += [(pairs[name], "delta_abs_plus", max(abs(x) for x in legacy.tango(r["b"], r["c"], NP_N, 0.10)))
             for name, r in counts["pairs"].items()]
    plug += [(policies[cid], "F_plus", legacy.clopper_pearson(k, NP_N, 0.10)[1]) for cid, k in counts["alarms"].items()]
    assert len(plug) == 14
    moved = 0
    for row, field, value in plug:
        assert type(value) is float and np.isclose(value, row[field], rtol=SETUP_RTOL, atol=SETUP_ATOL), field
        moved += value != row[field]
        row[field] = value
    twin_data = _canon(twin)
    assert moved == NP_PROBE_LEGACY_DIFFS and twin_data != ref_data
    assert hashlib.sha256(twin_data).hexdigest() != NP_PROBE_PLAN_ID
    projection, content, data = _np_sizing(monkeypatch, desc, NP_PROBE_DIGEST, NP_PROBE_IDS, alarm)
    _np_assert_sizing(content, NP_PROBE_DIGEST, NP_PROBE_IDS, counts)
    assert data == ref_data and data != twin_data
    assert projection == {"status": ADEQUATE, "n_hold": NP_PROBE_N_HOLD, "plan_id": NP_PROBE_PLAN_ID}
    assert content["raw_plan_status"] == ADEQUATE and content["at_cap"] is False
    assert content["details"]["n_req"] == NP_PROBE_N_HOLD


NP_PHASES = (*CAL_PHASES, "NULL_PLAN")
NP_PATH0 = ("path", SMOKE[0], *SETUP, "NULL_PLAN", 0)
NP_KEY = ["NULL_PLAN", *SETUP]
NP_ROWS, NP_FLIP = 200, 4
NP_WITNESS = frozenset({"group", "role", "index", "policy", "calibration_id", "first_hit", "mask_sha256"})
NP_FALSE = ("cal_digest_resigned", "index0_alarm_flipped")
NP_STAGE_PRODUCER = (*NP_PRODUCER, (pio, ("guarded_partition", "_lineage", "_staged_design", "authorize",
                                          "_partition_path")))
NP_KERNELS = ("_null_plan_sizing", "_scores", "_masks", "_scan", "_costs", "calibration", "_cal")


@functools.lru_cache(maxsize=None)
def _np_source():
    desc, (frame, _, fit, _) = _smoke_desc(), _setup_inputs()
    return pio.path_scores(desc, frame, fit, "RESIDUAL", NP_PATH0)


def _np_fixture(root, case=None):
    fx, cal, info = _cal_fixture(root)
    desc, cell, digest = fx["desc"], info["dev"], cal["phase_digest"]
    Y0 = _np_source().copy()
    assert desc["mode"] == "smoke" and desc["null_plan"]["n_plan"] == NP_ROWS and pio._plan_applies(desc)
    assert Y0.dtype == np.float64 and Y0.shape == (250, 20) and np.isfinite(Y0).all()
    columns = [(group, cid, row) for group in GROUPS for cid, row in info["groups"][group].items()]
    assert [row["label"] for _, _, row in columns] == [*P_CONF, *P_CONF]
    cells, ids, witness = pio._cal_cells(desc, "RESIDUAL", cell), {}, []
    alarm = np.zeros((NP_ROWS, len(columns)), dtype=bool)
    alarm[1:] = (5 * np.arange(1, NP_ROWS)[:, None] + 3 * np.arange(len(columns))) % 13 < 2
    for j, (group, cid, row) in enumerate(columns):
        assert row["h"] == cal["derived"]["thresholds"][cid]["h"]
        (bundle,) = [c[3] for c in cells if c[1] == row["policy_id"] and c[2] is None]
        scan = pio.nonoracle_scan(Y0[None], bundle, row["h"])
        first, bits = int(scan["first"][0]), np.ascontiguousarray(scan["mask_bits"][0], dtype=np.uint32)
        assert first == -1 or 1 <= first <= 250
        alarm[0, j] = first > 0
        ids.setdefault(group, {})[row["label"]] = cid
        witness.append({"group": group, "role": "NULL_PLAN", "index": 0, "policy": row["label"],
                        "calibration_id": cid, "first_hit": first,
                        "mask_sha256": hashlib.sha256(bits.tobytes()).hexdigest()})
    projection, content = pio._t7_null_plan(copy.deepcopy(desc), digest, copy.deepcopy(ids), alarm.copy())
    data = pio.pdb.canon(content).encode()
    staged, signed = alarm.copy(), _flip(digest) if case == "cal_digest_resigned" else digest
    if case == "index0_alarm_flipped":
        staged[0, NP_FLIP] = not staged[0, NP_FLIP]
    derived = json.loads(_canon(pio._t7_null_plan(copy.deepcopy(desc), signed, copy.deepcopy(ids), staged.copy())[0]))
    upstream = {"SETUP": info["setup"]["phase_digest"], "DEV": info["dev_record"]["phase_digest"], "CAL": digest}
    parts = [[list(NP_KEY), {"alarm": staged}]]
    record = _seal(fx, "NULL_PLAN", derived, parts, upstream)
    fx["spec"]["NULL_PLAN"] = [derived, parts]
    fx["decoys"] = fx["decoys"] - {"NULL_PLAN.json"}
    return fx, record, {**info, "cal": cal, "ids": ids, "alarm": alarm, "staged_alarm": staged,
                        "np_witness": witness, "projection": projection, "data": data}


def _np_admitted(audit, fx, record):
    stages = audit._Stages(fx["staging"], audit._Inputs(sealed=None))
    for phase in CAL_PHASES:
        stages.phase(phase)
    derived, parts = stages.phase("NULL_PLAN")
    assert derived == record["derived"] and stages.records["NULL_PLAN"] == record
    assert list(parts) == [tuple(NP_KEY)]
    assert _same_arrays(parts[tuple(NP_KEY)][0], fx["spec"]["NULL_PLAN"][1][0][1])


def _assert_np_forged(case, fx, record, info):
    desc, ids, digest = fx["desc"], info["ids"], info["cal"]["phase_digest"]
    true, forged, staged = info["projection"], record["derived"], info["staged_alarm"]
    rebuilt = pio._t7_null_plan(copy.deepcopy(desc), digest, copy.deepcopy(ids), staged.copy())[0]
    assert record["phase_digest"] == _phase_sha(record) and record["upstream"]["CAL"] == digest
    assert record["partitions"][0]["sha256"] == _sha256(_stem(fx, NP_KEY, ".npz"))
    assert forged["plan_id"] != true["plan_id"]
    if case == "cal_digest_resigned":
        assert np.array_equal(staged, info["alarm"]) and rebuilt == true
        assert {**forged, "plan_id": true["plan_id"]} == true
        assert forged == pio._t7_null_plan(copy.deepcopy(desc), _flip(digest), copy.deepcopy(ids), staged.copy())[0]
    else:
        assert np.argwhere(staged != info["alarm"]).tolist() == [[0, NP_FLIP]] and rebuilt == forged
        assert bool(staged[0, NP_FLIP]) != (info["np_witness"][NP_FLIP]["first_hit"] > 0)


def _np_seeds(seeds):
    return [words for words in seeds if type(words) is tuple and len(words) > 7 and words[7] == _crc("NULL_PLAN")]


def test_null_plan_replays_one_seeded_index0_path_at_the_frozen_cal_thresholds_into_the_signed_projection(
        tmp_path, monkeypatch):
    audit = _audit()
    fx, record, info = _np_fixture(tmp_path)
    desc, staging, cal, witness = fx["desc"], fx["staging"], info["cal"], info["np_witness"]
    assert pio.partition_plan(desc)["NULL_PLAN"] == [NP_KEY]
    assert record["upstream"] == {"SETUP": info["setup"]["phase_digest"], "DEV": info["dev_record"]["phase_digest"],
                                  "CAL": cal["phase_digest"]}
    assert record["phase_digest"] == _phase_sha(record) and [row["key"] for row in record["partitions"]] == [NP_KEY]
    assert record["partitions"][0]["n_rows"] == NP_ROWS and record["derived"] == info["projection"]
    assert info["projection"]["plan_id"] == hashlib.sha256(info["data"]).hexdigest()
    assert info["alarm"][0].tolist() == [w["first_hit"] > 0 for w in witness]
    _np_admitted(audit, fx, record)
    inputs, calls = audit._Inputs(sealed=None), _phase_spy(monkeypatch, audit)
    with _canaries(monkeypatch, fx) as probes, _cal_replay_trapped(monkeypatch, NP_STAGE_PRODUCER) as (touched, seeds):
        stages = audit._Stages(staging, inputs)
        models, apps, _ = audit._setup(stages)
        cell = stages.phase("DEV")[0]["setups"][SETUP_NAME]["RESIDUAL"]
        groups = audit._cal(stages, models, apps, cell)[0]
        result = audit._null_plan(stages, models, groups)
    ledger = _ledger(fx, NP_PHASES)
    assert touched == [] and probes["refused"] == [] and calls == [[phase, True] for phase in NP_PHASES]
    assert not _strays(probes["seen"], staging, _files(fx, NP_PHASES))
    assert {label: inputs.sha.get(label) for label in ledger} == ledger
    assert set(inputs.sha) - set(ledger) <= LEGACY_SOURCE
    assert stages.records == {"SETUP": info["setup"], "DEV": info["dev_record"], "CAL": cal, "NULL_PLAN": record}
    assert _np_seeds(seeds) == [tuple(_words(SMOKE[1], NP_PATH0))]
    assert type(result) is tuple and len(result) == 3
    projection, content, replay = result
    assert type(projection) is dict and set(projection) == NP_PROJECTION and type(projection["n_hold"]) is int
    assert projection == info["projection"] and _canon(projection) == _canon(record["derived"])
    assert type(content) is dict and _canon(content) == info["data"]
    assert content["cal_digest"] == cal["phase_digest"]
    assert content["calibration_ids"] == [[w["group"], w["policy"], w["calibration_id"]] for w in witness]
    assert type(replay) is list and len(replay) == len(witness) == 2 * len(P_CONF)
    for got, want in zip(replay, witness):
        assert type(got) is dict and NP_WITNESS <= set(got) and {k: got[k] for k in NP_WITNESS} == want, want
        assert type(got["index"]) is int and type(got["first_hit"]) is int, want


@pytest.mark.parametrize("case", NP_FALSE)
def test_null_plan_refuses_a_rehashed_foreign_cal_digest_or_index0_alarm_flip_after_structural_admission(
        tmp_path, monkeypatch, case):
    audit = _audit()
    fx, record, info = _np_fixture(tmp_path, case)
    _assert_np_forged(case, fx, record, info)
    _np_admitted(audit, fx, record)
    inputs, calls = audit._Inputs(sealed=None), _phase_spy(monkeypatch, audit)
    with _canaries(monkeypatch, fx) as probes, _cal_replay_trapped(monkeypatch, NP_STAGE_PRODUCER) as (touched, seeds):
        stages = audit._Stages(fx["staging"], inputs)
        models, apps, _ = audit._setup(stages)
        cell = stages.phase("DEV")[0]["setups"][SETUP_NAME]["RESIDUAL"]
        groups = audit._cal(stages, models, apps, cell)[0]
        with pytest.raises(audit.AuditError):
            audit._null_plan(stages, models, groups)
    assert touched == [] and probes["refused"] == [] and calls == [[phase, True] for phase in NP_PHASES]
    assert list(stages.records) == list(NP_PHASES) and stages.records["NULL_PLAN"] == record
    if case == "index0_alarm_flipped":
        assert _np_seeds(seeds) == [tuple(_words(SMOKE[1], NP_PATH0))]


class _InapplicableStages:
    def __init__(self, kind):
        self.desc, self.plan, self.calls, self.local = _desc(kind), _expected_plan(kind), [], {}
        self.did = hashlib.sha256(_canon(self.desc)).hexdigest()
        self.records = {phase: {"design_id": self.did, "phase": phase,
                                "phase_digest": hashlib.sha256(phase.encode()).hexdigest()} for phase in CAL_PHASES}

    def phase(self, name):
        self.calls.append(name)
        if name != "NULL_PLAN":
            raise AssertionError(f"the inapplicable NULL_PLAN replay read {name}")
        upstream = {phase: record["phase_digest"] for phase, record in self.records.items()}
        self.records[name] = {"design_id": self.did, "phase": name, "upstream": upstream, "partitions": [],
                              "derived": {"status": "NOT_APPLICABLE"}}
        return {"status": "NOT_APPLICABLE"}, {}


@pytest.mark.parametrize("kind", ["pilot", "cal10k"])
def test_null_plan_returns_the_empty_not_applicable_record_of_an_admitted_pilot_or_cal10k_design_without_compute(
        monkeypatch, kind):
    audit, stages = _audit(), _InapplicableStages(kind)
    desc = stages.desc
    assert desc["null_plan"] is None and not pio._plan_applies(desc) and stages.plan["NULL_PLAN"] == []
    assert audit._admitted(copy.deepcopy(desc))["null_plan"] is None
    models, groups, kernels = {SETUP: (None, None)}, {"COMMON": {}}, []

    def trap(name):
        def refuse(*args, **kwargs):
            kernels.append(name)
            raise AssertionError(f"the inapplicable NULL_PLAN reached audit.{name}")
        return refuse

    with _isolated(monkeypatch) as io_touched, _np_producer_trapped(monkeypatch) as touched, \
            monkeypatch.context() as m:
        for name in NP_KERNELS:
            m.setattr(audit, name, trap(name))
        result = audit._null_plan(stages, models, groups)
    assert touched == [] and io_touched == [] and kernels == [] and stages.calls == ["NULL_PLAN"]
    assert models == {SETUP: (None, None)} and groups == {"COMMON": {}}
    assert type(result) is tuple and len(result) == 3
    projection, content, replay = result
    assert type(projection) is dict and _canon(projection) == _canon({"status": "NOT_APPLICABLE"})
    assert content is None and type(replay) is list and replay == []


HOLD_PHASES = (*NP_PHASES, "HOLD")
HOLD_N, HOLD_ORDINARY, HOLD_ALPHA, HOLD_EPS, HOLD_TAIL = 400, 200, 0.05, 0.01, 0.05
HOLD_SPANS = ((0, 150), (150, 200), (200, 350), (350, 400))
HOLD_STARTS = tuple(start for start, _ in HOLD_SPANS)
HOLD_KEYS = [(*HOLD_COHORT, start) for start in HOLD_STARTS]
HOLD_PATHS = tuple(("path", SMOKE[0], *SETUP, "HOLD_NULL", start) for start in HOLD_STARTS)
HOLD_K = (6, 10, 24, 30, 60, 80)
HOLD_STATUS = ("NULL_VALIDATED",) * 2 + ("NULL_INCONCLUSIVE",) * 2 + ("NULL_FAILED",) * 2
HOLD_WORD = (1 << 20) - 1
HOLD_CHECK = frozenset({"setup_id", "policy_id", "n", "k", "lo", "hi", "status"})
HOLD_EXACT = ("setup_id", "policy_id", "n", "k", "status")
HOLD_FALSE = {"later_block_mask_rehashed": (3, 1), "later_block_first_hit_rebuilt": (2, 3),
              "cp_status_forged": (None, 0), "cp_count_forged": (None, 4)}
HOLD_STAGE_PRODUCER = (*NP_STAGE_PRODUCER, (pio, ("_hold_checks", "_hold_valid", "_hold_plan_keys", "_hold_spans",
                                                  "_expected_rows", "_scheduled_keys", "partition_plan",
                                                  "oracle_scan")))


@functools.lru_cache(maxsize=None)
def _hold_source():
    desc, (frame, _, fit, _) = _smoke_desc(), _setup_inputs()
    return tuple(pio.path_scores(desc, frame, fit, "RESIDUAL", key) for key in HOLD_PATHS)


def _hold_parts(scans):
    parts = []
    for key, (start, stop) in zip(HOLD_KEYS, HOLD_SPANS):
        arrays = {"path_index": np.arange(start, stop, dtype=np.int64)}
        for cid, (first, mask) in scans.items():
            arrays["first_" + cid], arrays["mask_" + cid] = first[start:stop].copy(), mask[start:stop].copy()
        parts.append([list(key), arrays])
    return parts


def _hold_reference(desc, columns, sid, parts):
    cells, loaded, ns = {}, {}, {}
    for key, arrays in parts:
        name = _canon(key).decode()
        cells[name] = [(cid, sid, row["policy_id"], None, None, row["h"]) for _, cid, row in columns]
        loaded[name] = {cid: int((arrays["first_" + cid] > 0).sum()) for _, cid, _ in columns}
        ns[name] = len(arrays["path_index"])
    return json.loads(_canon(pio._hold_checks(copy.deepcopy(desc), cells, loaded, ns)))


def _hold_fixture(root, case=None):
    fx, plan, info = _np_fixture(root)
    desc, staging, sid = fx["desc"], fx["staging"], info["sid"]
    assert desc["sizes"]["HOLD_NULL"] == HOLD_ORDINARY and desc["allocation"]["hold_block_rows"] == SMOKE_BLOCK
    assert plan["derived"] == info["projection"] and plan["derived"]["n_hold"] == HOLD_N == desc["null_plan"]["n_cap"]
    scheduled = pio._scheduled_keys(desc, "HOLD", pio.partition_plan(desc)["HOLD"], {"NULL_PLAN": plan})
    assert scheduled == [list(key) for key in HOLD_KEYS] and HOLD_STARTS[1] < HOLD_ORDINARY == HOLD_STARTS[2]
    columns = [(group, cid, row) for group in GROUPS for cid, row in info["groups"][group].items()]
    assert [row["label"] for _, _, row in columns] == [*P_CONF, *P_CONF]
    bundles, witness, real = pio._cal_cells(desc, "RESIDUAL", info["dev"]), [], {}
    for start, Y in zip(HOLD_STARTS, _hold_source()):
        assert Y.dtype == np.float64 and Y.shape == (250, 20) and np.isfinite(Y).all()
        for group, cid, row in columns:
            (bundle,) = [c[3] for c in bundles if c[1] == row["policy_id"] and c[2] is None]
            scan = pio.nonoracle_scan(Y.copy()[None], bundle, row["h"])
            first, bits = int(scan["first"][0]), np.ascontiguousarray(scan["mask_bits"][0], dtype=np.uint32)
            assert first == -1 or 1 <= first <= 250
            if row["label"] == "FULL_K":
                assert np.all(bits == HOLD_WORD)
            else:
                assert bits[0] == 1 and np.all((bits > 0) & (bits <= HOLD_WORD))
            real[start, cid] = first, bits
            witness.append({"group": group, "role": "HOLD_NULL", "index": start, "policy": row["label"],
                            "calibration_id": cid, "first_hit": first,
                            "mask_sha256": hashlib.sha256(bits.tobytes()).hexdigest()})
    rows, days = np.arange(HOLD_N), np.arange(250)
    spare, true = np.setdiff1d(rows, HOLD_STARTS), {}
    for j, (_, cid, row) in enumerate(columns):
        need = HOLD_K[j] - sum(int(real[start, cid][0] > 0) for start in HOLD_STARTS)
        alarmed = spare[np.argsort((37 * spare + 11 * j) % HOLD_N, kind="stable")[:need]]
        first = np.full(HOLD_N, -1, dtype=np.int64)
        first[alarmed] = 1 + (7 * alarmed + 13 * j) % 250
        if row["label"] == "FULL_K":
            mask = np.full((HOLD_N, 250), HOLD_WORD, dtype=np.uint32)
        else:
            mask = (1 + (31 * rows[:, None] + 17 * days + 5 * j) % HOLD_WORD).astype(np.uint32)
            mask[:, 0] = 1
        for start in HOLD_STARTS:
            first[start], mask[start] = real[start, cid]
        assert int((first > 0).sum()) == HOLD_K[j] and np.all((mask > 0) & (mask <= HOLD_WORD))
        true[cid] = first, mask
    staged = {cid: (first.copy(), mask.copy()) for cid, (first, mask) in true.items()}
    block, j = HOLD_FALSE.get(case, (None, None))
    target = None if j is None else columns[j][1]
    if case == "later_block_mask_rehashed":
        word = int(staged[target][1][HOLD_STARTS[block], -1])
        staged[target][1][HOLD_STARTS[block], -1] = word ^ 1 if word ^ 1 else word ^ 2
    elif case == "later_block_first_hit_rebuilt":
        first = staged[target][0]
        first[HOLD_STARTS[block]] = -1 if first[HOLD_STARTS[block]] > 0 else 1
    reference, parts = _hold_reference(desc, columns, sid, _hold_parts(true)), _hold_parts(staged)
    derived = _hold_reference(desc, columns, sid, parts)
    if case == "cp_status_forged":
        derived["null_checks"][target]["status"] = "NULL_INCONCLUSIVE"
    elif case == "cp_count_forged":
        check = derived["null_checks"][target]
        k = check["k"] + 1
        lo, hi = pio.cp_bounds(k, HOLD_N, HOLD_TAIL)
        check.update(k=k, lo=lo, hi=hi, status=pio.null_status(k, HOLD_N, HOLD_ALPHA, HOLD_EPS, HOLD_TAIL))
    upstream = {"SETUP": info["setup"]["phase_digest"], "DEV": info["dev_record"]["phase_digest"],
                "CAL": info["cal"]["phase_digest"], "NULL_PLAN": plan["phase_digest"]}
    record = _seal(fx, "HOLD", derived, parts, upstream)
    fx["spec"]["HOLD"] = [derived, parts]
    later, decoys = {**upstream, "HOLD": record["phase_digest"]}, {"ALT.json"}
    for family in FAMILIES:
        key = ["ALT", *SETUP, "RESIDUAL", family]
        fp = hashlib.sha256(_canon({"design_id": fx["did"], "key": key, "upstream": later})).hexdigest()
        for ext in (".json", ".npz"):
            _put(staging / "partitions" / f"{fp}{ext}", b"{}\n")
            decoys.add(fp + ext)
    _put(staging / "phases" / "ALT.json", _canon({"design_id": fx["did"], "phase": "ALT"}) + b"\n")
    fx["decoys"] = (fx["decoys"] - {"HOLD.json"}) | decoys
    return fx, record, {**info, "plan": plan, "columns": columns, "hold_witness": witness, "hold_true": true,
                        "hold_staged": staged, "hold_reference": reference}


def _hold_admitted(audit, fx, record):
    stages = audit._Stages(fx["staging"], audit._Inputs(sealed=None))
    for phase in NP_PHASES:
        stages.phase(phase)
    derived, parts = stages.phase("HOLD")
    assert derived == record["derived"] and stages.records["HOLD"] == record and list(parts) == HOLD_KEYS
    assert all(_same_arrays(parts[tuple(key)][0], arrays) for key, arrays in fx["spec"]["HOLD"][1])


def _assert_hold_forged(case, record, info):
    block, j = HOLD_FALSE[case]
    cid, true, staged = info["columns"][j][1], info["hold_true"], info["hold_staged"]
    reference, forged = info["hold_reference"]["null_checks"], record["derived"]["null_checks"]
    moved = {(c, i): np.argwhere(true[c][i] != staged[c][i]).tolist() for c in true for i in (0, 1)}
    moved = {at: where for at, where in moved.items() if where}
    changed = {c for c in reference if forged.get(c) != reference[c]}
    assert record["phase_digest"] == _phase_sha(record) and set(forged) == set(reference)
    if block is None:
        assert moved == {} and changed == {cid}
        if case == "cp_status_forged":
            assert reference[cid]["status"] == HOLD_STATUS[j] != forged[cid]["status"]
            assert {**forged[cid], "status": reference[cid]["status"]} == reference[cid]
        else:
            k = reference[cid]["k"] + 1
            assert forged[cid]["k"] == k and (forged[cid]["lo"], forged[cid]["hi"]) == pio.cp_bounds(
                k, HOLD_N, HOLD_TAIL)
        return
    start = HOLD_STARTS[block]
    assert start >= HOLD_ORDINARY
    if case == "later_block_mask_rehashed":
        assert moved == {(cid, 1): [[start, 249]]} and changed == set()
        assert info["columns"][j][2]["label"] != "FULL_K"
    else:
        assert moved == {(cid, 0): [[start]]} and changed == {cid}
        assert abs(forged[cid]["k"] - reference[cid]["k"]) == 1


def _hold_seeds(seeds):
    return [words for words in seeds if type(words) is tuple and len(words) > 8 and words[3] == _crc("path")
            and words[7] == _crc("HOLD_NULL")]


def test_hold_replays_each_numeric_block_start_at_the_frozen_cal_thresholds_into_verified_cp_null_checks(
        tmp_path, monkeypatch):
    audit = _audit()
    fx, record, info = _hold_fixture(tmp_path)
    staging, plan, columns, witness = fx["staging"], info["plan"], info["columns"], info["hold_witness"]
    reference = info["hold_reference"]["null_checks"]
    assert record["upstream"] == {"SETUP": info["setup"]["phase_digest"], "DEV": info["dev_record"]["phase_digest"],
                                  "CAL": info["cal"]["phase_digest"], "NULL_PLAN": plan["phase_digest"]}
    assert record["phase_digest"] == _phase_sha(record) and record["derived"] == info["hold_reference"]
    assert [row["key"] for row in record["partitions"]] == [list(key) for key in HOLD_KEYS]
    assert [row["n_rows"] for row in record["partitions"]] == [stop - start for start, stop in HOLD_SPANS]
    assert audit._hold_spans(HOLD_ORDINARY, SMOKE_BLOCK, HOLD_N) == list(HOLD_SPANS)
    assert len(set(HOLD_K)) == len(HOLD_K) and set(reference) == {cid for _, cid, _ in columns}
    for j, (_, cid, row) in enumerate(columns):
        check = reference[cid]
        assert set(check) == HOLD_CHECK and (check["setup_id"], check["policy_id"]) == (info["sid"], row["policy_id"])
        assert (check["n"], check["k"], check["status"]) == (HOLD_N, HOLD_K[j], HOLD_STATUS[j]), cid
        assert (check["lo"], check["hi"]) == pio.cp_bounds(HOLD_K[j], HOLD_N, HOLD_TAIL), cid
    assert {check["status"] for check in reference.values()} == set(HOLD_STATUS)
    assert sorted({w["index"] for w in witness}) == list(HOLD_STARTS)
    _hold_admitted(audit, fx, record)
    inputs, calls = audit._Inputs(sealed=None), _phase_spy(monkeypatch, audit)
    with _canaries(monkeypatch, fx) as probes, \
            _cal_replay_trapped(monkeypatch, HOLD_STAGE_PRODUCER) as (touched, seeds):
        stages = audit._Stages(staging, inputs)
        models, apps, _ = audit._setup(stages)
        cell = stages.phase("DEV")[0]["setups"][SETUP_NAME]["RESIDUAL"]
        groups = audit._cal(stages, models, apps, cell)[0]
        projection = audit._null_plan(stages, models, groups)[0]
        result = audit._hold(stages, models, groups, projection)
    ledger = _ledger(fx, HOLD_PHASES)
    assert touched == [] and probes["refused"] == [] and calls == [[phase, True] for phase in HOLD_PHASES]
    assert not _strays(probes["seen"], staging, _files(fx, HOLD_PHASES))
    assert {label: inputs.sha.get(label) for label in ledger} == ledger
    assert set(inputs.sha) - set(ledger) <= LEGACY_SOURCE
    assert stages.records == {"SETUP": info["setup"], "DEV": info["dev_record"], "CAL": info["cal"],
                              "NULL_PLAN": plan, "HOLD": record}
    assert projection == plan["derived"]
    assert _hold_seeds(seeds) == [tuple(_words(SMOKE[1], key)) for key in HOLD_PATHS]
    assert type(result) is tuple and len(result) == 3
    checks, blocks, replay = result
    assert isinstance(checks, dict) and set(checks) == set(reference)
    for cid, want in reference.items():
        got = checks[cid]
        assert type(got) is dict and set(got) == HOLD_CHECK, cid
        assert {k: got[k] for k in HOLD_EXACT} == {k: want[k] for k in HOLD_EXACT}, cid
        assert type(got["n"]) is int and type(got["k"]) is int, cid
        assert all(type(got[b]) is float and _close(got[b], want[b]) for b in ("lo", "hi")), cid
    staged = {tuple(key): arrays for key, arrays in fx["spec"]["HOLD"][1]}
    shas = {tuple(row["key"]): row["sha256"] for row in record["partitions"]}
    assert type(blocks) is list and all(type(b) is tuple and len(b) == 3 for b in blocks)
    assert [b[0] for b in blocks] == HOLD_KEYS and all(type(b[0]) is tuple for b in blocks)
    for key, arrays, sha in blocks:
        assert sha == shas[key] == _sha256(_stem(fx, list(key), ".npz")) and _same_arrays(arrays, staged[key]), key
    assert np.concatenate([arrays["path_index"] for _, arrays, _ in blocks]).tolist() == list(range(HOLD_N))
    assert type(replay) is list and len(replay) == len(witness) == len(HOLD_STARTS) * len(columns)
    for got, want in zip(replay, witness):
        assert type(got) is dict and NP_WITNESS <= set(got) and {k: got[k] for k in NP_WITNESS} == want, want
        assert type(got["index"]) is int and type(got["first_hit"]) is int, want


@pytest.mark.parametrize("case", sorted(HOLD_FALSE))
def test_hold_refuses_a_rehashed_later_block_witness_or_forged_cp_count_or_status_after_structural_admission(
        tmp_path, monkeypatch, case):
    audit = _audit()
    fx, record, info = _hold_fixture(tmp_path, case)
    _assert_hold_forged(case, record, info)
    _hold_admitted(audit, fx, record)
    inputs, calls = audit._Inputs(sealed=None), _phase_spy(monkeypatch, audit)
    with _canaries(monkeypatch, fx) as probes, \
            _cal_replay_trapped(monkeypatch, HOLD_STAGE_PRODUCER) as (touched, seeds):
        stages = audit._Stages(fx["staging"], inputs)
        models, apps, _ = audit._setup(stages)
        cell = stages.phase("DEV")[0]["setups"][SETUP_NAME]["RESIDUAL"]
        groups = audit._cal(stages, models, apps, cell)[0]
        projection = audit._null_plan(stages, models, groups)[0]
        with pytest.raises(audit.AuditError):
            audit._hold(stages, models, groups, projection)
    assert touched == [] and probes["refused"] == [] and calls == [[phase, True] for phase in HOLD_PHASES]
    assert list(stages.records) == list(HOLD_PHASES) and stages.records["HOLD"] == record
    assert projection == info["plan"]["derived"]
    got, expected = _hold_seeds(seeds), [tuple(_words(SMOKE[1], key)) for key in HOLD_PATHS]
    block = HOLD_FALSE[case][0]
    assert got == expected[:len(got)]
    if block is not None:
        assert len(got) >= block + 1
    if case == "later_block_mask_rehashed":
        assert got == expected


DIAG_SELECTION_KEYS = frozenset({
    "design_id", "setup_id", "application", "phase", "family", "prior_status", "setup_phase_digest",
    "dev_phase_digest", "cal_phase_digest", "phase_digest", "partition_inventory_sha256", "jaccard_status",
    "jaccard_counts", "jaccard_sum", "jaccard_denominator", "jaccard_mean", "policy_label", "policy_id",
    "calibration_id", "prior", "s2", "n", "H", "K", "h", "pc_axes", "axis_counts", "axis_frequencies", "d_counts",
    "mean_dimension", "axis_denominator", "switch_count", "switch_denominator", "switch_rate"})
DIAG_SELECTION_FLOAT = ("axis_frequencies", "mean_dimension", "switch_rate")
DIAG_JACCARD = ("jaccard_counts", "jaccard_sum", "jaccard_denominator", "jaccard_mean")
DIAG_PAIRS = ((("COMMON", P_CONF[0]), ("COMMON", P_CONF[1])), (("COMMON", P_CONF[0]), ("COMMON", P_CONF[2])),
              (("S2_DEV", P_CONF[0]), ("S2_DEV", P_CONF[1])), (("S2_DEV", P_CONF[0]), ("S2_DEV", P_CONF[2])),
              *((("S2_DEV", label), ("COMMON", label)) for label in P_CONF))
DIAG_PAIRED_EXACT = ("candidate_prior", "reference_prior", "candidate_policy_label", "reference_policy_label",
                     "candidate_variant", "reference_variant", "candidate_calibration_id", "reference_calibration_id",
                     "candidate_policy_id", "reference_policy_id", "candidate_calibration_family",
                     "reference_calibration_family", "candidate_null_status", "reference_null_status", "candidate_h",
                     "reference_h", "prior_status", "in_null_plan", "n_hold", "candidate_n_hold", "reference_n_hold",
                     "hold_pairing", "fpr_status", "fpr_interval_label", "tail", "fpr_b", "fpr_c", "hold_phase_digest")
DIAG_PAIRED_FLOAT = ("fpr_delta", "fpr_ci")
DIAG_PAIRED_KEYS = frozenset({*DIAG_PAIRED_EXACT, *DIAG_PAIRED_FLOAT, "tango_intervals"})
DIAG_PAIRED_SOURCE = DIAG_PAIRED_KEYS - {"hold_phase_digest"}
DIAG_TANGO = (("nominal_95", 0.025), ("nominal_tost_90", 0.05), ("historical_parity", 0.05 / 3))
DIAG_TANGO_KEYS = frozenset({"tail", "level", "lo", "hi", "method", "coverage_claim", "n_hold", "b", "c", "delta",
                             "candidate_null_status", "reference_null_status"})
DIAG_TANGO_FLOAT = ("level", "lo", "hi", "delta")
DIAG_CLAIM = "NULL_FAILED \u2014 NOT_CLAIMABLE"
DIAG_CLAIMABLE = (False, False, True, True, False, True, True)
DIAG_IN_PLAN = (True,) * 4 + (False,) * 3
DIAG_ALT_N = 6
DIAG_PRODUCER = ((pio, PRODUCER),
                 (pio, ("_t7_hold_selection_rows", "_t7_alt_selection_rows", "_t7_selection_add", "_t7_selection_finish",
                        "_t7_selection_totals", "selection_telemetry", "_t7_effective_cells", "_t7_jaccard_totals",
                        "_staged_hold_blocks", "_staged_hold_cells", "_staged_descriptive_rows",
                        "descriptive_contrasts", "_common_hold_prefix", "_bootstrap_indices", "_head_diagnostics",
                        "hold_selection_telemetry", "_alt_valid", "_partition_rows", "_primary_setup")))
DIAG_IO = ((builtins, "open"), (io, "open"), (os, "open"), (os, "stat"), (os, "lstat"), (os, "scandir"),
           (os, "listdir"), (os, "walk"), (os, "mkdir"), (os, "makedirs"), (os, "replace"), (os, "rename"),
           (os, "remove"), (os, "unlink"), (os, "rmdir"), (os, "fsync"), (pickle, "load"), (pickle, "loads"),
           (pickle, "dump"), (pickle, "dumps"), (np, "load"), (np, "save"), (np, "savez"), (np, "savez_compressed"),
           (np, "fromfile"), (np, "loadtxt"), (np, "genfromtxt"), (np.random, "SeedSequence"),
           (np.random, "default_rng"))
DIAG_BOUNDED = ("concatenate", "vstack", "hstack", "stack", "copy")


def _diag_dev(records):
    return records["DEV"]["derived"]["setups"][SETUP_NAME]["RESIDUAL"]


def _diag_ids(records):
    dev, thresholds, ids = _diag_dev(records), records["CAL"]["derived"]["thresholds"], {}
    for group, variant in zip(GROUPS, ("PRIMARY", "S2_DEV")):
        for label in P_CONF:
            pid = dev["policies"][variant][label]["policy_id"]
            (ids[group, label],) = [cid for cid, row in thresholds.items() if row["policy_id"] == pid]
    return ids


def _diag_typed(value):
    if isinstance(value, dict):
        return {key: _diag_typed(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_diag_typed(item) for item in value]
    return type(value).__name__


def _assert_diag_row(got, want, floats, where, nested=()):
    assert type(got) is dict and set(got) == set(want), (where, sorted(set(got) ^ set(want)))
    for key, value in want.items():
        if key in nested:
            continue
        assert _diag_typed(got[key]) == _diag_typed(value), (where, key)
        assert _close(got[key], value) if key in floats else got[key] == value, (where, key)


def _diag_inventory(records):
    shas = {tuple(row["key"]): row["sha256"] for row in records["HOLD"]["partitions"]}
    return hashlib.sha256(_canon([[list(key), shas[key]] for key in HOLD_KEYS])).hexdigest()


def _diag_counts(mask, K):
    n, H = mask.shape
    bits = (mask[:, :, None] >> np.arange(K, dtype=np.uint32)) & np.uint32(1)
    return {"n": n, "H": H, "K": K, "pc_axes": list(range(2, K + 2)),
            "axis_counts": [int(a) for a in bits.sum(axis=(0, 1))],
            "d_counts": [int(d) for d in np.bincount(bits.sum(axis=2).astype(np.int64).ravel(), minlength=K + 1)],
            "axis_denominator": n * H, "switch_count": int((mask[:, 1:] != mask[:, :-1]).sum()),
            "switch_denominator": n * (H - 1)}


def _hold_handoff(audit, monkeypatch, fx):
    inputs = audit._Inputs(sealed=None)
    with _canaries(monkeypatch, fx) as probes, \
            _cal_replay_trapped(monkeypatch, HOLD_STAGE_PRODUCER) as (touched, _):
        stages = audit._Stages(fx["staging"], inputs)
        models, apps, _ = audit._setup(stages)
        cell = stages.phase("DEV")[0]["setups"][SETUP_NAME]["RESIDUAL"]
        groups = audit._cal(stages, models, apps, cell)[0]
        projection = audit._null_plan(stages, models, groups)[0]
        checks, blocks, _ = audit._hold(stages, models, groups, projection)
    assert touched == [] and probes["refused"] == [] and list(stages.records) == list(HOLD_PHASES)
    assert [key for key, _, _ in blocks] == HOLD_KEYS and list(groups) == list(GROUPS)
    return stages, groups, checks, blocks


@contextlib.contextmanager
def _diag_sealed(monkeypatch, audit):
    touched = []

    def trap(label):
        def refuse(*args, **kwargs):
            touched.append(label)
            raise AssertionError(f"the HOLD diagnostics reached {label}")
        return refuse

    def bounded(original, label):
        def guard(*args, **kwargs):
            items = [a for arg in (*args, *kwargs.values()) for a in (arg if isinstance(arg, (list, tuple)) else (arg,))]
            if any(isinstance(a, np.ndarray) and a.ndim >= 2 for a in items):
                touched.append(label)
                raise AssertionError(f"the HOLD diagnostics copied a 2-D array through {label}")
            return original(*args, **kwargs)
        return guard

    with monkeypatch.context() as m:
        for owner, names in (*SETUP_PRODUCER, *DEV_PRODUCER, *DEV_STAGE_PRODUCER, *CAL_PRODUCER,
                             *HOLD_STAGE_PRODUCER, *DIAG_PRODUCER):
            for name in names:
                m.setattr(owner, name, trap(f"{owner.__name__}.{name}"))
        for owner, name in DIAG_IO:
            m.setattr(owner, name, trap(f"{owner.__name__}.{name}"))
        for name in DIAG_BOUNDED:
            m.setattr(np, name, bounded(getattr(np, name), f"numpy.{name}"))
        for owner, name in ((audit._Stages, "phase"), (audit._Stages, "read"), (audit._Inputs, "read")):
            m.setattr(owner, name, trap(f"audit.{owner.__name__}.{name}"))
        yield touched


def _diag_call(audit, monkeypatch, stages, groups, checks, blocks):
    kernel = audit._hold_diagnostics
    for _, arrays, _ in blocks:
        for value in arrays.values():
            value.setflags(write=False)
    before = _canon([stages.records, groups, checks])
    held = [(key, sha, arrays, dict(arrays)) for key, arrays, sha in blocks]
    with _diag_sealed(monkeypatch, audit) as touched:
        result = kernel(stages, groups, checks, blocks)
    assert touched == []
    assert _canon([stages.records, groups, checks]) == before
    after = [(key, sha, arrays, dict(arrays)) for key, arrays, sha in blocks]
    assert len(after) == len(held) and all(
        k0 == k1 and s0 == s1 and a0 is a1 and list(d0) == list(d1) and all(d0[n] is d1[n] for n in d0)
        for (k0, s0, a0, d0), (k1, s1, a1, d1) in zip(held, after))
    assert type(result) is tuple and len(result) == 2
    selection, paired = result
    assert type(selection) is list and type(paired) is list
    assert all(type(row) is dict for row in (*selection, *paired))
    _canon([selection, paired])
    return selection, paired


def _diag_selection_reference(fx, records):
    return list(pio._t7_hold_selection_rows(fx["staging"], fx["did"], copy.deepcopy(records),
                                            copy.deepcopy(fx["desc"])))


def _assert_diag_selection(expected, fx, records, columns, true, status):
    params = fx["desc"]["science"]["parameters"]
    K, H = params["K"], params["H"]
    assert (K, H) == (20, 250) and len(expected) == len(columns)
    base = {"design_id": fx["did"], "setup_id": _diag_dev(records)["setup_id"], "application": "RESIDUAL",
            "phase": "HOLD", "family": None, "prior_status": status,
            "setup_phase_digest": records["SETUP"]["phase_digest"], "dev_phase_digest": records["DEV"]["phase_digest"],
            "cal_phase_digest": records["CAL"]["phase_digest"], "phase_digest": records["HOLD"]["phase_digest"],
            "partition_inventory_sha256": _diag_inventory(records), "jaccard_status": "NOT_APPLICABLE_H0",
            **dict.fromkeys(DIAG_JACCARD)}
    for (group, cid, cell), row in zip(columns, expected):
        assert set(row) == DIAG_SELECTION_KEYS and {k: row[k] for k in base} == base, cid
        assert (row["prior"], row["policy_label"], row["calibration_id"]) == (group, cell["label"], cid)
        assert (row["policy_id"], row["s2"], row["h"]) == (cell["policy_id"], cell["s2"], cell["h"]), cid
        counts, nH = _diag_counts(true[cid][1], K), HOLD_N * H
        assert {k: row[k] for k in counts} == counts and (row["n"], row["H"]) == (HOLD_N, H), cid
        assert _close(row["switch_rate"], counts["switch_count"] / counts["switch_denominator"]), cid
        assert _close(row["mean_dimension"], sum(d * c for d, c in enumerate(counts["d_counts"])) / nH), cid
        assert _close(row["axis_frequencies"], [a / nH for a in counts["axis_counts"]]), cid
        if cell["label"] == "FULL_K":
            assert counts["axis_counts"] == [nH] * K and counts["d_counts"] == [0] * K + [nH], cid
            assert counts["switch_count"] == 0, cid
        else:
            assert counts["switch_count"] > 0 and sum(counts["d_counts"]) == nH and counts["d_counts"][0] == 0, cid


def _diag_paired_reference(desc, records, firsts):
    H, dev = desc["science"]["parameters"]["H"], _diag_dev(records)
    status, thresholds = dev["s2_status"], records["CAL"]["derived"]["thresholds"]
    null, digest = records["HOLD"]["derived"]["null_checks"], records["HOLD"]["phase_digest"]
    prefix, cells = ("path", desc["campaign"], *SETUP, "HOLD_NULL"), {}
    for variant in ("PRIMARY",) if status == ALIAS else ("PRIMARY", "S2_DEV"):
        for label in P_CONF:
            pid = dev["policies"][variant][label]["policy_id"]
            (cid,) = [c for c, row in thresholds.items() if row["policy_id"] == pid]
            cells[cid] = {"policy_label": label, "variant": variant, "policy_id": pid, "calibration_family": None,
                          "null_status": null[cid]["status"], "h": thresholds[cid]["h"], "prior_status": status}
    hold = {cid: firsts[cid].copy() for cid in cells}
    paths = {cid: (prefix, np.arange(HOLD_N, dtype=np.int64)) for cid in cells}
    subsets, i = [], np.arange(DIAG_ALT_N)
    for shift in (0, 1):
        alt = {cid: np.where((i + j + shift) % 3, -1, 1 + (5 * i + 7 * j + shift) % H).astype(np.int64)
               for j, cid in enumerate(cells)}
        rows = pio.descriptive_contrasts(desc["mode"], H, FAMILIES[0], copy.deepcopy(cells), hold, alt,
                                         np.zeros((1, DIAG_ALT_N), dtype=np.int64), hold_paths=paths,
                                         desc=copy.deepcopy(desc))
        assert all(DIAG_PAIRED_SOURCE <= set(row) for row in rows)
        subsets.append([{**{k: row[k] for k in (*DIAG_PAIRED_SOURCE, "claimability") if k in row},
                         "hold_phase_digest": digest} for row in rows])
    assert subsets[0] == subsets[1] and all(set(row) - {"claimability"} == DIAG_PAIRED_KEYS for row in subsets[0])
    return subsets[0]


def _assert_diag_tango(got_row, want_row, b, c, i):
    got, want = got_row["tango_intervals"], want_row["tango_intervals"]
    assert type(got) is dict and list(got) == list(want) == [name for name, _ in DIAG_TANGO], i
    for name, tail in DIAG_TANGO:
        entry, ref = got[name], want[name]
        assert set(ref) == DIAG_TANGO_KEYS | ({"equivalent"} if name != "nominal_95" else set()), (i, name)
        _assert_diag_row(entry, ref, DIAG_TANGO_FLOAT, (i, name))
        assert entry["tail"] == tail and (entry["b"], entry["c"], entry["n_hold"]) == (b, c, HOLD_N), (i, name)
        assert (entry["method"], entry["coverage_claim"]) == ("TANGO_SCORE_ASYMPTOTIC", "NONE_FINITE"), (i, name)
        assert (entry["candidate_null_status"], entry["reference_null_status"]) == (
            got_row["candidate_null_status"], got_row["reference_null_status"]), (i, name)
        assert _close(entry["level"], 1 - 2 * tail) and _close(entry["delta"], (b - c) / HOLD_N), (i, name)
        assert entry["lo"] <= entry["delta"] <= entry["hi"], (i, name)
        if name == "nominal_95":
            assert _close([entry["lo"], entry["hi"]], list(got_row["fpr_ci"])), i
        else:
            assert entry["equivalent"] is (-0.01 <= entry["lo"] and entry["hi"] <= 0.01), (i, name)
        if b == c == 0:
            z = float(norm.isf(tail))
            h = z * z / (HOLD_N + z * z)
            assert _close([entry["lo"], entry["hi"]], [-h, h]), (i, name)


def _assert_diag_paired(paired, reference, records, firsts):
    ids, null = _diag_ids(records), records["HOLD"]["derived"]["null_checks"]
    prefix = ["path", SMOKE[0], *SETUP, "HOLD_NULL"]
    assert len(paired) == len(reference) == len(DIAG_PAIRS)
    for i, (got, want, ((cg, cp), (rg, rp))) in enumerate(zip(paired, reference, DIAG_PAIRS)):
        cand, ref = ids[cg, cp], ids[rg, rp]
        hit, other = firsts[cand] > 0, firsts[ref] > 0
        b, c = int((hit & ~other).sum()), int((~hit & other).sum())
        states = (null[cand]["status"], null[ref]["status"])
        assert (want["candidate_prior"], want["candidate_policy_label"]) == (cg, cp), i
        assert (want["reference_prior"], want["reference_policy_label"]) == (rg, rp), i
        assert (want["candidate_calibration_id"], want["reference_calibration_id"]) == (cand, ref), i
        assert (want["candidate_policy_id"], want["reference_policy_id"]) == (
            null[cand]["policy_id"], null[ref]["policy_id"]), i
        assert (want["candidate_null_status"], want["reference_null_status"]) == states, i
        assert (want["fpr_b"], want["fpr_c"], want["n_hold"]) == (b, c, HOLD_N), i
        assert _close(want["fpr_delta"], (b - c) / HOLD_N), i
        assert (want["candidate_n_hold"], want["reference_n_hold"]) == (HOLD_N, HOLD_N), i
        assert want["hold_pairing"] == {"path_key_prefix": prefix, "start": 0, "stop": HOLD_N}, i
        assert want["in_null_plan"] is DIAG_IN_PLAN[i], i
        assert want["hold_phase_digest"] == records["HOLD"]["phase_digest"], i
        assert want.get("claimability", DIAG_CLAIM) == DIAG_CLAIM, i
        assert ("claimability" in want) == ("NULL_FAILED" in states), i
        assert cand != ref or b == c == 0, i
        _assert_diag_row(got, want, DIAG_PAIRED_FLOAT, ("paired", i), ("tango_intervals",))
        _assert_diag_tango(got, want, b, c, i)


def _diag_alias(stages, groups, checks, blocks):
    records, common = copy.deepcopy(stages.records), list(groups["COMMON"])
    dev = records["DEV"]["derived"]
    cell = dev["setups"][SETUP_NAME]["RESIDUAL"]
    cell.update(s2_status=ALIAS, multiplier=1)
    cell["choices"]["s2_dev"] = cell["s2_common"]
    cell["policies"]["S2_DEV"] = copy.deepcopy(cell["policies"]["PRIMARY"])
    cell["dev_id"] = _dev_identity(cell)
    dev["dev_ids"] = {DEV_NAME: cell["dev_id"]}
    digests = {"SETUP": records["SETUP"]["phase_digest"]}
    for phase in HOLD_PHASES[1:]:
        record = records[phase]
        record["upstream"] = {prior: digests[prior] for prior in record["upstream"]}
        if phase == "CAL":
            thresholds = record["derived"]["thresholds"]
            record["derived"]["thresholds"] = {cid: row for cid, row in thresholds.items() if cid in common}
            record["partitions"] = [row for row in record["partitions"] if row["key"][-1] == "COMMON"]
        elif phase == "HOLD":
            null = record["derived"]["null_checks"]
            record["derived"]["null_checks"] = {cid: row for cid, row in null.items() if cid in common}
        record["phase_digest"] = digests[phase] = _phase_sha(record)
    aliased = copy.copy(stages)
    aliased.records = records
    view = [(key, {name: value for name, value in arrays.items()
                   if name == "path_index" or name.split("_", 1)[1] in common}, sha) for key, arrays, sha in blocks]
    return aliased, {"COMMON": copy.deepcopy(groups["COMMON"])}, {cid: copy.deepcopy(checks[cid]) for cid in common}, view


def test_hold_diagnostics_rebuild_the_producer_selection_rows_and_seven_logical_hold_contrasts_without_alt(
        tmp_path, monkeypatch):
    audit = _audit()
    fx, record, info = _hold_fixture(tmp_path)
    desc, columns, true = fx["desc"], info["columns"], info["hold_true"]
    stages, groups, checks, blocks = _hold_handoff(audit, monkeypatch, fx)
    assert stages.records["HOLD"] == record and set(checks) == {cid for _, cid, _ in columns}
    for _, cid, _ in columns:
        assert np.array_equal(np.concatenate([arrays["first_" + cid] for _, arrays, _ in blocks]), true[cid][0])
    selection, paired = _diag_call(audit, monkeypatch, stages, groups, checks, blocks)
    records = copy.deepcopy(stages.records)
    assert _diag_dev(records)["setup_id"] == info["sid"] and _diag_dev(records)["s2_status"] == DISTINCT
    expected = _diag_selection_reference(fx, records)
    _assert_diag_selection(expected, fx, records, columns, true, DISTINCT)
    assert len(selection) == len(expected)
    for j, (got, want) in enumerate(zip(selection, expected)):
        _assert_diag_row(got, want, DIAG_SELECTION_FLOAT, ("selection", j))
    firsts = {cid: first for cid, (first, _) in true.items()}
    reference = _diag_paired_reference(desc, records, firsts)
    assert tuple("claimability" in row for row in reference) == DIAG_CLAIMABLE
    assert [row["prior_status"] for row in reference] == [DISTINCT] * len(DIAG_PAIRS)
    assert all(row["candidate_calibration_id"] != row["reference_calibration_id"] for row in reference)
    _assert_diag_paired(paired, reference, records, firsts)


def test_hold_diagnostics_keep_logical_prior_labels_with_zero_self_discordance_under_an_in_memory_alias(
        tmp_path, monkeypatch):
    audit = _audit()
    fx, _, info = _hold_fixture(tmp_path)
    stages, groups, checks, blocks = _hold_handoff(audit, monkeypatch, fx)
    distinct = _diag_selection_reference(fx, copy.deepcopy(stages.records))
    aliased, alias_groups, alias_checks, alias_blocks = _diag_alias(stages, groups, checks, blocks)
    records, common = copy.deepcopy(aliased.records), list(groups["COMMON"])
    cell, ids = _diag_dev(records), _diag_ids(records)
    assert cell["s2_status"] == ALIAS and cell["dev_id"] == _dev_identity(cell)
    assert all(records[p]["phase_digest"] == _phase_sha(records[p]) for p in HOLD_PHASES)
    assert [ids["S2_DEV", label] for label in P_CONF] == [ids["COMMON", label] for label in P_CONF] == common
    selection, paired = _diag_call(audit, monkeypatch, aliased, alias_groups, alias_checks, alias_blocks)
    digests = {f"{p.lower()}_phase_digest": records[p]["phase_digest"] for p in ("DEV", "CAL")}
    expected = [{**row, **digests, "prior_status": ALIAS, "phase_digest": records["HOLD"]["phase_digest"]}
                for row in distinct if row["prior"] == "COMMON"]
    assert [row["calibration_id"] for row in expected] == common and len(selection) == len(expected)
    for j, (got, want) in enumerate(zip(selection, expected)):
        _assert_diag_row(got, want, DIAG_SELECTION_FLOAT, ("alias selection", j))
    firsts = {cid: info["hold_true"][cid][0] for cid in common}
    reference = _diag_paired_reference(fx["desc"], records, firsts)
    assert [(row["candidate_prior"], row["reference_prior"]) for row in reference] == [
        (cg, rg) for (cg, _), (rg, _) in DIAG_PAIRS]
    assert {row["candidate_variant"] for row in reference} == {row["reference_variant"] for row in reference} == {
        "PRIMARY"}
    assert all(row["candidate_calibration_id"] == row["reference_calibration_id"] and row["fpr_b"] == row["fpr_c"] == 0
               for row in reference[4:])
    assert not any("claimability" in row for row in reference)
    tost, parity = ([row["tango_intervals"][name]["equivalent"] for row in reference[4:]]
                    for name in ("nominal_tost_90", "historical_parity"))
    assert tost == [True] * 3 and parity == [False] * 3
    _assert_diag_paired(paired, reference, records, firsts)


PRE_SCHEMA, LEGACY_SCHEMA = "stream32-t7-p1-p4-audit/1", "stream32-t7-audit/1"
LEGACY_AUDIT = "tools.ops.audit_stream32_t7"
PRE_REPORT = frozenset({"schema", "pass", "verdict", "utc", "design_id", "auditor_sha256", "seed_plan_sha256",
                        "phase_digests", "inputs", "replay_tolerance", "null_plan", "head", "dev", "calibration", "hold",
                        "selection", "hold_contrasts", "replay", "alt_replay_plan"})
PRE_TOLERANCE = {"relative": 5e-10, "absolute": 1e-11, "exact": ["mask", "first_hit", "GE_boundary"]}
PRE_KERNELS = ("_setup", "_dev", "_cal", "_null_plan", "_hold", "_hold_diagnostics")
PRE_TRAPS = (*HOLD_STAGE_PRODUCER, *DIAG_PRODUCER)
PRE_LIST_BOUND, PRE_REPORT_BYTES = 32, 1 << 18
PRE_ALT_KEYS = sorted((["ALT", *SETUP, "RESIDUAL", family] for family in FAMILIES), key=_canon)


def _pre_records(staging):
    return {phase: json.loads((staging / "phases" / f"{phase}.json").read_bytes()) for phase in PRE_ALT}


def _pre_ledger(fx):
    legacy = {label: _sha256(ROOT / label[len("source/"):]) for label in LEGACY_SOURCE}
    return {**_ledger(fx, HOLD_PHASES), **legacy}


def _tree(root):
    return {path.relative_to(root).as_posix(): _sha256(path) for path in sorted(root.rglob("*")) if path.is_file()}


def _pass_seals(folder):
    seals = []
    for path in sorted(folder.iterdir()):
        try:
            sealed = json.loads(path.read_bytes())
        except ValueError:
            continue
        if isinstance(sealed, dict) and sealed.get("verdict") == "PASS":
            seals.append(path.name)
    return seals


def _kernel_spy(monkeypatch, audit):
    calls = []

    def spy(name, kernel):
        def call(*args, **kwargs):
            calls.append(name)
            return kernel(*args, **kwargs)
        return call

    for name in PRE_KERNELS:
        monkeypatch.setattr(audit, name, spy(name, getattr(audit, name)))
    return calls


def _alt_draws(seeds):
    return [w for w in seeds if type(w) is tuple and len(w) > 7 and (w[3] == _crc("boot") or w[7] == _crc("ALT"))]


def _staged_opens(seen, staging):
    return [label for kind, label in seen if kind == "open" and staging in Path(label).parents]


def _json_lists(node):
    if isinstance(node, dict):
        for value in node.values():
            yield from _json_lists(value)
    elif isinstance(node, list):
        yield node
        for value in node:
            yield from _json_lists(value)


def _named_tango(rows):
    names = [name for name, _ in DIAG_TANGO]
    assert type(rows) is list and all(type(row) is dict for row in rows)
    named = []
    for i, row in enumerate(rows):
        tango = row.get("tango_intervals")
        assert type(tango) is dict and set(tango) == set(names), i
        named.append({**row, "tango_intervals": {name: tango[name] for name in names}})
    return named


def _assert_array_free(report, data, fx, roots):
    lists = list(_json_lists(report))
    numeric = [len(items) for items in lists if all(type(v) in (bool, int, float) for v in items)]
    assert len(data) < PRE_REPORT_BYTES and max(numeric, default=0) <= PRE_LIST_BOUND
    seen = {_canon(items) for items in lists}
    for phase in PRE_ALT:
        for key, arrays in fx["spec"][phase][1]:
            for name, value in arrays.items():
                rows = [value, *(value if value.ndim > 1 else ())]
                small = [row for row in rows if len(row) <= PRE_LIST_BOUND]
                assert not any(_canon(row.tolist()) in seen for row in small), (phase, key, name)
    assert not any(os.fsencode(root) in data for root in roots)
    assert b'"environment":' not in data and b'"descriptor":' not in data


def test_pre_alt_seals_one_canonical_pass_report_of_the_smoke_replay_through_hold_with_a_preselected_alt_plan(
        tmp_path, monkeypatch):
    audit, legacy = _audit(), importlib.import_module(LEGACY_AUDIT)
    fx, record, info = _hold_fixture(tmp_path)
    desc, staging, reports = fx["desc"], fx["staging"], tmp_path / "reports"
    records, firsts = _pre_records(staging), {cid: first for cid, (first, _) in info["hold_true"].items()}
    dev, ids, null = _diag_dev(records), _diag_ids(records), records["HOLD"]["derived"]["null_checks"]
    assert records["HOLD"] == record and dev["s2_status"] == DISTINCT and set(null) == set(ids.values())
    selection, contrasts = _diag_selection_reference(fx, records), _diag_paired_reference(desc, records, firsts)
    assert pio.partition_plan(desc)["ALT"] == PRE_ALT_KEYS and desc["sizes"]["ALT"] == DIAG_ALT_N
    plan = [{"key": key, "index": 0, "group": group, "policy": label, "calibration_id": ids[group, label]}
            for key in PRE_ALT_KEYS for group in GROUPS for label in P_CONF]
    publication = tmp_path / f"publication-{fx['did'][:16]}"
    decoys = [item for item in staging.rglob("*") if item.name in fx["decoys"]]
    assert len(decoys) == 2 + 2 * len(FAMILIES) and (publication / "manifest.json").is_file()
    ledger, tree, seal = _pre_ledger(fx), _tree(staging), reports / "pre-alt.json"
    reports.mkdir()
    assert legacy.SCHEMA == LEGACY_SCHEMA and PRE_SCHEMA not in (SCHEMA, LEGACY_SCHEMA) and not seal.exists()
    assert audit.pre_alt is not legacy.pre_alt and audit.pre_alt.__module__ == AUDIT
    assert list(inspect.signature(audit.pre_alt).parameters) == ["staging", "report"]
    calls, kernels = _phase_spy(monkeypatch, audit), _kernel_spy(monkeypatch, audit)
    with _canaries(monkeypatch, fx) as probes, _cal_replay_trapped(monkeypatch, PRE_TRAPS) as (touched, seeds):
        before = datetime.now(timezone.utc)
        digest = audit.pre_alt(staging, seal)
        after = datetime.now(timezone.utc)
        sealed, done, mark = seal.read_bytes(), (copy.deepcopy(calls), list(kernels)), len(probes["seen"])
        with pytest.raises(audit.AuditError):
            audit.pre_alt(staging, seal)
    assert touched == [] and probes["refused"] == [] and _alt_draws(seeds) == []
    assert not _strays(probes["seen"], staging, _files(fx, HOLD_PHASES))
    assert not _staged_opens(probes["seen"][mark:], staging)
    assert done == ([[phase, True] for phase in HOLD_PHASES], list(PRE_KERNELS)) == (calls, kernels)
    draws = [words for words in seeds if type(words) is tuple and len(words) > 7]
    assert [words for words in draws if words[7] == _crc("CAL_NULL")] == [tuple(_words(SMOKE[1], CAL_PATH0))]
    assert _np_seeds(seeds) == [tuple(_words(SMOKE[1], NP_PATH0))]
    assert _hold_seeds(seeds) == [tuple(_words(SMOKE[1], key)) for key in HOLD_PATHS]
    data = seal.read_bytes()
    assert data == sealed and _tree(staging) == tree
    assert sorted(item.name for item in reports.iterdir()) == _pass_seals(reports) == [seal.name]
    report = json.loads(data.decode("utf-8"))
    assert type(digest) is str and digest == hashlib.sha256(data).hexdigest()
    assert data.endswith(b"\n") and data.count(b"\n") == 1 and _canon(report) + b"\n" == data
    assert type(report) is dict and set(report) == PRE_REPORT
    assert (report["schema"], report["pass"], report["verdict"]) == (PRE_SCHEMA, "pre-alt", "PASS")
    stamp = datetime.fromisoformat(report["utc"])
    assert stamp.utcoffset() is not None and stamp.utcoffset().total_seconds() == 0 and before <= stamp <= after
    assert (report["design_id"], report["seed_plan_sha256"]) == (fx["did"], desc["seed_plan_sha256"])
    assert report["auditor_sha256"] == ledger["source/" + AUDIT_FILE] == _sha256(ROOT / AUDIT_FILE)
    assert report["inputs"] == ledger and report["replay_tolerance"] == PRE_TOLERANCE
    assert report["phase_digests"] == {phase: records[phase]["phase_digest"] for phase in PRE_ALT}
    assert report["null_plan"] == records["NULL_PLAN"]["derived"] == info["projection"]
    assert report["null_plan"]["n_hold"] == HOLD_N
    assert report["null_plan"]["plan_id"] == hashlib.sha256(info["data"]).hexdigest()
    head = records["SETUP"]["derived"]["setups"][SETUP_NAME]["applications"]["RESIDUAL"]["head"]
    assert list(report["head"]) == [dev["setup_id"]] == [info["sid"]]
    _assert_head(report["head"][info["sid"]], head["geometry"])
    assert _canon(report["dev"]) == _canon(dev)
    assert _canon(report["calibration"]) == _canon(records["CAL"]["derived"]["thresholds"])
    assert set(report["hold"]) == set(null)
    for cid, want in null.items():
        got = report["hold"][cid]
        assert set(got) == HOLD_CHECK and {k: got[k] for k in HOLD_EXACT} == {k: want[k] for k in HOLD_EXACT}, cid
        assert all(type(got[b]) is float and _close(got[b], want[b]) for b in ("lo", "hi")), cid
    assert len(report["selection"]) == len(selection) == len(ids)
    for j, (got, want) in enumerate(zip(report["selection"], selection)):
        _assert_diag_row(got, want, DIAG_SELECTION_FLOAT, ("pre-alt selection", j))
    assert tuple("claimability" in row for row in contrasts) == DIAG_CLAIMABLE
    _assert_diag_paired(_named_tango(report["hold_contrasts"]), contrasts, records, firsts)
    cal, later = list(info["witness"].values()), [*info["np_witness"], *info["hold_witness"]]
    replay, exact = report["replay"], sorted(CAL_WITNESS - {"maximum"})
    assert type(replay) is list and len(replay) == len(cal) + len(later) == len(ids) * (2 + len(HOLD_STARTS))
    for got, want in zip(replay, cal):
        assert set(got) == CAL_WITNESS and {k: got[k] for k in exact} == {k: want[k] for k in exact}, want
        assert type(got["maximum"]) is float and _close(got["maximum"], want["maximum"]), want
    for got, want in zip(replay[len(cal):], later):
        assert set(got) == NP_WITNESS and got == want, want
    assert report["alt_replay_plan"] == plan and len(plan) == len(FAMILIES) * len(ids)
    _assert_array_free(report, data, fx, (tmp_path, ROOT))


def test_pre_alt_refuses_an_in_tree_report_or_an_altered_hold_payload_without_a_pass_seal_or_any_alt_access(
        tmp_path, monkeypatch):
    audit = _audit()
    fx, record, _ = _hold_fixture(tmp_path)
    staging, reports = fx["staging"], tmp_path / "reports"
    payload = _stem(fx, list(HOLD_KEYS[-1]), ".npz")
    altered = payload.read_bytes() + b"A2"
    payload.write_bytes(altered)
    row = record["partitions"][-1]
    assert row["key"] == list(HOLD_KEYS[-1]) and row["sha256"] != hashlib.sha256(altered).hexdigest()
    reports.mkdir()
    inside, refused, tree = staging / "pre-alt.json", reports / "refused.json", _tree(staging)
    assert callable(audit.pre_alt) and audit.pre_alt.__module__ == AUDIT
    calls, kernels = _phase_spy(monkeypatch, audit), _kernel_spy(monkeypatch, audit)
    with _canaries(monkeypatch, fx) as probes, _cal_replay_trapped(monkeypatch, PRE_TRAPS) as (touched, seeds):
        with pytest.raises(audit.AuditError):
            audit.pre_alt(staging, inside)
        early, mark = (list(calls), list(kernels)), len(probes["seen"])
        with pytest.raises(audit.AuditError, match="payload SHA-256 differs"):
            audit.pre_alt(staging, refused)
    assert touched == [] and probes["refused"] == [] and _alt_draws(seeds) == []
    assert early == ([], []) and not _staged_opens(probes["seen"][:mark], staging)
    assert calls == [*([phase, True] for phase in NP_PHASES), ["HOLD", False]]
    assert kernels == list(PRE_KERNELS[:-1]) and not _strays(probes["seen"][mark:], staging, _files(fx, HOLD_PHASES))
    assert not inside.exists() and _tree(staging) == tree
    assert {item.name for item in reports.iterdir()} <= {refused.name} and _pass_seals(reports) == []


def test_pre_alt_withdraws_its_pass_seal_when_only_the_post_link_directory_sync_fails(tmp_path, monkeypatch):
    audit, reports = _audit(), tmp_path / "reports"
    reports.mkdir()
    seal, real, files, folders = reports / "pre-alt.json", os.fsync, [], []
    boom = OSError(errno.EIO, "injected report directory fsync failure")

    def fsync(fd):
        if not stat.S_ISDIR(os.fstat(fd).st_mode):
            files.append(fd)
            return real(fd)
        folders.append(sorted(item.name for item in reports.iterdir()))
        if len(folders) == 1:
            raise boom
        return real(fd)

    monkeypatch.setattr(os, "fsync", fsync)
    with pytest.raises(OSError) as caught:
        audit._write_pass(seal, {"design_id": "0" * 64})
    assert caught.value is boom and len(files) == 1 and folders == [[seal.name], []]
    assert not seal.exists() and list(reports.iterdir()) == [] and _pass_seals(reports) == []


SEAL_ENVELOPE = ("schema", "pass", "verdict", "utc")
SEAL_PARAMETERS = ["staging", "seal", "seal_sha256"]
SEAL_STATES = ("NULL_VALIDATED", "NULL_INCONCLUSIVE", "NULL_FAILED")
SEAL_LEGACY = ROOT / "tools" / "ops" / "audit_stream32_t7.py"
SEAL_RESTAMP = "2001-01-01T00:00:00+00:00"
SEAL_UNHASHED = ("missing_seal", "flipped_digest", "uppercase_digest")


@pytest.fixture(scope="module")
def sealed_pre_alt(tmp_path_factory):
    audit, root = _audit(), tmp_path_factory.mktemp("sealed-pre-alt")
    fx, _, info = _hold_fixture(root)
    reports = root / "reports"
    reports.mkdir()
    seal = reports / "pre-alt.json"
    digest = audit.pre_alt(fx["staging"], seal)
    data = seal.read_bytes()
    assert digest == hashlib.sha256(data).hexdigest() and json.loads(data)["verdict"] == "PASS"
    return fx, info, seal, digest, data


def _staged_label(fx, path):
    return "staging/" + path.relative_to(fx["staging"]).as_posix()


def _last_hold_payload(fx):
    return _staged_label(fx, _stem(fx, list(HOLD_KEYS[-1]), ".npz"))


def _publication(fx):
    (pub,) = [folder for folder in fx["dirs"] if folder.name.startswith("publication-")]
    return pub


def _reseal(folder, data):
    path = folder / "seal.json"
    return path, _put(path, data)


def _upper_entry(report, fx):
    label = _last_hold_payload(fx)
    report["inputs"][label] = report["inputs"][label].upper()


def _escaping_entry(report, fx):
    pub = _publication(fx)
    up = "/".join([".."] * len(fx["staging"].relative_to(pub.parent).parts))
    report["inputs"][f"staging/{up}/{pub.name}/manifest.json"] = _sha256(pub / "manifest.json")


def _foreign_group_entry(report, fx):
    report["inputs"]["publication/manifest.json"] = _sha256(_publication(fx) / "manifest.json")


def _changed_entry(report, fx):
    label = "staging/phases/HOLD.json"
    report["inputs"][label] = _flip(report["inputs"][label])


def _alt_entry(report, fx):
    report["inputs"]["staging/phases/ALT.json"] = _sha256(fx["staging"] / "phases" / "ALT.json")


def _false_hold_status(report, fx):
    check = report["hold"][min(report["hold"])]
    check["status"] = next(state for state in SEAL_STATES if state != check["status"])


SEAL_REFUSALS = {
    "missing_seal": ("envelope", None),
    "flipped_digest": ("envelope", None),
    "uppercase_digest": ("envelope", None),
    "noncanonical_bytes": ("envelope", None),
    "refused_verdict": ("envelope", lambda r, fx: r.update(verdict="DESIGN_REFUSED")),
    "alt_pass_label": ("envelope", lambda r, fx: r.update({"pass": "alt"})),
    "legacy_schema": ("envelope", lambda r, fx: r.update(schema=LEGACY_SCHEMA)),
    "foreign_design": ("identity", lambda r, fx: r.update(design_id=_flip(r["design_id"]))),
    "foreign_auditor": ("identity", lambda r, fx: r.update(auditor_sha256=_flip(r["auditor_sha256"]))),
    "legacy_auditor": ("identity", lambda r, fx: r.update(auditor_sha256=_sha256(SEAL_LEGACY))),
    "ledger_as_pairs": ("ledger", lambda r, fx: r.update(inputs=sorted(map(list, r["inputs"].items())))),
    "ledger_uppercase_digest": ("ledger", _upper_entry),
    "ledger_escaping_label": ("ledger", _escaping_entry),
    "ledger_foreign_group": ("ledger", _foreign_group_entry),
    "changed_entry": ("semantic", _changed_entry),
    "missing_entry": ("semantic", lambda r, fx: r["inputs"].pop(_last_hold_payload(fx))),
    "extra_alt_entry": ("semantic", _alt_entry),
    "loosened_tolerance": ("semantic", lambda r, fx: r["replay_tolerance"].update(relative=1e-6)),
    "reordered_witness_plan": ("semantic", lambda r, fx: r["alt_replay_plan"].reverse()),
    "foreign_witness_plan": ("semantic", lambda r, fx: r["alt_replay_plan"][0].update(index=1)),
    "false_hold_status": ("semantic", _false_hold_status),
}


def _verify_sealed(audit, monkeypatch, fx, seal, digest, refused=False):
    staging, tree, result = fx["staging"], _tree(fx["staging"]), None
    calls, kernels = _phase_spy(monkeypatch, audit), _kernel_spy(monkeypatch, audit)
    with _canaries(monkeypatch, fx) as probes, _cal_replay_trapped(monkeypatch, PRE_TRAPS) as (touched, seeds):
        if refused:
            with pytest.raises(audit.AuditError):
                audit._verify_pre_alt(staging, seal, digest)
        else:
            result = audit._verify_pre_alt(staging, seal, digest)
    assert touched == [] and probes["refused"] == [] and _alt_draws(seeds) == []
    assert all(phase in HOLD_PHASES for phase, _ in calls) and _tree(staging) == tree
    assert not _strays(probes["seen"], staging, _files(fx, HOLD_PHASES))
    return result, probes["seen"], calls, kernels


@pytest.mark.parametrize("restamp", [False, True], ids=["genuine", "restamped_utc"])
def test_verify_pre_alt_replays_a_trusted_pass_seal_into_the_pre_alt_handoff_without_alt_or_publication(
        tmp_path, monkeypatch, sealed_pre_alt, restamp):
    audit = _audit()
    fx, _, seal, digest, data = sealed_pre_alt
    staging, report = fx["staging"], json.loads(data)
    assert set(report) == PRE_REPORT and _canon(report) + b"\n" == data and report["verdict"] == "PASS"
    expected = data
    if restamp:
        assert report["utc"] != SEAL_RESTAMP
        expected = _canon({**report, "utc": SEAL_RESTAMP}) + b"\n"
        seal, digest = _reseal(tmp_path, expected)
        assert digest != sealed_pre_alt[3]
    assert list(inspect.signature(audit._verify_pre_alt).parameters) == SEAL_PARAMETERS
    result, seen, calls, kernels = _verify_sealed(audit, monkeypatch, fx, seal, digest)
    assert calls == [[phase, True] for phase in HOLD_PHASES] and kernels == list(PRE_KERNELS)
    opened = [i for i, (kind, label) in enumerate(seen) if kind == "open" and Path(label) == seal]
    staged = [i for i, (kind, label) in enumerate(seen) if kind == "open" and staging in Path(label).parents]
    assert opened and staged and opened[0] < staged[0]
    assert type(result) is tuple and len(result) == 4
    evidence, stages, models, groups = result
    assert _canon(evidence) == _canon({key: value for key, value in report.items() if key not in SEAL_ENVELOPE})
    assert isinstance(stages, audit._Stages) and stages.did == report["design_id"] == fx["did"]
    assert stages.script_sha == report["auditor_sha256"] == _sha256(ROOT / AUDIT_FILE)
    assert list(stages.records) == list(PRE_ALT) and stages.records == _pre_records(staging)
    assert stages.inputs.sealed is None and stages.inputs.sha == report["inputs"] == _pre_ledger(fx)
    assert stages.local == {label[8:]: {"status": "LOCAL_HASHED_ONLY", "sha256": sha}
                            for label, sha in report["inputs"].items() if label.endswith(".npz")}
    assert stages.plan["ALT"] == PRE_ALT_KEYS and list(groups) == list(GROUPS) and models is not None
    assert seal.read_bytes() == expected and sealed_pre_alt[2].read_bytes() == data


@pytest.mark.parametrize("case", sorted(SEAL_REFUSALS))
def test_verify_pre_alt_refuses_an_untrusted_or_divergent_seal_before_any_alt_or_publication_probe(
        tmp_path, monkeypatch, sealed_pre_alt, case):
    audit = _audit()
    fx, _, genuine, digest, data = sealed_pre_alt
    bound, edit = SEAL_REFUSALS[case]
    staging, folder, seal = fx["staging"], tmp_path / "reports", genuine
    folder.mkdir()
    if case == "missing_seal":
        seal = folder / "absent.json"
        assert not seal.exists()
    elif case == "flipped_digest":
        digest = _flip(digest)
    elif case == "uppercase_digest":
        digest = digest.upper()
        assert digest != digest.lower() == hashlib.sha256(data).hexdigest()
    elif case == "noncanonical_bytes":
        seal, digest = _reseal(folder, json.dumps(json.loads(data), indent=1).encode() + b"\n")
    else:
        report = json.loads(data)
        edit(report, fx)
        assert report != json.loads(data)
        seal, digest = _reseal(folder, _canon(report) + b"\n")
    if case not in SEAL_UNHASHED:
        assert seal != genuine and seal.read_bytes() != data
        assert hashlib.sha256(seal.read_bytes()).hexdigest() == digest
    _, seen, calls, kernels = _verify_sealed(audit, monkeypatch, fx, seal, digest, refused=True)
    opened = {Path(label).relative_to(staging).as_posix() for label in _staged_opens(seen, staging)}
    if bound != "semantic":
        allowed = {"design.json"} if bound == "identity" else set()
        assert calls == [] and kernels == [] and opened <= allowed, (case, sorted(opened))
    assert genuine.read_bytes() == data


def test_verify_pre_alt_refuses_a_genuine_seal_once_a_sealed_pre_alt_staging_entry_has_changed(
        tmp_path, monkeypatch):
    audit = _audit()
    fx, _, _ = _hold_fixture(tmp_path)
    reports = tmp_path / "reports"
    reports.mkdir()
    seal = reports / "pre-alt.json"
    digest = audit.pre_alt(fx["staging"], seal)
    data = seal.read_bytes()
    payload = _stem(fx, list(HOLD_KEYS[-1]), ".npz")
    payload.write_bytes(payload.read_bytes() + b"A2")
    assert json.loads(data)["inputs"][_staged_label(fx, payload)] != _sha256(payload)
    assert hashlib.sha256(data).hexdigest() == digest
    _, _, calls, kernels = _verify_sealed(audit, monkeypatch, fx, seal, digest, refused=True)
    assert calls == [*([phase, True] for phase in NP_PHASES), ["HOLD", False]]
    assert kernels == list(PRE_KERNELS[:-1]) and seal.read_bytes() == data


ADMISSION = ("in_staging", "relative", "dotted", "linked_parent", "double_root_path", "double_root_staging")


@pytest.mark.parametrize("entry", ["pre_alt", "verify"])
@pytest.mark.parametrize("case", ADMISSION)
def test_pre_alt_entry_points_refuse_an_alt_report_or_seal_path_before_any_probe_of_it(
        tmp_path, monkeypatch, entry, case):
    audit = _audit()
    staging, out = tmp_path / "logs" / "staging" / "synthetic", tmp_path / "reports"
    alt = staging / "phases" / "ALT.json"
    digest = _put(alt, b"{}\n")
    out.mkdir()
    named = {"in_staging": alt, "relative": alt.relative_to(tmp_path),
             "dotted": staging / "phases" / ".." / "phases" / "ALT.json",
             "linked_parent": out / "phases" / "ALT.json",
             "double_root_path": Path("/" + alt.as_posix()), "double_root_staging": alt}[case]
    root = Path("/" + staging.as_posix()) if case == "double_root_staging" else staging
    if case.startswith("double_root"):
        assert "//" in (named.anchor, root.anchor) and named.anchor != root.anchor
        assert not named.is_relative_to(root) and named.samefile(alt) and root.samefile(staging)
    if case == "relative":
        monkeypatch.chdir(tmp_path)
    if case == "linked_parent":
        (out / "phases").symlink_to(staging / "phases", target_is_directory=True)
    fx, reached = {"decoys": {"ALT.json"}, "dirs": set()}, []
    for name in ("_preflight", "_read"):
        monkeypatch.setattr(audit, name, lambda *args, _name=name, **kwargs: reached.append(_name))
    before = _tree(staging), sorted(item.name for item in out.iterdir())
    with _canaries(monkeypatch, fx) as probes:
        with pytest.raises(audit.AuditError):
            if entry == "pre_alt":
                audit.pre_alt(root, named)
            else:
                audit._verify_pre_alt(root, named, digest)
    assert probes["refused"] == [] and reached == []
    assert not any("ALT.json" in Path(label).parts for _, label in probes["seen"])
    assert (_tree(staging), sorted(item.name for item in out.iterdir())) == before


ALT_N, ALT_H, ALT_JOINT_ROW = 6, 250, 3
ALT_BASIS = "ORACLE_DIAGONAL_GAUSSIAN_PROXY"
ALT_PATHS = tuple(("path", SMOKE[0], *SETUP, "ALT", i) for i in range(ALT_N))
ALT_METAS = {family: tuple(("meta", SMOKE[0], *SETUP, "ALT", family, i) for i in range(ALT_N)) for family in FAMILIES}
ALT_PATH0 = tuple(_words(SMOKE[1], ALT_PATHS[0]))
ALT_META = frozenset(tuple(_words(SMOKE[1], key)) for keys in ALT_METAS.values() for key in keys)
ALT_PARAMETERS = ["stages", "models", "groups", "evidence"]
ALT_TRIAL = frozenset({"setup_id", "family", "calibration_ids", "oracle_basis"})
ALT_PLAN = ("key", "index", "group", "policy", "calibration_id")
ALT_WITNESS = frozenset({*ALT_PLAN, "first_hit", "mask_sha256"})
ALT_FALSE = {"joint_row_rehashed": (FAMILIES[2], None), "index0_mask_rehashed": (FAMILIES[1], 0),
             "trial_basis_forged": (FAMILIES[3], None)}
ALT_TRAPS = (*PRE_TRAPS, (pio, ("alt_phase", "_alt_confirmatory", "_masked_alt_paths", "_bootstrap_bound",
                                "export_alt_selections", "export_trial_summaries", "export_selections",
                                "export_selection_dynamics", "export_aggregates", "export_payloads")))


@functools.lru_cache(maxsize=None)
def _alt_source():
    desc, (frame, _, fit, _) = _smoke_desc(), _setup_inputs()
    W = fit["V"][:, 1:21] / np.sqrt(fit["lam"][1:21])
    nulls, source = [pio.null_returns(desc, frame, key) for key in ALT_PATHS], {}
    for family in FAMILIES:
        infos = [pio.direction_information(desc, frame, fit, list(SETUP), "RESIDUAL", key)
                 for key in ALT_METAS[family]]
        assert all(info["status"] == "SUPPORTED" and info["family"] == family and info["oracle_basis"] == ALT_BASIS
                   for info in infos)
        deltas = np.array([info["delta"] for info in infos], dtype=np.float64)
        Y = np.stack([pio.path_scores(desc, frame, fit, "RESIDUAL", key, delta)
                      for key, delta in zip(ALT_PATHS, deltas)])
        shared = np.stack([(X + delta - fit["mean"]) @ W for X, delta in zip(nulls, deltas)])
        joint = np.array([info["I_joint"] for info in infos], dtype=np.float64)
        assert Y.dtype == np.float64 and Y.shape == (ALT_N, ALT_H, 20) and np.isfinite(Y).all() and _close(Y, shared)
        assert deltas.shape == (ALT_N, SETUP[1]) and deltas.any(axis=1).all() and (joint > 0).all()
        source[family] = Y, joint
    return source


def _alt_inputs():
    return {family: (Y.copy(), joint.copy()) for family, (Y, joint) in _alt_source().items()}


def _alt_fixture(root):
    fx, hold, info = _hold_fixture(root)
    desc, sid, columns = fx["desc"], info["sid"], info["columns"]
    thresholds = info["cal"]["derived"]["thresholds"]
    assert desc["sizes"]["ALT"] == ALT_N and pio.partition_plan(desc)["ALT"] == PRE_ALT_KEYS
    assert pio.PROJECTION_ARMS[ARM] == ALT_BASIS != pio.INFO_BASES[1]
    bundles, cids = pio._cal_cells(desc, "RESIDUAL", info["dev"]), [cid for _, cid, _ in columns]
    index = {(row["setup_id"], row["policy_id"], row.get("family")): cid for cid, row in thresholds.items()}
    source, parts, trials, witness, producer = _alt_inputs(), [], {}, [], {}
    assert len(cids) == len(set(cids)) == len(GROUPS) * len(P_CONF)
    for key in PRE_ALT_KEYS:
        family = key[5]
        Y, joint = source[family]
        ids = [index[sid, pid, cell_family] for _, pid, cell_family, _ in bundles if cell_family in (None, family)]
        assert len(ids) == len(set(ids)) == len(cids) and set(ids) == set(cids)
        arrays = {"path_index": np.arange(ALT_N, dtype=np.int64), "I_joint": joint}
        for group, cid, row in columns:
            (bundle,) = [c[3] for c in bundles if c[1] == row["policy_id"] and c[2] is None]
            scan = pio.nonoracle_scan(Y.copy(), bundle, row["h"])
            first = np.asarray(scan["first"], dtype=np.int64)
            mask = np.ascontiguousarray(scan["mask_bits"], dtype=np.uint32)
            assert np.array_equal(first, scan["first"]) and first.shape == (ALT_N,) and mask.shape == (ALT_N, ALT_H)
            assert np.all((first == -1) | ((first >= 1) & (first <= ALT_H))) and np.all((mask > 0) & (mask <= HOLD_WORD))
            assert np.all(mask == HOLD_WORD) if row["label"] == "FULL_K" else np.all(mask[:, 0] == 1)
            arrays["first_" + cid], arrays["mask_" + cid] = first, mask
            witness.append({"key": list(key), "index": 0, "group": group, "policy": row["label"],
                            "calibration_id": cid, "first_hit": int(first[0]),
                            "mask_sha256": hashlib.sha256(mask[0].tobytes()).hexdigest()})
        assert pio._alt_valid([(cid,) for cid in ids], arrays, ALT_N, ALT_H, 20, 0)
        parts.append([list(key), arrays])
        producer[_canon(key).decode()] = list(ids)
        trials[_canon(key).decode()] = {"setup_id": sid, "family": family, "calibration_ids": ids,
                                        "oracle_basis": pio.PROJECTION_ARMS[ARM]}
    derived, upstream = {"trials": trials}, {**hold["upstream"], "HOLD": hold["phase_digest"]}
    record = _seal(fx, "ALT", derived, parts, upstream)
    alt_files = {"ALT.json", *(fx["fp"][_canon(key)] + ext for key in PRE_ALT_KEYS for ext in (".json", ".npz"))}
    assert alt_files <= fx["decoys"]
    fx["spec"]["ALT"], fx["alt_files"] = [derived, parts], alt_files
    return fx, record, {**info, "hold": hold, "alt_witness": witness, "alt_source": source, "alt_ids": producer}


@pytest.fixture(scope="module")
def sealed_alt(tmp_path_factory):
    audit, root = _audit(), tmp_path_factory.mktemp("sealed-alt")
    fx, record, info = _alt_fixture(root)
    reports = root / "reports"
    reports.mkdir()
    seal = reports / "pre-alt.json"
    digest = audit.pre_alt(fx["staging"], seal)
    data = seal.read_bytes()
    assert digest == hashlib.sha256(data).hexdigest() and json.loads(data)["verdict"] == "PASS"
    return fx, record, info, seal, digest


def _alt_views(fx):
    post, pub = fx["decoys"] - fx["alt_files"], _publication(fx)
    assert fx["alt_files"] <= fx["decoys"] and {"FINAL.json", pub.name} <= post
    assert (fx["staging"] / "phases" / "FINAL.json").is_file() and (pub / "manifest.json").is_file()
    return fx, {**fx, "decoys": post}


def _alt_labels(fx):
    paths = [fx["staging"] / "phases" / "ALT.json"]
    paths += [_stem(fx, key, ext) for key in PRE_ALT_KEYS for ext in (".json", ".npz")]
    return {_staged_label(fx, path): _sha256(path) for path in paths}


def _alt_copy(root, fx):
    staging = root / "logs" / "staging" / fx["staging"].name
    shutil.copytree(fx["staging"], staging)
    assert _tree(staging) == _tree(fx["staging"])
    return {**fx, "staging": staging, "fp": dict(fx["fp"]), "spec": dict(fx["spec"])}


def _alt_forged(case, spec, columns):
    derived = copy.deepcopy(spec[0])
    parts = [[list(key), {name: value.copy() for name, value in arrays.items()}] for key, arrays in spec[1]]
    family, j = ALT_FALSE[case]
    key = ["ALT", *SETUP, "RESIDUAL", family]
    (arrays,) = [arrays for k, arrays in parts if k == key]
    if case == "joint_row_rehashed":
        arrays["I_joint"][ALT_JOINT_ROW] *= 1 + 1e-6
    elif case == "index0_mask_rehashed":
        mask = arrays["mask_" + columns[j][1]]
        word = int(mask[0, -1])
        mask[0, -1] = word ^ 1 if word ^ 1 else word ^ 2
    else:
        derived["trials"][_canon(key).decode()]["oracle_basis"] = pio.INFO_BASES[1]
    return derived, parts


def _assert_alt_forged(case, genuine, forged, fx, view, columns):
    family, j = ALT_FALSE[case]
    key = ["ALT", *SETUP, "RESIDUAL", family]
    name = _canon(key).decode()
    assert forged["phase_digest"] == _phase_sha(forged) != genuine["phase_digest"]
    assert forged["upstream"] == genuine["upstream"] and [row["key"] for row in forged["partitions"]] == PRE_ALT_KEYS
    for row in forged["partitions"]:
        sidecar = json.loads(_stem(view, row["key"], ".json").read_bytes())
        assert row["n_rows"] == ALT_N and row["sha256"] == sidecar["payload_sha256"]
        assert row["sha256"] == _sha256(_stem(view, row["key"], ".npz"))
        assert sidecar["upstream"] == genuine["upstream"] and sidecar["fingerprint"] == fx["fp"][_canon(row["key"])]
    moved = [new["key"] for new, old in zip(forged["partitions"], genuine["partitions"]) if new["sha256"] != old["sha256"]]
    true = {_canon(k): arrays for k, arrays in fx["spec"]["ALT"][1]}
    staged = {_canon(k): arrays for k, arrays in view["spec"]["ALT"][1]}
    diffs = {(k, n): np.argwhere(staged[k][n] != true[k][n]).tolist() for k in true for n in true[k]}
    diffs = {at: where for at, where in diffs.items() if where}
    before, after = genuine["derived"]["trials"], forged["derived"]["trials"]
    changed = {k for k in before if after.get(k) != before[k]}
    if case == "trial_basis_forged":
        assert moved == [] and diffs == {} and changed == {name} and set(after) == set(before)
        assert after[name]["oracle_basis"] == pio.INFO_BASES[1] != ALT_BASIS
        assert {**after[name], "oracle_basis": ALT_BASIS} == before[name]
        return
    assert moved == [key] and changed == set() and forged["derived"] == genuine["derived"]
    if case == "joint_row_rehashed":
        got, want = staged[_canon(key)]["I_joint"][ALT_JOINT_ROW], true[_canon(key)]["I_joint"][ALT_JOINT_ROW]
        assert diffs == {(_canon(key), "I_joint"): [[ALT_JOINT_ROW]]} and ALT_JOINT_ROW != 0
        assert got > 0 and not _close(got, want)
    else:
        cid = columns[j][1]
        assert columns[j][2]["label"] != "FULL_K" and diffs == {(_canon(key), "mask_" + cid): [[0, ALT_H - 1]]}


def _alt_seeds_ok(seeds, complete):
    drawn = set(seeds)
    assert all(type(words) is tuple for words in seeds) and drawn <= {ALT_PATH0} | ALT_META
    assert not [words for words in seeds if words[3] == _crc("boot")]
    if complete:
        assert drawn == {ALT_PATH0} | ALT_META and len(ALT_META) == len(FAMILIES) * ALT_N


def test_alt_acquires_and_replays_the_staged_smoke_alt_partitions_only_through_the_trusted_pre_alt_seal(
        monkeypatch, sealed_alt):
    audit = _audit()
    fx, record, info, seal, digest = sealed_alt
    staging, sid, witness, hold = fx["staging"], info["sid"], info["alt_witness"], info["hold"]
    report, cids = json.loads(seal.read_bytes()), [cid for _, cid, _ in info["columns"]]
    upstream = {phase: report["phase_digests"][phase] for phase in PRE_ALT}
    assert record["upstream"] == upstream == {**hold["upstream"], "HOLD": hold["phase_digest"]}
    assert (record["design_id"], record["phase"], record["phase_digest"]) == (fx["did"], "ALT", _phase_sha(record))
    assert [row["key"] for row in record["partitions"]] == PRE_ALT_KEYS
    assert all(row["n_rows"] == ALT_N for row in record["partitions"])
    trials = record["derived"]["trials"]
    assert list(record["derived"]) == ["trials"] and list(trials) == [_canon(key).decode() for key in PRE_ALT_KEYS]
    for key, arrays in fx["spec"]["ALT"][1]:
        trial, (_, joint) = trials[_canon(key).decode()], info["alt_source"][key[5]]
        ids = info["alt_ids"][_canon(key).decode()]
        assert len(ids) == len(set(ids)) == len(cids) and set(ids) == set(cids)
        assert set(trial) == ALT_TRIAL and trial == {"setup_id": sid, "family": key[5], "calibration_ids": ids,
                                                     "oracle_basis": ALT_BASIS}
        assert set(arrays) == {"path_index", "I_joint", *(p + cid for cid in cids for p in ("first_", "mask_"))}
        assert arrays["path_index"].dtype == np.int64 and arrays["path_index"].tolist() == list(range(ALT_N))
        assert arrays["I_joint"].dtype == np.float64 and np.array_equal(arrays["I_joint"], joint)
        sidecar = json.loads(_stem(fx, key, ".json").read_bytes())
        assert sidecar == {"design_id": fx["did"], "key": key, "upstream": upstream, "fingerprint": fx["fp"][_canon(key)],
                           "payload_sha256": _sha256(_stem(fx, key, ".npz")), "n_rows": ALT_N}
    assert len(witness) == len(FAMILIES) * len(cids)
    assert report["alt_replay_plan"] == [{k: w[k] for k in ALT_PLAN} for w in witness]
    labels = _alt_labels(fx)
    assert not set(labels) & set(report["inputs"]) and len(labels) == 1 + 2 * len(FAMILIES)
    assert callable(audit._alt) and audit._alt.__module__ == AUDIT
    assert list(inspect.signature(audit._alt).parameters) == ALT_PARAMETERS
    pre, post = _alt_views(fx)
    tree, reports = _tree(staging), sorted(item.name for item in seal.parent.iterdir())
    with _canaries(monkeypatch, pre) as probes, _cal_replay_trapped(monkeypatch, PRE_TRAPS) as (touched, seeds):
        evidence, stages, models, groups = audit._verify_pre_alt(staging, seal, digest)
        mark, state = len(probes["seen"]), copy.deepcopy(stages.records)
        with pytest.raises(audit.AuditError):
            stages.phase("ALT")
        assert len(probes["seen"]) == mark and stages.records == state
    assert touched == [] and probes["refused"] == [] and _alt_draws(seeds) == []
    assert not _strays(probes["seen"], staging, _files(fx, HOLD_PHASES)) and list(stages.records) == list(PRE_ALT)
    assert evidence["alt_replay_plan"] == report["alt_replay_plan"] and list(groups) == list(GROUPS)
    held = _canon(evidence)
    with _canaries(monkeypatch, post) as probes, _cal_replay_trapped(monkeypatch, ALT_TRAPS) as (touched, seeds):
        result = audit._alt(stages, models, groups, evidence)
        mark = len(probes["seen"])
        with pytest.raises(audit.AuditError):
            stages.phase("ALT")
        assert len(probes["seen"]) == mark
    assert touched == [] and probes["refused"] == []
    opened = {Path(label) for label in _staged_opens(probes["seen"], staging)}
    assert opened == {staging / label[len("staging/"):] for label in labels}
    assert not _strays(probes["seen"], staging, _files(fx, PHASES))
    _alt_seeds_ok(seeds, complete=True)
    assert _canon(evidence) == held and _tree(staging) == tree
    assert sorted(item.name for item in seal.parent.iterdir()) == reports
    assert type(result) is tuple and len(result) == 3
    derived, parts, replay = result
    assert derived == record["derived"] and _canon(derived) == _canon(record["derived"])
    assert list(stages.records) == list(PHASES) and stages.records["ALT"] == record
    shas = {tuple(row["key"]): row["sha256"] for row in record["partitions"]}
    assert type(parts) is dict and list(parts) == [tuple(key) for key in PRE_ALT_KEYS]
    for key, arrays in fx["spec"]["ALT"][1]:
        got, sha = parts[tuple(key)]
        assert sha == shas[tuple(key)] == _sha256(_stem(fx, key, ".npz")) and _same_arrays(got, arrays), key
    assert {label: stages.inputs.sha.get(label) for label in labels} == labels
    assert all(stages.local.get(label[len("staging/"):]) == {"status": "LOCAL_HASHED_ONLY", "sha256": sha}
               for label, sha in labels.items() if label.endswith(".npz"))
    assert type(replay) is list and len(replay) == len(witness)
    for got, want in zip(replay, witness):
        assert type(got) is dict and ALT_WITNESS <= set(got) and {k: got[k] for k in ALT_WITNESS} == want, want
        assert type(got["index"]) is int and type(got["first_hit"]) is int, want


@pytest.mark.parametrize("case", sorted(ALT_FALSE))
def test_alt_refuses_a_rehashed_alt_array_or_trial_identity_that_passes_the_shape_checks(
        tmp_path, monkeypatch, sealed_alt, case):
    audit = _audit()
    fx, record, info, seal, digest = sealed_alt
    view, columns = _alt_copy(tmp_path, fx), info["columns"]
    derived, parts = _alt_forged(case, fx["spec"]["ALT"], columns)
    forged = _seal(view, "ALT", derived, parts, record["upstream"])
    view["spec"]["ALT"] = [derived, parts]
    _assert_alt_forged(case, record, forged, fx, view, columns)
    cells = [(cid,) for _, cid, _ in columns]
    assert all(pio._alt_valid(cells, arrays, ALT_N, ALT_H, 20, 0) for _, arrays in parts)
    pre, post = _alt_views(view)
    staging, sealed = view["staging"], seal.read_bytes()
    tree = _tree(staging)
    with _canaries(monkeypatch, pre) as probes, _cal_replay_trapped(monkeypatch, PRE_TRAPS) as (touched, seeds):
        evidence, stages, models, groups = audit._verify_pre_alt(staging, seal, digest)
    assert touched == [] and probes["refused"] == [] and _alt_draws(seeds) == []
    assert list(stages.records) == list(PRE_ALT) and stages.root == staging
    with _canaries(monkeypatch, post) as probes, _cal_replay_trapped(monkeypatch, ALT_TRAPS) as (touched, seeds):
        with pytest.raises(audit.AuditError):
            audit._alt(stages, models, groups, evidence)
    assert touched == [] and probes["refused"] == []
    assert not _strays(probes["seen"], staging, _files(view, PHASES))
    _alt_seeds_ok(seeds, complete=False)
    assert _tree(staging) == tree and seal.read_bytes() == sealed


POST_PARAMETERS = ["stages", "groups", "parts", "hold_contrasts"]
POST_B = 10000
POST_KEYS = [("boot", SMOKE[0], *SETUP, "RESIDUAL", family) for family in FAMILIES]
POST_BOOT = [tuple(_words(SMOKE[1], key)) for key in POST_KEYS]
POST_CI = (Fraction(1, 40), Fraction(39, 40))
POST_HEAD_TAILS = (("nominal", Fraction(1, 20)), ("historical_parity", Fraction(1, 60)))
POST_HEAD_ROWS = [(FAMILIES[-1], 0), (FAMILIES[-1], 2)]
POST_HEAD = frozenset({"rmst_info", "rmst_prefix", "d_ni", "n_alt", "B", "method", "bounds", "geometry_summary",
                       "all_I_E_positive", "n_profiles"})
POST_TRIAL = frozenset({"design_id", "setup_id", "application", "family", "alt_phase_digest", "partition_key",
                        "partition_sha256", "prior", "policy_label", "policy_id", "calibration_id", "horizon", "n", "k",
                        "n_censored", "alarm_rate", "rmst_h", "median_detected_h"})
POST_PROVENANCE = ("design_id", "setup_id", "application", "alt_phase_digest", "bootstrap_key", "bootstrap_sha256")
POST_HOLD = (*DIAG_PAIRED_KEYS, "claimability")
POST_PRODUCER = ((pio, ("head_control", "tango_interval", "_tango_score", "_tango_qtilde", "_discordances", "cp_bounds",
                        "null_status", "confirmatory_inference", "_t7_p1_p4_design", "v_rmst_diagnostic",
                        "export_aggregates")),
                 (pio.pdb, ("label_code", "check_entropies")))
POST_IO = tuple(item for item in DIAG_IO if item[0] is not np.random)
POST_AUDIT = (*PRE_KERNELS, "_alt", "_alt_handoff", "_alt_replay", "_verify_pre_alt", "_replay_pre_alt", "_preflight",
              "pre_alt", "_write_pass", "_read", "_npz", "_null", "_directions", "_scan", "_masks")
POST_METHODS = (("_Stages", "phase"), ("_Stages", "read"), ("_Stages", "admitted_alt"), ("_Stages", "_acquire"),
                ("_Inputs", "read"))


def _post_handoff(audit, monkeypatch, fx, seal, digest, record):
    pre, post = _alt_views(fx)
    with _canaries(monkeypatch, pre) as probes, _cal_replay_trapped(monkeypatch, PRE_TRAPS) as (touched, seeds):
        evidence, stages, models, groups = audit._verify_pre_alt(fx["staging"], seal, digest)
    assert touched == [] and probes["refused"] == [] and _alt_draws(seeds) == []
    with _canaries(monkeypatch, post) as probes, _cal_replay_trapped(monkeypatch, ALT_TRAPS) as (touched, seeds):
        derived, parts, _ = audit._alt(stages, models, groups, evidence)
    assert touched == [] and probes["refused"] == []
    _alt_seeds_ok(seeds, complete=True)
    hold, sealed = evidence["hold_contrasts"], json.loads(seal.read_bytes())
    assert derived == record["derived"] and stages.records["ALT"] == record and list(stages.records) == list(PHASES)
    assert stages.admitted is None and list(groups) == list(GROUPS)
    assert _diag_dev(stages.records)["s2_status"] == DISTINCT
    assert list(parts) == [tuple(key) for key in PRE_ALT_KEYS] and [key[5] for key in parts] == list(FAMILIES)
    assert all(arrays["path_index"].tolist() == list(range(ALT_N)) for arrays, _ in parts.values())
    assert len(hold) == len(DIAG_PAIRS) and _canon(hold) == _canon(sealed["hold_contrasts"])
    return stages, groups, parts, hold


def _post_alias(audit, fx, stages, groups, parts):
    shas = {tuple(row["key"]): row["sha256"] for row in stages.records["HOLD"]["partitions"]}
    blocks = [(tuple(key), arrays, shas[tuple(key)]) for key, arrays in fx["spec"]["HOLD"][1]]
    null = stages.records["HOLD"]["derived"]["null_checks"]
    aliased, alias_groups, checks, view = _diag_alias(stages, groups, null, blocks)
    records, common = aliased.records, list(alias_groups["COMMON"])
    sealed = copy.copy(aliased)
    sealed.records = {phase: records[phase] for phase in PRE_ALT}
    hold = audit._hold_diagnostics(sealed, alias_groups, checks, view)[1]
    alt = records["ALT"]
    alt["upstream"] = {phase: records[phase]["phase_digest"] for phase in PRE_ALT}
    for trial in alt["derived"]["trials"].values():
        trial["calibration_ids"] = [cid for cid in trial["calibration_ids"] if cid in common]
    alt["phase_digest"] = _phase_sha(alt)
    cut = {key: ({name: value for name, value in arrays.items()
                  if name in ("path_index", "I_joint") or name.split("_", 1)[1] in common}, sha)
           for key, (arrays, sha) in parts.items()}
    return aliased, alias_groups, cut, hold


def _post_producer(desc, records, alt_true, hold_true):
    H, B, dev = desc["science"]["parameters"]["H"], desc["science"]["bootstrap"]["B"], _diag_dev(records)
    status, thresholds = dev["s2_status"], records["CAL"]["derived"]["thresholds"]
    null, digest = records["HOLD"]["derived"]["null_checks"], records["HOLD"]["phase_digest"]
    geometry = records["SETUP"]["derived"]["setups"][SETUP_NAME]["applications"]["RESIDUAL"]["head"]["geometry"]
    prefix, cells, rows, boots = ("path", desc["campaign"], *SETUP, "HOLD_NULL"), {}, {}, {}
    for variant in ("PRIMARY",) if status == ALIAS else ("PRIMARY", "S2_DEV"):
        for label in P_CONF:
            pid = dev["policies"][variant][label]["policy_id"]
            (cid,) = [c for c, row in thresholds.items() if row["policy_id"] == pid]
            cells[cid] = {"policy_label": label, "variant": variant, "policy_id": pid, "calibration_family": None,
                          "null_status": null[cid]["status"], "h": thresholds[cid]["h"], "prior_status": status}
    hold = {cid: hold_true[cid][0].copy() for cid in cells}
    paths = {cid: (prefix, np.arange(HOLD_N, dtype=np.int64)) for cid in cells}
    for family, key in zip(FAMILIES, POST_KEYS):
        boot = pio._bootstrap_indices(desc["seed"], key, B, ALT_N)
        alt = {cid: alt_true[family]["first_" + cid].copy() for cid in cells}
        found = pio.descriptive_contrasts(desc["mode"], H, family, copy.deepcopy(cells), hold, alt, boot,
                                          hold_paths=paths, desc=copy.deepcopy(desc))
        for row in found:
            row["hold_phase_digest"] = digest
            if (family == FAMILIES[-1] and row["candidate_prior"] == row["reference_prior"]
                    and (row["candidate_policy_label"], row["reference_policy_label"]) == P_CONF[:2]):
                row["head"] = pio._head_diagnostics(copy.deepcopy(desc), alt[row["candidate_calibration_id"]],
                                                    alt[row["reference_calibration_id"]], boot, copy.deepcopy(geometry))
                if "claimability" in row:
                    row["head"]["claimability"] = row["claimability"]
        rows[family], boots[family] = found, boot
    return rows, boots


def _post_boot(key):
    rng = np.random.default_rng(np.random.SeedSequence(_words(SMOKE[1], key)))
    boot = rng.integers(0, ALT_N, size=(POST_B, ALT_N), dtype=np.int64)
    assert boot.dtype == np.int64 and boot.shape == (POST_B, ALT_N) and boot.flags["C_CONTIGUOUS"]
    assert (int(boot.min()), int(boot.max())) == (0, ALT_N - 1)
    return boot, hashlib.sha256(boot.tobytes()).hexdigest()


def _post_times(arrays, cid):
    first = arrays["first_" + cid]
    return first, np.where(first > 0, first, ALT_H).astype(np.int64)


def _post_quantile(sums, p, n):
    s = np.sort(np.asarray(sums, dtype=np.int64))
    r = (len(s) - 1) * p
    k = int(r)
    return float((int(s[k]) + (r - k) * int(s[min(k + 1, len(s) - 1)] - s[k])) / n)


def _post_trials(did, records, alt_true):
    dev, alt, thresholds = _diag_dev(records), records["ALT"], records["CAL"]["derived"]["thresholds"]
    ids, shas = _diag_ids(records), {_canon(row["key"]): row["sha256"] for row in alt["partitions"]}
    groups, rows = GROUPS if dev["s2_status"] == DISTINCT else GROUPS[:1], []
    for key in PRE_ALT_KEYS:
        for group, label in itertools.product(groups, P_CONF):
            cid = ids[group, label]
            first, T = _post_times(alt_true[key[5]], cid)
            k = int((first > 0).sum())
            rows.append({"design_id": did, "setup_id": dev["setup_id"], "application": "RESIDUAL", "family": key[5],
                         "alt_phase_digest": alt["phase_digest"], "partition_key": key,
                         "partition_sha256": shas[_canon(key)], "prior": group, "policy_label": label,
                         "policy_id": thresholds[cid]["policy_id"], "calibration_id": cid, "horizon": ALT_H,
                         "n": ALT_N, "k": k, "n_censored": ALT_N - k, "alarm_rate": k / ALT_N,
                         "rmst_h": int(T.sum()) / ALT_N,
                         "median_detected_h": float(np.median(first[first > 0])) if k else None})
    return rows


def _assert_post_tree(got, want, where):
    if isinstance(want, dict):
        assert type(got) is dict and set(got) == set(want), (where, sorted(set(got) ^ set(want))
                                                              if type(got) is dict else type(got).__name__)
        for key, value in want.items():
            _assert_post_tree(got[key], value, (*where, key))
    elif isinstance(want, (list, tuple)):
        assert type(got) in (list, tuple) and len(got) == len(want), (where, got)
        for i, (item, value) in enumerate(zip(got, want)):
            _assert_post_tree(item, value, (*where, i))
    elif type(want) is float:
        assert type(got) is float and _close(got, want), (where, got, want)
    else:
        assert type(got) is type(want) and got == want, (where, got, want)


def _assert_post_rmst(row, arrays, boot, where):
    (fa, a), (fr, r) = (_post_times(arrays, row[side + "_calibration_id"]) for side in ("candidate", "reference"))
    n = len(a)
    assert _close([row["rmst_candidate"], row["rmst_reference"], row["rmst_difference"]],
                  [int(a.sum()) / n, int(r.sum()) / n, int((a - r).sum()) / n]), where
    assert _close(row["rmst_ratio_candidate_over_reference"], int(a.sum()) / int(r.sum())), where
    assert _close(list(row["rmst_ci"]), [_post_quantile((a - r)[boot].sum(axis=1), p, n) for p in POST_CI]), where
    for side, first in (("candidate", fa), ("reference", fr)):
        k = int((first > 0).sum())
        assert _close([row[side + "_detected_fraction"], row[side + "_censored_fraction"]], [k / n, (n - k) / n]), where
        assert row[side + "_median_given_detection"] == (float(np.median(first[first > 0])) if k else None), where


def _assert_post_head(row, arrays, boot, geometry, desc, where):
    head, H = row["head"], desc["science"]["parameters"]["H"]
    kappa_det, kappa_geo = (desc["science"]["head"][name] for name in ("kappa_det", "kappa_geo"))
    assert row["family"] == FAMILIES[-1] and row["candidate_prior"] == row["reference_prior"], where
    assert (row["candidate_policy_label"], row["reference_policy_label"]) == P_CONF[:2], where
    assert set(head) == POST_HEAD | ({"claimability"} & set(row)), where
    assert head.get("claimability") == row.get("claimability"), where
    a, c = (_post_times(arrays, row[side + "_calibration_id"])[1] for side in ("candidate", "reference"))
    n, ni = len(a), 10 * a - 11 * c
    assert _close([head["rmst_info"], head["rmst_prefix"], head["d_ni"]],
                  [int(a.sum()) / n, int(c.sum()) / n, int(ni.sum()) / (10 * n)]), where
    assert (head["n_alt"], head["B"], head["method"]) == (n, POST_B, "BOOTSTRAP_PERCENTILE_APPROX"), where
    low = geometry["summary"]["f_E"]["min"]
    aligned = geometry["all_I_E_positive"] is True and low is not None and low >= kappa_geo
    assert set(head["bounds"]) == {name for name, _ in POST_HEAD_TAILS}, where
    for name, tail in POST_HEAD_TAILS:
        bound, u = head["bounds"][name], _post_quantile(c[boot].sum(axis=1), 1 - tail, n)
        d_ni = _post_quantile(ni[boot].sum(axis=1), 1 - tail, 10 * n)
        assert _close([bound["tail"], bound["u_prefix"], bound["d_ni_upper"]], [float(tail), u, d_ni]), (where, name)
        detectable, control = u <= kappa_det * H, bound["control"]
        assert (control["geometry_status"], control["prefix_status"], control["valid"]) == (
            ALIGNED if aligned else INCONCLUSIVE,
            "PREFIX_DETECTABLE" if detectable else "PREFIX_DETECTABILITY_NOT_ESTABLISHED",
            aligned and detectable), (where, name)


@contextlib.contextmanager
def _post_sealed(monkeypatch, audit):
    with _cal_replay_trapped(monkeypatch, (*ALT_TRAPS, *POST_PRODUCER)) as (touched, seeds), \
            monkeypatch.context() as m:
        def trap(label):
            def refuse(*args, **kwargs):
                touched.append(label)
                raise AssertionError(f"the post-ALT diagnostics reached {label}")
            return refuse

        for owner, name in POST_IO:
            m.setattr(owner, name, trap(f"{owner.__name__}.{name}"))
        for name in POST_AUDIT:
            m.setattr(audit, name, trap(f"audit.{name}"))
        for owner, name in POST_METHODS:
            m.setattr(getattr(audit, owner), name, trap(f"audit.{owner}.{name}"))
        yield touched, seeds


def _post_call(audit, monkeypatch, stages, groups, parts, hold):
    for arrays, _ in parts.values():
        for value in arrays.values():
            value.setflags(write=False)
    held = [(key, arrays, sha, dict(arrays)) for key, (arrays, sha) in parts.items()]
    state = (_canon([stages.records, groups, hold]), dict(stages.inputs.sha), copy.deepcopy(stages.local))
    with _post_sealed(monkeypatch, audit) as (touched, seeds):
        result = audit._alt_diagnostics(stages, groups, parts, hold)
    assert touched == [] and seeds == POST_BOOT
    assert (_canon([stages.records, groups, hold]), stages.inputs.sha, stages.local) == state
    assert stages.admitted is None and list(stages.records) == list(PHASES)
    after = [(key, arrays, sha, dict(arrays)) for key, (arrays, sha) in parts.items()]
    assert len(after) == len(held) and all(
        k0 == k1 and a0 is a1 and s0 == s1 and list(d0) == list(d1) and all(d0[n] is d1[n] for n in d0)
        for (k0, a0, s0, d0), (k1, a1, s1, d1) in zip(held, after))
    assert type(result) is tuple and len(result) == 2
    trials, contrasts = result
    assert type(trials) is list and type(contrasts) is list
    assert all(type(row) is dict for row in (*trials, *contrasts))
    _canon([trials, contrasts])
    return trials, contrasts


def _assert_post_array_free(result, alt_true):
    lists = list(_json_lists(json.loads(_canon(list(result)))))
    numeric = [len(items) for items in lists if items and all(type(v) in (bool, int, float) for v in items)]
    seen = {_canon(items) for items in lists}
    assert max(numeric, default=0) < ALT_N
    assert not any(_canon(value.tolist()) in seen for arrays in alt_true.values() for value in arrays.values()
                   if value.ndim == 1)


@pytest.mark.parametrize("prior", [DISTINCT, ALIAS], ids=["distinct", "alias_view"])
def test_alt_diagnostics_rebuild_trial_summaries_seven_logical_contrasts_and_same_prior_head_on_one_family_bootstrap(
        monkeypatch, sealed_alt, prior):
    audit = _audit()
    fx, record, info, seal, digest = sealed_alt
    desc, did, width = fx["desc"], fx["did"], len(DIAG_PAIRS)
    scope, alt_true = desc["scope"], {key[5]: arrays for key, arrays in fx["spec"]["ALT"][1]}
    firsts = {cid: first for cid, (first, _) in info["hold_true"].items()}
    stages, groups, parts, hold = _post_handoff(audit, monkeypatch, fx, seal, digest, record)
    if prior == ALIAS:
        stages, groups, parts, hold = _post_alias(audit, fx, stages, groups, parts)
    records, effective = copy.deepcopy(stages.records), GROUPS if prior == DISTINCT else GROUPS[:1]
    dev, alt_record = _diag_dev(records), records["ALT"]
    geometry = records["SETUP"]["derived"]["setups"][SETUP_NAME]["applications"]["RESIDUAL"]["head"]["geometry"]
    assert dev["s2_status"] == prior and list(groups) == list(effective) and list(records) == list(PHASES)
    assert all(records[phase]["phase_digest"] == _phase_sha(records[phase]) for phase in PHASES)
    assert audit.TOLERANCE == (SETUP_RTOL, SETUP_ATOL) and desc["science"]["bootstrap"]["B"] == POST_B
    assert POST_KEYS == [("boot", desc["campaign"], *scope["setups"][0], *scope["applications"], family)
                         for family in scope["families"]]
    assert [key for key in _planned_seed_keys(desc) if key[0] == "boot"] == POST_KEYS
    assert desc["seed_plan_sha256"] == _digest(desc)
    hold_reference = _diag_paired_reference(desc, records, firsts)
    _assert_diag_paired(hold, hold_reference, records, firsts)
    producer, boots = _post_producer(desc, records, alt_true, info["hold_true"])
    explicit, digests = {}, {}
    for family, key in zip(FAMILIES, POST_KEYS):
        explicit[family], digests[family] = _post_boot(key)
        assert boots[family].dtype == np.int64 and np.array_equal(boots[family], explicit[family]), family
    assert len(set(digests.values())) == len(FAMILIES)
    expected = _post_trials(did, records, alt_true)
    assert callable(getattr(audit, "_alt_diagnostics", None)) and audit._alt_diagnostics.__module__ == AUDIT
    assert list(inspect.signature(audit._alt_diagnostics).parameters) == POST_PARAMETERS
    trials, contrasts = _post_call(audit, monkeypatch, stages, groups, parts, hold)
    assert len(trials) == len(expected) == len(FAMILIES) * len(effective) * len(P_CONF)
    for j, (got, want) in enumerate(zip(trials, expected)):
        assert set(want) == POST_TRIAL
        _assert_post_tree(got, want, ("trial", j))
    assert len(contrasts) == len(FAMILIES) * width
    assert [row["bootstrap_key"] for row in contrasts] == [list(key) for key in POST_KEYS for _ in DIAG_PAIRS]
    heads = []
    for f, (family, key) in enumerate(zip(FAMILIES, POST_KEYS)):
        rows, boot, arrays = contrasts[f * width:(f + 1) * width], explicit[family], alt_true[family]
        base = dict(zip(POST_PROVENANCE, (did, dev["setup_id"], "RESIDUAL", alt_record["phase_digest"], list(key),
                                          digests[family])))
        sides = {}
        for i, (got, want) in enumerate(zip(rows, producer[family])):
            _assert_post_tree(got, {**want, **base}, ("contrast", family, i))
            assert (got["family"], got["B"], got["n_alt"], got["n_hold"]) == (family, POST_B, ALT_N, HOLD_N), i
            _assert_post_rmst(got, arrays, boot, (family, i))
            if "head" in got:
                heads.append((family, i))
                _assert_post_head(got, arrays, boot, geometry, desc, (family, i))
            for side in ("candidate", "reference"):
                sides[want[side + "_calibration_id"]] = [want["rmst_" + side], want[side + "_detected_fraction"],
                                                         want[side + "_censored_fraction"],
                                                         want[side + "_median_given_detection"]]
        mine = [row for row in expected if row["family"] == family]
        assert set(sides) == {row["calibration_id"] for row in mine}, family
        for row in mine:
            *fractions, median = sides[row["calibration_id"]]
            values = [row["rmst_h"], row["alarm_rate"], row["n_censored"] / ALT_N]
            assert _close(values, fractions) and row["median_detected_h"] == median, row["calibration_id"]
        projected = [{name: row[name] for name in POST_HOLD if name in row} for row in rows]
        _assert_post_tree(projected, hold, ("hold", family))
        _assert_diag_paired(projected, hold_reference, records, firsts)
        claims = tuple("claimability" in row for row in rows)
        assert claims == (DIAG_CLAIMABLE if prior == DISTINCT else (False,) * width), family
    assert heads == POST_HEAD_ROWS
    head = [contrasts[(len(FAMILIES) - 1) * width + i]["head"] for _, i in POST_HEAD_ROWS]
    if prior == DISTINCT:
        assert all(row["candidate_calibration_id"] != row["reference_calibration_id"] for row in contrasts)
        assert ["claimability" in item for item in head] == [False, True] and head[1]["claimability"] == DIAG_CLAIM
    else:
        assert _canon(head[0]) == _canon(head[1])
        for row in (row for f in range(len(FAMILIES)) for row in contrasts[f * width + 4:(f + 1) * width]):
            assert row["candidate_calibration_id"] == row["reference_calibration_id"]
            assert (row["candidate_prior"], row["reference_prior"]) == GROUPS[::-1]
            assert (row["rmst_difference"], list(row["rmst_ci"]), row["rmst_ratio_candidate_over_reference"]) == (
                0.0, [0.0, 0.0], 1.0)
            assert (row["fpr_b"], row["fpr_c"], row["fpr_delta"]) == (0, 0, 0.0)
    _assert_post_array_free((trials, contrasts), alt_true)


def test_alt_selection_pins_producer_rows(monkeypatch, sealed_alt):
    audit = _audit()
    fx, record, _, seal, digest = sealed_alt
    pre, post = _alt_views(fx)
    with _canaries(monkeypatch, pre) as probes, _cal_replay_trapped(monkeypatch, PRE_TRAPS) as (touched, seeds):
        evidence, stages, models, groups = audit._verify_pre_alt(fx["staging"], seal, digest)
    assert touched == [] and probes["refused"] == [] and _alt_draws(seeds) == []
    with _canaries(monkeypatch, post) as probes, _cal_replay_trapped(monkeypatch, ALT_TRAPS) as (touched, seeds):
        derived, parts, _ = audit._alt(stages, models, groups, evidence)
    assert touched == [] and probes["refused"] == []
    assert derived == record["derived"] and stages.records["ALT"] == record
    want = list(pio._t7_alt_selection_rows(fx["staging"], fx["did"], stages.records, fx["desc"]))
    assert len(want) == 24
    row = next(r for r in want if r["switch_count"] > 0)
    arrays, _ = parts[next(key for key in parts if key[5] == row["family"])]
    mask = arrays["mask_" + str(row["calibration_id"])]
    assert row["switch_count"] == int(np.count_nonzero(mask[:, 1:] != mask[:, :-1]))
    assert list(row["d_counts"]) == np.bincount(np.bitwise_count(mask).ravel(), minlength=row["K"] + 1).tolist()
    assert row["jaccard_denominator"] == mask.size
    assert sum(entry[2] for entry in row["jaccard_counts"]) == row["jaccard_denominator"]
    names = ["_t7_alt_selection_rows", "direction_information", "best_sets"]
    traps = (*ALT_TRAPS, (pio, names))
    with _canaries(monkeypatch, pre) as probes, _cal_replay_trapped(monkeypatch, traps) as (touched, seeds):
        _assert_post_tree(list(audit._alt_selection(stages, models, groups, parts)), want, ("ALT selection",))
    assert probes["seen"] == [] and probes["refused"] == [] and touched == []
    assert set(seeds) == ALT_META and len(seeds) == len(ALT_META)


def test_alt_information_pins_selections_csv(monkeypatch, sealed_alt, tmp_path):
    audit = _audit()
    fx, record, _, seal, digest = sealed_alt
    pre, post = _alt_views(fx)
    with _canaries(monkeypatch, pre) as probes, _cal_replay_trapped(monkeypatch, PRE_TRAPS) as (touched, seeds):
        evidence, stages, models, groups = audit._verify_pre_alt(fx["staging"], seal, digest)
    assert touched == [] and probes["refused"] == [] and _alt_draws(seeds) == []
    with _canaries(monkeypatch, post) as probes, _cal_replay_trapped(monkeypatch, ALT_TRAPS) as (touched, seeds):
        derived, parts, _ = audit._alt(stages, models, groups, evidence)
    assert touched == [] and probes["refused"] == []
    assert derived == record["derived"] and stages.records["ALT"] == record
    out = tmp_path / "reference"
    out.mkdir()
    digest = pio.export_alt_selections(out, fx["staging"], fx["did"], stages.records)
    path = out / "selections.csv"
    want = pio.pandas.read_csv(
        path,
        float_precision="round_trip",
        dtype={
            "design_id": str,
            "setup_id": str,
            "policy_id": str,
            "calibration_id": str,
            "alt_payload_sha256": str,
            "gamma_M": float,
        },
    ).to_dict("records")
    assert digest == _sha256(path)
    assert len(want) == 24
    for row in want:
        if row["policy"] == "FULL_K":
            assert row["d_mean"] == 20
            family = next(arrays["I_joint"] for key, (arrays, _) in parts.items() if key[5] == row["family"])
            assert _close(row["I_joint_mean"], float(np.mean(family)))
    names = ["masked_alt_information", "projection_diagnostics", "direction_information"]
    traps = (*ALT_TRAPS, (pio, names))
    with _canaries(monkeypatch, pre) as probes, _cal_replay_trapped(monkeypatch, traps) as (touched, seeds):
        got = list(audit._alt_information(stages, models, groups, parts))
    _assert_post_tree(got, want, ("ALT information",))
    assert probes["seen"] == [] and probes["refused"] == [] and touched == []
    assert set(seeds) == ALT_META and len(seeds) == len(ALT_META)


def test_publication_pins_realization(monkeypatch, sealed_alt, tmp_path):
    audit = _audit()
    fx, record, _, seal, digest = sealed_alt
    fx = _alt_copy(tmp_path, fx)
    stages, _, _, _ = _post_handoff(audit, monkeypatch, fx, seal, digest, record)
    staging = fx["staging"]
    publication = tmp_path / "published"
    go = tmp_path / "fixture-go.md"
    go_sha = _put(go, f"Synthetic publication fixture for {fx['did']}\n".encode())
    authority = {
        "stage": fx["desc"]["mode"],
        "design_id": fx["did"],
        "go_reference": {"path": go.name, "sha256": go_sha},
    }

    def build(temp, ident, records):
        rows = list(
            pio._staged_descriptive_rows(staging, ident, records, fx["desc"], {}, lambda: None)
        )
        pio.export_payloads(temp, staging, ident, records, descriptive_rows=rows)
        return {"wall_seconds": 0.25}

    (staging / "phases" / "FINAL.json").unlink()
    final = pio.finalize_planned(
        staging, publication, authority, pio.partition_plan(fx["desc"]), build
    )
    expected_bytes = {p.name: p.read_bytes() for p in publication.glob("*.csv")}
    assert set(expected_bytes) == {
        "aggregates.csv",
        "calibration.csv",
        "dev_summary.csv",
        "issues.csv",
        "null_plan_summary.csv",
        "selection_dynamics.csv",
        "selections.csv",
        "trials_summary.csv",
    }
    expected_sha = {
        name: hashlib.sha256(blob).hexdigest() for name, blob in expected_bytes.items()
    }
    manifest_bytes = (publication / "manifest.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    assert final == json.loads((staging / "phases" / "FINAL.json").read_bytes())
    rid, real = pio.realization(stages.records, expected_sha)
    assert rid == manifest["realization_id"]
    assert rid == final["realization_id"]
    assert real == manifest["realization_descriptor"]
    assert final["manifest_sha256"] == hashlib.sha256(manifest_bytes).hexdigest()
    assert manifest["payloads"] == {
        **stages.local,
        **{name: {"status": "PUBLISHED", "sha256": sha} for name, sha in expected_sha.items()},
    }
    assert audit._publication(stages, publication, tmp_path) == (
        expected_bytes,
        expected_sha,
        final,
    )
    selections = publication / "selections.csv"
    pristine = selections.read_bytes()
    selections.write_bytes(pristine + b"stale\n")
    with pytest.raises(audit.AuditError):
        audit._publication(stages, publication, tmp_path)
    selections.write_bytes(pristine)
    go.write_bytes(b"replaced go fixture\n")
    with pytest.raises(audit.AuditError):
        audit._publication(stages, publication, tmp_path)


def test_publication_refuses_rehashed_claimability(monkeypatch, sealed_alt, tmp_path):
    audit = _audit()
    fx, record, _, seal, digest = sealed_alt
    fx = _alt_copy(tmp_path, fx)
    stages, groups, parts, _ = _post_handoff(audit, monkeypatch, fx, seal, digest, record)
    frame, _, fit, _ = _setup_inputs()
    models = {SETUP: (frame, fit)}
    pre = json.loads(seal.read_bytes())

    staging = fx["staging"]
    publication = tmp_path / "published"
    go = tmp_path / "fixture-go.md"
    go_sha = _put(go, f"Synthetic publication fixture for {fx['did']}\n".encode())
    authority = {
        "stage": fx["desc"]["mode"],
        "design_id": fx["did"],
        "go_reference": {"path": go.name, "sha256": go_sha},
    }

    def build(temp, ident, records):
        rows = list(
            pio._staged_descriptive_rows(staging, ident, records, fx["desc"], {}, lambda: None)
        )
        pio.export_payloads(temp, staging, ident, records, descriptive_rows=rows)
        return {"wall_seconds": 0.25}

    (staging / "phases" / "FINAL.json").unlink()
    pio.finalize_planned(staging, publication, authority, pio.partition_plan(fx["desc"]), build)

    pub, shas, _ = audit._publication(stages, publication, tmp_path)

    key = "aggregates.csv"
    table = pio.pandas.read_csv(
        publication / key, float_precision="round_trip", dtype=str, keep_default_na=False
    )
    forged = 0
    for index in table.index:
        if table.at[index, "record_kind"] != "DESCRIPTIVE_CONTRAST":
            continue
        decoded = json.loads(table.at[index, "inference_json"])
        if decoded.get("claimability") != "NULL_FAILED — NOT_CLAIMABLE":
            continue
        del decoded["claimability"]
        table.at[index, "inference_json"] = _canon(decoded).decode()
        forged += 1
        break
    assert forged == 1, forged

    altered = tmp_path / "altered.csv"
    pio.pipelines.save_fair_csv(table, altered)
    forged_pub = {**pub, key: altered.read_bytes()}
    forged_shas = {**shas, key: _sha256(altered)}
    assert forged_shas[key] != shas[key]

    audit._verify_csvs(stages, pub, shas, pre, models, groups, parts)
    with pytest.raises(audit.AuditError):
        audit._verify_csvs(stages, forged_pub, forged_shas, pre, models, groups, parts)


NATIVE_SIZES = {"DEV_LIB": 8, "DEV_NULL": 39, "DEV_ALT": 4, "CAL_NULL": 40, "HOLD_NULL": 40, "ALT": 6}
NATIVE_STATUS = {"smoke": "DESCRIPTIVE_NOMINAL", "pilot": "PILOT_ONLY", "full": "DESCRIPTIVE_NOMINAL"}


def _native_sandbox(monkeypatch, root):
    monkeypatch.setattr(pio, "REPO_ROOT", root)


def _native_go(root, did, stage):
    go = root / f"native-go-{stage}.md"
    sha = _put(go, f"Synthetic native CLI fixture for {did}\n".encode())
    return {"stage": stage, "design_id": did, "go_reference": {"path": go.name, "sha256": sha}}


def _native_config(root, cfg, stage):
    desc = pio.design_descriptor(cfg, stage)
    did = pio.design_id(desc)
    config = root / f"native-{stage}.yaml"
    text = yaml.safe_dump({**cfg, "authorization": _native_go(root, did, stage)}, sort_keys=False)
    config.write_text(text, encoding="utf-8")
    return config, desc


def _native_runtime(desc, seconds):
    plan = pio.partition_plan(desc)
    return {"token": "1" * 32, "deadline": pio.time.monotonic() + seconds,
            "cal_reserves": {pio.pdb.canon(key): {"cpu_seconds": 1, "wall_seconds": 1} for key in plan["CAL"]}}


def _native_reduced(monkeypatch, mode):
    original = pio._t7_p1_p4_design

    def reduced(name, block, campaign=None):
        template = original(name, block, campaign)
        if name == mode:
            run = template["modes"][name]
            run["sizes"] = dict(NATIVE_SIZES)
            if run["null_plan"] is not None:
                run["null_plan"] = {**run["null_plan"], "n_plan": 40, "n_min": 40, "n_cap": 80}
            template["dev"] = {**template["dev"], "n_lib": 8}
        return template

    monkeypatch.setattr(pio, "_t7_p1_p4_design", reduced)
    return reduced


def _native_logical():
    audit = _audit()
    groups, policies = audit.CAL_GROUPS, audit.POLICIES
    logical = [((group, policies[0]), (group, label)) for group in groups for label in policies[1:]]
    logical += [((groups[1], label), (groups[0], label)) for label in policies]
    return [(cg, cp, rg, rp) for (cg, cp), (rg, rp) in logical]


def _assert_native_aggregates(path, did, status):
    rows = _audit()._csv_rows(path.read_bytes(), "aggregates.csv")
    assert Counter(row["record_kind"] for row in rows) == {"DESCRIPTIVE_V_RMST": 1, "DESCRIPTIVE_CONTRAST": 28}
    assert {row["design_id"] for row in rows} == {did}
    summary, *contrasts = rows
    assert summary["record_kind"] == summary["status"] == "DESCRIPTIVE_V_RMST"
    assert all(row["hypothesis"] == "" and row["status"] == status for row in contrasts)
    assert Counter(row["family"] for row in contrasts) == dict.fromkeys(FAMILIES, 7)
    expected = sorted(_native_logical())
    for family in FAMILIES:
        decoded = [row["inference_json"] for row in contrasts if row["family"] == family]
        assert {(row["family"], row["status"]) for row in decoded} == {(family, status)}
        labels = [(row["candidate_prior"], row["candidate_policy_label"],
                   row["reference_prior"], row["reference_policy_label"]) for row in decoded]
        assert sorted(labels) == expected


def test_native_cli_resume_of_the_sealed_smoke_publishes_descriptive_contrasts_that_both_audit_passes_accept(
    monkeypatch, sealed_alt, tmp_path, capsys
):
    audit = _audit()
    fx, _, _, _, _ = sealed_alt
    fx = _alt_copy(tmp_path, fx)
    for name in (*sorted(audit.CODE_FILES), audit.LEGACY, audit.SCRIPT):
        _put(tmp_path / name, (ROOT / name).read_bytes())
    monkeypatch.setattr(audit, "ROOT", tmp_path)
    _native_sandbox(monkeypatch, tmp_path)

    staging = fx["staging"]
    (staging / "phases" / "FINAL.json").unlink()
    _put(staging / "resources.json", _canon({"design_id": fx["did"], "cpu_seconds": {}}) + b"\n")
    config, desc = _native_config(tmp_path, _smoke_cfg(), "smoke")
    assert pio.design_id(desc) == fx["did"]

    publication = tmp_path / "native-cli-published"
    argv = ["--mode", "smoke", "--config", str(config), "--resume", "--log-dir", str(staging.parent.parent),
            "--output-dir", str(publication)]
    code = pio.main(argv, runtime=_native_runtime(fx["desc"], 300))
    assert code == 0, capsys.readouterr().err
    capsys.readouterr()
    final = json.loads((staging / "phases" / "FINAL.json").read_bytes())
    assert final["design_id"] == fx["did"]

    seal, report = tmp_path / "native-seal.json", tmp_path / "native-alt.json"
    base = ["--staging", str(staging)]
    code = audit.main(["--pre-alt", *base, "--report", str(seal)])
    seen = capsys.readouterr()
    assert code == 0, seen.err
    seal_sha = _sha256(seal)
    assert seen.out == seal_sha + "\n"
    sealed = json.loads(seal.read_bytes())
    assert sealed["pass"] == "pre-alt" and sealed["verdict"] == "PASS" and sealed["design_id"] == fx["did"]

    code = audit.main(["--alt", *base, "--publication", str(publication), "--seal", str(seal),
                       "--seal-sha256", seal_sha, "--report", str(report)])
    seen = capsys.readouterr()
    assert code == 0, seen.err
    assert seen.out == _sha256(report) + "\n"
    result = json.loads(report.read_bytes())
    assert result["pass"] == "alt" and result["verdict"] == "PASS" and result["design_id"] == fx["did"]
    assert result["pre_alt_sha256"] == seal_sha
    assert result["realization_id"] == final["realization_id"]
    assert result["manifest_sha256"] == final["manifest_sha256"] == _sha256(publication / "manifest.json")
    assert result["csv_sha256"] == {name: _sha256(publication / name) for name in audit.CSV_NAMES}

    _assert_native_aggregates(publication / "aggregates.csv", fx["did"], NATIVE_STATUS["smoke"])


@pytest.mark.parametrize("mode", ["pilot", "full"])
def test_native_cli_fresh_reduced_pilot_and_full_publish_28_logical_descriptive_contrasts(
    monkeypatch, tmp_path, capsys, mode
):
    _native_sandbox(monkeypatch, tmp_path)
    reduced = _native_reduced(monkeypatch, mode)
    cfg = yaml.safe_load(
        (ROOT / "configs" / f"pca_info_online_t7_p1_p4_{mode}.yaml").read_text(encoding="utf-8")
    )
    template = reduced(mode, 20 if mode == "full" else None, cfg["campaign"])
    cfg["modes"], cfg["dev"] = template["modes"], template["dev"]
    config, desc = _native_config(tmp_path, cfg, mode)
    did = pio.design_id(desc)
    assert desc["mode"] == mode and desc["sizes"] == NATIVE_SIZES
    assert ("allocation" in desc) == (mode == "full") and (desc["null_plan"] is not None) == (mode == "full")

    publication = tmp_path / "native-cli-published"
    argv = ["--mode", mode, "--config", str(config), "--log-dir", str(tmp_path / "logs"),
            "--output-dir", str(publication)]
    code = pio.main(argv, runtime=_native_runtime(desc, 900))
    assert code == 0, capsys.readouterr().err
    manifest = json.loads((publication / "manifest.json").read_bytes())
    assert manifest["status"] == "COMPLETE" and manifest["design_id"] == did
    assert manifest["authority"]["stage"] == mode

    _assert_native_aggregates(publication / "aggregates.csv", did, NATIVE_STATUS[mode])


def test_audit_cli_seals_and_audits_the_same_publication(monkeypatch, sealed_alt, tmp_path, capsys):
    audit = _audit()
    fx, _, info, _, _ = sealed_alt
    fx = _alt_copy(tmp_path, fx)
    for name in (*sorted(audit.CODE_FILES), audit.LEGACY, audit.SCRIPT):
        _put(tmp_path / name, (ROOT / name).read_bytes())
    monkeypatch.setattr(audit, "ROOT", tmp_path)

    staging = fx["staging"]
    publication = tmp_path / "cli-published"
    go = tmp_path / "fixture-go.md"
    authority = {
        "stage": fx["desc"]["mode"],
        "design_id": fx["did"],
        "go_reference": {
            "path": go.name,
            "sha256": _put(go, f"Synthetic CLI fixture for {fx['did']}\n".encode()),
        },
    }

    def build(temp, ident, records):
        rows = list(
            pio._staged_descriptive_rows(staging, ident, records, fx["desc"], {}, lambda: None)
        )
        pio.export_payloads(temp, staging, ident, records, descriptive_rows=rows)
        return {"wall_seconds": 0.25}

    (staging / "phases" / "FINAL.json").unlink()
    final = pio.finalize_planned(
        staging, publication, authority, pio.partition_plan(fx["desc"]), build
    )

    base = ["--staging", str(staging)]
    seal = tmp_path / "seal.json"
    report = tmp_path / "alt.json"
    decoys = fx["decoys"] | {publication.name}

    with _canaries(monkeypatch, {**fx, "decoys": decoys}) as probes:
        assert audit.main(["--pre-alt", *base, "--report", str(seal)]) == 0
    assert probes["refused"] == []
    seal_sha = _sha256(seal)
    assert capsys.readouterr().out == seal_sha + "\n"

    sealed = json.loads(seal.read_bytes())
    assert sealed["schema"] == audit.REPORT_SCHEMA
    assert sealed["pass"] == "pre-alt"
    assert sealed["verdict"] == "PASS"
    assert sealed["design_id"] == fx["did"]

    alt = [
        "--alt",
        *base,
        "--publication",
        str(publication),
        "--seal",
        str(seal),
        "--report",
        str(report),
    ]
    with _canaries(monkeypatch, {**fx, "decoys": decoys}) as probes:
        assert audit.main([*alt, "--seal-sha256", "0" * 64]) == 2
    assert "DESIGN_REFUSED" in capsys.readouterr().err
    if report.exists():
        assert json.loads(report.read_bytes())["verdict"] != "PASS"
        report.unlink()
    assert probes["refused"] == []

    assert audit.main([*alt, "--seal-sha256", seal_sha]) == 0
    report_sha = _sha256(report)
    assert capsys.readouterr().out == report_sha + "\n"
    result = json.loads(report.read_bytes())
    assert result["schema"] == audit.REPORT_SCHEMA
    assert result["pass"] == "alt"
    assert result["verdict"] == "PASS"
    assert result["design_id"] == fx["did"]
    assert result["pre_alt_sha256"] == seal_sha
    assert result["realization_id"] == final["realization_id"]
    assert result["manifest_sha256"] == final["manifest_sha256"]
    assert len(result["alt_replay"]) == len(info["alt_witness"])
    expected_csv = {name: _sha256(publication / name) for name in audit.CSV_NAMES}
    assert result["csv_sha256"] == expected_csv

    before = report.read_bytes()
    assert audit.main([*alt, "--seal-sha256", seal_sha]) == 2
    assert report.read_bytes() == before
    capsys.readouterr()

    with pytest.raises(SystemExit) as refused_argv:
        audit.main(
            ["--pre-alt", *base, "--publication", str(publication), "--report", str(seal)]
        )
    assert refused_argv.value.code == 2


@pytest.mark.parametrize("aliased", ["report", "staging"])
def test_audit_alt_refuses_link_parent_before_descendant_probe(monkeypatch, tmp_path, aliased):
    audit = _audit()
    publication = tmp_path / "published"
    publication.mkdir()
    alias = tmp_path / "alias"
    alias.symlink_to(publication, target_is_directory=True)
    staging = tmp_path / "staging"
    staging.mkdir()
    report = tmp_path / "report.json"
    marker = "untrusted-audit-child"
    if aliased == "report":
        report = alias / marker
    else:
        staging = alias / marker

    with _canaries(monkeypatch, {"decoys": {marker}, "dirs": {publication}}) as probes:
        with pytest.raises(audit.AuditError):
            audit.audit_alt(
                staging, publication, tmp_path / "missing-seal.json", "0" * 64, report
            )

    assert probes["refused"] == []
    assert not report.exists()
