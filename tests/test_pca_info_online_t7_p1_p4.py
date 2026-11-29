import csv
import hashlib
import inspect
import io
import itertools
import json
import math
import shutil
import zlib
from fractions import Fraction

import numpy as np
import pandas as pd
import pytest
import yaml
from scipy.stats import norm

from experiments import pca_drift_benchmark as pdb
from experiments import pca_info_online as pio

SCHEMA = "pca_info_online/t7_p1_p4/1"
FAMILIES = ["F0_ISOTROPIC_RESIDUAL", "F1_TAIL_RESIDUAL", "F2_STRUCTURED_RESIDUAL", "F_HEAD_RESIDUAL"]
SIGNED = {"application": "RESIDUAL", "q": "I_star/4", "signs": "RADEMACHER_PER_AXIS_AND_PATH"}
ARM = "FITTED_LW_T7"
CAPS = {"full": {"DEV_NULL": 1000, "DEV_ALT": 200, "CAL_NULL": 10000, "NULL_PLAN": 2000, "HOLD_NULL": 20000,
                 "ALT": 2000},
        "pilot": {"DEV_NULL": 200, "DEV_ALT": 50, "CAL_NULL": 200, "HOLD_NULL": 200, "ALT": 200}}
TOTALS = {"full": 44406, "pilot": 2256}
QUAL = {"cal10k": ("T7_P1_P4_QUAL_CAL10K", 323203, 10093), "smoke": ("T7_P1_P4_QUAL_SMOKE", 323204, 927)}
QUAL_CAPS = {"cal10k": {"DEV_NULL": 39, "DEV_ALT": 4, "CAL_NULL": 10000, "NULL_PLAN": 0, "HOLD_NULL": 0, "ALT": 0},
             "smoke": {"DEV_NULL": 39, "DEV_ALT": 4, "CAL_NULL": 200, "NULL_PLAN": 200, "HOLD_NULL": 400, "ALT": 6}}
QUAL_HEADS = {kind: {"frame": 1, "fit": 1, "devlib": 4 * 8, **({"boot": 4} if kind == "smoke" else {}),
                     **{f"path:{r}": n for r, n in caps.items() if n}, "meta:DEV_ALT": 4 * 4,
                     **({"meta:ALT": 4 * 6} if kind == "smoke" else {})}
              for kind, caps in QUAL_CAPS.items()}
PRIOR = 2 * math.log(250 / 0.05) / (250 * 20)
GRID = (1, 4, 16, 64)
P_CONF = ("ONLINE_INFO_MIX_W128", "ONLINE_PREFIX_MIX_W128", "FULL_K")
WIN = ((10.0, 10.0, 10.0, 10.0), (10.0, 10.0, 10.0, 10.0), (10.0, 10.0, 10.0, 58.0))
LOSE = ((20.0, 20.0, 20.0, 20.0), (20.0, 20.0, 20.0, 20.0), (20.0, 20.0, 20.0, 2.0))


class _Stop(Exception):
    pass


def _crc(label):
    return zlib.crc32(label.encode("utf-8"))


def _words(cfg, key):
    return [32, cfg["seed"], _crc(cfg["campaign"]), _crc(key[0]),
            *(_crc(part) if isinstance(part, str) else part for part in key[2:])]


def _canary(monkeypatch):
    seen = []

    def seq(entropy=None, *args, **kwargs):
        seen.append([int(word) for word in entropy])
        raise _Stop

    monkeypatch.setattr(np.random, "SeedSequence", seq)
    return seen


def _heads(keys):
    heads = {}
    for key in keys:
        head = f"{key[0]}:{key[5]}" if key[0] in ("path", "meta") else key[0]
        heads[head] = heads.get(head, 0) + 1
    return heads


def _cfg(mode):
    full = mode == "full"
    if full:
        run = {"sizes": {"DEV_LIB": 100, "DEV_NULL": 1000, "DEV_ALT": 200, "CAL_NULL": 10000, "HOLD_NULL": 2000,
                         "ALT": 2000},
               "allocation": {"cal_groups": ["COMMON", "S2_DEV"], "hold_block_rows": 1000},
               "null_plan": {"m": 3, "eps": 0.01, "eps_v": 0.01, "eta": 0.10, "beta": 0.20, "n_plan": 2000,
                             "n_min": 2000, "n_cap": 20000}}
    else:
        run = {"sizes": {"DEV_LIB": 100, "DEV_NULL": 200, "DEV_ALT": 50, "CAL_NULL": 200, "HOLD_NULL": 200,
                         "ALT": 200},
               "null_plan": None}
    return {
        "schema_version": SCHEMA, "campaign": f"T7_P1_P4_{mode.upper()}", "seed": 323201 if full else 323202,
        "setup_seed_convention": "B",
        "parameters": {"H": 250, "K": 20, "alpha": 0.05, "T_fit": 1000, "I_star": 0.25, "gamma_M": 504,
                       "windows": [128], "primary_window": 128, "s2_rule": "2*ln(H/alpha)/(H*K)",
                       "affine": "AFF_OLS_1_16", "frame": "QR_FIRST_COLUMN_ONES",
                       "spectrum": {"lambda_1": 16.0, "floor": 0.05, "scale": 6.0, "decay": 8.0}},
        "applications": {"RESIDUAL": [2, 21]},
        "families": {"F0_ISOTROPIC_RESIDUAL": {"application": "RESIDUAL", "support": "UNIFORM_SPHERE"},
                     "F1_TAIL_RESIDUAL": {**SIGNED, "support": [18, 19, 20, 21]},
                     "F2_STRUCTURED_RESIDUAL": {**SIGNED, "support": [3, 9, 17, 21]},
                     "F_HEAD_RESIDUAL": {**SIGNED, "support": [2, 3, 4, 5]}},
        "policies": {"online": {"orders": ["INFO", "PREFIX"], "costs": ["MIX"], "windows": [128]},
                     "static": ["FULL_K"]},
        "dev": {"families": list(FAMILIES), "n_lib": 100, "d_grid": [1, 2, 4, 8, 16, 20], "s2_grid": [1, 4, 16, 64],
                "select_s2": True, "criterion": "MEAN_RMST_H_EQUAL_POLICY_AND_FAMILY_WEIGHTS", "ties": "SMALLEST"},
        "null_status": {"tail": 0.05, "eps_v": 0.01}, "bootstrap": {"B": 10000},
        "head": {"kappa_geo": 0.80, "kappa_det": 0.80, "delta_NI": 0.10},
        "inference": "DESCRIPTIVE_NOMINAL" if full else "PILOT_ONLY", "fit_scope": "FIT_CONDITIONAL",
        "modes": {mode: run},
        "scope": {"setups": [["FITTED_LW_T7", 239, 0]], "applications": ["RESIDUAL"], "families": list(FAMILIES),
                  "policies": ["ONLINE_INFO_MIX_W128", "ONLINE_PREFIX_MIX_W128", "FULL_K"]},
        "envelope": {"memory_max_gib": 8, "cpu_hours_max": 6.0 if full else 2.0,
                     "wall_seconds_per_invocation": 2700, "jobs_max": 1},
        "authorization": None}


def _qual(kind, block=1000):
    cfg, probe = _cfg("full"), kind == "cal10k"
    campaign, seed, _ = QUAL[kind]
    plan = {**cfg["modes"]["full"]["null_plan"], "n_plan": 200, "n_min": 200, "n_cap": 400}
    run = {"sizes": {"DEV_LIB": 8, "DEV_NULL": 39, "DEV_ALT": 4, "CAL_NULL": 10000 if probe else 200,
                     "HOLD_NULL": 0 if probe else 200, "ALT": 0 if probe else 6},
           "allocation": {"cal_groups": ["COMMON", "S2_DEV"], "hold_block_rows": block},
           "null_plan": None if probe else plan}
    return {**cfg, "campaign": campaign, "seed": seed, "inference": "QUALIFICATION_ONLY",
            "dev": {**cfg["dev"], "n_lib": 8}, "modes": {"smoke": run}}


def test_full_descriptor_is_active_allocated_with_applicable_null_plan_m3():
    desc = pio.design_descriptor(_cfg("full"), "full")
    assert (desc["schema_version"], desc["mode"]) == (SCHEMA, "full")
    assert "phi" not in desc and "phi" not in desc["science"]
    assert desc["allocation"]["cal_groups"] == ["COMMON", "S2_DEV"] and desc["null_plan"]["m"] == 3
    assert pio._plan_applies(desc) is True


def test_pilot_descriptor_is_active_unallocated_with_s2_and_inapplicable_null_plan():
    desc = pio.design_descriptor(_cfg("pilot"), "pilot")
    assert (desc["schema_version"], desc["mode"]) == (SCHEMA, "pilot")
    assert "phi" not in desc and "phi" not in desc["science"]
    assert "allocation" not in desc and desc["null_plan"] is None and desc["science"]["dev"]["select_s2"] is True
    assert pio._plan_applies(desc) is False


@pytest.mark.parametrize("mode, path, value", [
    ("full", ("schema_version",), SCHEMA + "-draft"),
    ("pilot", ("setup_seed_convention",), None),
    ("full", ("scope", "setups"), [["FITTED_LW_T7", 240, 0]]),
    ("full", ("modes", "full", "allocation", "cal_groups"), ["COMMON"]),
    ("full", ("modes", "full", "null_plan", "m"), 2),
    ("pilot", ("modes", "pilot", "allocation"), {"cal_groups": ["COMMON", "S2_DEV"], "hold_block_rows": 1000})])
def test_invalid_t7_designs_are_refused_before_effects(mode, path, value):
    cfg = _cfg(mode)
    node = cfg
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value
    with pytest.raises(ValueError):
        pio.design_descriptor(cfg, mode)
    with pytest.raises(pio.AuthorizationRefused):
        pio.authorize(mode, cfg, {}, 1)


@pytest.mark.parametrize("mode", ["full", "pilot"])
def test_pure_guard_accepts_matching_go_and_refuses_tampered_identity_and_sha(tmp_path, monkeypatch, mode):
    cfg = _cfg(mode)
    desc = pio.design_descriptor(cfg, mode)
    did = pio.design_id(desc)
    go = tmp_path / f"GO-{mode}.md"
    go.write_text(f"GO {mode} {did}\n")
    ref = {"path": go.name, "sha256": hashlib.sha256(go.read_bytes()).hexdigest()}
    block = {"stage": mode, "design_id": did, "go_reference": ref}
    granted = {**cfg, "authorization": block}
    monkeypatch.setattr(pio, "REPO_ROOT", tmp_path)
    grant = pio.authorize(mode, granted, desc, 1)
    assert (grant["stage"], grant["design_id"], grant["go_reference"]) == (mode, did, ref)
    corrupt = {**ref, "sha256": format(int(ref["sha256"], 16) ^ 1, "064x")}
    for bad_cfg, bad_desc in (({**granted, "setup_seed_convention": "A"}, desc),
                              (granted, {**desc, "schema_version": SCHEMA + "-draft"}),
                              ({**granted, "authorization": {**block, "go_reference": corrupt}}, desc)):
        with pytest.raises(pio.AuthorizationRefused):
            pio.authorize(mode, bad_cfg, bad_desc, 1)


@pytest.mark.parametrize("mode", ["full", "pilot"])
def test_main_refuses_null_authority_at_the_guard_before_staging(tmp_path, monkeypatch, capsys, mode):
    config, out, logs = tmp_path / "t7.yaml", tmp_path / "out", tmp_path / "logs"
    config.write_text(yaml.safe_dump(_cfg(mode), sort_keys=False))
    guarded, authorize = [], pio.authorize

    def staging_canary(stage, *args, **kwargs):
        guarded.append(stage)
        guarded.append(authorize(stage, *args, **kwargs))
        raise AssertionError("staging entered without a GO")

    monkeypatch.setattr(pio, "authorize", staging_canary)
    rc = pio.main(["--config", str(config), "--mode", mode, "--output-dir", str(out), "--log-dir", str(logs)])
    assert (rc, guarded) == (2, [mode]), capsys.readouterr().err
    assert not out.exists() and not logs.exists()


@pytest.mark.parametrize("mode", ["full", "pilot"])
def test_seed_inventory_plans_unique_primitive_entropies_of_the_t7_campaign(mode):
    cfg, caps = _cfg(mode), CAPS[mode]
    plan = pio.seed_plan(cfg, mode)
    keys, words = plan["keys"], [_words(cfg, key) for key in plan["keys"]]
    heads = {"frame": 1, "fit": 1, "devlib": 4 * 100, "boot": 4, **{f"path:{r}": n for r, n in caps.items()},
             "meta:DEV_ALT": 4 * caps["DEV_ALT"], "meta:ALT": 4 * caps["ALT"]}
    canonical = json.dumps(sorted(words), sort_keys=True, separators=(",", ":"))
    assert len(keys) == len(set(keys)) == len({tuple(w) for w in words}) == sum(heads.values()) == TOTALS[mode]
    assert _heads(keys) == heads and {key[1] for key in keys} == {cfg["campaign"]} and min(map(len, words)) >= 5
    assert plan["sha256"] == hashlib.sha256(canonical.encode()).hexdigest()
    assert pio.design_descriptor(cfg, mode)["seed_plan_sha256"] == plan["sha256"]


@pytest.mark.parametrize(("kind", "use_runtime"), [("cal10k", False), ("smoke", False), ("cal10k", True)])
def test_qualification_cli_stops_after_cal_only_for_cal10k(tmp_path, monkeypatch, kind, use_runtime):
    cfg, mode = _qual(kind), "smoke"
    desc = pio.design_descriptor(cfg, mode)
    did = pio.design_id(desc)
    go = tmp_path / "fixture-go.md"
    go.write_text(f"GO {mode} {did}\n")
    auth = {"stage": mode, "design_id": did, "go_reference": {"path": go.name, "sha256": pdb.file_sha256(go)}}
    config, out, logs = tmp_path / "qual.yaml", tmp_path / "output", tmp_path / "logs"
    config.write_text(yaml.safe_dump({**cfg, "authorization": auth}))
    phases = logs / "staging" / did[:16] / "phases"
    calls = []
    runtime = {
        "token": "1" * 32, "deadline": pio.time.monotonic() + 200,
        "cal_reserves": {pdb.canon(key): {"cpu_seconds": 120.0, "wall_seconds": 140.0}
                         for key in pio.partition_plan(desc)["CAL"]},
    } if use_runtime else {}

    def phase_record(phase):
        def controller(cfg, mode, context):
            calls.append(phase)
            assert kind != "cal10k" or phase in pio.PHASES[:3], f"CAL10K entered {phase}"
            if phase == "CAL" and use_runtime:
                assert {key: context[key] for key in runtime} == runtime
            record = {"design_id": did, "phase": phase, "phase_digest": "3" * 64}
            phases.mkdir(exist_ok=True)
            (phases / f"{phase}.json").write_text(pdb.canon(record))
            return record
        return controller

    def finalize(*args):
        calls.append("FINAL")
        assert kind != "cal10k", "CAL10K entered finalization"
        return {"status": "PUBLISHED"}

    monkeypatch.setattr(pio, "REPO_ROOT", tmp_path)
    for phase in pio.PHASES:
        monkeypatch.setattr(pio, f"{phase.lower()}_phase", phase_record(phase))
    monkeypatch.setattr(pio, "_planned_progress", lambda *args: (dict.fromkeys(pio.PHASES), []))
    monkeypatch.setattr(pio, "finalize_planned", finalize)
    if use_runtime:
        assert "runtime" in inspect.signature(pio.main).parameters, "missing runtime context handoff"
    rc = pio.main(["--config", str(config), "--mode", mode, "--output-dir", str(out), "--log-dir", str(logs)],
                  **({"runtime": runtime} if use_runtime else {}))
    assert rc == 0, (kind, rc, calls)
    expected = pio.PHASES[:3] if kind == "cal10k" else (*pio.PHASES, "FINAL")
    assert calls == list(expected), (calls, expected)
    assert json.loads((phases / "CAL.json").read_text())["design_id"] == did
    if use_runtime:
        journal = json.loads((phases.parent / "resources.json").read_text())
        assert set(journal["cpu_seconds"]) == {runtime["token"]}
    if kind == "cal10k":
        assert sorted(p.name for p in phases.iterdir()) == ["CAL.json", "DEV.json", "SETUP.json"]
        assert not out.exists(), out


def test_full_and_pilot_entropies_are_disjoint_with_cal_one_primitive_cohort_and_no_group_words():
    entropies, legacy = {}, {_crc("FULL"), _crc("PILOT")}
    for mode in ("full", "pilot"):
        cfg = _cfg(mode)
        campaign, keys, n_cal = cfg["campaign"], pio.seed_plan(cfg, mode)["keys"], CAPS[mode]["CAL_NULL"]
        labels = {part for key in keys for part in key if isinstance(part, str)}
        cal = [key for key in keys if key[0] == "path" and key[5] == "CAL_NULL"]
        assert labels == {"frame", "fit", "path", "meta", "devlib", "boot", campaign, ARM, "RESIDUAL",
                          *CAPS[mode], *FAMILIES}
        assert not {"COMMON", "S2_DEV", "PRIOR"} & labels and len(cal) == n_cal
        assert set(cal) == {("path", campaign, ARM, 239, 0, "CAL_NULL", i) for i in range(n_cal)}
        entropies[mode] = {tuple(_words(cfg, key)) for key in keys}
        assert {w[:3] for w in entropies[mode]} == {(32, cfg["seed"], _crc(campaign))}
        assert not legacy & {w[2] for w in entropies[mode]}
    assert not entropies["full"] & entropies["pilot"]
    assert len(entropies["full"] | entropies["pilot"]) == TOTALS["full"] + TOTALS["pilot"]


@pytest.mark.parametrize("mode", ["full", "pilot"])
def test_planned_path_and_meta_indices_are_dense_up_to_their_caps(mode):
    cfg, caps = _cfg(mode), CAPS[mode]
    campaign, keys, setup = cfg["campaign"], set(pio.seed_plan(cfg, mode)["keys"]), (ARM, 239, 0)
    indices = {}
    for key in keys:
        if key[0] in ("path", "meta"):
            indices.setdefault(key[:-1], []).append(key[-1])
    expected = {("path", campaign, *setup, r): n for r, n in caps.items()}
    expected.update({("meta", campaign, *setup, r, f): caps[r] for r in ("DEV_ALT", "ALT") for f in FAMILIES})
    assert {head: sorted(v) for head, v in indices.items()} == {head: list(range(n)) for head, n in expected.items()}
    assert {("frame", campaign, 239), ("fit", campaign, *setup), ("devlib", campaign, *setup, FAMILIES[0], 99),
            ("boot", campaign, *setup, "RESIDUAL", FAMILIES[3])} <= keys
    assert not {("path", campaign, *setup, r, n) for r, n in caps.items()} & keys
    assert ("devlib", campaign, *setup, FAMILIES[0], 100) not in keys


@pytest.mark.parametrize("mode", ["full", "pilot"])
def test_population_frame_seeds_the_planned_t7_frame_key_before_any_draw(monkeypatch, mode):
    cfg = _cfg(mode)
    key = ("frame", cfg["campaign"], 239)
    assert key in pio.seed_plan(cfg, mode)["keys"]
    seen = _canary(monkeypatch)
    with pytest.raises(_Stop):
        pio.population_frame(cfg, mode, 239)
    assert seen == [_words(cfg, key)]


def test_full_fit_null_request_resolves_t7_words_with_t_fit_rows():
    cfg = _cfg("full")
    desc, key = pio.design_descriptor(cfg, "full"), ("fit", cfg["campaign"], ARM, 239, 0)
    assert key in pio.seed_plan(cfg, "full")["keys"] and "phi" not in desc["science"]
    assert pio._planned_null_key(desc, key, (ARM,)) == (_words(cfg, key), 1000, 239, ARM)


@pytest.mark.parametrize("role, cap", [("CAL_NULL", 10000), ("HOLD_NULL", 20000)])
def test_full_null_path_requests_resolve_t7_words_up_to_cal_and_hold_caps(role, cap):
    cfg = _cfg("full")
    desc, keys = pio.design_descriptor(cfg, "full"), set(pio.seed_plan(cfg, "full")["keys"])
    inside, outside = (("path", cfg["campaign"], ARM, 239, 0, role, i) for i in (cap - 1, cap))
    assert inside in keys and outside not in keys and "phi" not in desc["science"]
    assert pio._planned_null_key(desc, inside, (ARM,)) == (_words(cfg, inside), 250, 239, ARM)
    with pytest.raises(ValueError, match="within its plan cap"):
        pio._planned_null_key(desc, outside, (ARM,))


@pytest.mark.parametrize("role, family, index", [("DEV_ALT", "F_HEAD_RESIDUAL", 199),
                                                 ("ALT", "F1_TAIL_RESIDUAL", 1999)])
def test_full_metadata_requests_seed_planned_t7_words_before_any_draw(monkeypatch, role, family, index):
    cfg = _cfg("full")
    desc, key = pio.design_descriptor(cfg, "full"), ("meta", cfg["campaign"], ARM, 239, 0, role, family, index)
    assert key in pio.seed_plan(cfg, "full")["keys"] and "phi" not in desc["science"]
    seen = _canary(monkeypatch)
    with pytest.raises(_Stop):
        pio.direction_draws(desc, key)
    assert seen == [_words(cfg, key)]


@pytest.mark.parametrize("kind", ["cal10k", "smoke"])
def test_qualification_descriptor_is_an_allocated_smoke_design_bound_to_its_campaign_and_root(kind):
    cfg = _qual(kind)
    desc = pio.design_descriptor(cfg, "smoke")
    assert (desc["schema_version"], desc["mode"], desc["campaign"], desc["seed"]) == (SCHEMA, "smoke", *QUAL[kind][:2])
    assert desc["science"]["inference"] == "QUALIFICATION_ONLY" and desc["science"]["dev"]["n_lib"] == 8
    assert desc["allocation"] == {"cal_groups": ["COMMON", "S2_DEV"], "hold_block_rows": 1000}
    assert pio._plan_applies(desc) is (kind == "smoke") and "phi" not in desc["science"]
    other = QUAL["smoke" if kind == "cal10k" else "cal10k"]
    run = cfg["modes"]["smoke"]
    bad = [{"seed": other[1]}, {"campaign": other[0]}, {"campaign": other[0], "seed": other[1]},
           {"campaign": "T7_P1_P4_FULL", "seed": 323201}, {"inference": "DESCRIPTIVE_NOMINAL"},
           {"dev": {**cfg["dev"], "n_lib": 100}},
           *({"modes": {"smoke": {**run, "allocation": {**run["allocation"], "hold_block_rows": b}}}} for b in (0, 1001))]
    for patch in bad:
        with pytest.raises(ValueError):
            pio.design_descriptor({**cfg, **patch}, "smoke")
    with pytest.raises(ValueError):
        pio.design_descriptor({**cfg, "modes": {"full": run}}, "full")


@pytest.mark.parametrize("kind", ["cal10k", "smoke"])
def test_qualification_seed_plan_is_admitted_with_its_exact_cohorts_and_boot_plan(kind):
    cfg = _qual(kind)
    plan = pio.seed_plan(cfg, "smoke")
    keys, words = plan["keys"], [_words(cfg, key) for key in plan["keys"]]
    canonical = json.dumps(sorted(words), sort_keys=True, separators=(",", ":"))
    assert len(keys) == len(set(keys)) == len({tuple(w) for w in words}) == sum(QUAL_HEADS[kind].values())
    assert len(keys) == QUAL[kind][2] and _heads(keys) == QUAL_HEADS[kind]
    assert {key[1] for key in keys} == {cfg["campaign"]} and min(map(len, words)) >= 5
    assert plan["sha256"] == hashlib.sha256(canonical.encode()).hexdigest()
    assert pio.design_descriptor(cfg, "smoke")["seed_plan_sha256"] == plan["sha256"]
    boot = {("boot", cfg["campaign"], ARM, 239, 0, "RESIDUAL", f) for f in FAMILIES}
    assert {key for key in keys if key[0] == "boot"} == (set() if kind == "cal10k" else boot)


@pytest.mark.parametrize("kind", ["cal10k", "smoke"])
def test_qualification_null_and_devlib_requests_resolve_up_to_effective_caps(kind):
    cfg = _qual(kind)
    camp, desc, keys = cfg["campaign"], pio.design_descriptor(cfg, "smoke"), set(pio.seed_plan(cfg, "smoke")["keys"])
    fit = ("fit", camp, ARM, 239, 0)
    assert fit in keys and pio._planned_null_key(desc, fit, (ARM,)) == (_words(cfg, fit), 1000, 239, ARM)
    for role, cap in QUAL_CAPS[kind].items():
        inside, outside = (("path", camp, ARM, 239, 0, role, i) for i in (cap - 1, cap))
        assert outside not in keys
        with pytest.raises(ValueError, match="within its plan cap"):
            pio._planned_null_key(desc, outside, (ARM,))
        if cap:
            assert inside in keys
            assert pio._planned_null_key(desc, inside, (ARM,)) == (_words(cfg, inside), 250, 239, ARM)
    assert ("devlib", camp, ARM, 239, 0, FAMILIES[0], 7) in keys
    with pytest.raises(ValueError, match="within its plan cap"):
        pio.direction_draws(desc, ("devlib", camp, ARM, 239, 0, FAMILIES[0], 8))


@pytest.mark.parametrize("kind, role, cap", [("cal10k", "DEV_ALT", 4), ("cal10k", "ALT", 0),
                                             ("smoke", "DEV_ALT", 4), ("smoke", "ALT", 6)])
def test_qualification_metadata_requests_seed_planned_words_up_to_their_caps(monkeypatch, kind, role, cap):
    cfg = _qual(kind)
    desc, keys = pio.design_descriptor(cfg, "smoke"), set(pio.seed_plan(cfg, "smoke")["keys"])
    inside, outside = (("meta", cfg["campaign"], ARM, 239, 0, role, FAMILIES[3], i) for i in (cap - 1, cap))
    seen = _canary(monkeypatch)
    with pytest.raises(ValueError, match="within its plan cap"):
        pio.direction_draws(desc, outside)
    assert outside not in keys and seen == []
    if cap:
        with pytest.raises(_Stop):
            pio.direction_draws(desc, inside)
        assert inside in keys and seen == [_words(cfg, inside)]


def test_full_pilot_and_qualification_entropies_are_disjoint_by_campaign_prefix():
    designs = {"full": (_cfg("full"), "full"), "pilot": (_cfg("pilot"), "pilot"),
               "cal10k": (_qual("cal10k"), "smoke"), "smoke": (_qual("smoke"), "smoke")}
    legacy, entropies, prefixes = {_crc("FULL"), _crc("PILOT"), _crc("SMOKE")}, {}, {}
    for name, (cfg, mode) in designs.items():
        keys = pio.seed_plan(cfg, mode)["keys"]
        labels = {part for key in keys for part in key if isinstance(part, str)}
        assert not {"COMMON", "S2_DEV", "PRIOR", "FULL", "PILOT", "SMOKE"} & labels
        entropies[name] = {tuple(_words(cfg, key)) for key in keys}
        prefixes[name] = {w[:3] for w in entropies[name]}
        assert prefixes[name] == {(32, cfg["seed"], _crc(cfg["campaign"]))} and _crc(cfg["campaign"]) not in legacy
    assert len(set().union(*prefixes.values())) == 4
    assert len(set().union(*entropies.values())) == TOTALS["full"] + TOTALS["pilot"] + QUAL["cal10k"][2] + QUAL["smoke"][2]
    desc = pio.design_descriptor(_qual("smoke"), "smoke")
    for campaign in (QUAL["cal10k"][0], "T7_P1_P4_FULL"):
        with pytest.raises(ValueError):
            pio._planned_null_key(desc, ("path", campaign, ARM, 239, 0, "CAL_NULL", 0), (ARM,))


@pytest.mark.parametrize("kind", ["cal10k", "smoke"])
def test_qualification_cannot_inherit_the_optional_smoke_authority(kind):
    cfg = _qual(kind)
    desc = pio.design_descriptor(cfg, "smoke")
    assert cfg["authorization"] is None and len(pio.design_id(desc)) == 64
    with pytest.raises(pio.AuthorizationRefused):
        pio.authorize("smoke", cfg, desc, 1)


def test_full_requests_against_a_forged_empty_scope_raise_value_error_before_any_seed(monkeypatch):
    cfg = _cfg("full")
    desc = pio.design_descriptor(cfg, "full")
    forged = {**desc, "scope": {**desc["scope"], "setups": []}}
    path = ("path", cfg["campaign"], ARM, 239, 0, "CAL_NULL", 0)
    meta = ("meta", cfg["campaign"], ARM, 239, 0, "DEV_ALT", FAMILIES[3], 0)
    seen = _canary(monkeypatch)
    with pytest.raises(ValueError):
        pio._planned_null_key(forged, path, (ARM,))
    with pytest.raises(ValueError):
        pio.direction_draws(forged, meta)
    assert seen == []


def _design(kind, block=1000):
    cfg, mode = (_cfg(kind), kind) if kind == "pilot" else (_qual(kind, block), "smoke")
    return pio.design_descriptor(cfg, mode)


def _row(values):
    return {"h": 1.0, "r": 1, "alarms": 0, "rmst_by_family": dict(zip(FAMILIES, values))}


def _trap(*args, **kwargs):
    raise AssertionError("a partition was read outside DEV_NULL")


def _stub(winners, calls):
    def candidate(Y_null, alts, bundle, alpha, H):
        label, s2 = bundle.get("label"), bundle["s2"]
        calls.append((label, s2, alpha, H, sorted(alts)))
        if label not in P_CONF:
            return _row((30.0,) * 4)
        m = next(m for m in GRID if s2 == m * PRIOR)
        return _row((WIN if m in winners else LOSE)[P_CONF.index(label)])
    return candidate


def _choice(desc, factor):
    d_rows = [{"d": d, "s2": PRIOR, **_row((30.0,) * 4), "J": 30.0} for d in desc["science"]["dev"]["d_grid"]]
    s2_rows = [{"s2": m * PRIOR, "J": 14.0 if m == factor else 18.5,
                "policies": {label: _row((WIN if m == factor else LOSE)[i]) for i, label in enumerate(P_CONF)}}
               for m in GRID]
    return {"d_dev": 1, "s2_dev": factor * PRIOR, "qualification": "COMMON_NOMINAL_ALPHA_DEV",
            "d_candidates": d_rows, "s2_candidates": s2_rows}


@pytest.mark.parametrize("kind", ["pilot", "smoke"])
@pytest.mark.parametrize("winners", [(1,), (4,), (16,), (64,), (1, 4, 16, 64), (16, 64), (4, 64)])
def test_s2_dev_chooser_takes_the_smallest_factor_of_the_equal_policy_family_mean(monkeypatch, kind, winners):
    desc = _design(kind)
    n_null, n_alt = desc["sizes"]["DEV_NULL"], desc["sizes"]["DEV_ALT"]
    assert pio.common_prior(desc) == PRIOR and desc["science"]["dev"]["s2_grid"] == list(GRID)
    assert kind != "pilot" or desc["null_plan"] is None
    assert sum(WIN[2]) > sum(LOSE[2]) and sum(r[3] for r in WIN) > sum(r[3] for r in LOSE)
    Y0, alts, calls = np.zeros((n_null, 250, 20)), {f: np.zeros((n_alt, 250, 20)) for f in FAMILIES}, []
    monkeypatch.setattr(pio, "_dev_candidate", _stub(winners, calls))
    monkeypatch.setattr(pio, "_verify_partition", _trap)
    monkeypatch.setattr(pio, "_load_phase", _trap)
    out = pio.dev_choices(desc, Y0, alts)
    scored = sorted((c[0], c[1]) for c in calls if c[0] in P_CONF)
    assert scored == sorted((label, m * PRIOR) for m in GRID for label in P_CONF)
    assert all(c[2:] == (0.05, 250, sorted(FAMILIES)) for c in calls)
    rows = out["s2_candidates"]
    assert [c["s2"] for c in rows] == [m * PRIOR for m in GRID]
    for m, c in zip(GRID, rows):
        values = [v for label in P_CONF for v in c["policies"][label]["rmst_by_family"].values()]
        assert set(c["policies"]) == set(P_CONF) and len(values) == 12
        assert c["J"] == math.fsum(values) / 12 == (14.0 if m in winners else 18.5)
    assert out["s2_dev"] == min(winners) * PRIOR


@pytest.mark.parametrize("kind", ["pilot", "smoke"])
@pytest.mark.parametrize("factor", GRID)
def test_dev_derived_seals_alias_or_three_distinct_s2_identities_from_dev_null_only(tmp_path, monkeypatch, kind,
                                                                                      factor):
    desc, setup = _design(kind), [ARM, 239, 0]
    name, reads = pdb.canon(setup), []

    def verify(staging, did, upstream, key):
        reads.append(list(key))
        return "e" * 64, desc["sizes"]["DEV_NULL"], {}

    monkeypatch.setattr(pio, "_verify_partition", verify)
    monkeypatch.setattr(pio, "_partition_rows", _trap)
    monkeypatch.setattr(pio, "_load_phase", _trap)
    library = {"setup_id": "5" * 16, "partitions": [], "qbar": [0.05] * 20, "qbar_sha": "6" * 64,
               "dev_library_id": "7" * 16}
    metas = {name: {"RESIDUAL": {"setup_id": "5" * 16, "baselines": {}}}}
    out = pio._dev_derived(desc, tmp_path, pio.design_id(desc), {"SETUP": "8" * 64}, {name: setup}, metas,
                           {name: library}, {name: _choice(desc, factor)})
    cell = out["setups"][name]["RESIDUAL"]
    primary, s2 = cell["policies"]["PRIMARY"], cell["policies"]["S2_DEV"]
    ids, s2_ids = {row["policy_id"] for row in primary.values()}, {row["policy_id"] for row in s2.values()}
    assert reads == [["DEV_NULL", desc["campaign"], ARM, 239, 0]] and cell["policies"]["GAMMA_M"] == {}
    assert set(primary) == set(s2) == set(P_CONF) and len(ids) == 3 and list(out["dev_ids"]) == [
        pdb.canon([*setup, "RESIDUAL"])]
    assert all(row["s2"] == PRIOR and row["status"] == "RUNNABLE" for row in primary.values())
    if factor == 1:
        assert cell["s2_status"] == "S2_DEV_EQUALS_COMMON" and s2 == primary and s2_ids == ids
    else:
        assert cell["s2_status"] == "S2_DEV_DISTINCT" and len(s2_ids) == 3 and not s2_ids & ids
        assert all(s2[label]["s2"] == factor * PRIOR and s2[label]["subset"] == primary[label]["subset"]
                   for label in P_CONF)


DEV_FAULTS = ("s2_common", "multiplier", "float_multiplier", "nested_s2_dev", "s2_status", "primary_prior",
              "s2_dev_prior", "policy_rule_id", "policy_id", "dev_id")


def _sealed(tmp_path, monkeypatch, factor, block=1000):
    desc, setup, sid, upstream = _design("smoke", block), [ARM, 239, 0], "5" * 16, {"SETUP": "8" * 64}
    did, name, campaign = pio.design_id(desc), pdb.canon(setup), desc["campaign"]
    n = {role: desc["sizes"][role] for role in ("DEV_LIB", "DEV_NULL", "DEV_ALT")}
    assert n["DEV_NULL"] == 39 and pdb.predictive_rank(39, desc["science"]["parameters"]["alpha"]) == 1
    tails = [("DEV_NULL", [])] + [(role, [f]) for role in ("DEV_LIB", "DEV_ALT") for f in FAMILIES]
    logical = sorted(([role, campaign, *setup, *tail] for role, tail in tails), key=pdb.canon)
    payloads, reads = {}, []
    for key in logical:
        if key[0] == "DEV_LIB":
            q = np.arange(n["DEV_LIB"] * 20, dtype=np.float64).reshape(n["DEV_LIB"], 20)
            payloads[pdb.canon(key)] = {"q": q / (160.0 * (FAMILIES.index(key[5]) + 1))}
        else:
            payloads[pdb.canon(key)] = {"Y": np.zeros((n[key[0]], 250, 20))}

    def verify(staging, design, lineage, key):
        reads.append(list(key))
        if design != did or lineage != upstream or pdb.canon(key) not in payloads:
            _trap()
        return hashlib.sha256(pdb.canon(key).encode()).hexdigest(), n[key[0]], dict(payloads[pdb.canon(key)])

    rows = [{"key": key, "sha256": hashlib.sha256(pdb.canon(key).encode()).hexdigest(), "n_rows": n[key[0]]}
            for key in logical]
    lib_rows = [row for row in rows if row["key"][0] == "DEV_LIB"]
    qbar = pio.dev_qbar(desc, {row["key"][5]: payloads[pdb.canon(row["key"])]["q"] for row in lib_rows})
    pairs = [[pdb.canon(row["key"]), row["sha256"]] for row in lib_rows]
    library = {"setup_id": sid, "partitions": lib_rows, "qbar": qbar.tolist(), "qbar_sha": pdb.array_sha256(qbar),
               "dev_library_id": pdb.sha16({"setup_id": sid, "partitions": pairs})}
    metas = {name: {"RESIDUAL": {"setup_id": sid, "baselines": {}}}}
    monkeypatch.setattr(pio, "_verify_partition", verify)
    monkeypatch.setattr(pio, "_load_phase", _trap)
    derived = pio._dev_derived(desc, tmp_path, did, upstream, {name: setup}, metas, {name: library},
                               {name: _choice(desc, factor)})
    record = {"design_id": did, "phase": "DEV", "upstream": upstream, "partitions": rows,
              "derived": json.loads(pdb.canon(derived))}
    return {"desc": desc, "did": did, "name": name, "setup": setup, "logical": logical, "metas": metas, "n": n,
            "record": record, "reads": reads}


def _reload(tmp_path, monkeypatch, s, record):
    setup_record, rebuilt, derive = {"phase_digest": "8" * 64}, [], pio._dev_derived

    def load(staging, desc, did, phase, records):
        if (did, phase, records) != (s["did"], "DEV", {"SETUP": setup_record}):
            _trap()
        return record

    def spy(*args, **kwargs):
        rebuilt.append(derive(*args, **kwargs))
        return rebuilt[-1]

    for fn in ("dev_choices", "_dev_candidate", "nonoracle_scan", "dev_qbar", "dev_library_block", "_score_requests",
               "direction_information", "best_sets"):
        monkeypatch.setattr(pio, fn, _trap)
    monkeypatch.setattr(pio, "_load_phase", load)
    monkeypatch.setattr(pio, "_dev_derived", spy)
    n = {role: s["n"][role] for role in ("DEV_NULL", "DEV_ALT")}
    out = pio._dev_reload(s["desc"], tmp_path, s["did"], setup_record, s["logical"], {s["name"]: s["setup"]},
                          s["metas"], n, 250)
    return out, rebuilt


@pytest.mark.parametrize("factor", GRID)
def test_t7_dev_cell_persists_common_prior_and_integer_multiplier_beside_the_nested_s2_dev(tmp_path, monkeypatch,
                                                                                           factor):
    s = _sealed(tmp_path, monkeypatch, factor)
    cell = s["record"]["derived"]["setups"][s["name"]]["RESIDUAL"]
    primary, s2 = cell["policies"]["PRIMARY"], cell["policies"]["S2_DEV"]
    assert s["reads"] == [["DEV_NULL", s["desc"]["campaign"], ARM, 239, 0]]
    assert set(cell) == {"applicability", "setup_id", "library", "choices", "s2_status", "dev_calibration_ids",
                         "policies", "dev_id", "s2_common", "multiplier"}
    assert type(cell["s2_common"]) is float and cell["s2_common"] == PRIOR
    assert type(cell["multiplier"]) is int and cell["multiplier"] == factor
    assert cell["choices"]["s2_dev"] == cell["multiplier"] * cell["s2_common"] == factor * PRIOR
    assert cell["s2_status"] == ("S2_DEV_EQUALS_COMMON" if factor == 1 else "S2_DEV_DISTINCT")
    assert all(row["s2"] == cell["s2_common"] for row in primary.values())
    assert all(row["s2"] == cell["choices"]["s2_dev"] for row in s2.values()) and (s2 == primary) is (factor == 1)
    assert len(set(cell["dev_calibration_ids"])) == len(s["desc"]["science"]["dev"]["d_grid"]) + len(GRID) * 3


@pytest.mark.parametrize("factor", [1, 16])
def test_t7_sealed_dev_reload_rebuilds_the_initial_projection_without_scores_or_later_reads(tmp_path, monkeypatch,
                                                                                            factor):
    s = _sealed(tmp_path, monkeypatch, factor)
    out, rebuilt = _reload(tmp_path, monkeypatch, s, json.loads(pdb.canon(s["record"])))
    cell = rebuilt[0]["setups"][s["name"]]["RESIDUAL"]
    assert out == s["record"] and len(rebuilt) == 1 and pdb.canon(rebuilt[0]) == pdb.canon(s["record"]["derived"])
    assert (cell["multiplier"], cell["s2_common"], cell["choices"]["s2_dev"]) == (factor, PRIOR, factor * PRIOR)
    assert {key[0] for key in s["reads"]} == {"DEV_LIB", "DEV_NULL", "DEV_ALT"}


@pytest.mark.parametrize("factor", [1, 16])
@pytest.mark.parametrize("fault", DEV_FAULTS)
def test_t7_sealed_dev_reload_refuses_corrupt_priors_policy_rows_and_dev_id(tmp_path, monkeypatch, factor, fault):
    s = _sealed(tmp_path, monkeypatch, factor)
    record = json.loads(pdb.canon(s["record"]))
    derived = record["derived"]
    cell = derived["setups"][s["name"]]["RESIDUAL"]
    rows = cell["policies"]
    if fault == "s2_common":
        cell["s2_common"] = 4 * PRIOR
    elif fault == "multiplier":
        cell["multiplier"] = 64
    elif fault == "float_multiplier":
        cell["multiplier"] = float(factor)
    elif fault == "nested_s2_dev":
        cell["choices"]["s2_dev"] = 64 * PRIOR
    elif fault == "s2_status":
        cell["s2_status"] = "S2_DEV_DISTINCT" if factor == 1 else "S2_DEV_EQUALS_COMMON"
    elif fault == "primary_prior":
        rows["PRIMARY"]["FULL_K"]["s2"] = 4 * PRIOR
    elif fault == "s2_dev_prior":
        rows["S2_DEV"]["ONLINE_INFO_MIX_W128"]["s2"] = 64 * PRIOR
    elif fault == "policy_rule_id":
        rows["S2_DEV"]["FULL_K"]["policy_rule_id"] = "0" * 16
    elif fault == "policy_id":
        rows["PRIMARY"]["ONLINE_PREFIX_MIX_W128"]["policy_id"] = "0" * 16
    else:
        cell["dev_id"] = derived["dev_ids"][pdb.canon([*s["setup"], "RESIDUAL"])] = "0" * 16
    assert pdb.canon(record) != pdb.canon(s["record"])
    with pytest.raises(pdb.PartitionMismatch):
        _reload(tmp_path, monkeypatch, s, record)


CAL_N = {"full": 10000, "pilot": 200, "cal10k": 10000, "smoke": 200}


def _cal(desc):
    return [["CAL_NULL", desc["campaign"], ARM, 239, 0, "RESIDUAL", group] for group in ("COMMON", "S2_DEV")]


@pytest.mark.parametrize("kind", ["full", "pilot", "cal10k", "smoke"])
def test_t7_cal_inventory_plans_common_and_s2_dev_cohorts_of_the_primary_residual_cell(kind):
    desc = pio.design_descriptor(_cfg("full"), "full") if kind == "full" else _design(kind)
    keys, plan, camp = _cal(desc), pio.partition_plan(desc), desc["campaign"]
    assert pio._cal_keys(desc) == plan["CAL"] == keys
    assert [pio._expected_rows(desc, "CAL", key, {}) for key in keys] == [CAL_N[kind]] * 2
    if kind == "cal10k":
        assert plan["NULL_PLAN"] == plan["HOLD"] == plan["ALT"] == []
    other = "T7_P1_P4_PILOT" if kind == "full" else "T7_P1_P4_FULL"
    foreign = [[*keys[0][:6], group] for group in ("P_CONF", "OTHER", "PRIOR")] + [keys[0][:6]]
    foreign += [["CAL_NULL", other, ARM, 239, 0, "RESIDUAL", "COMMON"],
                ["CAL_NULL", camp, ARM, 240, 0, "RESIDUAL", "S2_DEV"],
                ["CAL_NULL", camp, "EXACT", 239, 0, "RESIDUAL", "COMMON"]]
    for key in foreign:
        with pytest.raises(ValueError):
            pio._expected_rows(desc, "CAL", key, {})


@pytest.mark.parametrize("factor", [1, 16])
def test_t7_cal_schedule_keeps_both_groups_until_a_sealed_dev_alias_leaves_only_common(tmp_path, monkeypatch,
                                                                                        factor):
    s = _sealed(tmp_path, monkeypatch, factor)
    desc, keys, setup = s["desc"], _cal(s["desc"]), {"SETUP": {"phase_digest": "8" * 64}}
    record = json.loads(pdb.canon(s["record"]))
    assert pio._scheduled_keys(desc, "CAL", list(keys), setup) == keys
    assert pio._scheduled_keys(desc, "CAL", list(keys), {**setup, "DEV": record}) == (
        keys[:1] if factor == 1 else keys)


@pytest.mark.parametrize("factor", [1, 16])
def test_t7_cal_cells_emit_three_alias_or_six_distinct_runnable_identities_split_by_prior(tmp_path, monkeypatch,
                                                                                         factor):
    s = _sealed(tmp_path, monkeypatch, factor)
    cell = json.loads(pdb.canon(s["record"]))["derived"]["setups"][s["name"]]["RESIDUAL"]
    ids = {row["policy_id"]: (label, row["s2"])
           for variant in ("PRIMARY", "S2_DEV") for label, row in cell["policies"][variant].items()}
    cells = pio._cal_cells(s["desc"], "RESIDUAL", cell)
    assert len(cells) == len({c[0] for c in cells}) == len({c[1] for c in cells}) == (3 if factor == 1 else 6)
    assert all(c[2] is None and c[3]["status"] == "RUNNABLE" for c in cells)
    assert {c[1]: (c[3]["label"], c[3]["s2"]) for c in cells} == ids
    assert sorted(ids.values()) == sorted({(label, m * PRIOR) for label in P_CONF for m in {1, factor}})


@pytest.mark.parametrize("kind", ["full", "pilot", "cal10k", "smoke"])
def test_open_staging_writes_then_resumes_the_exact_t7_design_record(tmp_path, kind):
    desc = pio.design_descriptor(_cfg("full"), "full") if kind == "full" else _design(kind)
    did, root = pio.design_id(desc), tmp_path / "log"
    staging = pio.open_staging(root, desc, False)
    text = (staging / "design.json").read_text(encoding="utf-8")
    stored = json.loads(text)
    assert staging == root / "staging" / did[:16] and text == pdb.canon({"design_id": did, "descriptor": desc}) + "\n"
    assert set(stored) == {"design_id", "descriptor"} and stored["design_id"] == did
    assert pdb.canon(stored["descriptor"]) == pdb.canon(desc) and pio.design_id(stored["descriptor"]) == did
    assert pio._staged_design(staging)[0] == did
    with pytest.raises(pio.OutputExists):
        pio.open_staging(root, desc, False)
    assert pio.open_staging(root, desc, True) == staging
    assert (staging / "design.json").read_text(encoding="utf-8") == text
    assert sorted(p.name for p in staging.iterdir()) == ["design.json"]
    unknown, other = {**desc, "schema_version": "pca_info_online/unknown/1"}, tmp_path / "other"
    with pytest.raises(ValueError):
        pio.open_staging(other, unknown, False)
    assert not other.exists()


CAL_DERIVED = {"fixture": "CAL_INVENTORY"}


def _cal_staging(tmp_path, monkeypatch, factor):
    load = pio._load_phase
    s = _sealed(tmp_path, monkeypatch, factor)
    monkeypatch.setattr(pio, "_load_phase", load)
    desc, did, keys = s["desc"], s["did"], _cal(s["desc"])
    staging = tmp_path / "log" / "staging" / did[:16]
    staging.mkdir(parents=True)
    (staging / "design.json").write_text(pdb.canon({"design_id": did, "descriptor": desc}) + "\n", encoding="utf-8")
    setup, dev = {"phase_digest": "8" * 64}, json.loads(pdb.canon(s["record"]))
    dev["phase_digest"] = pio._phase_digest(did, "DEV", dev["upstream"], dev["partitions"], dev["derived"])
    records, upstream = {"SETUP": setup, "DEV": dev}, {"SETUP": setup["phase_digest"], "DEV": dev["phase_digest"]}
    shas = {pdb.canon(key): hashlib.sha256(f"CAL{pdb.canon(key)}".encode()).hexdigest() for key in keys}

    def lineage(path, design, ident, phase, prior):
        if (path, ident, phase, prior) == (staging, did, "SETUP", {}):
            return setup
        if (path, ident, phase, prior) == (staging, did, "DEV", {"SETUP": setup}):
            return dev
        return load(path, design, ident, phase, prior)

    def verify(path, ident, up, key):
        if (path, ident, up) != (staging, did, upstream) or pdb.canon(key) not in shas:
            _trap()
        return shas[pdb.canon(key)], CAL_N["smoke"], {}

    monkeypatch.setattr(pio, "_load_phase", lineage)
    monkeypatch.setattr(pio, "_verify_partition", verify)
    exact, wrong = (keys[:1], keys) if factor == 1 else (keys, keys[:1])
    return {"desc": desc, "did": did, "staging": staging, "load": load, "records": records, "upstream": upstream,
            "shas": shas, "exact": exact, "wrong": wrong}


def _cal_record(c, keys):
    rows = [{"key": list(key), "sha256": c["shas"][pdb.canon(key)], "n_rows": CAL_N["smoke"]} for key in keys]
    rows.sort(key=lambda row: pdb.canon(row["key"]))
    return {"design_id": c["did"], "phase": "CAL", "upstream": c["upstream"], "partitions": rows,
            "derived": CAL_DERIVED, "phase_digest": pio._phase_digest(c["did"], "CAL", c["upstream"], rows, CAL_DERIVED)}


@pytest.mark.parametrize("factor", [1, 16])
def test_t7_cal_record_writes_and_replays_the_exact_effective_group_inventory(tmp_path, monkeypatch, factor):
    c = _cal_staging(tmp_path, monkeypatch, factor)
    path, expected = c["staging"] / "phases" / "CAL.json", _cal_record(c, c["exact"])
    record = pio.phase_record(c["staging"], "CAL", c["upstream"], [list(k) for k in c["exact"]], CAL_DERIVED)
    text = path.read_text(encoding="utf-8")
    assert record == expected and text == pdb.canon(expected) + "\n"
    assert [row["key"][6] for row in record["partitions"]] == (["COMMON"] if factor == 1 else ["COMMON", "S2_DEV"])
    assert c["load"](c["staging"], c["desc"], c["did"], "CAL", dict(c["records"])) == expected
    assert pio.phase_record(c["staging"], "CAL", None, None, None) == expected
    assert pio.phase_record(c["staging"], "CAL", c["upstream"], list(c["exact"]), CAL_DERIVED) == expected
    assert path.read_text(encoding="utf-8") == text


@pytest.mark.parametrize("factor", [1, 16])
def test_t7_cal_record_refuses_a_new_write_of_a_non_effective_group_inventory(tmp_path, monkeypatch, factor):
    c = _cal_staging(tmp_path, monkeypatch, factor)
    assert [key[6] for key in c["wrong"]] == (["COMMON", "S2_DEV"] if factor == 1 else ["COMMON"])
    with pytest.raises((ValueError, pdb.PartitionMismatch)):
        pio.phase_record(c["staging"], "CAL", c["upstream"], list(c["wrong"]), CAL_DERIVED)
    assert not (c["staging"] / "phases" / "CAL.json").exists()


@pytest.mark.parametrize("factor", [1, 16])
def test_t7_cal_load_refuses_a_self_consistent_record_of_a_non_effective_group_inventory(tmp_path, monkeypatch,
                                                                                         factor):
    c = _cal_staging(tmp_path, monkeypatch, factor)
    record = _cal_record(c, c["wrong"])
    assert [row["key"][6] for row in record["partitions"]] == (["COMMON", "S2_DEV"] if factor == 1 else ["COMMON"])
    assert pio._partition_rows(c["staging"], c["did"], c["upstream"], list(c["wrong"])) == record["partitions"]
    (c["staging"] / "phases").mkdir()
    (c["staging"] / "phases" / "CAL.json").write_text(pdb.canon(record) + "\n", encoding="utf-8")
    with pytest.raises(pdb.PartitionMismatch):
        c["load"](c["staging"], c["desc"], c["did"], "CAL", dict(c["records"]))
    with pytest.raises(pdb.PartitionMismatch):
        pio.phase_record(c["staging"], "CAL", None, None, None)


CAL_AUTH = {"fixture": "CAL_GROUPS"}


def _cal_m(label, s2, index):
    return (np.asarray(index) * 37 % 200) / 8.0 + 32.0 * P_CONF.index(label) + (0.0 if s2 == PRIOR else 1024.0)


def _cal_groups(tmp_path, monkeypatch, factor, block=1000):
    verify, load, n = pio._verify_partition, pio._load_phase, CAL_N["smoke"]
    s = _sealed(tmp_path, monkeypatch, factor, block)
    desc, did, name, campaign = s["desc"], s["did"], s["name"], s["desc"]["campaign"]
    setup = {"phase_digest": "8" * 64, "derived": {"setups": {name: {"applications": s["metas"][name]}}}}
    dev = json.loads(pdb.canon(s["record"]))
    dev["phase_digest"] = pio._phase_digest(did, "DEV", dev["upstream"], dev["partitions"], dev["derived"])
    cell, state = dev["derived"]["setups"][name]["RESIDUAL"], {"stop": None}
    log = {label: [] for label in ("score", "scan", "guard", "oracle")}
    scores = np.zeros((n, 250, 20))
    scores[:, 0, 0] = np.arange(n)
    rows = {variant: {label: (row["policy_id"], row["s2"]) for label, row in cell["policies"][variant].items()}
            for variant in ("PRIMARY", "S2_DEV")}

    def lineage(path, design, ident, phase, prior):
        if (ident, phase, prior) == (did, "SETUP", {}):
            return setup
        if (ident, phase, prior) == (did, "DEV", {"SETUP": setup}):
            return dev
        return load(path, design, ident, phase, prior)

    def frozen(path, ident, up, key):
        if up == {} and key[0] in ("frame", "fit"):
            return "f" * 64, 1, {"fixture": np.zeros(1)}
        return verify(path, ident, up, key)

    def score(design, frame, fit, app, requests, context):
        log["score"].append((frame, fit, app, list(requests)))
        Y = np.zeros((len(requests), 250, 20))
        Y[:, 0, 0] = [key[-1] for key, _ in requests]
        return Y

    def scan(Y, bundle, h=None):
        log["scan"].append((bundle["label"], bundle["s2"], pdb.array_sha256(Y)))
        m = _cal_m(bundle["label"], bundle["s2"], Y[:, 0, 0])
        return {"W": np.stack([m - 1.0, m], axis=1)}

    def guarded(context, phase, upstream, key, produce):
        log["guard"].append(list(key))
        if list(key[6:]) == [state["stop"]]:
            raise _Stop
        return pio.partition(context["staging"], phase, upstream, key, produce)

    def oracle(*args, **kwargs):
        log["oracle"].append(len(args))
        raise AssertionError("a non-oracle CAL group requested an ORACLE input or scan")

    def staging(label):
        path = pio.open_staging(tmp_path / label, desc, False)
        (path / "phases").mkdir()
        (path / "phases" / "DEV.json").write_text("{}\n", encoding="utf-8")
        return path

    def run(path):
        context = {"staging": path, "authority": CAL_AUTH, "plan": pio.partition_plan(desc), "token": "cal-groups",
                   "cpu_start": 0.0, "started": 0.0}
        return pio.cal_phase(_qual("smoke", block), "smoke", context)

    def expected(variants):
        out = {}
        for variant in variants:
            for label, (pid, s2) in rows[variant].items():
                m = _cal_m(label, s2, np.arange(n))
                base = {"setup_id": cell["setup_id"], "policy_id": pid, "n_cal": n,
                        "maxima_sha256": pdb.array_sha256(m)}
                h = float(np.nextafter(np.sort(m)[n - 10], np.inf))
                out[pdb.sha16({**base, "rule": "GE"})] = {**base, "h": h, "r": 9, "alarms": 9}
        return {"rule": pio.CAL_RULE, "thresholds": out}

    stubs = {"_verify_partition": frozen, "_load_phase": lineage, "_setup_cache": lambda arrays, key: ("cache", *key),
             "_score_requests": score, "nonoracle_scan": scan, "guarded_partition": guarded,
             "dev_phase": lambda cfg, mode, context: dev, "authorize": lambda mode, cfg, design, jobs: CAL_AUTH,
             "charge_cpu": lambda *args, **kwargs: 0.0, "require_budget": lambda *args, **kwargs: math.inf,
             "calibrate_oracle": oracle, "oracle_scan": oracle, "direction_information": oracle}
    for fn, stub in stubs.items():
        monkeypatch.setattr(pio, fn, stub)
    names = {variant: {"w_" + pdb.sha16([pid, None]) for pid, _ in rows[variant].values()} for variant in rows}
    maxima = {"w_" + pdb.sha16([pid, None]): _cal_m(label, s2, np.arange(n))
              for variant in rows for label, (pid, s2) in rows[variant].items()}
    inputs = (("cache", "frame", campaign, 239), ("cache", "fit", campaign, ARM, 239, 0), "RESIDUAL")
    return {"did": did, "keys": _cal(desc), "log": log, "state": state, "staging": staging, "run": run,
            "upstream": {"SETUP": setup["phase_digest"], "DEV": dev["phase_digest"]}, "rows": rows, "names": names,
            "maxima": maxima, "expected": expected, "scores": pdb.array_sha256(scores),
            "call": (*inputs, [(("path", campaign, ARM, 239, 0, "CAL_NULL", i), None) for i in range(n)])}


def _cal_payload(c, staging, key):
    _, n_rows, arrays = pio._verify_partition(staging, c["did"], c["upstream"], key)
    return pio._partition_path(staging, c["did"], c["upstream"], key), n_rows, arrays


def test_t7_cal_distinct_groups_share_indexed_scores_and_seal_three_ge_identities_each(tmp_path, monkeypatch):
    c = _cal_groups(tmp_path, monkeypatch, 16)
    keys, log, staging = c["keys"], c["log"], c["staging"]("distinct")
    record = c["run"](staging)
    assert [row["key"] for row in record["partitions"]] == keys and log["guard"] == keys and log["oracle"] == []
    assert 1 <= len(log["score"]) <= 2 and all(call == c["call"] for call in log["score"])
    assert sorted(e[:2] for e in log["scan"]) == sorted((label, m * PRIOR) for label in P_CONF for m in (1, 16))
    assert {e[2] for e in log["scan"]} == {c["scores"]} and not c["names"]["PRIMARY"] & c["names"]["S2_DEV"]
    assert record["derived"] == c["expected"](("PRIMARY", "S2_DEV")) and len(record["derived"]["thresholds"]) == 6
    by_policy = {}
    for key, variant in zip(keys, ("PRIMARY", "S2_DEV")):
        _, n_rows, arrays = _cal_payload(c, staging, key)
        assert n_rows == 200 and set(arrays) == c["names"][variant]
        assert all(arrays[k].dtype == np.float64 and np.array_equal(arrays[k], c["maxima"][k]) for k in arrays)
        by_policy.update({pid: arrays["w_" + pdb.sha16([pid, None])] for pid, _ in c["rows"][variant].values()})
    for row in record["derived"]["thresholds"].values():
        m = by_policy[row["policy_id"]]
        assert row["maxima_sha256"] == pdb.array_sha256(m) and pdb.rank_threshold(m, 0.05, "GE") == (row["h"], 9, 9)
        assert np.nextafter(row["h"], -np.inf) - m.min() == 190 / 8 and int((m >= row["h"]).sum()) == row["alarms"]
    assert len(by_policy) == 6 and pio.phase_record(staging, "CAL", None, None, None) == record


def test_t7_cal_resume_before_s2_dev_reloads_sealed_common_and_produces_only_s2_dev(tmp_path, monkeypatch):
    c = _cal_groups(tmp_path, monkeypatch, 16)
    keys, log, state = c["keys"], c["log"], c["state"]
    continuous = c["staging"]("continuous")
    record = c["run"](continuous)
    reference = {pdb.canon(key): _cal_payload(c, continuous, key)[2] for key in keys}
    resumed = c["staging"]("resumed")
    other, cal = pio._partition_path(resumed, c["did"], c["upstream"], keys[1]), resumed / "phases" / "CAL.json"
    for entries in log.values():
        entries.clear()
    state["stop"] = "S2_DEV"
    with pytest.raises(_Stop):
        c["run"](resumed)
    common, n_rows, arrays = _cal_payload(c, resumed, keys[0])
    files = [common.with_suffix(".json"), common.with_suffix(".npz")]
    assert sorted((resumed / "partitions").iterdir()) == sorted(files) and not cal.exists()
    assert log["guard"] == keys and log["score"] == [c["call"]] and {e[1] for e in log["scan"]} == {PRIOR}
    assert n_rows == 200 and set(arrays) == c["names"]["PRIMARY"]
    assert all(np.array_equal(arrays[k], reference[pdb.canon(keys[0])][k]) for k in arrays)
    sealed = {path: path.read_bytes() for path in files}
    sidecar, payload = json.loads(sealed[files[0]]), hashlib.sha256(sealed[files[1]]).hexdigest()
    assert sidecar["payload_sha256"] == payload == record["partitions"][0]["sha256"]
    state["stop"] = None
    files[0].write_text(pdb.canon({**sidecar, "payload_sha256": "0" * 64}) + "\n", encoding="utf-8")
    for entries in log.values():
        entries.clear()
    with pytest.raises(pdb.PartitionMismatch):
        c["run"](resumed)
    assert log["guard"] == log["score"] == [] and not other.with_suffix(".json").exists() and not cal.exists()
    files[0].write_bytes(sealed[files[0]])
    assert c["run"](resumed) == record and pio.phase_record(resumed, "CAL", None, None, None) == record
    assert log["guard"] == [keys[1]] and log["score"] == [c["call"]] and log["oracle"] == []
    assert {e[1] for e in log["scan"]} == {16 * PRIOR} and {e[2] for e in log["scan"]} == {c["scores"]}
    assert {path: path.read_bytes() for path in files} == sealed
    assert set(record["derived"]["thresholds"]) == set(c["expected"](("PRIMARY", "S2_DEV"))["thresholds"])
    for key in keys:
        _, n_rows, arrays = _cal_payload(c, resumed, key)
        assert n_rows == 200 and set(arrays) == set(reference[pdb.canon(key)])
        assert all(np.array_equal(arrays[k], reference[pdb.canon(key)][k]) for k in arrays)


def test_t7_cal_alias_seals_only_the_three_common_identities_without_an_s2_dev_partition(tmp_path, monkeypatch):
    c = _cal_groups(tmp_path, monkeypatch, 1)
    keys, log, staging = c["keys"], c["log"], c["staging"]("alias")
    record = c["run"](staging)
    common, n_rows, arrays = _cal_payload(c, staging, keys[0])
    other = pio._partition_path(staging, c["did"], c["upstream"], keys[1])
    files = sorted([common.with_suffix(".json"), common.with_suffix(".npz")])
    assert c["rows"]["PRIMARY"] == c["rows"]["S2_DEV"] and [row["key"] for row in record["partitions"]] == keys[:1]
    assert log["guard"] == keys[:1] and sorted((staging / "partitions").iterdir()) == files
    assert not other.with_suffix(".json").exists() and not other.with_suffix(".npz").exists()
    assert log["score"] == [c["call"]] and log["oracle"] == [] and {e[2] for e in log["scan"]} == {c["scores"]}
    assert sorted(e[:2] for e in log["scan"]) == sorted((label, PRIOR) for label in P_CONF)
    assert n_rows == 200 and set(arrays) == c["names"]["PRIMARY"]
    assert all(np.array_equal(arrays[k], c["maxima"][k]) for k in arrays)
    assert record["derived"] == c["expected"](("PRIMARY",)) and len(record["derived"]["thresholds"]) == 3
    assert pio.phase_record(staging, "CAL", None, None, None) == record


@pytest.mark.parametrize("kind", ["cal10k", "smoke"])
def test_authority_guard_refuses_a_null_go_grant_for_qualification_but_keeps_legacy_smoke(kind):
    desc = _design(kind)
    did = pio.design_id(desc)
    grant = {"stage": "smoke", "design_id": did, "go_reference": None}
    cited = {**grant, "go_reference": {"path": "GO.md", "sha256": "a" * 64}}
    legacy = {"schema_version": pio.SCHEMA_VERSION, "mode": "smoke", "campaign": "SMOKE"}
    assert pio._authority_ok(grant, did, desc) is False
    assert pio._authority_ok(cited, did, desc) is True and pio._authority_ok(grant, did, legacy) is True


GO_REF = {"path": "GO.md", "sha256": "a" * 64}
RESERVE = {"cpu_seconds": 3000.0, "wall_seconds": 900.0}


def _admission(tmp_path, monkeypatch, cpu_left, wall_left):
    desc = _design("cal10k")
    did, keys, env = pio.design_id(desc), _cal(desc), desc["envelope"]
    cap, wall = env["cpu_hours_max"] * 3600, float(env["wall_seconds_per_invocation"])
    assert (cap, wall) == (21600.0, 2700.0)
    staging = pio.open_staging(tmp_path / "log", desc, False)
    log, store = {"charge": [], "partition": [], "produce": []}, {}

    def journal(path, ident):
        if (path, ident) != (staging, did):
            _trap()
        return {"invocation-1": cap - cpu_left}

    def progress(path, ident, design, plan, out):
        return {"SETUP": {}, "DEV": {}}, [{"phase": "CAL", "key": key} for key in keys]

    def partition(path, phase, upstream, key, produce, *, before_commit=None):
        k = pdb.canon(key)
        log["partition"].append(k)
        if k not in store:
            arrays = produce()
            if before_commit is not None:
                before_commit()
            store[k] = arrays
        return store[k]

    def produce():
        log["produce"].append(len(log["partition"]))
        return {"index": np.arange(3)}

    stubs = {"_cpu_journal": journal, "_planned_progress": progress, "partition": partition,
             "charge_cpu": lambda path, token, cpu: log["charge"].append(cpu), "_cpu_now": lambda: 0.0}
    for fn, stub in stubs.items():
        monkeypatch.setattr(pio, fn, stub)
    context = {"staging": staging, "authority": {"stage": "smoke", "design_id": did, "go_reference": GO_REF},
               "plan": pio.partition_plan(desc), "token": "invocation-2", "cpu_start": 0.0, "started": 0.0,
               "cal_reserves": {pdb.canon(key): dict(RESERVE) for key in keys}}
    upstream = {"SETUP": "8" * 64, "DEV": "9" * 64}

    def call(key):
        with monkeypatch.context() as mp:
            mp.setattr(pio.time, "monotonic", lambda: wall - wall_left)
            return pio.guarded_partition(context, "CAL", dict(upstream), list(key), produce)

    def budget():
        with monkeypatch.context() as mp:
            mp.setattr(pio.time, "monotonic", lambda: wall - wall_left)
            return pio.require_budget(staging, context["authority"], context["plan"], 0.0)

    return {"did": did, "keys": keys, "staging": staging, "log": log, "store": store, "context": context,
            "call": call, "budget": budget, "status": staging / "status.json"}


def test_cal_operational_deadline_prevents_group_launch(tmp_path, monkeypatch):
    witness = _admission(tmp_path, monkeypatch, cpu_left=6000, wall_left=1500)
    witness["context"]["deadline"] = 2099
    with pytest.raises(pio.ResourceBlocked):
        witness["call"](witness["keys"][0])
    assert witness["log"]["produce"] == []


@pytest.mark.parametrize("group", [0, 1])
@pytest.mark.parametrize("short", ["cpu", "wall"])
def test_t7_cal_admission_blocks_a_new_group_below_its_cpu_or_wall_reserve_before_production(tmp_path, monkeypatch,
                                                                                             short, group):
    cpu_left = RESERVE["cpu_seconds"] - (0.5 if short == "cpu" else 0.0)
    wall_left = RESERVE["wall_seconds"] - (0.5 if short == "wall" else 0.0)
    a = _admission(tmp_path, monkeypatch, cpu_left, wall_left)
    key = a["keys"][group]
    assert cpu_left > 0 and wall_left > 0 and not a["status"].exists()
    with pytest.raises(pio.ResourceBlocked):
        a["call"](key)
    status = json.loads(a["status"].read_text(encoding="utf-8"))
    assert a["log"]["produce"] == [] and a["store"] == {}
    assert status["status"] == "BLOCKED_RESOURCE" and status["design_id"] == a["did"]
    assert {"phase": "CAL", "key": key} in status["missing_partitions"]


@pytest.mark.parametrize("group", [0, 1])
def test_t7_cal_admission_admits_a_new_group_at_exactly_sufficient_cpu_and_wall_reserves(tmp_path, monkeypatch,
                                                                                        group):
    a = _admission(tmp_path, monkeypatch, RESERVE["cpu_seconds"], RESERVE["wall_seconds"])
    key = a["keys"][group]
    arrays = a["call"](key)
    assert len(a["log"]["produce"]) == 1 and list(a["store"]) == [pdb.canon(key)]
    assert np.array_equal(arrays["index"], np.arange(3)) and not a["status"].exists()


@pytest.mark.parametrize("missing", ["key", "mapping"])
def test_t7_cal_admission_refuses_a_new_group_without_a_reservation_before_production(tmp_path, monkeypatch,
                                                                                     missing):
    a = _admission(tmp_path, monkeypatch, 4 * RESERVE["cpu_seconds"], 2 * RESERVE["wall_seconds"])
    key = a["keys"][1]
    if missing == "key":
        a["context"]["cal_reserves"].pop(pdb.canon(key))
    else:
        a["context"].pop("cal_reserves")
    with pytest.raises((pio.ResourceBlocked, ValueError)):
        a["call"](key)
    assert a["log"]["produce"] == [] and a["store"] == {}


@pytest.mark.parametrize("reserve", ["unmet", "absent"])
def test_t7_cal_admission_cache_hit_reuses_a_group_without_its_production_reserve(tmp_path, monkeypatch, reserve):
    a = _admission(tmp_path, monkeypatch, 0.5, 0.5)
    key, cached = a["keys"][1], {"index": np.arange(3)}
    a["store"][pdb.canon(key)] = cached
    if reserve == "absent":
        a["context"]["cal_reserves"].pop(pdb.canon(key))
    assert a["budget"]() == 0.5 and not a["status"].exists()
    assert a["call"](key) is cached
    assert a["log"]["produce"] == [] and a["log"]["partition"] == [pdb.canon(key)] and not a["status"].exists()


def test_t7_cal_ge_rank_witness_at_10000_ties_the_cutoff_and_alarms_strictly_above_it():
    n, cut, sid, cell = 10000, 50.0, "5" * 16, ("w_witness", "p" * 16, None)
    m = np.concatenate([100.0 + np.arange(480), np.full(40, cut), np.arange(9480) / 1000.0])
    m = m[np.arange(n) * 7919 % n]
    odd = (np.arange(n) % 2 == 1)[:, None]
    W = np.where(odd, np.stack([m - 1.0, m], axis=1), np.stack([m, m - 1.0], axis=1))
    out = pio._calibrate_ge(W, 0.05)
    h, r, alarms = out["h"], out["r"], out["alarms"]
    assert out["n"] == n and r == 499 == pdb.predictive_rank(n, 0.05)
    assert h == np.nextafter(cut, np.inf) > cut and np.nextafter(h, -np.inf) == cut
    assert alarms == 480 == int((m >= h).sum()) == int((m > cut).sum()) and int((m == cut).sum()) == 40
    assert not (m[m == cut] >= h).any() and int((m >= cut).sum()) == 520 > r >= alarms
    assert np.array_equal(out["maxima"], m) and pdb.array_sha256(out["maxima"]) == pdb.array_sha256(m)
    cid, row = pio._cal_row(sid, cell, out["maxima"], n, 0.05, h, r, alarms)
    base = {"setup_id": sid, "policy_id": cell[1], "n_cal": n, "maxima_sha256": pdb.array_sha256(m)}
    assert row == {**base, "h": float(h), "r": 499, "alarms": 480} and cid == pdb.sha16({**base, "rule": "GE"})
    for bad in ((cut, r, alarms), (np.nextafter(h, np.inf), r, alarms), (h, 500, alarms), (h, r, 481)):
        with pytest.raises(ValueError):
            pio._cal_row(sid, cell, m, n, 0.05, *bad)


def test_t7_cal_alias_refuses_a_committed_looking_s2_dev_sidecar_before_any_new_scan(tmp_path, monkeypatch):
    c = _cal_groups(tmp_path, monkeypatch, 1)
    keys, log, staging = c["keys"], c["log"], c["staging"]("alias-sidecar")
    other = pio._partition_path(staging, c["did"], c["upstream"], keys[1])
    other.parent.mkdir(parents=True, exist_ok=True)
    sidecar = {"design_id": c["did"], "key": keys[1], "upstream": c["upstream"], "fingerprint": other.name,
               "payload_sha256": "0" * 64, "n_rows": 200}
    other.with_suffix(".json").write_text(pdb.canon(sidecar) + "\n", encoding="utf-8")
    with pytest.raises((pdb.PartitionMismatch, ValueError)):
        c["run"](staging)
    assert log["guard"] == log["score"] == log["scan"] == log["oracle"] == []
    assert sorted((staging / "partitions").iterdir()) == [other.with_suffix(".json")]
    assert not (staging / "phases" / "CAL.json").exists()


PLAN_CIDS = {"COMMON": dict(zip(P_CONF, ("f" * 16, "e" * 16, "d" * 16))),
             "S2_DEV": dict(zip(P_CONF, ("c" * 16, "b" * 16, "a" * 16)))}
PLAN_DIGEST = "9" * 64
PLAN_ARGS = {"alpha": 0.05, "m": 3, "eps": 0.01, "eps_v": 0.01, "beta": 0.2, "eta": 0.1, "n_min": 2000,
             "n_cap": 20000}
PLAN_SPANS = {0: [(0, 40)], 1: [(4, 43)], 2: [(0, 35), (100, 102)],
              3: [(1000, 1050)], 4: [(1000, 1047), (1900, 1906)], 5: [(1001, 1050)]}
PLAN_MARGINS = {"COMMON": (40, 39, 37), "S2_DEV": (50, 53, 49)}
PLAN_DISCORDANT = {"COMMON": ((4, 3), (5, 2)), "S2_DEV": ((3, 6), (1, 0))}


def _alarm(columns, spans):
    alarm = np.zeros((2000, columns), dtype=bool)
    for j, rows in spans.items():
        for start, stop in rows:
            alarm[start:stop, j] = True
    return alarm


def _plan_counts(groups, margins, discordant):
    alarms = {PLAN_CIDS[g][label]: k for g in groups for label, k in zip(P_CONF, margins[g])}
    pairs = {f"{PLAN_CIDS[g][P_CONF[0]]}|{PLAN_CIDS[g][label]}": {"b": b, "c": c}
             for g in groups for label, (b, c) in zip(P_CONF[1:], discordant[g])}
    return {"n": 2000, "pairs": pairs, "alarms": alarms}


def _plan_spy(monkeypatch):
    calls, real = [], pio.plan_holdout

    def spy(*args, **kwargs):
        bound = inspect.signature(real).bind(*args, **kwargs).arguments
        calls.append((dict(bound), real(*args, **kwargs)))
        return calls[-1][1]

    monkeypatch.setattr(pio, "plan_holdout", spy)
    return calls, real


def _sized(calls, counts):
    assert len(calls) == 1
    args, (n_hold, status, details) = calls[0]
    assert {key: args[key] for key in PLAN_ARGS} == PLAN_ARGS and args["counts"] == counts
    assert (details["z_a"], details["z_eq"], details["z_b"], details["z_v"]) == tuple(
        float(norm.isf(p)) for p in (0.05 / 3, 0.1, 0.2, 0.05))
    return n_hold, status, details


def _projection(out, n_hold, status):
    assert set(out) == {"status", "n_hold", "plan_id"} and (out["status"], out["n_hold"]) == (status, n_hold)
    assert type(out["n_hold"]) is int and len(out["plan_id"]) == 64 and set(out["plan_id"]) <= set("0123456789abcdef")


def test_t7_null_plan_counts_six_cal_ids_and_four_within_prior_pairs_at_the_historical_m3_kernel(monkeypatch):
    desc, (calls, real) = pio.design_descriptor(_cfg("full"), "full"), _plan_spy(monkeypatch)
    counts = _plan_counts(("COMMON", "S2_DEV"), PLAN_MARGINS, PLAN_DISCORDANT)
    out = pio._null_plan_derived(desc, PLAN_DIGEST, PLAN_CIDS, _alarm(6, PLAN_SPANS))
    n_hold, status, details = _sized(calls, counts)
    assert real(counts, **PLAN_ARGS) == (n_hold, status, details) and len(details["policies"]) == 6
    assert status == "PLAN_ADEQUATE" and 2000 <= n_hold < 20000 and len(details["pairs"]) == 4
    _projection(out, n_hold, status)


def test_t7_null_plan_alias_counts_three_common_ids_and_two_pairs_once_and_keeps_m3(monkeypatch):
    desc, (calls, real) = pio.design_descriptor(_cfg("full"), "full"), _plan_spy(monkeypatch)
    alias, alarm = {"COMMON": PLAN_CIDS["COMMON"]}, _alarm(3, {j: PLAN_SPANS[j] for j in range(3)})
    counts = _plan_counts(("COMMON",), PLAN_MARGINS, PLAN_DISCORDANT)
    out = pio._null_plan_derived(desc, PLAN_DIGEST, alias, alarm)
    n_hold, status, details = _sized(calls, counts)
    assert real(counts, **PLAN_ARGS) == (n_hold, status, details) and status == "PLAN_ADEQUATE"
    _projection(out, n_hold, status)
    for ids, bad in ((alias, np.concatenate([alarm, alarm], axis=1)), (PLAN_CIDS, alarm)):
        with pytest.raises((ValueError, pdb.PartitionMismatch)):
            pio._null_plan_derived(desc, PLAN_DIGEST, ids, bad)
    assert len(calls) == 1


@pytest.mark.parametrize("k, n_req, n_hold, status", [(0, 2000, 2000, "PLAN_ADEQUATE"),
                                                      (90, 4217, 4217, "PLAN_ADEQUATE"),
                                                      (100, 33077, 20000, "PLAN_CAPPED_EXPECT_INCONCLUSIVE"),
                                                      (130, None, 20000, "PLAN_CAPPED_EXPECT_INCONCLUSIVE")])
def test_t7_null_plan_dev_prior_alone_sizes_min_intermediate_capped_and_infinite_plans(monkeypatch, k, n_req, n_hold,
                                                                                       status):
    desc, (calls, _) = pio.design_descriptor(_cfg("full"), "full"), _plan_spy(monkeypatch)
    margins, discordant = {"COMMON": (0, 0, 0), "S2_DEV": (k, k, k)}, {g: ((0, 0), (0, 0)) for g in PLAN_CIDS}
    out = pio._null_plan_derived(desc, PLAN_DIGEST, PLAN_CIDS, _alarm(6, {j: [(0, k)] for j in (3, 4, 5)}))
    _, raw, details = _sized(calls, _plan_counts(("COMMON", "S2_DEV"), margins, discordant))
    dev = {details["policies"][cid]["n_v"] for cid in PLAN_CIDS["S2_DEV"].values()}
    common = [details["policies"][cid]["n_v"] for cid in PLAN_CIDS["COMMON"].values()]
    assert (details["n_req"], raw) == (n_req, status) and len(dev) == 1 and (k == 0 or dev == {n_req})
    assert max(common) < 2000 and all(row["n_eq"] < 2000 for row in details["pairs"].values())
    _projection(out, n_hold, status)


def test_t7_null_plan_id_commits_cal_lineage_ids_and_canonical_column_semantics():
    desc, alarm = pio.design_descriptor(_cfg("full"), "full"), _alarm(6, PLAN_SPANS)
    base = pio._null_plan_derived(desc, PLAN_DIGEST, PLAN_CIDS, alarm)
    reordered = {g: {label: PLAN_CIDS[g][label] for label in reversed(P_CONF)} for g in ("S2_DEV", "COMMON")}
    assert pio._null_plan_derived(desc, PLAN_DIGEST, reordered, alarm.copy()) == base
    swapped = {"COMMON": PLAN_CIDS["S2_DEV"], "S2_DEV": PLAN_CIDS["COMMON"]}
    variants = [("d" * 64, PLAN_CIDS, alarm), (PLAN_DIGEST, swapped, alarm),
                (PLAN_DIGEST, PLAN_CIDS, alarm[:, [0, 2, 1, 3, 4, 5]]),
                (PLAN_DIGEST, PLAN_CIDS, alarm[:, [3, 4, 5, 0, 1, 2]])]
    plans = [base, *(pio._null_plan_derived(desc, *variant) for variant in variants)]
    assert len({plan["plan_id"] for plan in plans}) == 5
    assert (plans[1]["status"], plans[1]["n_hold"]) == (base["status"], base["n_hold"])


NULL_PLAN_KEY = ["NULL_PLAN", ARM, 239, 0]


def _plan_w(label, s2, index):
    j = P_CONF.index(label) + (0 if s2 == PRIOR else len(P_CONF))
    return _cal_m(label, s2, np.asarray(index) + j) + j / 8.0


def _bundle_view(bundle):
    return json.dumps(bundle, sort_keys=True, default=lambda value: value.tolist())


def _tree(path):
    return {str(p.relative_to(path)): p.read_bytes() for p in sorted(path.rglob("*")) if p.is_file()}


def _later(*args, **kwargs):
    raise AssertionError("NULL_PLAN reached a HOLD or ALT read, a recalibration or a draw")


def _null_plan_groups(tmp_path, monkeypatch, factor, block=1000):
    c = _cal_groups(tmp_path, monkeypatch, factor, block)
    desc, did, n, staging = _design("smoke", block), c["did"], CAL_N["smoke"], c["staging"](f"null-plan-{factor}")
    cal, campaign, name = c["run"](staging), desc["campaign"], pdb.canon([ARM, 239, 0])
    variants = ("PRIMARY",) if factor == 1 else ("PRIMARY", "S2_DEV")
    records = pio._lineage(staging, desc, did, "NULL_PLAN")
    cell = records["DEV"]["derived"]["setups"][name]["RESIDUAL"]
    sid = records["SETUP"]["derived"]["setups"][name]["applications"]["RESIDUAL"]["setup_id"]
    assert records["CAL"] == cal and cal["derived"] == c["expected"](variants)
    assert desc["null_plan"]["n_plan"] == n == 200 and pio.partition_plan(desc)["NULL_PLAN"] == [NULL_PLAN_KEY]
    bundles = {entry[1]: _bundle_view(entry[3]) for entry in pio._cal_cells(desc, "RESIDUAL", cell)}
    thresholds, ids, columns = cal["derived"]["thresholds"], {}, []
    for group, variant in zip(("COMMON", "S2_DEV"), variants):
        for label in P_CONF:
            pid, s2 = c["rows"][variant][label]
            [(cid, row)] = [(k, r) for k, r in thresholds.items() if (r["setup_id"], r["policy_id"]) == (sid, pid)]
            ids.setdefault(group, {})[label] = cid
            columns.append((label, s2, row["h"], bundles[pid]))
    index, scores = np.arange(n), np.zeros((n, 250, 20))
    scores[:, 0, 0] = index
    alarm = np.stack([_plan_w(label, s2, index) >= h for label, s2, h, _ in columns], axis=1)
    assert alarm.dtype == np.bool_ and alarm.sum(axis=0).tolist() == list(range(9, 9 + len(columns)))
    derived = pio._null_plan_derived(desc, cal["phase_digest"], ids, alarm)
    log, reads, verify, load = {"score": [], "scan": []}, [], pio._verify_partition, pio._load_phase

    def score(design, frame, fit, app, requests, context):
        keys = [key for key, _ in requests]
        if any(tuple(key[:6]) != ("path", campaign, ARM, 239, 0, "NULL_PLAN") for key in keys):
            _later()
        log["score"].append((frame, fit, app, list(requests)))
        Y = np.zeros((len(keys), 250, 20))
        Y[:, 0, 0] = [key[6] for key in keys]
        return Y

    def scan(Y, bundle, h=None):
        log["scan"].append((_bundle_view(bundle), h, pdb.array_sha256(Y)))
        if h is None:
            raise AssertionError("a NULL_PLAN scan ran without its frozen CAL threshold")
        rows = np.asarray(Y)[:, 0, 0].astype(int)
        w = _plan_w(bundle["label"], bundle["s2"], rows)
        return {"W": np.stack([w - 1.0, w], axis=1), "first": np.where(w >= h, 1 + rows, -1)}

    def read(path, ident, up, key):
        reads.append(list(key))
        return _later() if key[0] in ("HOLD_NULL", "ALT") else verify(path, ident, up, key)

    def phase(path, design, ident, which, prior):
        return _later() if which in ("HOLD", "ALT") else load(path, design, ident, which, prior)

    stubs = {"_score_requests": score, "nonoracle_scan": scan, "_verify_partition": read, "_load_phase": phase,
             **dict.fromkeys(("hold_phase", "alt_phase", "calibrate_nonoracle", "path_scores", "score_path_batch",
                              "null_returns", "direction_draws", "population_frame"), _later)}
    for fn, stub in stubs.items():
        monkeypatch.setattr(pio, fn, stub)
    for entries in c["log"].values():
        entries.clear()
    seen = _canary(monkeypatch)
    context = {"staging": staging, "authority": CAL_AUTH, "plan": pio.partition_plan(desc), "token": "null-plan",
               "cpu_start": 0.0, "started": 0.0}
    paths = [(("path", campaign, ARM, 239, 0, "NULL_PLAN", i), None) for i in range(n)]
    return {"did": did, "desc": desc, "staging": staging, "cal": cal, "ids": ids, "columns": columns, "alarm": alarm,
            "derived": derived, "log": log, "guard": c["log"]["guard"], "oracle": c["log"]["oracle"], "reads": reads,
            "seen": seen, "Y": pdb.array_sha256(scores), "upstream": {**c["upstream"], "CAL": cal["phase_digest"]},
            "call": (*c["call"][:3], paths), "verify": verify, "load": load,
            "run": lambda: pio.null_plan_phase(_qual("smoke", block), "smoke", context)}


@pytest.mark.parametrize("factor", [1, 16])
def test_t7_null_plan_phase_commits_grouped_alarms_at_frozen_cal_thresholds_and_replays_without_a_scan(
        tmp_path, monkeypatch, factor):
    p = _null_plan_groups(tmp_path, monkeypatch, factor)
    did, staging, log, upstream, k = p["did"], p["staging"], p["log"], p["upstream"], 3 if factor == 1 else 6
    assert list(p["ids"]) == ["COMMON", "S2_DEV"][:k // 3] and p["alarm"].shape == (200, k)
    record = p["run"]()
    assert log["score"] == [p["call"]] and p["guard"] == [NULL_PLAN_KEY] and len(log["scan"]) == k
    assert sorted(log["scan"]) == sorted((view, h, p["Y"]) for _, _, h, view in p["columns"])
    assert record == json.loads((staging / "phases" / "NULL_PLAN.json").read_text(encoding="utf-8"))
    assert (record["design_id"], record["phase"], record["upstream"]) == (did, "NULL_PLAN", upstream)
    assert [row["key"] for row in record["partitions"]] == [NULL_PLAN_KEY] and record["derived"] == p["derived"]
    digest = pio._phase_digest(did, "NULL_PLAN", upstream, record["partitions"], p["derived"])
    assert set(record["derived"]) == {"status", "n_hold", "plan_id"} and record["phase_digest"] == digest
    sha, n_rows, arrays = pio._verify_partition(staging, did, upstream, NULL_PLAN_KEY)
    assert (sha, n_rows, set(arrays)) == (record["partitions"][0]["sha256"], 200, {"alarm"})
    assert arrays["alarm"].dtype == np.bool_ and np.array_equal(arrays["alarm"], p["alarm"])
    assert pio._null_plan_derived(p["desc"], p["cal"]["phase_digest"], p["ids"], arrays["alarm"]) == record["derived"]
    assert pio.phase_record(staging, "NULL_PLAN", None, None, None) == record
    before = _tree(staging)
    for entries in (*log.values(), p["guard"]):
        entries.clear()
    assert p["run"]() == record and _tree(staging) == before
    assert log["score"] == log["scan"] == p["guard"] == p["oracle"] == p["seen"] == []
    assert {key[0] for key in p["reads"]} <= {"frame", "fit", "CAL_NULL", "NULL_PLAN"}


@pytest.mark.parametrize("factor", [1, 16])
def test_t7_null_plan_replay_refuses_a_rehashed_one_ulp_cal_threshold_shift_before_any_new_scan(
        tmp_path, monkeypatch, factor):
    p = _null_plan_groups(tmp_path, monkeypatch, factor)
    staging, log, path = p["staging"], p["log"], p["staging"] / "phases" / "CAL.json"
    p["run"]()
    cal = json.loads(path.read_text(encoding="utf-8"))
    row = cal["derived"]["thresholds"][p["ids"][list(p["ids"])[-1]][P_CONF[-1]]]
    row["h"] = float(np.nextafter(row["h"], np.inf))
    cal["phase_digest"] = pio._phase_digest(p["did"], "CAL", cal["upstream"], cal["partitions"], cal["derived"])
    path.write_text(pdb.canon(cal) + "\n", encoding="utf-8")
    assert cal["partitions"] == p["cal"]["partitions"] and cal["derived"] != p["cal"]["derived"]
    before = _tree(staging)
    for entries in (*log.values(), p["guard"]):
        entries.clear()
    with pytest.raises(pdb.PartitionMismatch):
        p["run"]()
    assert _tree(staging) == before and log["score"] == log["scan"] == p["guard"] == p["seen"] == []


@pytest.mark.parametrize("below, status", [(1, "PLAN_ADEQUATE"), (0, "PLAN_CAPPED_EXPECT_INCONCLUSIVE")])
def test_t7_null_plan_projects_a_raw_adequate_size_equal_to_n_cap_as_capped_and_keeps_the_size(
        monkeypatch, below, status):
    desc, calls, real = pio.design_descriptor(_cfg("full"), "full"), [], pio.plan_holdout

    def kernel(*args, **kwargs):
        calls.append(dict(inspect.signature(real).bind(*args, **kwargs).arguments))
        size = calls[-1]["n_cap"] - below
        return size, "PLAN_ADEQUATE", {**real(*args, **kwargs)[2], "n_req": size}

    monkeypatch.setattr(pio, "plan_holdout", kernel)
    out = pio._null_plan_derived(desc, PLAN_DIGEST, PLAN_CIDS, _alarm(6, PLAN_SPANS))
    assert len(calls) == 1 and {key: calls[0][key] for key in PLAN_ARGS} == PLAN_ARGS
    _projection(out, PLAN_ARGS["n_cap"] - below, status)


HOLD_COHORT = ["HOLD_NULL", ARM, 239, 0, "RESIDUAL"]
HOLD_PLANS = [(2000, "PLAN_ADEQUATE"), (2001, "PLAN_ADEQUATE"), (20000, "PLAN_CAPPED_EXPECT_INCONCLUSIVE")]


@pytest.mark.parametrize("n_hold, status", HOLD_PLANS)
@pytest.mark.parametrize("block", [1, 1000])
def test_t7_full_hold_reserves_cap_starts_then_schedules_realized_blocks_at_the_null_plan_boundary(
        block, n_hold, status):
    cfg = _cfg("full")
    cfg["modes"]["full"]["allocation"]["hold_block_rows"] = block
    desc, cap = pio.design_descriptor(cfg, "full"), list(range(0, 20000, block))
    derived, starts = {"status": status, "n_hold": n_hold, "plan_id": PLAN_DIGEST}, list(range(0, n_hold, block))
    records, plan = {"NULL_PLAN": {"derived": derived}}, pio.partition_plan(desc)["HOLD"]
    assert desc["allocation"]["hold_block_rows"] == block and pio._check_plan(desc, derived, [NULL_PLAN_KEY]) is None
    assert plan == pio._hold_plan_keys(desc) == sorted(([*HOLD_COHORT, s] for s in cap), key=pdb.canon)
    assert sorted(key[5] for key in plan) == cap and [key[5] for key in plan] != cap
    assert pio._scheduled_keys(desc, "HOLD", plan, {}) == plan
    active = pio._scheduled_keys(desc, "HOLD", plan, records)
    assert active == sorted(([*HOLD_COHORT, s] for s in starts), key=pdb.canon)
    assert sorted(key[5] for key in active) == starts and len(active) == math.ceil(n_hold / block)
    for start in {0, 2000 - block, min(2000, starts[-1]), starts[-1]}:
        assert pio._expected_rows(desc, "HOLD", [*HOLD_COHORT, start], records) == min(block, n_hold - start)
    for start in (-1, n_hold, 20000, str(block), float(block), True):
        with pytest.raises(ValueError):
            pio._expected_rows(desc, "HOLD", [*HOLD_COHORT, start], records)


@pytest.mark.parametrize("n_hold, status", HOLD_PLANS)
def test_t7_full_hold_state_takes_exactly_the_realized_blocks_and_refuses_missing_or_foreign_keys(n_hold, status):
    desc, starts = pio.design_descriptor(_cfg("full"), "full"), list(range(0, n_hold, 1000))
    records = {"NULL_PLAN": {"derived": {"status": status, "n_hold": n_hold, "plan_id": PLAN_DIGEST}}}
    keys = sorted(([*HOLD_COHORT, s] for s in starts), key=pdb.canon)
    limits = pio._state_limits(desc, "HOLD", keys, None, records)
    assert limits == {pdb.canon([*HOLD_COHORT, s]): min(1000, n_hold - s) for s in starts}
    assert sum(limits.values()) == n_hold
    swaps = ([*keys[1:], [*HOLD_COHORT, start]] for start in (0.0, False, "0"))
    extras = ([*keys, key] for key in ([*HOLD_COHORT, n_hold], [*HOLD_COHORT, 500], HOLD_COHORT, keys[0],
                                       ["HOLD_NULL", ARM, 239, 1, "RESIDUAL", 0]))
    for bad in (keys[1:], keys[:-1], *swaps, *extras):
        with pytest.raises(ValueError):
            pio._state_limits(desc, "HOLD", bad, None, records)


def test_t7_full_null_plan_state_refuses_an_adequate_projection_at_n_cap_and_seals_the_signed_capped_control():
    desc, keys = pio.design_descriptor(_cfg("full"), "full"), [NULL_PLAN_KEY]
    capped = {"status": "PLAN_CAPPED_EXPECT_INCONCLUSIVE", "n_hold": 20000, "plan_id": PLAN_DIGEST}
    adequate = {**capped, "status": "PLAN_ADEQUATE"}
    for derived in (capped, {**adequate, "n_hold": 19999}):
        assert pio._state_limits(desc, "NULL_PLAN", keys, derived, {}) == {pdb.canon(NULL_PLAN_KEY): 2000}
    for derived in (adequate, {**capped, "n_hold": 19999}):
        with pytest.raises(ValueError):
            pio._check_plan(desc, derived, keys)
        with pytest.raises(ValueError):
            pio._state_limits(desc, "NULL_PLAN", keys, derived, {})


def test_t7_pilot_hold_keeps_its_single_ordinary_200_row_cohort_without_an_applicable_null_plan():
    desc, derived = pio.design_descriptor(_cfg("pilot"), "pilot"), {"status": "NOT_APPLICABLE"}
    plan, records = pio.partition_plan(desc), {"NULL_PLAN": {"derived": derived}}
    assert (plan["NULL_PLAN"], plan["HOLD"], pio._hold_plan_keys(desc)) == ([], [HOLD_COHORT], [HOLD_COHORT])
    assert pio._state_limits(desc, "NULL_PLAN", [], derived, {}) == {}
    for prior in ({}, records):
        assert pio._scheduled_keys(desc, "HOLD", plan["HOLD"], prior) == [HOLD_COHORT]
    assert pio._state_limits(desc, "HOLD", [HOLD_COHORT], None, records) == {pdb.canon(HOLD_COHORT): 200}
    with pytest.raises(ValueError):
        pio._check_plan(desc, {"status": "PLAN_ADEQUATE", "n_hold": 200, "plan_id": PLAN_DIGEST}, [])
    with pytest.raises(ValueError):
        pio._check_plan(desc, derived, [NULL_PLAN_KEY])


HOLD_N, HOLD_BLOCK = 269, 64
HOLD_SPANS = ((0, 64), (64, 128), (128, 192), (192, 200), (200, 264), (264, 269))


def _hold_first(j, index):
    index = np.asarray(index, dtype=np.int64)
    return np.where(index % 7 == j, -1, np.where(index % 11 == j, 250, 1 + (13 * index + j) % 249))


def _hold_mask(j, index):
    index = np.asarray(index, dtype=np.int64)[:, None]
    return (1 + (31 * index + 7 * np.arange(250) + j) % ((1 << 20) - 1)).astype(np.uint32)


def _beyond(*args, **kwargs):
    raise AssertionError("HOLD reached an ALT read, a NULL_PLAN rescan, an oracle or a draw")


def _hold_groups(tmp_path, monkeypatch, factor):
    hold, real = pio.hold_phase, pio.plan_holdout
    monkeypatch.setattr(pio, "plan_holdout", lambda *args, **kwargs: (
        HOLD_N, "PLAN_ADEQUATE", {**real(*args, **kwargs)[2], "n_req": HOLD_N}))
    p = _null_plan_groups(tmp_path, monkeypatch, factor, HOLD_BLOCK)
    desc, did, staging, verify, load = p["desc"], p["did"], p["staging"], p["verify"], p["load"]
    assert (desc["allocation"]["hold_block_rows"], desc["sizes"]["HOLD_NULL"]) == (HOLD_BLOCK, 200)
    bare = tmp_path / "bare" / "staging" / did[:16]
    shutil.copytree(staging, bare)
    null = p["run"]()
    assert null["derived"] == p["derived"] and null["derived"]["n_hold"] == HOLD_N
    assert null["derived"]["status"] == "PLAN_ADEQUATE" and null["partitions"][0]["key"] == NULL_PLAN_KEY
    upstream, campaign = {**p["upstream"], "NULL_PLAN": null["phase_digest"]}, desc["campaign"]
    log, state = {"guard": [], "score": [], "scan": [], "reads": []}, {"stop": None}
    numeric = [[*HOLD_COHORT, start] for start, _ in HOLD_SPANS]

    def score(design, frame, fit, app, requests, context):
        keys = [key for key, _ in requests]
        if (frame, fit, app) != p["call"][:3] or any(
                tuple(key[:6]) != ("path", campaign, ARM, 239, 0, "HOLD_NULL") for key in keys):
            _beyond()
        log["score"].append(tuple(key[6] for key in keys))
        Y = np.zeros((len(keys), 250, 20))
        Y[:, 0, 0] = [key[6] for key in keys]
        return Y

    def scan(Y, bundle, h=None):
        rows = np.asarray(Y)[:, 0, 0].astype(np.int64)
        j = P_CONF.index(bundle["label"]) + (0 if bundle["s2"] == PRIOR else len(P_CONF))
        log["scan"].append((_bundle_view(bundle), h, tuple(rows.tolist())))
        return {"first": _hold_first(j, rows), "mask_bits": _hold_mask(j, rows)}

    def guarded(context, phase, up, key, produce):
        log["guard"].append(key[5])
        if (phase, up, key[:5]) != ("HOLD", upstream, HOLD_COHORT):
            _beyond()
        if key[5] == state["stop"]:
            raise _Stop
        return pio.partition(context["staging"], phase, up, key, produce)

    def read(path, ident, up, key):
        log["reads"].append(list(key))
        return _beyond() if key[0] == "ALT" else verify(path, ident, up, key)

    def phase(path, design, ident, which, prior):
        return _beyond() if which == "ALT" else load(path, design, ident, which, prior)

    stubs = {"_score_requests": score, "nonoracle_scan": scan, "guarded_partition": guarded,
             "_verify_partition": read, "_load_phase": phase}
    for fn, stub in stubs.items():
        monkeypatch.setattr(pio, fn, stub)

    def clone(label):
        path = tmp_path / label / "staging" / did[:16]
        shutil.copytree(staging, path)
        return path

    def run(path):
        context = {"staging": path, "authority": CAL_AUTH, "plan": pio.partition_plan(desc), "token": "hold",
                   "cpu_start": 0.0, "started": 0.0}
        return hold(_qual("smoke", HOLD_BLOCK), "smoke", context)

    cids, index, checks = [cid for group in p["ids"].values() for cid in group.values()], np.arange(HOLD_N), {}
    first = [_hold_first(j, index) for j in range(len(cids))]
    mask = [_hold_mask(j, index) for j in range(len(cids))]
    assert all(f.dtype == np.int64 and {-1, 250} <= set(f.tolist()) for f in first)
    for cid, f in zip(cids, first):
        row, k = p["cal"]["derived"]["thresholds"][cid], int((f > 0).sum())
        lo, hi = pio.cp_bounds(k, HOLD_N, 0.05)
        checks[cid] = {"setup_id": row["setup_id"], "policy_id": row["policy_id"], "n": HOLD_N, "k": k, "lo": lo,
                       "hi": hi, "status": pio.null_status(k, HOLD_N, 0.05, 0.01, 0.05)}
    return {"did": did, "desc": desc, "null": null, "upstream": upstream, "log": log, "state": state,
            "seen": p["seen"], "oracle": p["oracle"], "verify": verify, "bare": bare, "clone": clone, "run": run,
            "cids": cids, "columns": p["columns"], "first": first, "mask": mask, "checks": checks,
            "numeric": numeric, "keys": sorted(numeric, key=pdb.canon)}


def _hold_work(h, starts):
    spans = dict(HOLD_SPANS)
    blocks = [tuple(range(start, spans[start])) for start in starts]
    return blocks, sorted((view, hh, block) for block in blocks for _, _, hh, view in h["columns"])


def _hold_sealed(h, staging, record):
    rows, names = {pdb.canon(row["key"]): row for row in record["partitions"]}, {"path_index"}
    names.update(prefix + cid for cid in h["cids"] for prefix in ("first_", "mask_"))
    assert [row["key"] for row in record["partitions"]] == h["keys"] and len(h["cids"]) in (3, 6)
    assert (record["design_id"], record["phase"], record["upstream"]) == (h["did"], "HOLD", h["upstream"])
    assert record == json.loads((staging / "phases" / "HOLD.json").read_text(encoding="utf-8"))
    for (start, stop), key in zip(HOLD_SPANS, h["numeric"]):
        sha, n_rows, arrays = h["verify"](staging, h["did"], h["upstream"], key)
        row = rows[pdb.canon(key)]
        assert (row["sha256"], row["n_rows"], n_rows, set(arrays)) == (sha, stop - start, stop - start, names)
        index = arrays["path_index"]
        assert index.dtype.kind == "i" and np.array_equal(index, np.arange(start, stop))
        for j, cid in enumerate(h["cids"]):
            first, mask = arrays["first_" + cid], arrays["mask_" + cid]
            assert first.dtype.kind == "i" and np.array_equal(first, h["first"][j][start:stop])
            assert mask.dtype == np.uint32 and mask.shape == (stop - start, 250)
            assert np.array_equal(mask, h["mask"][j][start:stop])
    checks = record["derived"]["null_checks"]
    assert set(checks) == set(h["cids"])
    for cid, expected in h["checks"].items():
        assert {field: checks[cid][field] for field in expected} == expected


@pytest.mark.parametrize("factor", [1, 16])
def test_t7_hold_scans_every_effective_cell_over_the_realized_numeric_blocks_and_replays_sealed_without_a_scan(
        tmp_path, monkeypatch, factor):
    h = _hold_groups(tmp_path, monkeypatch, factor)
    log, staging, starts = h["log"], h["clone"]("continuous"), [start for start, _ in HOLD_SPANS]
    blocks, scans = _hold_work(h, starts)
    assert pio._hold_spans(h["desc"], HOLD_N) == list(HOLD_SPANS)
    assert [len(block) for block in blocks] == [64, 64, 64, 8, 64, 5]
    assert [key[5] for key in h["keys"]] == [0, 128, 192, 200, 264, 64]
    assert len(h["cids"]) == (3 if factor == 1 else 6)
    record = h["run"](staging)
    assert log["guard"] == starts and list(dict.fromkeys(log["score"])) == blocks
    assert sorted(log["scan"]) == scans and h["seen"] == h["oracle"] == []
    _hold_sealed(h, staging, record)
    assert pio.phase_record(staging, "NULL_PLAN", None, None, None) == h["null"]
    assert sorted(path.name for path in (staging / "phases").iterdir()) == [
        "CAL.json", "DEV.json", "HOLD.json", "NULL_PLAN.json"]
    for start in (328, 392):
        stem = pio._partition_path(staging, h["did"], h["upstream"], [*HOLD_COHORT, start])
        assert not stem.with_suffix(".json").exists() and not stem.with_suffix(".npz").exists()
    before = _tree(staging)
    for entries in log.values():
        entries.clear()
    assert h["run"](staging) == record and pio.phase_record(staging, "HOLD", None, None, None) == record
    assert _tree(staging) == before and log["guard"] == log["score"] == log["scan"] == h["seen"] == []
    assert {pdb.canon(key) for key in log["reads"] if key[0] == "HOLD_NULL"} == set(map(pdb.canon, h["keys"]))


@pytest.mark.parametrize("factor, stop", [(16, 64), (16, 200), (1, 200)])
def test_t7_hold_resume_reuses_committed_blocks_and_produces_only_missing_blocks_in_numeric_order(
        tmp_path, monkeypatch, factor, stop):
    h = _hold_groups(tmp_path, monkeypatch, factor)
    log, state, starts = h["log"], h["state"], [start for start, _ in HOLD_SPANS]
    continuous, resumed = h["clone"]("continuous"), h["clone"]("resumed")
    record = h["run"](continuous)
    done, todo = [s for s in starts if s < stop], [s for s in starts if s >= stop]
    stems = [pio._partition_path(resumed, h["did"], h["upstream"], key) for key in h["numeric"]]
    paths = [stem.with_suffix(suffix) for stem in stems for suffix in (".json", ".npz")]
    for entries in log.values():
        entries.clear()
    state["stop"] = stop
    with pytest.raises(_Stop):
        h["run"](resumed)
    blocks, scans = _hold_work(h, done)
    sealed = {path: path.read_bytes() for path in paths if path.exists()}
    assert log["guard"] == [*done, stop] and list(dict.fromkeys(log["score"])) == blocks
    assert sorted(log["scan"]) == scans and h["seen"] == []
    assert list(sealed) == paths[:2 * len(done)] and not (resumed / "phases" / "HOLD.json").exists()
    for entries in log.values():
        entries.clear()
    state["stop"] = None
    blocks, scans = _hold_work(h, todo)
    assert h["run"](resumed) == record and log["guard"] == todo and h["seen"] == h["oracle"] == []
    assert list(dict.fromkeys(log["score"])) == blocks and sorted(log["scan"]) == scans
    assert {pdb.canon(key) for key in h["numeric"] if key[5] < stop} <= {pdb.canon(key) for key in log["reads"]}
    assert {path: path.read_bytes() for path in sealed} == sealed and _tree(resumed) == _tree(continuous)
    _hold_sealed(h, resumed, record)
    before = _tree(resumed)
    for entries in log.values():
        entries.clear()
    assert h["run"](resumed) == record and _tree(resumed) == before
    assert log["guard"] == log["score"] == log["scan"] == h["seen"] == []


def test_t7_hold_before_a_committed_null_plan_is_refused_before_any_hold_read_write_or_scan(tmp_path, monkeypatch):
    h = _hold_groups(tmp_path, monkeypatch, 16)
    log, bare = h["log"], h["bare"]
    before = _tree(bare)
    assert (bare / "phases" / "CAL.json").exists() and not (bare / "phases" / "NULL_PLAN.json").exists()
    with pytest.raises(pio.PhaseOrderError):
        h["run"](bare)
    assert _tree(bare) == before and log["guard"] == log["score"] == log["scan"] == h["seen"] == []
    assert not any(key[0] in ("NULL_PLAN", "HOLD_NULL") for key in log["reads"])


def _hold_replayed(tmp_path, monkeypatch, factor):
    h = _hold_groups(tmp_path, monkeypatch, factor)
    staging = h["clone"]("staged")
    record = h["run"](staging)
    _hold_sealed(h, staging, record)
    records = pio._lineage(staging, h["desc"], h["did"], "ALT")
    assert records["NULL_PLAN"] == h["null"] and records["HOLD"] == record
    assert set(h["cids"]) == set(records["CAL"]["derived"]["thresholds"])
    assert [row["key"] for row in record["partitions"]] == h["keys"] != h["numeric"]
    for entries in h["log"].values():
        entries.clear()

    def cells(kind, held=None):
        return pio._staged_hold_cells(staging, h["did"], h["desc"], held or records, list(HOLD_COHORT), kind,
                                      list(h["cids"]))

    return {**h, "staging": staging, "record": record, "records": records, "cells": cells, "before": _tree(staging)}


def _hold_rebuilt(r, cells, kind):
    shas = {pdb.canon(row["key"]): row["sha256"] for row in r["record"]["partitions"]}
    blocks, index = [[key, shas[pdb.canon(key)]] for key in r["numeric"]], np.arange(HOLD_N)
    assert sorted(cells) == sorted(r["cids"])
    for j, cid in enumerate(r["cids"]):
        cell, expected = cells[cid], r[kind][j]
        assert (expected.dtype, expected.shape) == (
            (np.dtype(np.int64), (HOLD_N,)) if kind == "first" else (np.dtype(np.uint32), (HOLD_N, 250)))
        assert cell["values"].dtype == expected.dtype and np.array_equal(cell["values"], expected)
        assert cell["paths"].dtype.kind == "i" and np.array_equal(cell["paths"], index)
        assert [[list(key), sha] for key, sha in cell["blocks"]] == blocks


@pytest.mark.parametrize("factor", [1, 16])
def test_t7_hold_staged_cells_rebuild_every_effective_cell_over_numeric_blocks_without_new_activity(
        tmp_path, monkeypatch, factor):
    r = _hold_replayed(tmp_path, monkeypatch, factor)
    log = r["log"]
    assert len(r["cids"]) == (3 if factor == 1 else 6)
    for kind in ("first", "mask"):
        _hold_rebuilt(r, r["cells"](kind), kind)
    assert _tree(r["staging"]) == r["before"] and log["guard"] == log["score"] == log["scan"] == []
    assert r["seen"] == r["oracle"] == [] and not any(key[0] == "ALT" for key in log["reads"])
    assert {pdb.canon(key) for key in log["reads"] if key[0] == "HOLD_NULL"} == set(map(pdb.canon, r["numeric"]))


def test_t7_hold_staged_cells_refuse_inventory_index_truncation_and_payload_corruption_as_partition_mismatch(
        tmp_path, monkeypatch):
    r = _hold_replayed(tmp_path, monkeypatch, 16)
    log, read, records, did = r["log"], pio._verify_partition, r["records"], r["did"]
    hold, cid = records["HOLD"], r["cids"][-1]
    rows, first, mask = {row["key"][5]: row for row in hold["partitions"]}, "first_" + cid, "mask_" + cid
    cut = {prefix + c for c in r["cids"][3:] for prefix in ("first_", "mask_")}

    def sealed(partitions=None, checks=None):
        held = json.loads(pdb.canon(hold))
        held["partitions"] = sorted(partitions or held["partitions"], key=lambda row: pdb.canon(row["key"]))
        held["derived"]["null_checks"].update(checks or {})
        held["phase_digest"] = pio._phase_digest(did, "HOLD", held["upstream"], held["partitions"], held["derived"])
        return {**records, "HOLD": held}

    def short(j):
        k = int((r["first"][j][:200] > 0).sum())
        lo, hi = pio.cp_bounds(k, 200, 0.05)
        return {**hold["derived"]["null_checks"][r["cids"][j]], "n": 200, "k": k, "lo": lo, "hi": hi,
                "status": pio.null_status(k, 200, 0.05, 0.01, 0.05)}

    def tamper(starts, edit):
        def tampered(path, ident, up, key):
            sha, n, arrays = read(path, ident, up, key)
            return sha, n, edit(dict(arrays)) if list(key[:5]) == HOLD_COHORT and key[5] in starts else arrays
        monkeypatch.setattr(pio, "_verify_partition", tampered)

    def put(name, change):
        return lambda arrays: {**arrays, name: change(arrays[name])}

    tamper({200, 264}, dict)
    assert sealed()["HOLD"] == hold
    for kind in ("first", "mask"):
        _hold_rebuilt(r, r["cells"](kind, sealed()), kind)
    foreign = [[*HOLD_COHORT, 328], ["HOLD_NULL", ARM, 239, 1, "RESIDUAL", 0]]
    cases = [((), dict, sealed([row for start, row in rows.items() if start != 200])),
             ((), dict, sealed([*rows.values(), rows[64]])),
             *(((), dict, sealed([*rows.values(), {**rows[0], "key": key}])) for key in foreign),
             ({264}, put("path_index", lambda index: index + (index >= 268)), records),
             ({264}, put("path_index", lambda index: np.minimum(index, 267)), records),
             ({200}, put("path_index", lambda index: index - 4), records),
             ({200, 264}, lambda arrays: {k: v for k, v in arrays.items() if k not in cut},
              sealed(checks={r["cids"][j]: short(j) for j in range(3, 6)})),
             *(({264}, put(first, change), records) for change in (
                 lambda v: v.reshape(-1, 1), lambda v: v.astype(np.float64), lambda v: np.full_like(v, 251))),
             *(({264}, put(mask, change), records) for change in (
                 lambda v: v[:, :-1], lambda v: v.astype(np.int64), lambda v: v | np.uint32(1 << 20)))]
    for starts, edit, held in cases:
        tamper(starts, edit)
        for kind in ("first", "mask"):
            with pytest.raises(pdb.PartitionMismatch):
                r["cells"](kind, held)
    monkeypatch.setattr(pio, "_verify_partition", read)
    assert _tree(r["staging"]) == r["before"] and log["guard"] == log["score"] == log["scan"] == []
    assert r["seen"] == r["oracle"] == [] and not any(key[0] == "ALT" for key in log["reads"])


ALT_N, ALT_BASE = 6, ["ALT", ARM, 239, 0, "RESIDUAL"]
ALT_HEAD = ("GEOMETRY_ALIGNED", 0.8)


def _head_meta(status, low):
    return json.loads(pdb.canon({"status": status, "kappa_geo": 0.8, "geometry": _r8h_geometry(low, None, 0.25)}))


def _alt_delta(f, i):
    delta = np.full(239, f + 1.0)
    delta[-1] += i / 4.0
    return delta


def _alt_joint(f, index):
    return np.asarray(index, dtype=np.float64) * (f + 1) / 16.0


def _alt_first(j, f, index):
    index = np.asarray(index, dtype=np.int64)
    return np.where(index == (j + f) % ALT_N, -1,
                    np.where(index == (j + f + 1) % ALT_N, 250, 1 + (17 * index + 5 * j + 3 * f) % 249))


def _alt_mask(j, f, index):
    index = np.asarray(index, dtype=np.int64)[:, None]
    return (1 + (29 * index + 11 * np.arange(250) + 7 * j + 3 * f) % ((1 << 20) - 1)).astype(np.uint32)


def _alt_beyond(*args, **kwargs):
    raise AssertionError("ALT reached a foreign read, score, guard or metadata draw")


def _alt_groups(tmp_path, monkeypatch, factor):
    hold, alt, load = pio.hold_phase, pio.alt_phase, pio._load_phase
    r = _hold_replayed(tmp_path, monkeypatch, factor)
    desc, did, records, campaign = r["desc"], r["did"], r["records"], r["desc"]["campaign"]
    name, basis = pdb.canon([ARM, 239, 0]), pio.PROJECTION_ARMS[ARM]
    meta = records["SETUP"]["derived"]["setups"][name]["applications"]["RESIDUAL"]
    meta["head"] = _head_meta(*ALT_HEAD)
    keys, upstream = [[*ALT_BASE, f] for f in FAMILIES], {**r["upstream"], "HOLD": r["record"]["phase_digest"]}
    assert pio.partition_plan(desc)["ALT"] == keys and desc["sizes"]["ALT"] == ALT_N
    assert desc["science"]["parameters"]["H"] == 250 and "phi" not in desc["science"]
    inputs = (("cache", "frame", campaign, 239), ("cache", "fit", campaign, ARM, 239, 0), "RESIDUAL")
    background = tuple(("path", campaign, ARM, 239, 0, "ALT", i) for i in range(ALT_N))
    log, state = {label: [] for label in ("guard", "meta", "score", "scan", "reads", "forbidden")}, {"stop": None}
    read, phase = pio._verify_partition, pio._load_phase

    def info(design, frame, fit, setup, app, key):
        if (frame, fit, app, list(setup)) != (*inputs, [ARM, 239, 0]) or not (
                type(key) is tuple and len(key) == 8 and key[:6] == ("meta", campaign, ARM, 239, 0, "ALT")
                and key[6] in FAMILIES and type(key[7]) is int and 0 <= key[7] < ALT_N):
            _alt_beyond()
        log["meta"].append(key)
        f, i = FAMILIES.index(key[6]), key[7]
        return {"status": "SUPPORTED", "family": key[6], "support": pio.DRIFT_FAMILIES[key[6]][1],
                "delta": _alt_delta(f, i), "q": np.full(20, (f + 1) / 80.0), "I_joint": float(_alt_joint(f, i)),
                "oracle_basis": basis}

    def score(design, frame, fit, app, requests, context):
        paths = tuple(tuple(key) for key, _ in requests)
        if (frame, fit, app) != inputs or paths != background:
            _alt_beyond()
        deltas = np.stack([np.asarray(delta, dtype=np.float64) for _, delta in requests])
        log["score"].append((paths, pdb.array_sha256(deltas)))
        Y = np.zeros((len(paths), 250, 20))
        Y[:, 0, 0], Y[:, 0, 1] = [key[6] for key in paths], deltas[:, 0]
        return Y

    def scan(Y, bundle, h=None):
        Y = np.asarray(Y)
        rows, f = Y[:, 0, 0].astype(np.int64), int(Y[0, 0, 1]) - 1
        j = P_CONF.index(bundle["label"]) + (0 if bundle["s2"] == PRIOR else len(P_CONF))
        log["scan"].append((FAMILIES[f], _bundle_view(bundle), h, pdb.array_sha256(Y)))
        return {"first": _alt_first(j, f, rows), "mask_bits": _alt_mask(j, f, rows)}

    def guarded(context, which, up, key, produce):
        if (which, up, list(key[:5])) != ("ALT", upstream, ALT_BASE):
            _alt_beyond()
        log["guard"].append(key[5])
        if key[5] == state["stop"]:
            raise _Stop
        return pio.partition(context["staging"], which, up, key, produce)

    def reads(path, ident, up, key):
        if key[0] != "ALT":
            return read(path, ident, up, key)
        log["reads"].append(list(key))
        return r["verify"](path, ident, up, key) if (ident, up) == (did, upstream) else _alt_beyond()

    def loads(path, design, ident, which, prior):
        return (load if which == "ALT" else phase)(path, design, ident, which, prior)

    def forbid(label):
        def canary(*args, **kwargs):
            log["forbidden"].append(label)
            raise AssertionError(f"the descriptive T7 ALT reached {label}")
        return canary

    stubs = {"hold_phase": hold, "direction_information": info, "_score_requests": score, "nonoracle_scan": scan,
             "guarded_partition": guarded, "_verify_partition": reads, "_load_phase": loads,
             "_alt_confirmatory": forbid("_alt_confirmatory"), "oracle_scan": forbid("oracle_scan")}
    for fn, stub in stubs.items():
        monkeypatch.setattr(pio, fn, stub)

    def clone(label):
        path = tmp_path / label / "staging" / did[:16]
        shutil.copytree(r["staging"], path)
        return path

    def run(path):
        context = {"staging": path, "authority": CAL_AUTH, "plan": pio.partition_plan(desc), "token": "alt",
                   "cpu_start": 0.0, "started": 0.0}
        return alt(_qual("smoke", HOLD_BLOCK), "smoke", context)

    def clear():
        for entries in log.values():
            entries.clear()

    def files(path, families):
        return [pio._partition_path(path, did, upstream, [*ALT_BASE, f]).with_suffix(suffix)
                for f in families for suffix in (".json", ".npz")]

    def work(families):
        ys = {}
        for f in families:
            Y = np.zeros((ALT_N, 250, 20))
            Y[:, 0, 0], Y[:, 0, 1] = np.arange(ALT_N), FAMILIES.index(f) + 1.0
            ys[f] = pdb.array_sha256(Y)
        metas = [("meta", campaign, ARM, 239, 0, "ALT", f, i) for f in families for i in range(ALT_N)]
        scores = [(background, pdb.array_sha256(np.stack([_alt_delta(FAMILIES.index(f), i) for i in range(ALT_N)])))
                  for f in families]
        return metas, scores, sorted((f, view, h, ys[f]) for f in families for _, _, h, view in r["columns"])

    return {"did": did, "desc": desc, "keys": keys, "upstream": upstream, "hold": r["record"],
            "sid": meta["setup_id"], "basis": basis, "cids": r["cids"], "verify": r["verify"], "seen": r["seen"],
            "before": r["before"], "log": log, "state": state, "clone": clone, "run": run, "clear": clear,
            "files": files, "work": work}


def _alt_sealed(a, staging, record):
    up, did, index = a["upstream"], a["did"], np.arange(ALT_N)
    names = {"path_index", "I_joint", *(prefix + cid for cid in a["cids"] for prefix in ("first_", "mask_"))}
    assert [row["key"] for row in record["partitions"]] == a["keys"] and len(a["cids"]) in (3, 6)
    assert (record["design_id"], record["phase"], record["upstream"]) == (did, "ALT", up)
    assert up["HOLD"] == a["hold"]["phase_digest"] and record == json.loads(
        (staging / "phases" / "ALT.json").read_text(encoding="utf-8"))
    assert record["phase_digest"] == pio._phase_digest(did, "ALT", up, record["partitions"], record["derived"])
    trials = record["derived"]["trials"]
    assert set(trials) == {pdb.canon(key) for key in a["keys"]}
    for f, (key, row) in enumerate(zip(a["keys"], record["partitions"])):
        stem, trial = pio._partition_path(staging, did, up, key), trials[pdb.canon(key)]
        sidecar = json.loads(stem.with_suffix(".json").read_text(encoding="utf-8"))
        payload = hashlib.sha256(stem.with_suffix(".npz").read_bytes()).hexdigest()
        assert (sidecar["key"], sidecar["upstream"], sidecar["payload_sha256"]) == (key, up, payload)
        sha, n_rows, arrays = a["verify"](staging, did, up, key)
        assert (sha, row["sha256"], n_rows, row["n_rows"], set(arrays)) == (payload, payload, ALT_N, ALT_N, names)
        ids = trial["calibration_ids"]
        assert (trial["setup_id"], trial["family"], trial["oracle_basis"]) == (a["sid"], FAMILIES[f], a["basis"])
        assert len(ids) == len(set(ids)) == len(a["cids"]) and set(ids) == set(a["cids"])
        paths, joint = arrays["path_index"], arrays["I_joint"]
        assert paths.dtype.kind == "i" and np.array_equal(paths, index)
        assert joint.dtype == np.float64 and joint.shape == (ALT_N,) and np.isfinite(joint).all()
        assert (joint >= 0).all() and np.array_equal(joint, _alt_joint(f, index))
        for j, cid in enumerate(a["cids"]):
            first, mask = arrays["first_" + cid], arrays["mask_" + cid]
            assert first.dtype.kind == "i" and np.array_equal(first, _alt_first(j, f, index))
            assert {-1, 250} <= set(first.tolist())
            assert mask.dtype == np.uint32 and mask.shape == (ALT_N, 250)
            assert np.array_equal(mask, _alt_mask(j, f, index))


@pytest.mark.parametrize("factor", [1, 16])
def test_t7_alt_scans_one_partition_per_family_on_shared_background_scores_at_frozen_cal_h_and_replays_sealed(
        tmp_path, monkeypatch, factor):
    a = _alt_groups(tmp_path, monkeypatch, factor)
    log, staging = a["log"], a["clone"]("alt-continuous")
    metas, scores, scans = a["work"](FAMILIES)
    assert len(a["cids"]) == (3 if factor == 1 else 6) and len(scans) == len(FAMILIES) * len(a["cids"])
    record = a["run"](staging)
    assert log["guard"] == FAMILIES and log["meta"] == metas and log["score"] == scores
    assert len({paths for paths, _ in log["score"]}) == 1 and sorted(log["scan"]) == scans
    assert log["forbidden"] == a["seen"] == []
    _alt_sealed(a, staging, record)
    tree = _tree(staging)
    added = {str(path.relative_to(staging)) for path in a["files"](staging, FAMILIES)} | {"phases/ALT.json"}
    assert set(tree) - set(a["before"]) == added and {name: tree[name] for name in a["before"]} == a["before"]
    assert pio.phase_record(staging, "HOLD", None, None, None) == a["hold"]
    a["clear"]()
    assert a["run"](staging) == record and pio.phase_record(staging, "ALT", None, None, None) == record
    assert _tree(staging) == tree and log["guard"] == log["meta"] == log["score"] == log["scan"] == []
    assert log["forbidden"] == a["seen"] == [] and {pdb.canon(key) for key in log["reads"]} == {
        pdb.canon(key) for key in a["keys"]}


@pytest.mark.parametrize("factor", [1, 16])
def test_t7_alt_resume_after_an_interrupted_second_family_keeps_committed_bytes_and_produces_only_missing_families(
        tmp_path, monkeypatch, factor):
    a = _alt_groups(tmp_path, monkeypatch, factor)
    log, state = a["log"], a["state"]
    continuous, resumed = a["clone"]("alt-continuous"), a["clone"]("alt-resumed")
    record = a["run"](continuous)
    done, todo = a["files"](resumed, FAMILIES[:1]), a["files"](resumed, FAMILIES[1:])
    a["clear"]()
    state["stop"] = FAMILIES[1]
    with pytest.raises(_Stop):
        a["run"](resumed)
    metas, scores, scans = a["work"](FAMILIES[:1])
    assert log["guard"] == FAMILIES[:2] and log["meta"] == metas and log["score"] == scores
    assert sorted(log["scan"]) == scans and log["forbidden"] == a["seen"] == []
    added = {str(path.relative_to(resumed)) for path in done}
    assert set(_tree(resumed)) - set(a["before"]) == added and not (resumed / "phases" / "ALT.json").exists()
    assert all(path.exists() for path in done) and not any(path.exists() for path in todo)
    sealed = {path: path.read_bytes() for path in done}
    a["clear"]()
    state["stop"] = None
    metas, scores, scans = a["work"](FAMILIES[1:])
    assert a["run"](resumed) == record and log["guard"] == FAMILIES[1:]
    assert log["meta"] == metas and log["score"] == scores and sorted(log["scan"]) == scans
    assert a["keys"][0] in log["reads"] and log["forbidden"] == a["seen"] == []
    assert {path: path.read_bytes() for path in sealed} == sealed and _tree(resumed) == _tree(continuous)
    _alt_sealed(a, resumed, record)
    before = _tree(resumed)
    a["clear"]()
    assert a["run"](resumed) == record and _tree(resumed) == before
    assert log["guard"] == log["meta"] == log["score"] == log["scan"] == log["forbidden"] == a["seen"] == []


@pytest.mark.parametrize("stop", [None, FAMILIES[1]], ids=["sealed", "cached"])
def test_t7_alt_replay_refuses_a_permuted_path_index_as_partition_mismatch_before_any_new_scan(
        tmp_path, monkeypatch, stop):
    a = _alt_groups(tmp_path, monkeypatch, 16)
    log, state, staging = a["log"], a["state"], a["clone"]("alt-permuted")
    state["stop"] = stop
    if stop is None:
        a["run"](staging)
    else:
        with pytest.raises(_Stop):
            a["run"](staging)
    target, read, swap = a["keys"][0 if stop else 2], pio._verify_partition, [1, 0, *range(2, ALT_N)]

    def permuted(path, ident, up, key):
        sha, n_rows, arrays = read(path, ident, up, key)
        if list(key) != target:
            return sha, n_rows, arrays
        return sha, n_rows, {**arrays, "path_index": arrays["path_index"][swap]}

    monkeypatch.setattr(pio, "_verify_partition", permuted)
    state["stop"] = None
    before = _tree(staging)
    a["clear"]()
    with pytest.raises(pdb.PartitionMismatch):
        a["run"](staging)
    assert _tree(staging) == before and log["guard"] == log["meta"] == log["score"] == log["scan"] == []
    assert log["forbidden"] == a["seen"] == [] and target in log["reads"]


NPZ_CASES = [*(("pilot", phase) for phase in ("SETUP", "DEV", "CAL", "HOLD", "ALT")),
             ("smoke", "NULL_PLAN"), ("full", "NULL_PLAN"), ("smoke", "HOLD")]


def _npz_same(out, arrays):
    assert set(out) == set(arrays)
    assert all(out[k].dtype == arrays[k].dtype and np.array_equal(out[k], arrays[k]) for k in arrays)


def _npz_stage(tmp_path, monkeypatch, kind, phase):
    desc = pio.design_descriptor(_cfg("full"), "full") if kind == "full" else _design(kind)
    did, setup, campaign, allocated = pio.design_id(desc), [ARM, 239, 0], desc["campaign"], "allocation" in desc
    staging = pio.open_staging(tmp_path / "log", desc, False)
    plan = ({"status": "PLAN_ADEQUATE", "n_hold": desc["null_plan"]["n_min"], "plan_id": PLAN_DIGEST}
            if pio._plan_applies(desc) else {"status": "NOT_APPLICABLE"})
    derived = {"DEV": {"setups": {pdb.canon(setup): {"RESIDUAL": {"s2_status": "S2_DEV_DISTINCT"}}}},
               "NULL_PLAN": plan}
    records = {p: {"phase_digest": hashlib.sha256(f"{did}|{p}".encode()).hexdigest(), "derived": derived.get(p, {})}
               for p in pio.PHASES[:pio.PHASES.index(phase)]}
    upstream = {p: record["phase_digest"] for p, record in records.items()}
    key = {"SETUP": ["frame", campaign, setup[1]], "DEV": ["DEV_NULL", campaign, *setup],
           "CAL": ["CAL_NULL", campaign, *setup, "RESIDUAL", "COMMON"], "NULL_PLAN": ["NULL_PLAN", *setup],
           "HOLD": [*HOLD_COHORT, 0] if allocated else list(HOLD_COHORT),
           "ALT": ["ALT", *setup, "RESIDUAL", FAMILIES[0]]}[phase]
    hold = (min(desc["allocation"]["hold_block_rows"], plan["n_hold"]) if allocated
            else desc["sizes"]["HOLD_NULL"])
    rows = {"SETUP": setup[1], "DEV": desc["sizes"]["DEV_NULL"], "CAL": desc["sizes"]["CAL_NULL"],
            "NULL_PLAN": (desc["null_plan"] or {}).get("n_plan"), "HOLD": hold, "ALT": desc["sizes"]["ALT"]}[phase]
    assert allocated is (kind != "pilot") and pio._plan_applies(desc) is allocated
    assert key in pio._scheduled_keys(desc, phase, pio.partition_plan(desc)[phase], records)
    assert rows > 0 and pio._expected_rows(desc, phase, key, records) in (None, rows)
    design_bytes = (staging / "design.json").stat().st_size
    width = -(-4 * design_bytes // rows)
    arrays = {"index": np.arange(rows, dtype=np.int64),
              "fill": (np.arange(rows * width) % 251).astype(np.uint8).reshape(rows, width)}
    payload, n_rows = pio._npz_payload(arrays)
    stem, calls = pio._partition_path(staging, did, upstream, key), []
    sidecar = pdb.canon({"design_id": did, "key": key, "upstream": upstream, "fingerprint": stem.name,
                         "payload_sha256": hashlib.sha256(payload).hexdigest(), "n_rows": rows}) + "\n"
    assert n_rows == rows and 2 * max(design_bytes, len(sidecar)) < len(payload)

    def lineage(path, design_desc, ident, which):
        if (path, ident, which) != (staging, did, phase) or pdb.canon(design_desc) != pdb.canon(desc):
            raise AssertionError("the NPZ byte gate read a lineage outside its staged design and phase")
        return json.loads(pdb.canon(records))

    def produce():
        calls.append(list(key))
        return {name: value.copy() for name, value in arrays.items()}

    monkeypatch.setattr(pio, "_lineage", lineage)
    return {"did": did, "staging": staging, "key": key, "upstream": upstream, "rows": rows, "arrays": arrays,
            "payload": payload, "size": len(payload), "sidecar": sidecar, "stem": stem, "calls": calls,
            "run": lambda: pio.partition(staging, phase, dict(upstream), list(key), produce)}


@pytest.mark.parametrize("offset", [1, 0, -1])
@pytest.mark.parametrize("kind, phase", NPZ_CASES)
def test_t7_staged_npz_write_decodes_below_the_cap_and_refuses_exact_or_over_without_a_partial_commit(
        tmp_path, monkeypatch, kind, phase, offset):
    n = _npz_stage(tmp_path, monkeypatch, kind, phase)
    staging, stem, before = n["staging"], n["stem"], _tree(n["staging"])
    files = {f"partitions/{stem.name}.json", f"partitions/{stem.name}.npz"}
    monkeypatch.setattr(pio, "MAX_PUBLISHED_BYTES", n["size"] + offset)
    if offset > 0:
        _npz_same(n["run"](), n["arrays"])
        sha, rows, arrays = pio._verify_partition(staging, n["did"], n["upstream"], n["key"])
        assert (sha, rows) == (hashlib.sha256(n["payload"]).hexdigest(), n["rows"])
        _npz_same(arrays, n["arrays"])
        assert stem.with_suffix(".npz").read_bytes() == n["payload"]
        assert stem.with_suffix(".json").read_text(encoding="utf-8") == n["sidecar"]
        assert set(_tree(staging)) == {*before, *files}
    else:
        with pytest.raises((ValueError, pdb.PartitionMismatch), match="bytes"):
            n["run"]()
        assert _tree(staging) == before
        assert not stem.with_suffix(".npz").exists() and not stem.with_suffix(".json").exists()
    assert n["calls"] == [n["key"]]


@pytest.mark.parametrize("offset", [1, 0, -1])
@pytest.mark.parametrize("kind, phase", NPZ_CASES)
def test_t7_staged_npz_replay_decodes_below_the_cap_and_refuses_the_cached_payload_at_or_over_it_before_produce(
        tmp_path, monkeypatch, kind, phase, offset):
    n = _npz_stage(tmp_path, monkeypatch, kind, phase)
    staging, stem, did, upstream, key = n["staging"], n["stem"], n["did"], n["upstream"], n["key"]
    monkeypatch.setattr(pio, "MAX_PUBLISHED_BYTES", n["size"] + 1)
    _npz_same(n["run"](), n["arrays"])
    sealed, data = _tree(staging), stem.with_suffix(".npz").read_bytes()
    assert data == n["payload"] and stem.with_suffix(".json").read_text(encoding="utf-8") == n["sidecar"]
    assert json.loads(n["sidecar"])["payload_sha256"] == hashlib.sha256(data).hexdigest()
    assert n["calls"] == [key] and not (staging / "phases").exists()
    n["calls"].clear()
    monkeypatch.setattr(pio, "MAX_PUBLISHED_BYTES", n["size"] + offset)
    if offset > 0:
        _npz_same(pio._verify_partition(staging, did, upstream, key)[2], n["arrays"])
        _npz_same(n["run"](), n["arrays"])
    else:
        with pytest.raises(pdb.PartitionMismatch, match="bytes"):
            pio._verify_partition(staging, did, upstream, key)
        with pytest.raises(pdb.PartitionMismatch, match="bytes"):
            n["run"]()
    assert n["calls"] == [] and _tree(staging) == sealed


META_ORDER = ("design", "sidecar", "phase")
META_WRITE_REFUSAL = (ValueError, pio.StagingMismatch, pdb.PartitionMismatch)


def _plain(arrays):
    return {name: [value.dtype.str, list(value.shape), value.tolist()] for name, value in sorted(arrays.items())}


def _meta_stage(tmp_path, artifact):
    desc = _design("pilot")
    did, root, campaign = pio.design_id(desc), tmp_path / "log", desc["campaign"]
    staging = root / "staging" / did[:16]
    design = (pdb.canon({"design_id": did, "descriptor": desc}) + "\n").encode("utf-8")
    width = 2 * len(design)
    key = ["frame", campaign, 239, *(["t" * width] if artifact == "sidecar" else [])]
    derived = {"fixture": "d" * (width if artifact == "phase" else 1)}
    arrays = {"index": np.arange(4, dtype=np.int64)}
    payload, n_rows = pio._npz_payload(arrays)
    sha = hashlib.sha256(payload).hexdigest()
    fingerprint = hashlib.sha256(pdb.canon({"design_id": did, "key": key, "upstream": {}}).encode()).hexdigest()
    sidecar = {"design_id": did, "key": key, "upstream": {}, "fingerprint": fingerprint, "payload_sha256": sha,
               "n_rows": n_rows}
    identity = {"design_id": did, "phase": "SETUP", "upstream": {}, "partitions": [[pdb.canon(key), sha]],
                "derived": derived}
    record = {"design_id": did, "phase": "SETUP", "upstream": {},
              "partitions": [{"key": key, "sha256": sha, "n_rows": n_rows}], "derived": derived,
              "phase_digest": hashlib.sha256(pdb.canon(identity).encode()).hexdigest()}
    files = {"design": {"design.json": design},
             "sidecar": {f"partitions/{fingerprint}.npz": payload,
                         f"partitions/{fingerprint}.json": (pdb.canon(sidecar) + "\n").encode("utf-8")},
             "phase": {"phases/SETUP.json": (pdb.canon(record) + "\n").encode("utf-8")}}
    target = {"design": "design.json", "sidecar": f"partitions/{fingerprint}.json", "phase": "phases/SETUP.json"}
    prior = {name: data for step in META_ORDER[:META_ORDER.index(artifact)] for name, data in files[step].items()}
    staged, size = {**prior, **files[artifact]}, len(files[artifact][target[artifact]])
    assert n_rows == 4 and key[:3] in pio.partition_plan(desc)["SETUP"]
    assert max((len(data) for name, data in staged.items() if name != target[artifact]), default=0) < size - 1
    calls, commits = [], []

    def produce():
        calls.append(list(key))
        return {name: value.copy() for name, value in arrays.items()}

    def put():
        out = pio.partition(staging, "SETUP", {}, list(key), produce, before_commit=lambda: commits.append(list(key)))
        return _plain(out)

    def verify():
        found, count, out = pio._verify_partition(staging, did, {}, list(key))
        return found, count, _plain(out)

    state, mismatch, plain = pio.StagingMismatch, pdb.PartitionMismatch, _plain(arrays)
    write = {"design": lambda: pio.open_staging(root, desc, False), "sidecar": put,
             "phase": lambda: pio.phase_record(staging, "SETUP", {}, [list(key)], derived)}
    replays = {"design": [(lambda: pio._staged_design(staging), (did, desc), state),
                          (lambda: pio.open_staging(root, desc, True), staging, (ValueError, state))],
               "sidecar": [(verify, (sha, n_rows, plain), mismatch), (put, plain, mismatch)],
               "phase": [(lambda: pio._load_phase(staging, desc, did, "SETUP", {}), record, mismatch),
                         (lambda: pio.phase_record(staging, "SETUP", None, None, None), record, mismatch),
                         (lambda: pio.phase_record(staging, "SETUP", {}, [list(key)], derived), record, mismatch),
                         (put, plain, mismatch)]}
    return {"staging": staging, "key": key, "size": size, "prior": prior, "files": files[artifact], "write": write,
            "wrote": {"design": staging, "sidecar": plain, "phase": record}[artifact], "replays": replays[artifact],
            "calls": calls, "commits": commits}


@pytest.mark.parametrize("offset", [1, 0, -1])
@pytest.mark.parametrize("artifact", META_ORDER)
def test_t7_staged_metadata_write_succeeds_below_the_cap_and_refuses_exact_or_over_without_a_partial_artifact(
        tmp_path, monkeypatch, artifact, offset):
    m = _meta_stage(tmp_path, artifact)
    staging = m["staging"]
    monkeypatch.setattr(pio, "MAX_PUBLISHED_BYTES", m["size"] + 1)
    for step in META_ORDER[:META_ORDER.index(artifact)]:
        m["write"][step]()
    assert (_tree(staging) if staging.exists() else {}) == m["prior"]
    m["calls"].clear()
    m["commits"].clear()
    monkeypatch.setattr(pio, "MAX_PUBLISHED_BYTES", m["size"] + offset)
    if offset > 0:
        assert m["write"][artifact]() == m["wrote"]
        assert _tree(staging) == {**m["prior"], **m["files"]}
        for read, expected, _ in m["replays"]:
            assert read() == expected
        assert _tree(staging) == {**m["prior"], **m["files"]}
    else:
        with pytest.raises(META_WRITE_REFUSAL, match="bytes"):
            m["write"][artifact]()
        assert not any((staging / name).exists() for name in m["files"])
        assert (_tree(staging) == m["prior"]) if m["prior"] else (not staging.exists())
    assert m["calls"] == ([m["key"]] if artifact == "sidecar" else [])
    assert m["commits"] == ([m["key"]] if artifact == "sidecar" and offset > 0 else [])


@pytest.mark.parametrize("offset", [1, 0, -1])
@pytest.mark.parametrize("artifact", META_ORDER)
def test_t7_staged_metadata_replay_rereads_below_the_cap_and_refuses_the_sealed_artifact_at_or_over_it_before_produce(
        tmp_path, monkeypatch, artifact, offset):
    m = _meta_stage(tmp_path, artifact)
    staging = m["staging"]
    monkeypatch.setattr(pio, "MAX_PUBLISHED_BYTES", m["size"] + 1)
    for step in META_ORDER[:META_ORDER.index(artifact) + 1]:
        m["write"][step]()
    sealed = _tree(staging)
    assert sealed == {**m["prior"], **m["files"]}
    m["calls"].clear()
    m["commits"].clear()
    monkeypatch.setattr(pio, "MAX_PUBLISHED_BYTES", m["size"] + offset)
    for read, expected, refusal in m["replays"]:
        if offset > 0:
            assert read() == expected
        else:
            with pytest.raises(refusal, match="bytes"):
                read()
    assert m["calls"] == m["commits"] == [] and _tree(staging) == sealed


PUB_CSV = "aggregates.csv"


def _rebuild(*args, **kwargs):
    raise AssertionError("a sealed T7 publication was rebuilt instead of verified")


def _pub_stage(tmp_path, monkeypatch, target):
    assert pio.MAX_PUBLISHED_BYTES == 52428800
    staging = pio.open_staging(tmp_path / "log", _design("pilot"), False)
    design = (staging / "design.json").read_bytes()
    stored = json.loads(design)
    did, desc = stored["design_id"], stored["descriptor"]
    key, base, phases = ["frame", desc["campaign"], 239], 2 * len(design) + 4096, staging / "phases"
    derived = {"SETUP": {"fixture": "SETUP"}, "DEV": {"dev_ids": {pdb.canon([ARM, 239, 0]): "1" * 16}},
               "CAL": {"thresholds": {"fixture": [0.5, 0.25]}}, "NULL_PLAN": {"status": "NOT_APPLICABLE"},
               "HOLD": {"fixture": "HOLD"}, "ALT": {"fixture": "ALT"}}
    records, chain = {}, {}
    for phase in pio.PHASES:
        rows = [{"key": key, "sha256": "c" * 64, "n_rows": 239}] if phase == "SETUP" else []
        identity = {"design_id": did, "phase": phase, "upstream": chain, "derived": derived[phase],
                    "partitions": sorted([pdb.canon(row["key"]), row["sha256"]] for row in rows)}
        digest = hashlib.sha256(pdb.canon(identity).encode()).hexdigest()
        records[phase] = {"design_id": did, "phase": phase, "upstream": chain, "partitions": rows,
                          "derived": derived[phase], "phase_digest": digest}
        chain = {**chain, phase: digest}
    phases.mkdir()
    for phase, record in records.items():
        (phases / f"{phase}.json").write_text(pdb.canon(record) + "\n", encoding="utf-8")
    n = base // 64 + 1 if target == "csv" else 2
    csv = ("design_id,family,rmst\n" + "".join(f"{did},{FAMILIES[i % 4]},{i / 8}\n" for i in range(n))).encode()
    telemetry = {"wall_seconds": 0.25, **({"trace": "t" * base} if target == "telemetry" else {})}
    authority = {"stage": desc["mode"], "design_id": did, "go_reference": dict(GO_REF)}
    sha = hashlib.sha256(csv).hexdigest()
    rid, real = pio.realization(records, {PUB_CSV: sha})
    local = hashlib.sha256(pdb.canon({"design_id": did, "key": key, "upstream": {}}).encode()).hexdigest()
    manifest = {"status": "COMPLETE", "design_id": did, "design_descriptor": desc, "realization_id": rid,
                "realization_descriptor": real, "authority": authority,
                "payloads": {PUB_CSV: {"status": "PUBLISHED", "sha256": sha},
                             f"partitions/{local}.npz": {"status": "LOCAL_HASHED_ONLY", "sha256": "c" * 64}}}
    expected = {PUB_CSV: csv, "manifest.json": (pdb.canon(manifest) + "\n").encode(),
                "telemetry.json": (pdb.canon(telemetry) + "\n").encode()}
    name = {"csv": PUB_CSV, "telemetry": "telemetry.json", "manifest": "manifest.json"}[target]
    size = len(expected[name])
    assert (desc["schema_version"], desc["mode"]) == (SCHEMA, "pilot") and "allocation" not in desc
    assert max(len(data) for data in (design, *(v for k, v in expected.items() if k != name))) < size - 1
    calls = []

    def lineage(path, design_desc, ident, phase):
        if (path, ident, phase) != (staging, did, "ALT") or pdb.canon(design_desc) != pdb.canon(desc):
            raise AssertionError("finalize asked a lineage outside its staged T7 design")
        return {p: json.loads((phases / f"{p}.json").read_text(encoding="utf-8")) for p in pio.PHASES[:-1]}

    def load(path, design_desc, ident, phase, prior):
        if pdb.canon(prior) != pdb.canon(lineage(path, design_desc, ident, phase)):
            raise AssertionError("finalize loaded ALT over another lineage")
        return json.loads((phases / "ALT.json").read_text(encoding="utf-8"))

    def build(temp, ident, given):
        calls.append(ident)
        assert pdb.canon(given) == pdb.canon(records) and not (temp / "manifest.json").exists()
        (temp / PUB_CSV).write_bytes(csv)
        return json.loads(pdb.canon(telemetry))

    monkeypatch.setattr(pio, "_lineage", lineage)
    monkeypatch.setattr(pio, "_load_phase", load)
    return {"staging": staging, "out": tmp_path / "out", "temp": tmp_path / f".out.publish-{did[:16]}.tmp",
            "final": phases / "FINAL.json", "did": did, "desc": desc, "records": records, "authority": authority,
            "build": build, "calls": calls, "expected": expected, "size": size,
            "record": {"status": "PUBLISHED", "design_id": did, "realization_id": rid,
                       "manifest_sha256": hashlib.sha256(expected["manifest.json"]).hexdigest()}}


def _pub_sealed(p, final):
    published, staged = _tree(p["out"]), _tree(p["staging"])
    assert {n: d for n, d in published.items() if n != "summary.md"} == p["expected"]
    assert "summary.md" in published and len(published["summary.md"]) < p["size"] - 1
    assert final == p["record"] and p["final"].read_bytes() == (pdb.canon(final) + "\n").encode()
    assert not p["temp"].exists() and p["calls"] == [p["did"]]
    assert pio.finalize(p["staging"], p["out"], p["authority"], _rebuild) == final
    assert _tree(p["out"]) == published and _tree(p["staging"]) == staged and p["calls"] == [p["did"]]


@pytest.mark.parametrize("offset", [1, 0, -1])
@pytest.mark.parametrize("target", ["csv", "telemetry"])
def test_t7_finalize_publishes_a_payload_below_the_cap_and_refuses_it_exact_or_over_without_publication_or_final(
        tmp_path, monkeypatch, target, offset):
    p = _pub_stage(tmp_path, monkeypatch, target)
    staged = _tree(p["staging"])
    monkeypatch.setattr(pio, "MAX_PUBLISHED_BYTES", p["size"] + offset)
    if offset > 0:
        _pub_sealed(p, pio.finalize(p["staging"], p["out"], p["authority"], p["build"]))
    else:
        with pytest.raises(ValueError, match="bytes"):
            pio.finalize(p["staging"], p["out"], p["authority"], p["build"])
        assert not p["out"].exists() and not p["final"].exists() and _tree(p["staging"]) == staged
        assert p["calls"] == [p["did"]]
        with pytest.raises(ValueError):
            pio._verified_publication(p["temp"])


@pytest.mark.parametrize("offset", [1, 0, -1])
@pytest.mark.parametrize("target", ["csv", "telemetry", "manifest"])
def test_t7_sealed_publication_verifies_and_recovers_below_the_cap_and_refuses_exact_or_over_without_a_byte_change(
        tmp_path, monkeypatch, target, offset):
    p = _pub_stage(tmp_path, monkeypatch, target)
    monkeypatch.setattr(pio, "MAX_PUBLISHED_BYTES", p["size"] + 1)
    final = pio.finalize(p["staging"], p["out"], p["authority"], p["build"])
    _pub_sealed(p, final)
    twin, twin_out = tmp_path / f".twin.publish-{p['did'][:16]}.tmp", tmp_path / "twin"
    shutil.copytree(p["out"], twin)
    sealed, staged, manifest = _tree(p["out"]), _tree(p["staging"]), json.loads(p["expected"]["manifest.json"])
    match = (p["out"], p["did"], p["desc"], p["records"], p["authority"])

    def replay():
        return pio.finalize(p["staging"], p["out"], p["authority"], _rebuild)

    monkeypatch.setattr(pio, "MAX_PUBLISHED_BYTES", p["size"] + offset)
    if offset > 0:
        assert pio._verified_publication(p["out"])[0] == manifest == pio._matching_publication(*match)
        assert replay() == final
        p["final"].unlink()
        assert replay() == final and _tree(p["staging"]) == staged
        assert pio.publish(twin, twin_out) == manifest and _tree(twin_out) == sealed and not twin.exists()
    else:
        with pytest.raises(ValueError, match="bytes"):
            pio._verified_publication(p["out"])
        assert pio._matching_publication(*match) is None
        with pytest.raises(pdb.PartitionMismatch):
            replay()
        p["final"].unlink()
        with pytest.raises((pdb.PartitionMismatch, pio.OutputExists)):
            replay()
        with pytest.raises(ValueError, match="bytes"):
            pio.publish(twin, twin_out)
        assert _tree(twin) == sealed and not twin_out.exists() and not p["final"].exists()
        assert _tree(p["staging"]) == {n: d for n, d in staged.items() if n != "phases/FINAL.json"}
    assert _tree(p["out"]) == sealed and p["calls"] == [p["did"]]


def _unbounded_reads(mp, target):
    import builtins
    import io
    import os
    from pathlib import Path
    seen = []

    class Bounded:
        def __init__(self, handle):
            self._handle = handle

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return self._handle.__exit__(*exc)

        def __getattr__(self, name):
            return getattr(self._handle, name)

        def read(self, size=-1):
            if size is None or size < 0:
                seen.append(target)
                raise AssertionError(f"unbounded read of {target} before its size refusal")
            return self._handle.read(size)

        def readall(self):
            return self.read()

    def guard(real):
        def opener(file, *args, **kwargs):
            handle = real(file, *args, **kwargs)
            same = isinstance(file, (str, os.PathLike)) and Path(file).resolve() == target
            return Bounded(handle) if same else handle
        return opener

    for owner in (builtins, io):
        mp.setattr(owner, "open", guard(owner.open))
    return seen


@pytest.mark.parametrize("excess", [0, 1], ids=["at_cap", "over_cap"])
def test_t7_finalize_refuses_an_on_disk_final_beyond_its_manifest_and_the_cap_before_an_unbounded_read(
        tmp_path, monkeypatch, excess):
    p = _pub_stage(tmp_path, monkeypatch, "manifest")
    monkeypatch.setattr(pio, "MAX_PUBLISHED_BYTES", p["size"] + 1)
    _pub_sealed(p, pio.finalize(p["staging"], p["out"], p["authority"], p["build"]))
    data = p["final"].read_bytes()
    assert len(data) < p["size"]
    p["final"].write_bytes(data + b" " * (p["size"] + 1 + excess - len(data)))
    sealed, staged = _tree(p["out"]), _tree(p["staging"])
    with monkeypatch.context() as mp:
        seen = _unbounded_reads(mp, p["final"].resolve())
        with pytest.raises(pdb.PartitionMismatch):
            pio.finalize(p["staging"], p["out"], p["authority"], _rebuild)
    assert seen == [] and _tree(p["out"]) == sealed and _tree(p["staging"]) == staged and p["calls"] == [p["did"]]


T7_STATUS = {False: "S2_DEV_DISTINCT", True: "S2_DEV_EQUALS_COMMON"}
T7_VARIANT = {"COMMON": "PRIMARY", "S2_DEV": "S2_DEV"}
T7_PIDS = {"COMMON": ("1" * 16, "2" * 16, "3" * 16), "S2_DEV": ("4" * 16, "5" * 16, "6" * 16)}
T7_H = {"COMMON": (12.5, 11.75, 14.25), "S2_DEV": (10.5, 9.75, 13.0)}
T7_NULL = {"COMMON": ("NULL_VALIDATED", "NULL_INCONCLUSIVE", "NULL_VALIDATED"),
           "S2_DEV": ("NULL_INCONCLUSIVE", "NULL_VALIDATED", "NULL_VALIDATED")}
T7_HOLD = {"COMMON": ((-1, 40, -1, 250, -1, 7), (-1, -1, 12, 250, -1, -1), (3, -1, -1, -1, -1, 9)),
           "S2_DEV": ((-1, 40, 12, -1, 5, -1), (-1, -1, -1, 250, 5, 7), (3, 40, -1, -1, -1, -1))}
T7_ALT = {"COMMON": ((17, -1, 250, 33, 8), (29, 61, -1, 33, 14), (-1, 75, 120, 40, -1)),
          "S2_DEV": ((12, 90, 250, 21, 8), (29, -1, 101, 18, 14), (-1, -1, -1, -1, -1))}
T7_BOOT = ((0, 1, 2, 3, 4), (4, 4, 0, 2, 1), (3, 0, 3, 1, 2), (2, 2, 4, 0, 0))
T7_ORDER = ((("COMMON", P_CONF[0]), ("COMMON", P_CONF[1])), (("COMMON", P_CONF[0]), ("COMMON", P_CONF[2])),
            (("S2_DEV", P_CONF[0]), ("S2_DEV", P_CONF[1])), (("S2_DEV", P_CONF[0]), ("S2_DEV", P_CONF[2])),
            *((("S2_DEV", label), ("COMMON", label)) for label in P_CONF))
T7_FIELDS = ("candidate_prior", "reference_prior", "candidate_h", "reference_h", "in_null_plan", "prior_status")
T7_FORBIDDEN = ("confirmatory_inference", "confirmatory_from_staging", "plan_holdout", "_verify_partition",
                "_staged_hold_cells", "_bootstrap_indices")


def _t7_trap(*args, **kwargs):
    raise AssertionError("a pure T7 contrast reached a confirmatory, sizing, staging or bootstrap entry")


def _t7_forbid(mp, *extra):
    for name in (*T7_FORBIDDEN, *extra):
        mp.setattr(pio, name, _t7_trap)


def _t7_hold_prefix(desc):
    return ("path", desc["campaign"], *desc["scope"]["setups"][0], "HOLD_NULL")


def _t7_inputs(desc, alias, family):
    shift, cells, hold, alt, paths = FAMILIES.index(family), {}, {}, {}, {}
    for g in ("COMMON",) if alias else ("COMMON", "S2_DEV"):
        for i, label in enumerate(P_CONF):
            cid = PLAN_CIDS[g][label]
            cells[cid] = {"policy_label": label, "variant": T7_VARIANT[g], "policy_id": T7_PIDS[g][i],
                          "calibration_family": None, "null_status": T7_NULL[g][i], "h": T7_H[g][i],
                          "prior_status": T7_STATUS[alias]}
            hold[cid] = np.array(T7_HOLD[g][i], dtype=np.int64)
            alt[cid] = np.roll(np.array(T7_ALT[g][i], dtype=np.int64), shift)
            paths[cid] = (_t7_hold_prefix(desc), np.arange(hold[cid].size, dtype=np.int64))
    return cells, hold, alt, paths


def _t7_quantile(values, q):
    s, pos = sorted(values), (len(values) - 1) * q
    lo = math.floor(pos)
    return s[lo] + (s[min(lo + 1, len(s) - 1)] - s[lo]) * (pos - lo)


def _t7_median(hits):
    s, m = sorted(hits), len(hits) // 2
    return None if not s else float(s[m]) if len(s) % 2 else (s[m - 1] + s[m]) / 2


def _t7_witness(H, hold, alt, boot, cand, ref):
    T = {c: [H if v == -1 else v for v in alt[c].tolist()] for c in (cand, ref)}
    x, y, n_alt = hold[cand].tolist(), hold[ref].tolist(), len(T[cand])
    reps = [sum(T[cand][j] - T[ref][j] for j in row) / n_alt for row in boot.tolist()]
    b = sum(1 for u, v in zip(x, y) if u != -1 and v == -1)
    c = sum(1 for u, v in zip(x, y) if u == -1 and v != -1)
    a, r = sum(T[cand]) / n_alt, sum(T[ref]) / n_alt
    out = {"rmst_candidate": a, "rmst_reference": r, "rmst_difference": a - r,
           "rmst_ratio_candidate_over_reference": a / r,
           "rmst_ci": (_t7_quantile(reps, 0.025), _t7_quantile(reps, 0.975)),
           "fpr_b": b, "fpr_c": c, "fpr_delta": (b - c) / len(x)}
    for side, cid in (("candidate", cand), ("reference", ref)):
        hits = [v for v in alt[cid].tolist() if v != -1]
        out[side + "_detected_fraction"] = len(hits) / n_alt
        out[side + "_censored_fraction"] = (n_alt - len(hits)) / n_alt
        out[side + "_median_given_detection"] = _t7_median(hits)
    return out


def _t7_match(row, witness):
    for key, value in witness.items():
        if value is None or type(value) is int:
            assert row[key] == value and type(row[key]) is type(value), key
        elif isinstance(value, tuple):
            assert tuple(row[key]) == pytest.approx(value, rel=1e-12, abs=1e-12), key
        else:
            assert row[key] == pytest.approx(value, rel=1e-12, abs=1e-12), key


@pytest.mark.parametrize("alias", [False, True], ids=["distinct", "alias"])
def test_t7_descriptive_contrasts_emit_seven_ordered_logical_pairs_per_family_on_frozen_ids_and_common_holds(
        monkeypatch, alias):
    import copy
    desc = pio.design_descriptor(_cfg("full"), "full")
    frozen_desc, boot = copy.deepcopy(desc), np.array(T7_BOOT, dtype=np.int64)
    H, prefix, status = desc["science"]["parameters"]["H"], _t7_hold_prefix(desc), T7_STATUS[alias]
    assert (H, prefix) == (250, ("path", "T7_P1_P4_FULL", ARM, 239, 0, "HOLD_NULL"))
    for family in FAMILIES:
        cells, hold, alt, paths = _t7_inputs(desc, alias, family)
        assert len(cells) == len({v["policy_id"] for v in cells.values()}) == (3 if alias else 6)
        assert {v["variant"] for v in cells.values()} == ({"PRIMARY"} if alias else {"PRIMARY", "S2_DEV"})
        assert all(math.isfinite(v["h"]) and v["prior_status"] == status for v in cells.values())
        assert all(p == prefix and i.dtype == np.int64 and np.array_equal(i, np.arange(6)) for p, i in paths.values())
        frozen = copy.deepcopy((cells, hold, alt, paths, boot))
        with monkeypatch.context() as mp:
            _t7_forbid(mp)
            rows = pio.descriptive_contrasts("full", H, family, cells, hold, alt, boot, hold_paths=paths, desc=desc)
        np.testing.assert_equal((cells, hold, alt, paths, boot), frozen)
        assert len(rows) == 7 and "CONFIRM" not in json.dumps(rows, sort_keys=True, allow_nan=False)
        ids = []
        for row, ((cp, cl), (rp, rl)) in zip(rows, T7_ORDER):
            cand, ref = (PLAN_CIDS["COMMON" if alias else p][label] for p, label in ((cp, cl), (rp, rl)))
            c, r = cells[cand], cells[ref]
            ids.append((cand, ref))
            assert (row["candidate_prior"], row["candidate_policy_label"], row["reference_prior"],
                    row["reference_policy_label"]) == (cp, cl, rp, rl)
            assert (row["candidate_calibration_id"], row["reference_calibration_id"]) == (cand, ref)
            for field in ("policy_id", "variant", "h", "null_status", "calibration_family"):
                assert (row["candidate_" + field], row["reference_" + field]) == (c[field], r[field]), field
            assert (row["family"], row["status"], row["fpr_status"]) == (family, "DESCRIPTIVE_NOMINAL",
                                                                         "DESCRIPTIVE_NOMINAL")
            assert row["prior_status"] == status and row["in_null_plan"] is (cp == rp)
            sizes = (row["n_hold"], row["candidate_n_hold"], row["reference_n_hold"], row["n_alt"], row["B"])
            assert sizes == (6, 6, 6, 5, 4)
            assert row["hold_pairing"] == {"path_key_prefix": list(prefix), "start": 0, "stop": 6}
            assert (row["deff"], row["coverage_claim"]) == (1, "NONE_FINITE")
            _t7_match(row, _t7_witness(H, hold, alt, boot, cand, ref))
        assert [row["in_null_plan"] for row in rows] == [True] * 4 + [False] * 3
        assert [row["candidate_prior"] for row in rows] == ["COMMON"] * 2 + ["S2_DEV"] * 5
        assert [row["reference_prior"] for row in rows] == ["COMMON"] * 2 + ["S2_DEV"] * 2 + ["COMMON"] * 3
        if alias:
            assert ids[2:4] == ids[:2] and ids[4:] == [(PLAN_CIDS["COMMON"][label],) * 2 for label in P_CONF]
            assert [row["candidate_variant"] for row in rows] == ["PRIMARY"] * 7
            for row in rows[4:]:
                zero = (row["rmst_difference"], tuple(row["rmst_ci"]), row["fpr_delta"], row["fpr_b"], row["fpr_c"])
                assert zero == (0.0, (0.0, 0.0), 0.0, 0, 0)
        else:
            assert len(set(ids)) == 7 and ids[4:] == [
                (PLAN_CIDS["S2_DEV"][label], PLAN_CIDS["COMMON"][label]) for label in P_CONF]
            sensed = [_t7_witness(H, hold, alt, boot, *pair) for pair in ids[4:]]
            assert all(w["rmst_difference"] != 0.0 and w["fpr_b"] + w["fpr_c"] > 0 for w in sensed)
    assert desc == frozen_desc


@pytest.mark.parametrize("alias", [False, True], ids=["distinct", "alias"])
def test_t7_descriptive_contrasts_refuse_permuted_explicit_hold_indices_before_any_contrast(monkeypatch, alias):
    desc = pio.design_descriptor(_cfg("full"), "full")
    cells, hold, alt, paths = _t7_inputs(desc, alias, FAMILIES[0])
    cid = PLAN_CIDS["COMMON" if alias else "S2_DEV"][P_CONF[2]]
    permuted = np.array([0, 2, 1, 3, 4, 5], dtype=np.int64)
    assert sorted(permuted.tolist()) == list(range(6)) and not np.array_equal(permuted, np.arange(6))
    paths[cid] = (paths[cid][0], permuted)
    with monkeypatch.context() as mp:
        _t7_forbid(mp, "tango_interval")
        with pytest.raises(ValueError):
            pio.descriptive_contrasts("full", 250, FAMILIES[0], cells, hold, alt, np.array(T7_BOOT, dtype=np.int64),
                                      hold_paths=paths, desc=desc)


def test_t7_descriptive_contrasts_keep_legacy_pairs_without_desc_and_take_desc_keyword_only():
    params = inspect.signature(pio.descriptive_contrasts).parameters
    assert [(params[name].kind, params[name].default) for name in ("hold_paths", "desc")] == [
        (inspect.Parameter.KEYWORD_ONLY, None)] * 2
    desc = pio.design_descriptor(_cfg("full"), "full")
    cells, hold, alt, _ = _t7_inputs(desc, False, FAMILIES[0])
    boot = np.array(T7_BOOT, dtype=np.int64)
    legacy = pio.descriptive_contrasts("full", 250, FAMILIES[0], cells, hold, alt, boot)
    info, prefix = (PLAN_CIDS["COMMON"][label] for label in P_CONF[:2])
    assert [(row["candidate_calibration_id"], row["reference_calibration_id"]) for row in legacy] == [
        (c, r) for r in (info, prefix) for c in sorted(cells) if c != r]
    assert not set().union(*legacy) & {*T7_FIELDS, "hold_pairing"}
    assert pio.descriptive_contrasts("full", 250, FAMILIES[0], cells, hold, alt, boot, desc=None) == legacy


T7_TAILS = {"nominal_95": 0.025, "nominal_tost_90": 0.05, "historical_parity": 0.05 / 3}
T7_ENTRY = {"tail", "level", "lo", "hi", "method", "coverage_claim", "n_hold", "b", "c", "delta",
            "candidate_null_status", "reference_null_status"}
T7_NOT_CLAIMABLE = "NULL_FAILED — NOT_CLAIMABLE"
T7_CP = {0: "NULL_VALIDATED", 24: "NULL_INCONCLUSIVE", 60: "NULL_FAILED"}
T7_COUNTS = {"COMMON": (0, 24, 60), "S2_DEV": (24, 60, 0)}
T7_INSIDE = {300: (False, True, False), 400: (True, True, False)}


def _t7_counted(desc, alias, n, counts):
    cells, _, alt, _ = _t7_inputs(desc, alias, FAMILIES[0])
    hold, paths = {}, {}
    for g in ("COMMON",) if alias else ("COMMON", "S2_DEV"):
        for label, k in zip(P_CONF, counts[g]):
            cid = PLAN_CIDS[g][label]
            hold[cid] = np.where(np.arange(n) < k, 7, -1).astype(np.int64)
            paths[cid] = (_t7_hold_prefix(desc), np.arange(n, dtype=np.int64))
            cells[cid]["null_status"] = pio.null_status(k, n, 0.05, 0.01, 0.05)
    return cells, hold, alt, paths


def _t7_rows(monkeypatch, desc, inputs, tango=None):
    cells, hold, alt, paths = inputs
    with monkeypatch.context() as mp:
        _t7_forbid(mp)
        if tango is not None:
            mp.setattr(pio, "tango_interval", tango)
        rows = pio.descriptive_contrasts("full", 250, FAMILIES[0], cells, hold, alt,
                                         np.array(T7_BOOT, dtype=np.int64), hold_paths=paths, desc=desc)
    assert len(rows) == 7 and [row["in_null_plan"] for row in rows] == [True] * 4 + [False] * 3
    return rows


def _t7_readings(row, bounds, tol=0.0):
    readings, states = row["tango_intervals"], (row["candidate_null_status"], row["reference_null_status"])
    flat = (row["n_hold"], row["fpr_b"], row["fpr_c"], row["fpr_delta"])
    assert set(readings) == set(T7_TAILS) and "fpr_equivalent" not in row
    assert "CONFIRM" not in json.dumps(row, sort_keys=True, allow_nan=False)
    for name, tail in T7_TAILS.items():
        e = readings[name]
        assert set(e) == T7_ENTRY | ({"equivalent"} if name != "nominal_95" else set()), name
        assert (e["tail"], e["method"], e["coverage_claim"]) == (tail, "TANGO_SCORE_ASYMPTOTIC", "NONE_FINITE")
        assert type(e["level"]) is float and e["level"] == pytest.approx(1 - 2 * tail, rel=0, abs=1e-12)
        assert (e["n_hold"], e["b"], e["c"], e["delta"]) == flat, name
        assert all(type(e[key]) is int for key in ("n_hold", "b", "c")), name
        assert (e["candidate_null_status"], e["reference_null_status"]) == states, name
        assert (e["lo"], e["hi"]) == pytest.approx(tuple(bounds[name]), rel=tol, abs=tol), name
        if name != "nominal_95":
            assert e["equivalent"] is bool(-0.01 <= e["lo"] and e["hi"] <= 0.01), name
    nominal = readings["nominal_95"]
    assert (row["tail"], row["fpr_interval_label"], tuple(row["fpr_ci"])) == (
        0.025, "TANGO_SCORE_ASYMPTOTIC", (nominal["lo"], nominal["hi"]))
    return readings


@pytest.mark.parametrize("n", [300, 400])
@pytest.mark.parametrize("alias", [False, True], ids=["distinct", "alias"])
def test_t7_zero_discordance_rows_separate_the_three_tango_readings_and_their_margin_inclusions(
        monkeypatch, alias, n):
    desc = pio.design_descriptor(_cfg("full"), "full")
    z2 = {name: float(norm.isf(tail)) ** 2 for name, tail in T7_TAILS.items()}
    limits = {name: z2[name] / (n + z2[name]) for name in T7_TAILS}
    assert limits["nominal_tost_90"] < limits["nominal_95"] < limits["historical_parity"]
    assert tuple(limits[name] <= 0.01 for name in T7_TAILS) == T7_INSIDE[n]
    rows = _t7_rows(monkeypatch, desc, _t7_counted(desc, alias, n, dict.fromkeys(T7_COUNTS, (0, 0, 0))))
    for row in rows:
        assert (row["n_hold"], row["fpr_b"], row["fpr_c"], row["fpr_delta"]) == (n, 0, 0, 0.0)
        readings = _t7_readings(row, {name: (-h, h) for name, h in limits.items()}, 1e-12)
        inside = tuple(bool(-0.01 <= readings[name]["lo"] and readings[name]["hi"] <= 0.01) for name in T7_TAILS)
        assert inside == T7_INSIDE[n]
        assert (readings["nominal_tost_90"]["equivalent"], readings["historical_parity"]["equivalent"]) == inside[1:]
        assert (row["candidate_null_status"], row["reference_null_status"]) == ("NULL_VALIDATED",) * 2
        assert row.get("claimability") != T7_NOT_CLAIMABLE


@pytest.mark.parametrize("alias", [False, True], ids=["distinct", "alias"])
def test_t7_tango_readings_keep_actual_cp_statuses_and_label_null_failed_rows_not_claimable(monkeypatch, alias):
    desc = pio.design_descriptor(_cfg("full"), "full")
    for k, state in T7_CP.items():
        cp_lo, cp_hi = pio.cp_bounds(k, 400, 0.05)
        assert pio.null_status(k, 400, 0.05, 0.01, 0.05) == state
        assert state == ("NULL_VALIDATED" if cp_hi <= 0.06 else "NULL_FAILED" if cp_lo > 0.06 else "NULL_INCONCLUSIVE")
    runs = []
    for counts in (T7_COUNTS, {"COMMON": T7_COUNTS["S2_DEV"], "S2_DEV": T7_COUNTS["COMMON"]}):
        inputs = _t7_counted(desc, alias, 400, counts)
        rows = _t7_rows(monkeypatch, desc, inputs)
        for row, pair in zip(rows, T7_ORDER):
            ids = tuple(PLAN_CIDS["COMMON" if alias else g][label] for g, label in pair)
            ks = tuple(counts["COMMON" if alias else g][P_CONF.index(label)] for g, label in pair)
            b, c, states = max(ks[0] - ks[1], 0), max(ks[1] - ks[0], 0), tuple(T7_CP[k] for k in ks)
            assert (row["candidate_calibration_id"], row["reference_calibration_id"]) == ids
            assert (row["candidate_policy_id"], row["reference_policy_id"]) == tuple(
                inputs[0][cid]["policy_id"] for cid in ids)
            assert (row["candidate_null_status"], row["reference_null_status"]) == states
            assert (row["status"], row["fpr_status"], row["fpr_b"], row["fpr_c"], row["fpr_delta"]) == (
                "DESCRIPTIVE_NOMINAL", "DESCRIPTIVE_NOMINAL", b, c, (b - c) / 400)
            readings = _t7_readings(row, {name: pio.tango_interval(b, c, 400, t) for name, t in T7_TAILS.items()})
            lo, hi = ({name: readings[name][key] for name in T7_TAILS} for key in ("lo", "hi"))
            assert lo["historical_parity"] < lo["nominal_95"] < lo["nominal_tost_90"]
            assert hi["nominal_tost_90"] < hi["nominal_95"] < hi["historical_parity"]
            assert (row.get("claimability") == T7_NOT_CLAIMABLE) is ("NULL_FAILED" in states)
        seen = {s for row in rows for s in (row["candidate_null_status"], row["reference_null_status"])}
        kinds = {(row["in_null_plan"], row.get("claimability") == T7_NOT_CLAIMABLE) for row in rows}
        assert seen == set(T7_CP.values()) and kinds == {(True, True), (True, False), (False, True), (False, False)}
        held = [row.get("claimability") == T7_NOT_CLAIMABLE for row in rows
                if row["tango_intervals"]["nominal_tost_90"]["equivalent"]]
        assert any(held) is alias
        runs.append(rows)
    if not alias:
        for row, flip in zip(runs[0][4:], runs[1][4:]):
            assert (flip["fpr_b"], flip["fpr_c"], flip["fpr_delta"]) == (row["fpr_c"], row["fpr_b"], -row["fpr_delta"])
            assert (flip["candidate_null_status"], flip["reference_null_status"]) == (
                row["reference_null_status"], row["candidate_null_status"])
            for name in T7_TAILS:
                e, f = row["tango_intervals"][name], flip["tango_intervals"][name]
                assert (f["lo"], f["hi"]) == pytest.approx((-e["hi"], -e["lo"]), rel=1e-12, abs=1e-12), name
                assert (f["b"], f["c"], f.get("equivalent")) == (e["c"], e["b"], e.get("equivalent")), name


@pytest.mark.parametrize("side", [0, 1], ids=["lo", "hi"])
@pytest.mark.parametrize("reading", ["nominal_tost_90", "historical_parity"])
def test_t7_tango_margin_inclusion_is_closed_at_the_exact_margin_and_fails_one_ulp_beyond(
        monkeypatch, reading, side):
    desc = pio.design_descriptor(_cfg("full"), "full")
    edge, calls = (-0.01, 0.01), []
    beyond = tuple(math.nextafter(x, math.copysign(1.0, x)) if i == side else x for i, x in enumerate(edge))
    assert abs(beyond[side]) == math.nextafter(0.01, 1.0) and beyond[1 - side] == edge[1 - side]
    bounds = {name: beyond if name == reading else edge for name in T7_TAILS}
    by_tail = {T7_TAILS[name]: bounds[name] for name in T7_TAILS}

    def tango(b, c, n, tail):
        calls.append((n, tail))
        return by_tail[tail]

    rows = _t7_rows(monkeypatch, desc, _t7_inputs(desc, False, FAMILIES[0]), tango)
    assert {n for n, _ in calls} == {6} and {tail for _, tail in calls} == set(T7_TAILS.values())
    for row in rows:
        readings = _t7_readings(row, bounds)
        assert {name: readings[name].get("equivalent") for name in T7_TAILS} == {
            "nominal_95": None, "nominal_tost_90": reading != "nominal_tost_90",
            "historical_parity": reading != "historical_parity"}


def test_t7_legacy_contrasts_keep_flat_nominal_tango_fields_without_readings_or_claimability():
    desc = pio.design_descriptor(_cfg("full"), "full")
    cells, hold, alt, _ = _t7_counted(desc, False, 400, T7_COUNTS)
    legacy = pio.descriptive_contrasts("full", 250, FAMILIES[0], cells, hold, alt,
                                       np.array(T7_BOOT, dtype=np.int64))
    assert any("NULL_FAILED" in (row["candidate_null_status"], row["reference_null_status"]) for row in legacy)
    for row in legacy:
        assert not {"tango_intervals", "claimability"} & set(row)
        assert (row["tail"], row["fpr_interval_label"], tuple(row["fpr_ci"])) == (
            0.025, "TANGO_SCORE_ASYMPTOTIC", pio.tango_interval(row["fpr_b"], row["fpr_c"], 400, 0.025))


T7_STAGED_FORBIDDEN = ("confirmatory_inference", "confirmatory_from_staging", "plan_holdout", "hold_phase",
                       "alt_phase", "partition", "phase_record", "_write_atomic", "export_payloads", "finalize")


def _t7_staged(tmp_path, monkeypatch, factor):
    planned = {key for key in pio.seed_plan(_qual("smoke", HOLD_BLOCK), "smoke")["keys"] if key[0] == "boot"}
    a = _alt_groups(tmp_path, monkeypatch, factor)
    desc, did, alias, staging = a["desc"], a["did"], factor == 1, a["clone"]("descriptive")
    record = a["run"](staging)
    _alt_sealed(a, staging, record)
    records = pio._lineage(staging, desc, did, "ALT")
    records["ALT"] = pio._load_phase(staging, desc, did, "ALT", dict(records))
    assert records["ALT"] == record and records["HOLD"] == a["hold"] and a["seen"] == []
    campaign, name = desc["campaign"], pdb.canon([ARM, 239, 0])
    cell = records["DEV"]["derived"]["setups"][name]["RESIDUAL"]
    thresholds, checks = records["CAL"]["derived"]["thresholds"], records["HOLD"]["derived"]["null_checks"]
    assert (cell["setup_id"], cell["s2_status"], desc["seed"]) == (a["sid"], T7_STATUS[alias], QUAL["smoke"][1])
    assert (desc["science"]["parameters"]["H"], desc["science"]["bootstrap"]["B"], desc["sizes"]["ALT"]) == (
        250, 10000, ALT_N)
    ids, pids = {}, {}
    for g in ("COMMON",) if alias else ("COMMON", "S2_DEV"):
        for label in P_CONF:
            pid = pids[g, label] = cell["policies"][T7_VARIANT[g]][label]["policy_id"]
            [ids[g, label]] = [c for c, t in thresholds.items()
                               if (t["setup_id"], t["policy_id"], t.get("family")) == (a["sid"], pid, None)]
    assert len(ids) == len(set(ids.values())) == (3 if alias else 6)
    assert sorted(ids.values()) == sorted(a["cids"]) == sorted(thresholds) == sorted(checks)
    assert all(type(t["h"]) is float and math.isfinite(t["h"]) for t in thresholds.values())
    assert all(check["n"] == HOLD_N for check in checks.values())
    shas, blocks = {pdb.canon(row["key"]): row["sha256"] for row in a["hold"]["partitions"]}, []
    for start, stop in HOLD_SPANS:
        key = [*HOLD_COHORT, start]
        sha, n_rows, arrays = a["verify"](staging, did, a["hold"]["upstream"], key)
        assert (sha, n_rows) == (shas[pdb.canon(key)], stop - start)
        blocks.append(arrays)
    assert np.array_equal(np.concatenate([arrays["path_index"] for arrays in blocks]), np.arange(HOLD_N))
    hold = {cid: np.concatenate([arrays["first_" + cid] for arrays in blocks]) for cid in ids.values()}
    assert all(v.dtype.kind == "i" and v.shape == (HOLD_N,) for v in hold.values())
    alt = {}
    for f, key, row in zip(FAMILIES, a["keys"], record["partitions"]):
        sha, n_rows, arrays = a["verify"](staging, did, a["upstream"], key)
        assert (sha, n_rows) == (row["sha256"], ALT_N) and np.array_equal(arrays["path_index"], np.arange(ALT_N))
        alt[f] = {cid: arrays["first_" + cid] for cid in ids.values()}
    boot_keys = {f: ("boot", campaign, ARM, 239, 0, "RESIDUAL", f) for f in FAMILIES}
    b, i = np.arange(10000)[:, None], np.arange(ALT_N)[None, :]
    boots = {f: ((b * (2 * k + 3) + i * i * (b % 5 + 1) + k) % ALT_N).astype(np.int64)
             for k, f in enumerate(FAMILIES)}
    assert planned == set(boot_keys.values()) and len({pdb.array_sha256(m) for m in boots.values()}) == len(FAMILIES)
    return {"a": a, "desc": desc, "did": did, "sid": a["sid"], "alias": alias, "staging": staging, "records": records,
            "ids": ids, "pids": pids, "thresholds": thresholds, "checks": checks, "hold": hold, "alt": alt,
            "boots": boots, "boot_keys": boot_keys, "planned": planned, "seed": desc["seed"],
            "alt_digest": record["phase_digest"], "hold_digest": a["hold"]["phase_digest"],
            "prefix": ["path", campaign, ARM, 239, 0, "HOLD_NULL"], "tree": _tree(staging),
            "canon": pdb.canon([records, desc])}


def _t7_staged_trap(name, hits):
    def trap(*args, **kwargs):
        hits.append(name)
        raise AssertionError(f"the staged descriptive join reached {name}")
    return trap


def _t7_staged_boot(s, cached, calls):
    def boot(seed, key, B, n_alt):
        key = tuple(key)
        calls.append(key)
        f = key[-1] if key and key[-1] in s["boots"] else None
        exact = [type(v) for v in key] == [str, str, str, int, int, str, str] and key in s["planned"]
        if not (exact and f not in cached and key == s["boot_keys"].get(f) and calls.count(key) == 1
                and (type(seed), seed, type(B), B, type(n_alt), n_alt) == (int, s["seed"], int, 10000, int, ALT_N)):
            raise AssertionError(f"a surplus or foreign bootstrap request {seed!r}, {key!r}, {B!r}, {n_alt!r}")
        return s["boots"][f].copy()
    return boot


def _t7_alt_order(target, order):
    def wrap(read):
        def ordered(path, ident, up, key):
            sha, n_rows, arrays = read(path, ident, up, key)
            if list(key) != target:
                return sha, n_rows, arrays
            return sha, n_rows, {**arrays, "path_index": arrays["path_index"][order]}
        return ordered
    return wrap


def _t7_staged_rows(monkeypatch, s, cached=(), read=None):
    a, calls, hits, rows, failure = s["a"], [], [], [], None
    cache = {s["boot_keys"][f]: s["boots"][f].copy() for f in cached}
    a["clear"]()
    with monkeypatch.context() as mp:
        for name in T7_STAGED_FORBIDDEN:
            mp.setattr(pio, name, _t7_staged_trap(name, hits))
        mp.setattr(np.random, "default_rng", _t7_staged_trap("default_rng", hits))
        mp.setattr(pio, "_bootstrap_indices", _t7_staged_boot(s, set(cached), calls))
        if read is not None:
            mp.setattr(pio, "_verify_partition", read(pio._verify_partition))
        try:
            for row in pio._staged_descriptive_rows(s["staging"], s["did"], s["records"], s["desc"], cache,
                                                    lambda: None):
                rows.append(row)
        except pdb.PartitionMismatch as exc:
            failure = exc
    log = a["log"]
    assert _tree(s["staging"]) == s["tree"] and pdb.canon([s["records"], s["desc"]]) == s["canon"] and hits == []
    assert log["guard"] == log["meta"] == log["score"] == log["scan"] == log["forbidden"] == a["seen"] == []
    return rows, calls, failure


def _t7_staged_check(s, rows):
    alias, ids, thresholds, checks, n = s["alias"], s["ids"], s["thresholds"], s["checks"], len(T7_ORDER)
    assert len(rows) == len(FAMILIES) * n == 28
    assert [row["family"] for row in rows] == [f for f in FAMILIES for _ in T7_ORDER]
    assert "CONFIRM" not in json.dumps(rows, sort_keys=True, allow_nan=False)
    for k, row in enumerate(rows):
        f, pair = FAMILIES[k // n], T7_ORDER[k % n]
        eff = [("COMMON" if alias else g, label) for g, label in pair]
        cand, ref, inf = ids[eff[0]], ids[eff[1]], json.loads(row["inference_json"])
        assert (row["design_id"], row["setup_id"], row["application"], row["status"]) == (
            s["did"], s["sid"], "RESIDUAL", "DESCRIPTIVE_NOMINAL")
        assert (row["record_kind"], row["hypothesis"], row["alt_phase_digest"]) == (
            "DESCRIPTIVE_CONTRAST", "", s["alt_digest"])
        assert row["bootstrap_key"] == json.dumps(list(s["boot_keys"][f]), sort_keys=True, separators=(",", ":"))
        assert (inf["family"], inf["status"], inf["fpr_status"], inf["hold_phase_digest"]) == (
            f, "DESCRIPTIVE_NOMINAL", "DESCRIPTIVE_NOMINAL", s["hold_digest"])
        assert (inf["candidate_prior"], inf["candidate_policy_label"], inf["reference_prior"],
                inf["reference_policy_label"]) == (*pair[0], *pair[1])
        for side, cid, e in (("candidate", cand, eff[0]), ("reference", ref, eff[1])):
            assert (inf[side + "_calibration_id"], inf[side + "_policy_id"], inf[side + "_variant"]) == (
                cid, s["pids"][e], T7_VARIANT[e[0]]) and thresholds[cid]["policy_id"] == s["pids"][e]
            assert type(inf[side + "_h"]) is float and inf[side + "_h"] == thresholds[cid]["h"]
            assert inf[side + "_calibration_family"] is None and inf[side + "_null_status"] == checks[cid]["status"]
        assert inf["prior_status"] == T7_STATUS[alias] and inf["in_null_plan"] is (pair[0][0] == pair[1][0])
        assert (inf["n_hold"], inf["candidate_n_hold"], inf["reference_n_hold"], inf["n_alt"], inf["B"]) == (
            HOLD_N, HOLD_N, HOLD_N, ALT_N, 10000)
        assert inf["hold_pairing"] == {"path_key_prefix": s["prefix"], "start": 0, "stop": HOLD_N}
        assert (inf["deff"], inf["coverage_claim"]) == (1, "NONE_FINITE")
        witness = _t7_witness(250, s["hold"], s["alt"][f], s["boots"][f], cand, ref)
        _t7_match(inf, witness)
        _t7_readings(inf, {name: pio.tango_interval(witness["fpr_b"], witness["fpr_c"], HOLD_N, tail)
                           for name, tail in T7_TAILS.items()})
        states = (checks[cand]["status"], checks[ref]["status"])
        assert (inf.get("claimability") == T7_NOT_CLAIMABLE) is ("NULL_FAILED" in states)
        if k % n >= 4 and alias:
            zero = (inf["rmst_difference"], tuple(inf["rmst_ci"]), inf["fpr_delta"], inf["fpr_b"], inf["fpr_c"])
            assert cand == ref and zero == (0.0, (0.0, 0.0), 0.0, 0, 0)
        elif k % n >= 4:
            assert cand != ref and witness["rmst_difference"] != 0.0 and witness["fpr_b"] + witness["fpr_c"] > 0


@pytest.mark.parametrize("factor", [16, 1], ids=["distinct", "alias"])
def test_t7_staged_descriptive_rows_join_verified_hold_and_alt_into_28_logical_rows_on_one_bootstrap_per_family(
        tmp_path, monkeypatch, factor):
    s = _t7_staged(tmp_path, monkeypatch, factor)
    rows, calls, failure = _t7_staged_rows(monkeypatch, s, cached=FAMILIES[1:2])
    assert failure is None and calls == [s["boot_keys"][f] for f in FAMILIES if f != FAMILIES[1]]
    assert {pdb.canon(key) for key in s["a"]["log"]["reads"]} == {pdb.canon(key) for key in s["a"]["keys"]}
    _t7_staged_check(s, rows)


@pytest.mark.parametrize("factor", [16, 1], ids=["distinct", "alias"])
def test_t7_staged_descriptive_rows_refuse_a_valid_hash_permuted_alt_path_index_before_its_bootstrap_or_rows(
        tmp_path, monkeypatch, factor):
    s = _t7_staged(tmp_path, monkeypatch, factor)
    target, log, keys = s["a"]["keys"][2], s["a"]["log"], s["boot_keys"]
    control, calls, failure = _t7_staged_rows(monkeypatch, s, read=_t7_alt_order(target, np.arange(ALT_N)))
    assert failure is None and target in log["reads"] and calls == [keys[f] for f in FAMILIES]
    _t7_staged_check(s, control)
    swap = np.array([1, 0, *range(2, ALT_N)], dtype=np.int64)
    assert sorted(swap.tolist()) == list(range(ALT_N)) and not np.array_equal(swap, np.arange(ALT_N))
    rows, calls, failure = _t7_staged_rows(monkeypatch, s, read=_t7_alt_order(target, swap))
    assert isinstance(failure, pdb.PartitionMismatch) and target in log["reads"]
    assert rows == control[:len(rows)] and {row["family"] for row in rows} <= set(FAMILIES[:2])
    assert keys[FAMILIES[2]] not in calls and set(calls) <= {keys[f] for f in FAMILIES[:2]}


T7P_N, T7P_SID, T7P_MULT = 200, "5" * 16, (3, 7, 9, 11)
T7P_ALARMS = {"COMMON": (0, 12, 100), "S2_DEV": (12, 100, 0)}
T7P_HEAD = ("DESIGN_CONTROL_INCONCLUSIVE", math.nextafter(0.8, 0.0))
T7P_FORBIDDEN = (*T7_STAGED_FORBIDDEN, "_staged_hold_cells", "_alt_confirmatory", "_score_requests",
                 "nonoracle_scan", "oracle_scan", "direction_information")
T7P_FAULTS = ("missing_family", "empty_inventory", "empty_cells", "truncated_cells", "permuted_paths")


def _t7p_hold_first(j, k, index):
    index = np.asarray(index, dtype=np.int64)
    return np.where((37 * index + 11 * j) % T7P_N < k, 1 + (13 * index + j) % 250, -1).astype(np.int64)


def _t7p_alt_first(j, f, index):
    index = np.asarray(index, dtype=np.int64)
    return np.where((index + 3 * f) % 10 == j, -1, 1 + (37 * index + 11 * f) % T7P_N + 10 * j).astype(np.int64)


def _t7p_record(did, phase, prior, rows, derived):
    upstream, derived = {p: r["phase_digest"] for p, r in prior.items()}, json.loads(pdb.canon(derived))
    return {"design_id": did, "phase": phase, "upstream": upstream, "partitions": rows, "derived": derived,
            "phase_digest": pio._phase_digest(did, phase, upstream, rows, derived)}


def _t7p_staged(tmp_path, monkeypatch, factor):
    desc, alias, H = pio.design_descriptor(_cfg("pilot"), "pilot"), factor == 1, 250
    did, name, campaign, science = pio.design_id(desc), pdb.canon([ARM, 239, 0]), desc["campaign"], desc["science"]
    plan, alt_keys = pio.partition_plan(desc), [[*ALT_BASE, f] for f in FAMILIES]
    assert "allocation" not in desc and desc["null_plan"] is None and pio._plan_applies(desc) is False
    assert (science["parameters"]["H"], science["parameters"]["K"], science["bootstrap"]["B"]) == (H, 20, 10000)
    assert (desc["sizes"]["HOLD_NULL"], desc["sizes"]["ALT"], science["inference"]) == (T7P_N, T7P_N, "PILOT_ONLY")
    assert (plan["NULL_PLAN"], plan["HOLD"], plan["ALT"]) == ([], [HOLD_COHORT], alt_keys)
    groups = ("COMMON",) if alias else ("COMMON", "S2_DEV")
    effective = [(g, label) for g in groups for label in P_CONF]
    ids = {e: PLAN_CIDS[e[0]][e[1]] for e in effective}
    pids = {e: T7_PIDS[e[0]][P_CONF.index(e[1])] for e in effective}
    slot = {ids[e]: j for j, e in enumerate(effective)}
    counts = {ids[e]: T7P_ALARMS[e[0]][P_CONF.index(e[1])] for e in effective}
    rules = {g: {label: {"policy_id": T7_PIDS[g][i], "s2": PRIOR * (factor if g == "S2_DEV" else 1)}
                 for i, label in enumerate(P_CONF)} for g in ("COMMON", "S2_DEV")}
    policies = {"PRIMARY": rules["COMMON"], "GAMMA_M": {}, "S2_DEV": rules["COMMON" if alias else "S2_DEV"]}
    dev = {"setup_id": T7P_SID, "s2_status": T7_STATUS[alias], "s2_common": PRIOR, "multiplier": factor,
           "policies": policies}
    thresholds = {ids[e]: {"setup_id": T7P_SID, "policy_id": pids[e], "h": T7_H[e[0]][P_CONF.index(e[1])]}
                  for e in effective}
    setup_meta = {"setup_id": T7P_SID, "head": _head_meta(*T7P_HEAD)}
    derived = {"SETUP": {"setups": {name: {"applications": {"RESIDUAL": setup_meta}}}},
               "DEV": {"setups": {name: {"RESIDUAL": dev}}}, "CAL": {"thresholds": thresholds},
               "NULL_PLAN": {"status": "NOT_APPLICABLE"}}
    records = {}
    for phase in pio.PHASES[:4]:
        records[phase] = _t7p_record(did, phase, records, [], derived[phase])
    assert pio._check_plan(desc, records["NULL_PLAN"]["derived"], plan["NULL_PLAN"]) is None
    assert pio._expected_rows(desc, "HOLD", list(HOLD_COHORT), records) == T7P_N
    staging, index = pio.open_staging(tmp_path / "log", desc, False), np.arange(T7P_N, dtype=np.int64)
    hold = {cid: _t7p_hold_first(j, counts[cid], index) for cid, j in slot.items()}
    alt = {f: {cid: _t7p_alt_first(j, k, index) for cid, j in slot.items()} for k, f in enumerate(FAMILIES)}
    payloads = {pdb.canon(HOLD_COHORT): {**{"first_" + cid: v for cid, v in hold.items()},
                                         **{"mask_" + cid: _hold_mask(j, index) for cid, j in slot.items()}}}
    for k, (f, key) in enumerate(zip(FAMILIES, alt_keys)):
        payloads[pdb.canon(key)] = {"path_index": index.copy(), "I_joint": _alt_joint(k, index),
                                    **{"first_" + cid: v for cid, v in alt[f].items()},
                                    **{"mask_" + cid: _alt_mask(j, k, index) for cid, j in slot.items()}}

    def lineage(path, design, ident, phase):
        if (path, ident) != (staging, did) or pdb.canon(design) != pdb.canon(desc):
            raise AssertionError("the T7 Pilot fixture staged a partition outside its design")
        return {p: records[p] for p in pio.PHASES[:pio.PHASES.index(phase)]}

    def put(phase, keys):
        up = {p: r["phase_digest"] for p, r in records.items()}
        for key in keys:
            arrays = payloads[pdb.canon(key)]
            pio.partition(staging, phase, dict(up), list(key), lambda arrays=arrays: dict(arrays))
        return pio._partition_rows(staging, did, up, [list(key) for key in keys])

    hk, cids = pdb.canon(HOLD_COHORT), list(slot)
    cells = {hk: [(cid, T7P_SID, thresholds[cid]["policy_id"], None, None, thresholds[cid]["h"]) for cid in cids]}
    trials = {pdb.canon(key): {"setup_id": T7P_SID, "family": f, "calibration_ids": list(cids),
                               "oracle_basis": pio.PROJECTION_ARMS[ARM]} for f, key in zip(FAMILIES, alt_keys)}
    with monkeypatch.context() as mp:
        mp.setattr(pio, "_lineage", lineage)
        held = put("HOLD", [HOLD_COHORT])
        derived_hold = pio._hold_checks(desc, cells, {hk: {cid: int((v > 0).sum()) for cid, v in hold.items()}},
                                        {hk: T7P_N})
        records["HOLD"] = _t7p_record(did, "HOLD", records, held, derived_hold)
        records["ALT"] = _t7p_record(did, "ALT", records, put("ALT", alt_keys), {"trials": trials})
    checks, listed = records["HOLD"]["derived"]["null_checks"], [(cid,) for cid in cids]
    sha, n_rows, arrays = pio._verify_partition(staging, did, records["HOLD"]["upstream"], list(HOLD_COHORT))
    assert (sha, n_rows) == (held[0]["sha256"], T7P_N) and pio._hold_valid(listed, arrays, T7P_N, H, 20)
    assert set(arrays) == {prefix + cid for cid in cids for prefix in ("first_", "mask_")}
    assert {cid: (check["n"], check["k"]) for cid, check in checks.items()} == {
        cid: (T7P_N, k) for cid, k in counts.items()}
    assert {check["status"] for check in checks.values()} == {"NULL_VALIDATED", "NULL_INCONCLUSIVE", "NULL_FAILED"}
    for row, key in zip(records["ALT"]["partitions"], alt_keys):
        sha, n_rows, arrays = pio._verify_partition(staging, did, records["ALT"]["upstream"], key)
        assert (row["key"], row["sha256"], row["n_rows"], n_rows) == (key, sha, T7P_N, T7P_N)
        assert pio._alt_valid(listed, arrays, T7P_N, H, 20, 0) and np.array_equal(arrays["path_index"], index)
    boot_keys = {f: ("boot", campaign, ARM, 239, 0, "RESIDUAL", f) for f in FAMILIES}
    planned = {key for key in pio.seed_plan(_cfg("pilot"), "pilot")["keys"] if key[0] == "boot"}
    cols = {f: (np.arange(10000, dtype=np.int64) * T7P_MULT[k] + k) % T7P_N for k, f in enumerate(FAMILIES)}
    boots = {f: np.broadcast_to(col[:, None], (10000, T7P_N)) for f, col in cols.items()}
    assert planned == set(boot_keys.values()) and len({col[:4].tobytes() for col in cols.values()}) == len(FAMILIES)
    return {"desc": desc, "did": did, "staging": staging, "records": records, "alias": alias, "ids": ids,
            "pids": pids, "thresholds": thresholds, "checks": checks, "hold": hold, "alt": alt, "cols": cols,
            "boots": boots, "boot_keys": boot_keys, "planned": planned, "seed": int(desc["seed"]),
            "alt_keys": alt_keys, "alt_digest": records["ALT"]["phase_digest"],
            "hold_digest": records["HOLD"]["phase_digest"], "prefix": ["path", campaign, ARM, 239, 0, "HOLD_NULL"],
            "tree": _tree(staging)}


def _t7p_boot(s, cached, calls):
    def boot(seed, key, B, n_alt):
        key = tuple(key)
        calls.append(key)
        f = key[-1] if key and key[-1] in s["boots"] else None
        exact = [type(v) for v in key] == [str, str, str, int, int, str, str] and key in s["planned"]
        if not (exact and f not in cached and key == s["boot_keys"].get(f) and calls.count(key) == 1
                and (type(seed), seed, type(B), B, type(n_alt), n_alt) == (int, s["seed"], int, 10000, int, T7P_N)):
            raise AssertionError(f"a surplus or foreign Pilot bootstrap request {seed!r}, {key!r}, {B!r}, {n_alt!r}")
        return s["boots"][f]
    return boot


def _t7p_rows(monkeypatch, s, records=None, cached=(), read=None):
    records, real = s["records"] if records is None else records, pio._verify_partition
    inner, frozen = real if read is None else read(real), pdb.canon([records, s["desc"]])
    calls, hits, reads, rows, failure = [], [], [], [], None
    cache = {s["boot_keys"][f]: s["boots"][f] for f in cached}

    def spy(path, ident, up, key):
        reads.append(list(key))
        return inner(path, ident, up, key)

    with monkeypatch.context() as mp:
        for name in T7P_FORBIDDEN:
            mp.setattr(pio, name, _t7_staged_trap(name, hits))
        mp.setattr(np.random, "default_rng", _t7_staged_trap("default_rng", hits))
        mp.setattr(pio, "_bootstrap_indices", _t7p_boot(s, set(cached), calls))
        mp.setattr(pio, "_verify_partition", spy)
        try:
            for row in pio._staged_descriptive_rows(s["staging"], s["did"], records, s["desc"], cache, lambda: None):
                rows.append(row)
        except pdb.PartitionMismatch as exc:
            failure = exc
    assert _tree(s["staging"]) == s["tree"] and pdb.canon([records, s["desc"]]) == frozen and hits == []
    return rows, calls, reads, failure


def _t7p_witness(s, f, cand, ref):
    alt, zero = s["alt"][f], np.zeros((1, T7P_N), dtype=np.int64)
    T = {c: [250 if v == -1 else v for v in alt[c].tolist()] for c in (cand, ref)}
    reps = [T[cand][j] - T[ref][j] for j in s["cols"][f].tolist()]
    return {**_t7_witness(250, s["hold"], alt, zero, cand, ref),
            "rmst_ci": (_t7_quantile(reps, 0.025), _t7_quantile(reps, 0.975))}


def _t7p_check(s, rows):
    alias, ids, thresholds, checks, n = s["alias"], s["ids"], s["thresholds"], s["checks"], len(T7_ORDER)
    assert len(rows) == len(FAMILIES) * n == 28
    assert [row["family"] for row in rows] == [f for f in FAMILIES for _ in T7_ORDER]
    assert "CONFIRM" not in json.dumps(rows, sort_keys=True, allow_nan=False)
    claims = set()
    for k, row in enumerate(rows):
        f, pair = FAMILIES[k // n], T7_ORDER[k % n]
        eff = [("COMMON" if alias else g, label) for g, label in pair]
        cand, ref, inf = ids[eff[0]], ids[eff[1]], json.loads(row["inference_json"])
        assert (row["design_id"], row["setup_id"], row["application"], row["status"]) == (
            s["did"], T7P_SID, "RESIDUAL", "PILOT_ONLY")
        assert (row["record_kind"], row["hypothesis"], row["alt_phase_digest"]) == (
            "DESCRIPTIVE_CONTRAST", "", s["alt_digest"])
        assert row["bootstrap_key"] == json.dumps(list(s["boot_keys"][f]), sort_keys=True, separators=(",", ":"))
        assert (inf["family"], inf["status"], inf["hold_phase_digest"]) == (f, "PILOT_ONLY", s["hold_digest"])
        assert (inf["candidate_prior"], inf["candidate_policy_label"], inf["reference_prior"],
                inf["reference_policy_label"]) == (*pair[0], *pair[1])
        for side, cid, e in (("candidate", cand, eff[0]), ("reference", ref, eff[1])):
            assert (inf[side + "_calibration_id"], inf[side + "_policy_id"], inf[side + "_variant"]) == (
                cid, s["pids"][e], T7_VARIANT[e[0]]) and thresholds[cid]["policy_id"] == s["pids"][e]
            assert type(inf[side + "_h"]) is float and inf[side + "_h"] == thresholds[cid]["h"]
            assert inf[side + "_calibration_family"] is None and inf[side + "_null_status"] == checks[cid]["status"]
        assert inf["prior_status"] == T7_STATUS[alias] and inf["in_null_plan"] is False
        sizes = tuple(inf[key] for key in ("n_hold", "candidate_n_hold", "reference_n_hold", "n_alt", "B"))
        assert sizes == (T7P_N,) * 4 + (10000,) and all(type(v) is int for v in sizes)
        pairing = inf["hold_pairing"]
        assert pairing == {"path_key_prefix": s["prefix"], "start": 0, "stop": T7P_N}
        assert [type(v) for v in (*pairing["path_key_prefix"], pairing["start"], pairing["stop"])] == [
            str, str, str, int, int, str, int, int]
        assert (inf["deff"], inf["coverage_claim"]) == (1, "NONE_FINITE")
        witness = _t7p_witness(s, f, cand, ref)
        _t7_match(inf, witness)
        _t7_readings(inf, {name: pio.tango_interval(witness["fpr_b"], witness["fpr_c"], T7P_N, tail)
                           for name, tail in T7_TAILS.items()})
        held = inf.get("claimability") == T7_NOT_CLAIMABLE
        assert held is ("NULL_FAILED" in (checks[cand]["status"], checks[ref]["status"]))
        claims.add(held)
        if k % n >= 4 and alias:
            zero = (inf["rmst_difference"], tuple(inf["rmst_ci"]), inf["fpr_delta"], inf["fpr_b"], inf["fpr_c"])
            assert cand == ref and zero == (0.0, (0.0, 0.0), 0.0, 0, 0)
        elif k % n >= 4:
            assert cand != ref and witness["rmst_difference"] != 0.0 and witness["fpr_b"] + witness["fpr_c"] > 0
    assert claims == {False, True}


@pytest.mark.parametrize("factor", [16, 1], ids=["distinct", "alias"])
def test_t7_pilot_staged_descriptive_rows_pair_the_ordinary_hold_with_indexed_alt_into_28_pilot_only_rows(
        tmp_path, monkeypatch, factor):
    s = _t7p_staged(tmp_path, monkeypatch, factor)
    null = s["records"]["NULL_PLAN"]
    assert (null["partitions"], null["derived"]) == ([], {"status": "NOT_APPLICABLE"})
    rows, calls, reads, failure = _t7p_rows(monkeypatch, s, cached=FAMILIES[1:2])
    assert failure is None and calls == [s["boot_keys"][f] for f in FAMILIES if f != FAMILIES[1]]
    assert {pdb.canon(key) for key in reads} == {pdb.canon(key) for key in [HOLD_COHORT, *s["alt_keys"]]}
    _t7p_check(s, rows)


@pytest.mark.parametrize("fault", T7P_FAULTS)
def test_t7_pilot_staged_descriptive_rows_refuse_a_broken_alt_inventory_or_path_order_before_its_bootstrap(
        tmp_path, monkeypatch, fault):
    s = _t7p_staged(tmp_path, monkeypatch, 16)
    keys, target, read = s["boot_keys"], s["alt_keys"][2], None
    alt = json.loads(pdb.canon(s["records"]["ALT"]))
    parts, trials = alt["partitions"], alt["derived"]["trials"]
    if fault == "missing_family":
        parts.pop()
        trials.pop(pdb.canon(s["alt_keys"][3]))
    elif fault == "empty_inventory":
        parts.clear()
        trials.clear()
    elif fault == "empty_cells":
        trials[pdb.canon(target)]["calibration_ids"] = []
    elif fault == "truncated_cells":
        trials[pdb.canon(target)]["calibration_ids"].pop()
    else:
        swap = np.array([1, 0, *range(2, T7P_N)], dtype=np.int64)
        read = _t7_alt_order(target, swap)
    prior = {p: s["records"][p] for p in pio.PHASES[:-1]}
    records = {**prior, "ALT": _t7p_record(s["did"], "ALT", prior, parts, alt["derived"])}
    assert (records["ALT"] == s["records"]["ALT"]) is (read is not None)
    rows, calls, reads, failure = _t7p_rows(monkeypatch, s, records, read=read)
    assert isinstance(failure, pdb.PartitionMismatch)
    if read is None:
        assert rows == calls == []
    else:
        assert target in reads and keys[FAMILIES[2]] not in calls and set(calls) <= {keys[f] for f in FAMILIES[:2]}
        assert {row["family"] for row in rows} <= set(FAMILIES[:2])


R8_REFUSAL = r"(?is)T7.*descriptive|descriptive.*T7"
R8_SID = "7" * 16
R8_INPUTS = ("hold_first", "alt_first", "null_states", "boot_indices", "geometry")
R8_STATS = ("_tail", "tango_interval", "head_control", "plan_holdout", "_bootstrap_indices")
R8_STAGING = ("_staged_design", "open_staging", "authorize", "_validated_plan", "_planned_progress",
              "_verify_partition", "_staged_hold_cells", "hold_phase", "alt_phase", "charge_cpu", "require_budget",
              "_bootstrap_indices", "confirmatory_inference", "partition", "phase_record", "_write_atomic")
R8_WRITERS = ("export_alt_selections", "export_trial_summaries", "export_calibration", "export_aggregates")
R8_ROW_FAULTS = {"confirmatory_kind": {"record_kind": "CONFIRMATORY"}, "hypothesis": {"hypothesis": "H1"},
                 "confirmed_attained": {"status": "CONFIRMED_AT_ATTAINED_COMPARABLE_FPR"},
                 "confirmed_nominal": {"status": "CONFIRMED_AT_COMMON_NOMINAL_ALPHA_ONLY"}}
R8_MAIN_FORBIDDEN = ("confirmatory_from_staging", "confirmatory_inference", "_alt_confirmatory",
                     "_bootstrap_indices", "_planned_progress", "_claimed_design")


class _R8Phi(dict):
    def __getitem__(self, key):
        if key == "phi":
            raise AssertionError("a T7 confirmation read the legacy phi block")
        return super().__getitem__(key)

    def get(self, key, default=None):
        return self[key] if key in self else default


class _R8Input:
    def __init__(self, name, hits):
        self.name, self.hits = name, hits

    def __getitem__(self, key):
        self.hits.append(self.name)
        raise AssertionError(f"a T7 confirmation read its {self.name} input")


def _r8_trap(name, hits):
    def trap(*args, **kwargs):
        hits.append(name)
        raise AssertionError(f"the T7 confirmatory boundary reached {name}")
    return trap


def _r8_desc(mode, phi):
    desc = pio.design_descriptor(_cfg(mode), mode)
    assert desc["schema_version"] == SCHEMA and "phi" not in desc and "phi" not in desc["science"]
    legacy = {"setup": list(desc["scope"]["setups"][0]), "application": "RESIDUAL", "window": 128, "cost": "MIX",
              "m": 3, "delta_NI": 0.1, "claims": dict(pio.ALT_CLAIMS)}
    science = {**desc["science"], "phi": legacy}
    return {"absent": desc, "legacy": {**desc, "science": science},
            "trap": {**desc, "science": _R8Phi(science)}}[phi]


def _r8_records(did):
    return {p: {"design_id": did, "phase": p, "phase_digest": hashlib.sha256(f"r8-{p}".encode()).hexdigest(),
                "derived": {"status": "PLAN_ADEQUATE", "n_hold": 2000} if p == "NULL_PLAN" else {}}
            for p in pio.PHASES}


def _r8_row(desc, did, family, alt, hold, record_kind="DESCRIPTIVE_CONTRAST", hypothesis="",
            status="DESCRIPTIVE_NOMINAL"):
    key = ["boot", desc["campaign"], *desc["scope"]["setups"][0], "RESIDUAL", family]
    inference = {"family": family, "status": status, "fpr_status": "DESCRIPTIVE_NOMINAL", "hold_phase_digest": hold,
                 "candidate_prior": "COMMON", "candidate_policy_label": P_CONF[0], "reference_prior": "COMMON",
                 "reference_policy_label": P_CONF[1], "rmst_difference": -1.5, "rmst_ci": [-2.0, -1.0],
                 "deff": 1, "coverage_claim": "NONE_FINITE"}
    return {"design_id": did, "setup_id": R8_SID, "application": "RESIDUAL", "status": status,
            "record_kind": record_kind, "hypothesis": hypothesis, "family": family, "alt_phase_digest": alt,
            "bootstrap_key": json.dumps(key, sort_keys=True, separators=(",", ":")),
            "inference_json": json.dumps(inference, sort_keys=True, separators=(",", ":"), allow_nan=False)}


def _r8_report(desc, did, alt, hold):
    setup, comparators = list(desc["scope"]["setups"][0]), {"H1": P_CONF[1], "H2": P_CONF[1], "H3": P_CONF[2]}
    claims = {k: {"family": f, "info_policy": P_CONF[0], "comparator_policy": comparators[k],
                  "status": "CONFIRMED_AT_ATTAINED_COMPARABLE_FPR", "hold_phase_digest": hold}
              for k, f in pio.ALT_CLAIMS.items()}
    keys = {f: ["boot", desc["campaign"], *setup, "RESIDUAL", f] for f in sorted(set(pio.ALT_CLAIMS.values()))}
    return {"design_id": did, "setup": setup, "setup_id": R8_SID, "alt_phase_digest": alt, "bootstrap_keys": keys,
            "claims": claims}


def _r8_export(tmp_path, monkeypatch):
    desc = pio.design_descriptor(_cfg("full"), "full")
    did, out, hits = pio.design_id(desc), tmp_path / "out", []
    staging, records = pio.open_staging(tmp_path / "log", desc, False), _r8_records(did)
    out.mkdir()
    assert pio._staged_design(staging)[0] == did and "allocation" in desc and pio._plan_applies(desc) is True

    def writer(name):
        def stop(*args, **kwargs):
            hits.append(name)
            raise _Stop
        return stop

    for name in R8_WRITERS:
        monkeypatch.setattr(pio, name, writer(name))
    monkeypatch.setattr(pio.pipelines, "save_fair_csv", writer("save_fair_csv"))
    return {"desc": desc, "did": did, "staging": staging, "out": out, "records": records, "hits": hits,
            "tree": _tree(staging), "alt": records["ALT"]["phase_digest"], "hold": records["HOLD"]["phase_digest"]}


@pytest.mark.parametrize("phi", ["absent", "legacy", "trap"])
@pytest.mark.parametrize("mode", ["full", "pilot"])
def test_t7_direct_pure_confirmation_is_refused_as_descriptive_before_phi_inputs_or_statistics(
        monkeypatch, mode, phi):
    desc, hits = _r8_desc(mode, phi), []
    inputs = [_R8Input(name, hits) for name in R8_INPUTS]
    with monkeypatch.context() as mp:
        for name in R8_STATS:
            mp.setattr(pio, name, _r8_trap(name, hits))
        with pytest.raises(ValueError, match=R8_REFUSAL):
            pio._alt_confirmatory(desc)
        with pytest.raises(ValueError, match=R8_REFUSAL):
            pio.confirmatory_inference(desc, *inputs, preconditions=True)
    assert hits == []


def test_t7_full_confirmatory_from_staging_is_refused_as_descriptive_before_staging_io_authority_or_bootstrap(
        tmp_path, monkeypatch):
    cfg = _cfg("full")
    desc = pio.design_descriptor(cfg, "full")
    did, hits, cache = pio.design_id(desc), [], {}
    assert desc["schema_version"] == SCHEMA and pio._plan_applies(desc) is True
    context = {"staging": tmp_path / "log" / "staging" / did[:16], "plan": {"fixture": "R8_PLAN"},
               "authority": {"stage": "full", "design_id": did, "go_reference": dict(GO_REF)}, "token": "r8",
               "cpu_start": 0.0, "started": 0.0, "bootstrap_cache": cache}
    with monkeypatch.context() as mp:
        for name in R8_STAGING:
            mp.setattr(pio, name, _r8_trap(name, hits))
        with pytest.raises(ValueError, match=R8_REFUSAL):
            pio.confirmatory_from_staging(cfg, "full", context)
    assert hits == [] and cache == {} and list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("with_rows", [False, True], ids=["report_only", "report_and_rows"])
def test_t7_export_payloads_refuses_an_identity_bound_h1_h3_report_before_any_writer(tmp_path, monkeypatch,
                                                                                      with_rows):
    e = _r8_export(tmp_path, monkeypatch)
    report = _r8_report(e["desc"], e["did"], e["alt"], e["hold"])
    rows = [_r8_row(e["desc"], e["did"], f, e["alt"], e["hold"]) for f in FAMILIES] if with_rows else []
    assert (sorted(report["claims"]), report["design_id"], report["alt_phase_digest"]) == (
        ["H1", "H2", "H3"], e["did"], e["alt"])
    assert {claim["hold_phase_digest"] for claim in report["claims"].values()} == {e["hold"]}
    with pytest.raises(ValueError):
        pio.export_payloads(e["out"], e["staging"], e["did"], e["records"], confirmation=report,
                            descriptive_rows=rows)
    assert e["hits"] == [] and _tree(e["out"]) == {} and _tree(e["staging"]) == e["tree"]


@pytest.mark.parametrize("fault", list(R8_ROW_FAULTS))
def test_t7_export_payloads_refuses_a_confirmatory_contrast_row_and_admits_the_descriptive_control_to_the_writers(
        tmp_path, monkeypatch, fault):
    e, change = _r8_export(tmp_path, monkeypatch), R8_ROW_FAULTS[fault]
    control = [_r8_row(e["desc"], e["did"], f, e["alt"], e["hold"]) for f in FAMILIES[:2]]
    bad = [control[0], _r8_row(e["desc"], e["did"], FAMILIES[1], e["alt"], e["hold"], **change)]
    assert {k for k in bad[1] if bad[1][k] != control[1][k]} == (
        {"status", "inference_json"} if "status" in change else set(change))
    assert all(row["inference_json"] == json.dumps(json.loads(row["inference_json"]), sort_keys=True,
                                                   separators=(",", ":"), allow_nan=False) for row in bad)
    with pytest.raises(ValueError):
        pio.export_payloads(e["out"], e["staging"], e["did"], e["records"], descriptive_rows=bad)
    assert e["hits"] == [] and _tree(e["out"]) == {}
    with pytest.raises(_Stop):
        pio.export_payloads(e["out"], e["staging"], e["did"], e["records"], confirmation=None,
                            descriptive_rows=control)
    assert e["hits"] == ["export_alt_selections"] and _tree(e["out"]) == {} and _tree(e["staging"]) == e["tree"]


def test_t7_main_full_build_with_an_applicable_null_plan_exports_blank_hypothesis_rows_without_confirmation(
        tmp_path, monkeypatch, capsys):
    cfg = _cfg("full")
    desc = pio.design_descriptor(cfg, "full")
    did, plan, hits, calls, exported, seen = pio.design_id(desc), {"fixture": "R8_PLAN"}, [], [], [], {}
    assert desc["schema_version"] == SCHEMA and pio._plan_applies(desc) is True and desc["null_plan"]["m"] == 3
    config, out, logs, staging, temp = (tmp_path / name for name in ("t7.yaml", "out", "logs", "staging", "temp"))
    config.write_text(yaml.safe_dump(cfg, sort_keys=False))
    authority, records = {"stage": "full", "design_id": did, "go_reference": dict(GO_REF)}, _r8_records(did)
    rows = [_r8_row(desc, did, f, records["ALT"]["phase_digest"], records["HOLD"]["phase_digest"]) for f in FAMILIES]

    def grant(stage, given, design, jobs):
        assert (stage, given, jobs) == ("full", cfg, 1) and pdb.canon(design) == pdb.canon(desc)
        return dict(authority)

    def stage(root, design, resume):
        assert (root, resume) == (logs, False) and pdb.canon(design) == pdb.canon(desc)
        staging.mkdir()
        return staging

    def start(path, given, planned, token):
        assert (path, given, planned) == (staging, authority, plan)
        return {"token": token, "cpu_start": 0.0, "started": 0.0}

    def finalize(path, output, given, planned, build):
        assert (path, output, given, planned) == (staging, out, authority, plan)
        temp.mkdir()
        seen["telemetry"] = build(temp, did, records)
        return {"status": "PUBLISHED", "design_id": did}

    def descriptive(path, ident, given, design, cache, checkpoint):
        assert (path, ident, given, cache) == (staging, did, records, {}) and pdb.canon(design) == pdb.canon(desc)
        calls.append("descriptive")
        return iter([dict(row) for row in rows])

    def export(temp_dir, path, ident, given, *, confirmation=None, descriptive_rows=()):
        exported.append((temp_dir, path, ident, given, confirmation, list(descriptive_rows)))

    stubs = {"authorize": grant, "partition_plan": lambda design: plan, "open_staging": stage,
             "start_invocation": start, "run_phases": lambda given, mode, context: calls.append(mode),
             "charge_cpu": lambda path, token, cpu: 1.5, "require_budget": lambda *args, **kwargs: None,
             "finalize_planned": finalize, "_staged_descriptive_rows": descriptive, "export_payloads": export}
    monkeypatch.setattr(pio.pdb, "check_env", lambda: [])
    for name, stub in stubs.items():
        monkeypatch.setattr(pio, name, stub)
    for name in R8_MAIN_FORBIDDEN:
        monkeypatch.setattr(pio, name, _r8_trap(name, hits))
    rc = pio.main(["--config", str(config), "--mode", "full", "--output-dir", str(out), "--log-dir", str(logs)])
    assert rc == 0, capsys.readouterr().err
    assert hits == [] and calls == ["full", "descriptive"] and len(exported) == 1
    temp_dir, path, ident, given, confirmation, sent = exported[0]
    assert (temp_dir, path, ident, given, confirmation) == (temp, staging, did, records, None)
    assert sent == rows and {(row["record_kind"], row["hypothesis"]) for row in sent} == {("DESCRIPTIVE_CONTRAST", "")}
    assert "CONFIRM" not in json.dumps(sent, sort_keys=True)
    assert (seen["telemetry"]["cpu_seconds_self_children_cumulative"], seen["telemetry"]["jobs"]) == (1.5, 1)
    assert not out.exists() and not logs.exists()


R8H_FORBIDDEN = ("confirmatory_inference", "confirmatory_from_staging", "_alt_confirmatory", "_bootstrap_indices",
                 "plan_holdout", "tango_interval")
R8H_INFO, R8H_PREFIX = (17, -1, 250, 40, 8), (201, 250, -1, 200, 3)
R8H_ROWS = {(4, 4, 4, 4, 4): 167, (0, 1, 2, 3, 4): 333, (3, 3, 3, 3, 3): 9333, (0, 3, 3, 3, 3): 167}
R8H_TAILS = {"nominal": Fraction(1, 20), "historical_parity": Fraction(1, 60)}
R8H_UPPER = {"nominal": (Fraction(-87647, 500), Fraction(200), Fraction(-15539, 100)),
             "historical_parity": (Fraction(-54177, 1000), Fraction(20007, 100), Fraction(-1058, 25))}
R8H_GEOMETRY = {"at_kappa": (0.8, None, True), "below_kappa": (math.nextafter(0.8, 0.0), None, False),
                "nonpositive_I_E": (0.8, 9, False)}
R8H_KEYS = {"rmst_info", "rmst_prefix", "d_ni", "n_alt", "B", "method", "bounds", "geometry_summary",
            "all_I_E_positive", "n_profiles"}
R8H_FAULTS = ("fifteen_profiles", "duplicate_profile", "short_f_pop", "info_beyond_H", "prefix_day_zero",
              "float_hits", "unaligned_prefix", "index_out_of_range", "negative_index", "short_bootstrap",
              "float_bootstrap")


def _r8h_boot():
    rows = [np.roll(np.array(row, dtype=np.int64), i) for row, count in R8H_ROWS.items() for i in range(count)]
    return np.stack(rows)[(np.arange(10000, dtype=np.int64) * 7919) % 10000]


def _r8h_upper(values, boot, tail, scale):
    sums = sorted(sum(values[j] for j in row) for row in boot.tolist())
    r = (len(sums) - 1) * (1 - tail)
    k = math.floor(r)
    return (sums[k] + (r - k) * (sums[min(k + 1, len(sums) - 1)] - sums[k])) / scale


def _r8h_summary(f_E, f_pop):
    return {name: {"min": None, "mean": None, "max": None} if None in values
            else {"min": min(values), "mean": math.fsum(values) / len(values), "max": max(values)}
            for name, values in (("f_E", f_E), ("f_pop", f_pop))}


def _r8h_geometry(low, zero, istar):
    I_E = [0.25 * (1 + i % 2) for i in range(16)]
    I_P4 = [(low if i == 5 else 0.875 + (i % 3) * 0.0625) * e for i, e in enumerate(I_E)]
    if zero is not None:
        I_E[zero] = 0.0
    f_E, f_pop = [p / e if e > 0 else None for p, e in zip(I_P4, I_E)], [p / istar for p in I_P4]
    return {"support": [2, 3, 4, 5], "signs": [list(s) for s in itertools.product((-1, 1), repeat=4)],
            "I_E": I_E, "I_P4": I_P4, "f_E": f_E, "f_pop": f_pop, "summary": _r8h_summary(f_E, f_pop),
            "all_I_E_positive": all(e > 0 for e in I_E)}


def _r8h_inputs():
    desc = pio.design_descriptor(_cfg("full"), "full")
    science = desc["science"]
    assert (desc["schema_version"], desc["mode"], science["parameters"]["H"], science["parameters"]["I_star"],
            science["bootstrap"]["B"], science["head"]["kappa_det"], science["head"]["kappa_geo"]) == (
        SCHEMA, "full", 250, 0.25, 10000, 0.8, 0.8)
    info, prefix = (np.array(v, dtype=np.int64) for v in (R8H_INFO, R8H_PREFIX))
    return desc, info, prefix, _r8h_boot()


def _r8h_forbid(mp, hits, *extra):
    for name in (*R8H_FORBIDDEN, *extra):
        mp.setattr(pio, name, _r8_trap(name, hits))
    for name in ("default_rng", "SeedSequence"):
        mp.setattr(np.random, name, _r8_trap(name, hits))


def _r8h_fault(fault, info, prefix, boot, geometry):
    if fault == "fifteen_profiles":
        for key in ("signs", "I_E", "I_P4", "f_E", "f_pop"):
            geometry[key] = geometry[key][:15]
        geometry["summary"] = _r8h_summary(geometry["f_E"], geometry["f_pop"])
    elif fault == "duplicate_profile":
        geometry["signs"][15] = list(geometry["signs"][14])
    elif fault == "short_f_pop":
        geometry["f_pop"] = geometry["f_pop"][:15]
    elif fault == "info_beyond_H":
        info[3] = 251
    elif fault == "prefix_day_zero":
        prefix[0] = 0
    elif fault == "float_hits":
        info = info.astype(np.float64)
    elif fault == "unaligned_prefix":
        prefix = np.append(prefix, np.int64(9))
    elif fault == "index_out_of_range":
        boot[17, 2] = 5
    elif fault == "negative_index":
        boot[42, 0] = -1
    elif fault == "short_bootstrap":
        boot = boot[:-1]
    else:
        boot = boot.astype(np.float64)
    return info, prefix, boot, geometry


@pytest.mark.parametrize("case", list(R8H_GEOMETRY))
def test_t7_head_diagnostics_pin_rmst_ni_and_both_tail_upper_bounds_with_signed_controls_on_setup_geometry(
        monkeypatch, case):
    desc, info, prefix, boot = _r8h_inputs()
    low, zero, aligned = R8H_GEOMETRY[case]
    geometry, positive, f_min = _r8h_geometry(low, zero, 0.25), zero is None, low if zero is None else None
    assert len(geometry["signs"]) == len({tuple(s) for s in geometry["signs"]}) == 16
    assert all(len(geometry[key]) == 16 for key in ("I_E", "I_P4", "f_E", "f_pop"))
    assert (geometry["summary"]["f_E"]["min"], geometry["all_I_E_positive"]) == (f_min, positive)
    T_I, T_P = ([250 if v == -1 else v for v in raw] for raw in (R8H_INFO, R8H_PREFIX))
    ni, diff, n = [10 * a - 11 * c for a, c in zip(T_I, T_P)], [a - c for a, c in zip(T_I, T_P)], len(T_I)
    assert (T_I, T_P, ni, sum(ni)) == ([17, 250, 250, 40, 8], [201, 250, 250, 200, 3],
                                       [-2041, -250, -250, -1800, 47], -4294)
    assert boot.shape == (10000, n) and boot.dtype == np.int64 and len({tuple(r) for r in boot.tolist()}) == 12
    upper = {name: tuple(_r8h_upper(v, boot, tail, s) for v, s in ((ni, 10 * n), (T_P, n), (diff, n)))
             for name, tail in R8H_TAILS.items()}
    assert upper == R8H_UPPER
    hits, arrays, frozen = [], (info, prefix, boot), (pdb.canon(desc), json.dumps(geometry, sort_keys=True))
    copies = [a.copy() for a in arrays]
    with monkeypatch.context() as mp:
        _r8h_forbid(mp, hits)
        out = pio._head_diagnostics(desc, info, prefix, boot, geometry)
    assert hits == [] and (pdb.canon(desc), json.dumps(geometry, sort_keys=True)) == frozen
    assert all(np.array_equal(a, b) and a.dtype == b.dtype for a, b in zip(arrays, copies))
    assert set(out) == R8H_KEYS and "CONFIRM" not in json.dumps(out, sort_keys=True, allow_nan=False)
    point = (out["rmst_info"], out["rmst_prefix"], out["d_ni"])
    assert point == (sum(T_I) / n, sum(T_P) / n, float(Fraction(sum(ni), 10 * n))) == (113.0, 180.8, -85.88)
    assert all(type(x) is float for x in point) and point[2] != point[0] - point[1]
    assert (out["n_alt"], out["B"], out["method"], out["n_profiles"]) == (n, 10000, "BOOTSTRAP_PERCENTILE_APPROX", 16)
    assert type(out["n_alt"]) is type(out["B"]) is type(out["n_profiles"]) is int
    assert out["geometry_summary"] == geometry["summary"] and out["all_I_E_positive"] is positive
    assert set(out["bounds"]) == set(R8H_TAILS)
    for name, tail in R8H_TAILS.items():
        entry, (ni_up, u, simple) = out["bounds"][name], upper[name]
        detectable = u <= Fraction(200)
        assert set(entry) == {"tail", "d_ni_upper", "u_prefix", "control"}
        assert (entry["tail"], entry["d_ni_upper"], entry["u_prefix"]) == (float(tail), float(ni_up), float(u))
        assert type(entry["tail"]) is type(entry["d_ni_upper"]) is type(entry["u_prefix"]) is float
        assert entry["d_ni_upper"] != float(simple) and entry["d_ni_upper"] != point[2]
        assert entry["control"] == {
            "geometry_status": "GEOMETRY_ALIGNED" if aligned else "DESIGN_CONTROL_INCONCLUSIVE",
            "prefix_status": "PREFIX_DETECTABLE" if detectable else "PREFIX_DETECTABILITY_NOT_ESTABLISHED",
            "valid": aligned and detectable, "kappa_det": 0.8, "kappa_geo": 0.8, "H": 250,
            "all_I_E_positive": positive, "f_E_min": f_min}
    assert out["bounds"]["nominal"]["u_prefix"] == 200.0 < out["bounds"]["historical_parity"]["u_prefix"]
    assert [out["bounds"][name]["control"]["valid"] for name in R8H_TAILS] == [aligned, False]


@pytest.mark.parametrize("fault", R8H_FAULTS)
def test_t7_head_diagnostics_refuse_malformed_profile_hit_or_index_evidence_before_the_statistic(
        monkeypatch, fault):
    desc, info, prefix, boot = _r8h_inputs()
    info, prefix, boot, geometry = _r8h_fault(fault, info, prefix, boot, _r8h_geometry(0.8, None, 0.25))
    hits = []
    with monkeypatch.context() as mp:
        _r8h_forbid(mp, hits, "head_control")
        with pytest.raises(ValueError):
            pio._head_diagnostics(desc, info, prefix, boot, geometry)
    assert hits == []


R8S_HEAD, R8S_PAIRS = FAMILIES[3], (0, 2)
R8S_FLAT = {"rmst_info", "rmst_prefix", "d_ni", "bounds", "geometry_summary", "n_profiles"}


def _r8s_spy(monkeypatch):
    calls, real = [], pio._head_diagnostics
    signature = inspect.signature(real)

    def spy(*args, **kwargs):
        calls.append(dict(signature.bind(*args, **kwargs).arguments))
        return real(*args, **kwargs)

    monkeypatch.setattr(pio, "_head_diagnostics", spy)
    return calls


def _r8s_setup_head(s):
    return s["records"]["SETUP"]["derived"]["setups"][pdb.canon([ARM, 239, 0])]["applications"]["RESIDUAL"]["head"]


def _r8s_row_sums(boot):
    rows = boot.tolist()
    return lambda values: [sum(values[j] for j in row) for row in rows]


def _r8s_column_sums(col, n):
    picks = col.tolist()
    return lambda values: [n * values[j] for j in picks]


def _r8s_upper(sums, tail, scale):
    r = (len(sums) - 1) * (1 - tail)
    k = math.floor(r)
    return (sums[k] + (r - k) * (sums[min(k + 1, len(sums) - 1)] - sums[k])) / scale


def _r8s_head(T_I, T_P, sums, geometry):
    n, ni = len(T_I), [10 * a - 11 * c for a, c in zip(T_I, T_P)]
    reps, bounds = (sorted(sums(ni)), sorted(sums(T_P))), {}
    low, positive = geometry["summary"]["f_E"]["min"], geometry["all_I_E_positive"]
    aligned = positive and low is not None and low >= 0.8
    assert len(reps[0]) == len(reps[1]) == 10000
    for name, tail in R8H_TAILS.items():
        u = float(_r8s_upper(reps[1], tail, n))
        detectable = u <= 200.0
        control = {"geometry_status": "GEOMETRY_ALIGNED" if aligned else "DESIGN_CONTROL_INCONCLUSIVE",
                   "prefix_status": "PREFIX_DETECTABLE" if detectable else "PREFIX_DETECTABILITY_NOT_ESTABLISHED",
                   "valid": aligned and detectable, "kappa_det": 0.8, "kappa_geo": 0.8, "H": 250,
                   "all_I_E_positive": positive, "f_E_min": low}
        bounds[name] = {"tail": float(tail), "d_ni_upper": float(_r8s_upper(reps[0], tail, 10 * n)), "u_prefix": u,
                        "control": control}
    return {"rmst_info": sum(T_I) / n, "rmst_prefix": sum(T_P) / n, "d_ni": sum(ni) / (10 * n), "n_alt": n,
            "B": 10000, "method": "BOOTSTRAP_PERCENTILE_APPROX", "bounds": bounds,
            "geometry_summary": geometry["summary"], "all_I_E_positive": positive, "n_profiles": 16}


def _r8s_check(s, rows, calls, sums, n_hold, n_alt):
    n, f, ids, checks, geometry = len(T7_ORDER), R8S_HEAD, s["ids"], s["checks"], _r8s_setup_head(s)["geometry"]
    key = json.dumps(list(s["boot_keys"][f]), sort_keys=True, separators=(",", ":"))
    heads, pairs, failed = {}, {}, []
    for k, row in enumerate(rows):
        inf, pair = json.loads(row["inference_json"]), T7_ORDER[k % n]
        assert not R8S_FLAT & set(inf)
        assert ("head" in inf) is (FAMILIES[k // n] == f and k % n in R8S_PAIRS), k
        if "head" not in inf:
            continue
        eff, prior, head = [("COMMON" if s["alias"] else g, label) for g, label in pair], pair[0][0], inf["head"]
        info, prefix = ids[eff[0]], ids[eff[1]]
        states = (checks[info]["status"], checks[prefix]["status"])
        mark = T7_NOT_CLAIMABLE if "NULL_FAILED" in states else None
        assert [label for _, label in pair] == list(P_CONF[:2]) and pair[1][0] == prior
        assert (row["family"], row["bootstrap_key"], row["alt_phase_digest"], inf["hold_phase_digest"]) == (
            f, key, s["alt_digest"], s["hold_digest"])
        assert (inf["candidate_calibration_id"], inf["reference_calibration_id"], inf["candidate_policy_id"],
                inf["reference_policy_id"]) == (info, prefix, s["pids"][eff[0]], s["pids"][eff[1]])
        assert (inf["candidate_h"], inf["reference_h"]) == (s["thresholds"][info]["h"], s["thresholds"][prefix]["h"])
        assert (inf["candidate_null_status"], inf["reference_null_status"]) == states
        assert (inf["n_hold"], inf["candidate_n_hold"], inf["reference_n_hold"], inf["n_alt"], inf["B"]) == (
            n_hold, n_hold, n_hold, n_alt, 10000)
        T_I, T_P = ([250 if v == -1 else v for v in s["alt"][f][c].tolist()] for c in (info, prefix))
        expected = _r8s_head(T_I, T_P, sums, geometry)
        if mark is not None:
            expected["claimability"] = mark
        assert head == json.loads(json.dumps(expected, allow_nan=False)), prior
        assert (inf.get("claimability"), head.get("claimability")) == (mark, mark)
        assert all(type(head[name]) is int for name in ("n_alt", "B", "n_profiles"))
        assert all(type(head[name]) is float for name in ("rmst_info", "rmst_prefix", "d_ni"))
        assert head["all_I_E_positive"] is geometry["all_I_E_positive"]
        for entry in head["bounds"].values():
            assert all(type(entry[name]) is float for name in ("tail", "d_ni_upper", "u_prefix"))
            assert type(entry["control"]["valid"]) is bool and type(entry["control"]["H"]) is int
        heads[prior], pairs[prior] = head, (info, prefix)
        failed.append(mark is not None)
    assert list(heads) == ["COMMON", "S2_DEV"]
    vectors = {tuple(tuple(s["alt"][f][c].tolist()) for c in pair) for pair in pairs.values()}
    points = {prior: (h["rmst_info"], h["rmst_prefix"], h["d_ni"]) for prior, h in heads.items()}
    if s["alias"]:
        assert pairs["COMMON"] == pairs["S2_DEV"] and heads["COMMON"] == heads["S2_DEV"] and len(vectors) == 1
    else:
        assert pairs["COMMON"] != pairs["S2_DEV"] and points["COMMON"] != points["S2_DEV"] and len(vectors) == 2
    seen = set()
    for call in calls:
        assert pdb.canon(call["desc"]) == pdb.canon(s["desc"]) and call["geometry"] == geometry
        assert np.array_equal(call["boot_indices"], s["boots"][f])
        seen.add(tuple(tuple(np.asarray(call[name]).tolist()) for name in ("info_first", "prefix_first")))
    assert seen == vectors
    return failed


@pytest.mark.parametrize("factor", [16, 1], ids=["distinct", "alias"])
def test_t7_staged_head_info_prefix_rows_nest_the_pure_head_diagnostic_of_each_prior_on_the_cached_family_bootstrap(
        tmp_path, monkeypatch, factor):
    s = _t7_staged(tmp_path, monkeypatch, factor)
    head = _r8s_setup_head(s)
    assert (head["status"], head["geometry"]["summary"]["f_E"]["min"]) == ALT_HEAD
    calls = _r8s_spy(monkeypatch)
    rows, boots, failure = _t7_staged_rows(monkeypatch, s, cached=(R8S_HEAD,))
    assert failure is None and boots == [s["boot_keys"][f] for f in FAMILIES if f != R8S_HEAD]
    assert {pdb.canon(key) for key in s["a"]["log"]["reads"]} == {pdb.canon(key) for key in s["a"]["keys"]}
    _t7_staged_check(s, rows)
    assert _r8s_check(s, rows, calls, _r8s_row_sums(s["boots"][R8S_HEAD]), HOLD_N, ALT_N) == [True, True]


@pytest.mark.parametrize("factor", [16, 1], ids=["distinct", "alias"])
def test_t7_pilot_staged_head_info_prefix_rows_nest_the_pure_head_diagnostic_on_the_broadcast_family_column(
        tmp_path, monkeypatch, factor):
    s = _t7p_staged(tmp_path, monkeypatch, factor)
    head, boot, col = _r8s_setup_head(s), s["boots"][R8S_HEAD], s["cols"][R8S_HEAD]
    assert (head["status"], head["geometry"]["summary"]["f_E"]["min"]) == T7P_HEAD
    assert boot.shape == (10000, T7P_N) and boot.strides[1] == 0 and np.array_equal(boot[:, 0], col)
    calls = _r8s_spy(monkeypatch)
    rows, boots, reads, failure = _t7p_rows(monkeypatch, s, cached=(R8S_HEAD,))
    assert failure is None and boots == [s["boot_keys"][f] for f in FAMILIES if f != R8S_HEAD]
    assert {pdb.canon(key) for key in reads} == {pdb.canon(key) for key in [HOLD_COHORT, *s["alt_keys"]]}
    _t7p_check(s, rows)
    assert _r8s_check(s, rows, calls, _r8s_column_sums(col, T7P_N), T7P_N, T7P_N) == [False, not s["alias"]]


R9_K = 20
R9_PCS = list(range(2, R9_K + 2))
R9_FIELDS = {"n", "H", "K", "h", "pc_axes", "axis_counts", "axis_frequencies", "d_counts", "mean_dimension",
             "axis_denominator", "switch_count", "switch_denominator", "switch_rate"}
R9_JACCARD_FIELDS = {"jaccard_counts", "jaccard_sum", "jaccard_denominator", "jaccard_mean"}


def _r9_word(*pcs):
    return sum(1 << (pc - 2) for pc in pcs)


def _r9_u32(rows):
    return np.array(rows, dtype=np.uint32)


R9_FULL = _r9_word(*R9_PCS)
R9_SELECTION = {
    "full_k_constant": (R9_K, 3.25, [[[R9_FULL] * 4] * 2, [[R9_FULL] * 4]], dict.fromkeys(R9_PCS, 12), {20: 12}, 0,
                        Fraction(20), Fraction(0)),
    "edit_turnover_blocks": (R9_K, -0.5, [[[_r9_word(2), _r9_word(2, 3), _r9_word(2, 3)],
                                            [_r9_word(21), _r9_word(21), _r9_word(2)]],
                                           [[_r9_word(2, 4), _r9_word(3, 5), _r9_word(2, 4)]]],
                             {2: 6, 3: 3, 4: 2, 5: 1, 21: 2}, {1: 4, 2: 5}, 4, Fraction(14, 9), Fraction(2, 3)),
    "single_day": (3, 7.0, [[[_r9_word(2)], [_r9_word(3, 4)]], [[_r9_word(2, 3, 4)]]], {2: 2, 3: 2, 4: 2},
                   {1: 1, 2: 1, 3: 1}, 0, Fraction(2), None),
}
R9_OK = _r9_u32([[1, 3]])
R9_SELECTION_FAULTS = {
    "empty_iterable": ((), 3, 0.0),
    "inconsistent_H": ((R9_OK, _r9_u32([[1, 3, 3]])), 3, 0.0),
    "zero_word_in_a_later_block": ((R9_OK, _r9_u32([[1, 0]])), 3, 0.0),
    "bit_at_K": ((R9_OK, _r9_u32([[1, 1 << 3]])), 3, 0.0),
    "int64_words": ((R9_OK, np.array([[1, 3]], dtype=np.int64)), 3, 0.0),
    "uint64_words": ((np.array([[1, 3]], dtype=np.uint64),), 3, 0.0),
    "one_dimensional_block": ((np.array([1, 3], dtype=np.uint32),), 3, 0.0),
    "nonfinite_h": ((R9_OK,), 3, math.nan),
    "K_above_32": ((R9_OK,), 33, 0.0),
}
R9_JACCARD_MASKS = [[_r9_word(2, 3), _r9_word(4, 5), _r9_word(2, 3, 4), _r9_word(2)],
                    [_r9_word(21), _r9_word(20, 21), _r9_word(20, 21), _r9_word(2)],
                    [_r9_word(2), _r9_word(2, 3), _r9_word(3), _r9_word(2)]]
R9_JACCARD_ORACLES = [_r9_word(2, 3), _r9_word(20, 21), _r9_word(2)]
R9_JACCARD_COUNTS = [[0, 2, 1], [0, 3, 1], [0, 4, 1], [1, 1, 2], [1, 2, 3], [2, 2, 3], [2, 3, 1]]
R9_MASK = _r9_u32([[1, 3], [4, 4]])
R9_ORACLE = _r9_u32([[1, 1], [6, 6]])
R9_JACCARD_FAULTS = {
    "time_varying_oracle": (R9_MASK, _r9_u32([[1, 3], [6, 6]]), 3),
    "shape_mismatch": (R9_MASK, R9_ORACLE[:, :1], 3),
    "zero_mask_word": (_r9_u32([[1, 0], [4, 4]]), R9_ORACLE, 3),
    "zero_oracle_path": (R9_MASK, _r9_u32([[1, 1], [0, 0]]), 3),
    "oracle_bit_at_K": (R9_MASK, _r9_u32([[1, 1], [8, 8]]), 3),
    "int64_mask": (R9_MASK.astype(np.int64), R9_ORACLE, 3),
    "one_dimensional": (R9_MASK[0], R9_ORACLE[0], 3),
    "empty": (R9_MASK[:0], R9_ORACLE[:0], 3),
    "K_zero": (R9_MASK, R9_ORACLE, 0),
}


@pytest.mark.parametrize("case", list(R9_SELECTION))
def test_t7_selection_totals_count_pc_axes_dimensions_and_within_path_switches_over_one_shot_blocks(case):
    K, h, rows, by_pc, sizes, switches, mean, rate = R9_SELECTION[case]
    blocks = [_r9_u32(block) for block in rows]
    n, H = sum(len(block) for block in blocks), blocks[0].shape[1]
    nH, counts = n * H, [by_pc.get(pc, 0) for pc in range(2, K + 2)]
    out = pio._t7_selection_totals((block for block in blocks), K, h)
    assert set(out) >= R9_FIELDS
    assert (out["n"], out["H"], out["K"], out["h"]) == (n, H, K, h)
    assert out["pc_axes"] == list(range(2, K + 2)) and all(type(pc) is int for pc in out["pc_axes"])
    assert out["axis_counts"] == counts and out["d_counts"] == [sizes.get(d, 0) for d in range(K + 1)]
    assert (out["axis_denominator"], out["switch_count"], out["switch_denominator"]) == (nH, switches, n * (H - 1))
    assert sum(out["d_counts"]) == nH and sum(counts) == sum(d * c for d, c in enumerate(out["d_counts"]))
    assert out["axis_frequencies"] == pytest.approx([c / nH for c in counts], rel=1e-14, abs=0)
    assert out["mean_dimension"] == pytest.approx(float(mean), rel=1e-14, abs=0)
    if rate is None:
        assert H == 1 and out["switch_rate"] is None
    else:
        assert out["switch_rate"] == pytest.approx(float(rate), rel=1e-14, abs=0)
    ref = pio.selection_telemetry(np.vstack(blocks), K, h)
    assert (ref["axis_counts"], ref["d_counts"], sum(ref["switches_per_path"])) == (counts, out["d_counts"], switches)
    assert pio._t7_selection_totals(list(blocks), K, h) == out


@pytest.mark.parametrize("fault", list(R9_SELECTION_FAULTS))
def test_t7_selection_totals_refuse_empty_inconsistent_or_invalid_mask_blocks(fault):
    blocks, K, h = R9_SELECTION_FAULTS[fault]
    with pytest.raises(ValueError):
        pio._t7_selection_totals(iter(blocks), K, h)


def test_t7_jaccard_totals_pin_the_compact_intersection_union_histogram_on_distinct_per_path_oracles():
    mask = _r9_u32(R9_JACCARD_MASKS)
    oracle = np.repeat(_r9_u32([[word] for word in R9_JACCARD_ORACLES]), mask.shape[1], axis=1)
    out = pio._t7_jaccard_totals(mask, oracle, R9_K)
    assert set(out) >= R9_JACCARD_FIELDS
    assert out["jaccard_counts"] == R9_JACCARD_COUNTS == sorted(R9_JACCARD_COUNTS)
    assert sum(Fraction(i, u) * c for i, u, c in R9_JACCARD_COUNTS) == Fraction(43, 6)
    assert out["jaccard_denominator"] == 12 == sum(c for *_, c in out["jaccard_counts"])
    assert out["jaccard_sum"] == pytest.approx(43 / 6, rel=1e-14, abs=0)
    assert out["jaccard_mean"] == pytest.approx(43 / 72, rel=1e-14, abs=0)
    same = pio._t7_jaccard_totals(oracle, oracle, R9_K)
    assert (same["jaccard_counts"], same["jaccard_denominator"]) == ([[1, 1, 4], [2, 2, 8]], 12)
    assert (same["jaccard_sum"], same["jaccard_mean"]) == (12.0, 1.0)


@pytest.mark.parametrize("fault", list(R9_JACCARD_FAULTS))
def test_t7_jaccard_totals_refuse_a_time_varying_oracle_or_malformed_words(fault):
    mask, oracle, K = R9_JACCARD_FAULTS[fault]
    with pytest.raises(ValueError):
        pio._t7_jaccard_totals(mask, oracle, K)


R9H_FORBIDDEN = ("partition", "phase_record", "_write_atomic", "guarded_partition", "open_staging", "hold_phase",
                 "alt_phase", "_bootstrap_indices", "_score_requests", "score_path_batch", "path_scores",
                 "null_returns", "direction_draws", "population_frame", "nonoracle_scan", "calibrate_nonoracle",
                 "oracle_scan", "calibrate_oracle", "direction_information", "best_sets", "oracle_mask_alignment",
                 "_masked_alt_paths", "_t7_jaccard_totals")
R9H_INTS = ("n", "H", "K", "axis_denominator", "switch_count", "switch_denominator")


def _r9h_mask(j, index):
    index = np.asarray(index, dtype=np.int64)[:, None]
    if j % len(P_CONF) == 2:
        return np.full((index.shape[0], 250), R9_FULL, dtype=np.uint32)
    low, day = np.left_shift(1, index % R9_K), np.arange(250)
    return np.where(day < 25 * (j + 1), low, low | np.left_shift(1, (index + 1) % R9_K)).astype(np.uint32)


def _r9h_totals(j, n, h):
    nH = 250 * n
    if j % len(P_CONF) == 2:
        axes, sizes, switches, mean = [nH] * R9_K, [0] * R9_K + [nH], 0, 20.0
    else:
        s, c = 25 * (j + 1), np.bincount(np.arange(n) % R9_K, minlength=R9_K)
        axes = (250 * c + (250 - s) * np.roll(c, 1)).tolist()
        sizes, switches, mean = [0, s * n, (250 - s) * n] + [0] * (R9_K - 2), n, (500 - s) / 250
    return {"n": n, "H": 250, "K": R9_K, "h": h, "pc_axes": list(R9_PCS), "axis_counts": axes,
            "axis_frequencies": [a / nH for a in axes], "d_counts": sizes, "mean_dimension": mean,
            "axis_denominator": nH, "switch_count": switches, "switch_denominator": 249 * n,
            "switch_rate": switches / (249 * n)}


def _r9h_staged(tmp_path, monkeypatch, kind, factor):
    monkeypatch.setitem(globals(), "_hold_mask", _r9h_mask)
    if kind == "pilot":
        s = _t7p_staged(tmp_path, monkeypatch, factor)
        return {"desc": s["desc"], "did": s["did"], "staging": s["staging"], "n": T7P_N,
                "keys": [list(HOLD_COHORT)], "records": {p: s["records"][p] for p in pio.PHASES[:-1]},
                "verify": pio._verify_partition, "quiet": []}
    r = _hold_replayed(tmp_path, monkeypatch, factor)
    log = r["log"]
    return {"desc": r["desc"], "did": r["did"], "staging": r["staging"], "n": HOLD_N, "keys": r["numeric"],
            "records": r["records"], "verify": r["verify"],
            "quiet": [log["guard"], log["score"], log["scan"], r["seen"], r["oracle"]]}


def _r9h_witness(s, alias, factor):
    records, did, n, name = s["records"], s["did"], s["n"], pdb.canon([ARM, 239, 0])
    hold, dev = records["HOLD"], records["DEV"]["derived"]["setups"][name]["RESIDUAL"]
    sid, thresholds = dev["setup_id"], records["CAL"]["derived"]["thresholds"]
    shas, blocks, payloads = {pdb.canon(row["key"]): row["sha256"] for row in hold["partitions"]}, [], []
    assert sorted(shas) == sorted(map(pdb.canon, s["keys"])) and dev["s2_status"] == T7_STATUS[alias]
    for key in s["keys"]:
        sha, _, arrays = s["verify"](s["staging"], did, hold["upstream"], list(key))
        assert sha == shas[pdb.canon(key)]
        blocks.append([list(key), sha])
        payloads.append(arrays)
    base = {"design_id": did, "setup_id": sid, "application": "RESIDUAL", "phase": "HOLD", "family": None,
            "prior_status": T7_STATUS[alias], "setup_phase_digest": records["SETUP"]["phase_digest"],
            "dev_phase_digest": records["DEV"]["phase_digest"], "cal_phase_digest": records["CAL"]["phase_digest"],
            "phase_digest": hold["phase_digest"],
            "partition_inventory_sha256": hashlib.sha256(pdb.canon(blocks).encode()).hexdigest(),
            "jaccard_status": "NOT_APPLICABLE_H0", **dict.fromkeys(R9_JACCARD_FIELDS)}
    rows = []
    for j, (g, label) in enumerate(itertools.product(("COMMON",) if alias else ("COMMON", "S2_DEV"), P_CONF)):
        rule, s2 = dev["policies"][T7_VARIANT[g]][label], PRIOR * (factor if g == "S2_DEV" else 1)
        [cid] = [c for c, t in thresholds.items()
                 if (t["setup_id"], t["policy_id"], t.get("family")) == (sid, rule["policy_id"], None)]
        mask = np.concatenate([arrays["mask_" + cid] for arrays in payloads])
        flat = mask.ravel()
        assert mask.dtype == np.uint32 and np.array_equal(mask, _r9h_mask(j, np.arange(n)))
        assert int((flat[1:] != flat[:-1]).sum()) == (0 if label == P_CONF[2] else 2 * n - 1)
        assert type(rule["s2"]) is float and rule["s2"] == s2 and (s2 == PRIOR) is (g == "COMMON")
        rows.append({**base, "policy_label": label, "policy_id": rule["policy_id"], "calibration_id": cid,
                     "prior": g, "s2": s2, **_r9h_totals(j, n, thresholds[cid]["h"])})
    assert sorted(row["calibration_id"] for row in rows) == sorted(thresholds)
    return rows


def _r9h_rows(monkeypatch, s, records=None, edit=None):
    records = s["records"] if records is None else records
    tree, frozen = _tree(s["staging"]), pdb.canon([records, s["desc"]])
    read, load, hits, reads, rows, failure = pio._verify_partition, pio._load_phase, [], [], None, None

    def trap(name):
        def hit(*args, **kwargs):
            hits.append(name)
            raise AssertionError(f"the HOLD selection rows reached {name}")
        return hit

    def spy(path, ident, up, key):
        reads.append(list(key))
        if key[0] != "HOLD_NULL":
            trap(f"a {key[0]} partition")()
        sha, n_rows, arrays = read(path, ident, up, key)
        return sha, n_rows, arrays if edit is None else edit(list(key), dict(arrays))

    def phase(path, design, ident, which, prior):
        if which == "ALT":
            trap("the ALT record")()
        return load(path, design, ident, which, prior)

    with monkeypatch.context() as mp:
        for name in R9H_FORBIDDEN:
            mp.setattr(pio, name, trap(name))
        for name in ("default_rng", "SeedSequence"):
            mp.setattr(np.random, name, trap(name))
        mp.setattr(pio, "_verify_partition", spy)
        mp.setattr(pio, "_load_phase", phase)
        try:
            rows = list(pio._t7_hold_selection_rows(s["staging"], s["did"], records, s["desc"]))
        except pdb.PartitionMismatch as exc:
            failure = exc
    assert _tree(s["staging"]) == tree and pdb.canon([records, s["desc"]]) == frozen and hits == []
    assert all(entry == [] for entry in s["quiet"])
    return rows, reads, failure


@pytest.mark.parametrize("kind, factor", [("allocated", 16), ("allocated", 1), ("pilot", 16)],
                         ids=["allocated-distinct", "allocated-alias", "pilot-distinct"])
def test_t7_hold_selection_rows_emit_one_flat_h0_row_per_effective_cell_from_masks_read_once_in_numeric_block_order(
        tmp_path, monkeypatch, kind, factor):
    s = _r9h_staged(tmp_path, monkeypatch, kind, factor)
    alias, n = factor == 1, s["n"]
    expected = _r9h_witness(s, alias, factor)
    rows, reads, failure = _r9h_rows(monkeypatch, s)
    assert failure is None and reads == s["keys"] and rows == expected
    assert len({row["calibration_id"] for row in rows}) == len(rows) == (3 if alias else 6)
    assert {row["prior"] for row in rows} == ({"COMMON"} if alias else {"COMMON", "S2_DEV"})
    for row in rows:
        nH, full = row["axis_denominator"], row["policy_label"] == P_CONF[2]
        floats = (row["h"], row["s2"], row["mean_dimension"], row["switch_rate"], *row["axis_frequencies"])
        assert json.loads(json.dumps(row, allow_nan=False)) == row
        assert not any(isinstance(value, dict) for value in row.values())
        assert all(type(row[k]) is int for k in R9H_INTS) and all(type(v) is float for v in floats)
        assert all(type(v) is int for k in ("pc_axes", "axis_counts", "d_counts") for v in row[k])
        assert (nH, row["switch_denominator"], row["switch_count"]) == (250 * n, 249 * n, 0 if full else n)
        assert sum(row["d_counts"]) == nH
        assert sum(row["axis_counts"]) == sum(d * c for d, c in enumerate(row["d_counts"]))
        assert not full or (row["axis_frequencies"], row["d_counts"][-1], row["switch_rate"]) == (
            [1.0] * R9_K, nH, 0.0)


def test_t7_hold_selection_rows_refuse_a_missing_or_mismatching_sealed_block_or_path_index_as_partition_mismatch(
        tmp_path, monkeypatch):
    s = _r9h_staged(tmp_path, monkeypatch, "allocated", 16)
    records, did, hold, block = s["records"], s["did"], s["records"]["HOLD"], [*HOLD_COHORT, 200]
    parts = {row["key"][5]: row for row in hold["partitions"]}

    def sealed(partitions):
        held = {**json.loads(pdb.canon(hold)), "partitions": sorted(partitions, key=lambda row: pdb.canon(row["key"]))}
        held["phase_digest"] = pio._phase_digest(did, "HOLD", held["upstream"], held["partitions"], held["derived"])
        return {**records, "HOLD": held}

    def reversed_index(key, arrays):
        return {**arrays, "path_index": arrays["path_index"][::-1].copy()} if key == block else arrays

    control, reads, failure = _r9h_rows(monkeypatch, s)
    assert failure is None and reads == s["keys"] and len(control) == 6
    cases = [(sealed([row for start, row in parts.items() if start != 200]), None),
             (sealed([*(row for start, row in parts.items() if start != 64),
                      {**parts[64], "sha256": parts[0]["sha256"]}]), None),
             (records, reversed_index)]
    for held, edit in cases:
        rows, reads, failure = _r9h_rows(monkeypatch, s, held, edit)
        assert rows is None and isinstance(failure, pdb.PartitionMismatch)
        assert edit is None or block in reads


R9A_FORBIDDEN = ("partition", "phase_record", "_write_atomic", "guarded_partition", "open_staging", "setup_phase",
                 "dev_phase", "cal_phase", "null_plan_phase", "hold_phase", "alt_phase", "_load_phase", "_lineage",
                 "_staged_hold_blocks", "_staged_hold_cells", "_t7_hold_selection_rows", "_bootstrap_indices",
                 "_score_requests", "score_path_batch", "path_scores", "null_returns", "direction_draws",
                 "population_frame", "population_drift", "projection_diagnostics", "nonoracle_scan", "oracle_scan",
                 "masked_scan", "online_masks", "calibrate_nonoracle", "calibrate_oracle")
R9A_PAIRS = {(1, 1), (2, 2), (1, 2), (0, 2), (0, 3)}


def _r9a_mask(j, f, index):
    return _r9h_mask(j, np.asarray(index, dtype=np.int64) + f)


def _r9a_joint(f, index):
    return 4096.0 + 64.0 * f + np.asarray(index, dtype=np.float64) + 1 / 128


def _r9a_q(f, i):
    a, q, delta = (i + f) % R9_K, np.zeros(R9_K), np.full(239, -1.0 - f)
    top = ([a], [a, (a + 1) % R9_K], [(a + 10) % R9_K], [])[a % 4]
    for k in top:
        q[k] = (f + 1) / 8.0 + i / 1024.0
    delta[(a + 7) % R9_K] = 64.0 + i
    return q, sum(1 << k for k in top) or 1, delta


def _r9a_jaccard(mask, words):
    oracle = np.broadcast_to(np.asarray(words, dtype=np.int64)[:, None], mask.shape)
    pairs, bins = np.stack([mask.astype(np.int64), oracle], axis=-1).reshape(-1, 2), {}
    for (m, w), c in zip(*np.unique(pairs, axis=0, return_counts=True)):
        pair = (bin(int(m) & int(w)).count("1"), bin(int(m) | int(w)).count("1"))
        bins[pair] = bins.get(pair, 0) + int(c)
    counts = [[i, u, c] for (i, u), c in sorted(bins.items())]
    total = sum((Fraction(i * c, u) for i, u, c in counts), Fraction(0))
    return {"jaccard_counts": counts, "jaccard_sum": float(total), "jaccard_denominator": mask.size,
            "jaccard_mean": float(total / mask.size)}


def _r9a_staged(tmp_path, monkeypatch, kind, factor):
    monkeypatch.setitem(globals(), "_alt_mask", _r9a_mask)
    monkeypatch.setitem(globals(), "_alt_joint", _r9a_joint)
    if kind == "pilot":
        s = _t7p_staged(tmp_path, monkeypatch, factor)
        return {"desc": s["desc"], "did": s["did"], "staging": s["staging"], "n": T7P_N, "records": s["records"],
                "ids": s["ids"], "verify": pio._verify_partition, "quiet": []}
    s = _t7_staged(tmp_path, monkeypatch, factor)
    a, log = s["a"], s["a"]["log"]
    a["clear"]()
    return {"desc": s["desc"], "did": s["did"], "staging": s["staging"], "n": ALT_N, "records": s["records"],
            "ids": s["ids"], "verify": a["verify"],
            "quiet": [log["guard"], log["meta"], log["score"], log["scan"], log["forbidden"], a["seen"]]}


def _r9a_witness(s, alias, factor):
    records, did, n, name = s["records"], s["did"], s["n"], pdb.canon([ARM, 239, 0])
    alt, dev, index = records["ALT"], records["DEV"]["derived"]["setups"][name]["RESIDUAL"], np.arange(n)
    sid, thresholds = dev["setup_id"], records["CAL"]["derived"]["thresholds"]
    effective = list(itertools.product(("COMMON",) if alias else ("COMMON", "S2_DEV"), P_CONF))
    digests = {p.lower() + "_phase_digest": records[p]["phase_digest"] for p in ("SETUP", "DEV", "CAL")}
    assert [row["key"] for row in alt["partitions"]] == [[*ALT_BASE, f] for f in FAMILIES]
    assert dev["s2_status"] == T7_STATUS[alias] and sorted(thresholds) == sorted(s["ids"].values())
    rows = []
    for k, (f, part) in enumerate(zip(FAMILIES, alt["partitions"])):
        sha, n_rows, arrays = s["verify"](s["staging"], did, alt["upstream"], part["key"])
        trial, words = alt["derived"]["trials"][pdb.canon(part["key"])], [_r9a_q(k, i)[1] for i in range(n)]
        assert (sha, n_rows, trial["family"]) == (part["sha256"], n, f)
        assert sorted(trial["calibration_ids"]) == sorted(thresholds)
        assert np.array_equal(arrays["path_index"], index)
        assert np.array_equal(arrays["I_joint"], _r9a_joint(k, index))
        base = {"design_id": did, "setup_id": sid, "application": "RESIDUAL", "phase": "ALT", "family": f,
                "prior_status": T7_STATUS[alias], **digests, "phase_digest": alt["phase_digest"],
                "partition_inventory_sha256": hashlib.sha256(pdb.canon([[part["key"], sha]]).encode()).hexdigest(),
                "jaccard_status": "COMPUTED"}
        for j, (g, label) in enumerate(effective):
            cid, rule = s["ids"][g, label], dev["policies"][T7_VARIANT[g]][label]
            mask, s2 = arrays["mask_" + cid], PRIOR * (factor if g == "S2_DEV" else 1)
            assert mask.dtype == np.uint32 and np.array_equal(mask, _r9a_mask(j, k, index))
            assert type(rule["s2"]) is float and rule["s2"] == s2
            assert thresholds[cid]["policy_id"] == rule["policy_id"]
            totals = _r9h_totals(j, n, thresholds[cid]["h"])
            axes = np.roll(totals["axis_counts"], k).tolist()
            rows.append({**base, "policy_label": label, "policy_id": rule["policy_id"], "calibration_id": cid,
                         "prior": g, "s2": s2, **totals, "axis_counts": axes,
                         "axis_frequencies": [c / totals["axis_denominator"] for c in axes],
                         **_r9a_jaccard(mask, words)})
    return rows


def _r9a_rows(monkeypatch, s, records=None, edit=None):
    records, desc, n = s["records"] if records is None else records, s["desc"], s["n"]
    campaign, read, best = desc["campaign"], pio._verify_partition, pio.best_sets
    frame, fit = ["frame", campaign, 239], ["fit", campaign, ARM, 239, 0]
    inputs = (("cache", *frame), ("cache", *fit), "RESIDUAL", [ARM, 239, 0])
    tree, frozen = _tree(s["staging"]), pdb.canon([records, desc])
    log, rows, failure = {"hits": [], "reads": [], "meta": [], "best": []}, None, None

    def trap(name):
        def hit(*args, **kwargs):
            log["hits"].append(name)
            raise AssertionError(f"the ALT selection rows reached {name}")
        return hit

    def spy(path, ident, up, key):
        log["reads"].append(list(key))
        if ident == s["did"] and up == {} and list(key) in (frame, fit):
            return "f" * 64, 1, {"fixture": np.zeros(1)}
        if key[0] != "ALT":
            trap(f"a {key[0]} partition")()
        sha, n_rows, arrays = read(path, ident, up, key)
        return sha, n_rows, arrays if edit is None else edit(list(key), dict(arrays))

    def info(design, frame_record, fit_record, setup, app, key):
        same = (frame_record, fit_record, app, list(setup)) == inputs and pdb.canon(design) == pdb.canon(desc)
        if not (same and type(key) is tuple and len(key) == 8 and key[:6] == ("meta", campaign, ARM, 239, 0, "ALT")
                and key[6] in FAMILIES and type(key[7]) is int and 0 <= key[7] < n):
            trap(f"an unplanned information request {key!r}")()
        log["meta"].append(key)
        f, i = FAMILIES.index(key[6]), key[7]
        q, _, delta = _r9a_q(f, i)
        return {"status": "SUPPORTED", "family": key[6], "support": pio.DRIFT_FAMILIES[key[6]][1], "delta": delta,
                "q": q, "I_joint": float(_alt_joint(f, i)), "oracle_basis": pio.PROJECTION_ARMS[ARM]}

    def chosen(q, cost, order):
        log["best"].append((np.array(q, dtype=np.float64), np.array(cost, dtype=np.float64), order))
        return best(q, cost, order)

    with monkeypatch.context() as mp:
        for name in R9A_FORBIDDEN:
            mp.setattr(pio, name, trap(name))
        for name in ("default_rng", "SeedSequence"):
            mp.setattr(np.random, name, trap(name))
        for name, stub in (("_verify_partition", spy), ("_setup_cache", lambda arrays, key: ("cache", *key)),
                           ("direction_information", info), ("best_sets", chosen)):
            mp.setattr(pio, name, stub)
        try:
            rows = list(pio._t7_alt_selection_rows(s["staging"], s["did"], records, desc))
        except pdb.PartitionMismatch as exc:
            failure = exc
    assert _tree(s["staging"]) == tree and pdb.canon([records, desc]) == frozen and log["hits"] == []
    assert all(entry == [] for entry in s["quiet"])
    return rows, log, failure


@pytest.mark.parametrize("kind, factor", [("allocated", 16), ("pilot", 1)], ids=["allocated-distinct", "pilot-alias"])
def test_t7_alt_selection_rows_emit_one_flat_row_per_family_and_effective_cell_with_offline_info_mix_oracle_jaccard(
        tmp_path, monkeypatch, kind, factor):
    s = _r9a_staged(tmp_path, monkeypatch, kind, factor)
    alias, n, desc, families = factor == 1, s["n"], s["desc"], range(len(FAMILIES))
    campaign, mix = desc["campaign"], pio.cost_vectors(504, R9_K)["MIX"]
    q = np.stack([_r9a_q(k, i)[0] for k in families for i in range(n)])
    words = [_r9a_q(k, i)[1] for k in families for i in range(n)]
    assert desc["science"]["parameters"]["gamma_M"] == 504 and (np.diff(mix) > 0).all() and mix[1] < 2 * mix[0]
    assert {int((row > 0).sum()) for row in q} == {0, 1, 2}
    assert [sum(1 << int(b) for b in np.flatnonzero(m)) for m in pio.best_sets(q, mix, "INFO")[1]] == words
    expected = _r9a_witness(s, alias, factor)
    rows, log, failure = _r9a_rows(monkeypatch, s)
    assert failure is None and rows == expected
    effective = list(itertools.product(("COMMON",) if alias else ("COMMON", "S2_DEV"), P_CONF))
    assert [(row["family"], row["calibration_id"]) for row in rows] == [
        (f, s["ids"][e]) for f in FAMILIES for e in effective]
    assert sorted(log["meta"]) == [("meta", campaign, ARM, 239, 0, "ALT", f, i) for f in FAMILIES for i in range(n)]
    assert log["best"] and all(order == "INFO" and np.array_equal(cost, mix) for _, cost, order in log["best"])
    assert np.array_equal(np.concatenate([chosen for chosen, _, _ in log["best"]]), q)
    assert [key for key in log["reads"] if key[0] == "ALT"] == [[*ALT_BASE, f] for f in FAMILIES]
    assert all(key in (["frame", campaign, 239], ["fit", campaign, ARM, 239, 0])
               for key in log["reads"] if key[0] != "ALT")
    pairs = set()
    for row in rows:
        bins, nH = row["jaccard_counts"], 250 * n
        assert json.loads(json.dumps(row, allow_nan=False)) == row and row["jaccard_status"] == "COMPUTED"
        assert not any(isinstance(v, dict) or isinstance(v, list) and len(v) > R9_K + 1 for v in row.values())
        assert all(type(row[k]) is int for k in (*R9H_INTS, "jaccard_denominator"))
        assert all(type(row[k]) is float for k in ("h", "s2", "mean_dimension", "switch_rate", "jaccard_sum",
                                                    "jaccard_mean"))
        assert all([type(v) for v in b] == [int] * 3 for b in bins) and sum(b[2] for b in bins) == nH
        assert (row["axis_denominator"], row["jaccard_denominator"], row["switch_denominator"]) == (nH, nH, 249 * n)
        if row["policy_label"] == P_CONF[2]:
            assert (row["axis_frequencies"], row["d_counts"][-1], row["switch_rate"]) == ([1.0] * R9_K, nH, 0.0)
            assert [(i, u) for i, u, _ in bins] == [(1, R9_K), (2, R9_K)]
        else:
            pairs.update((i, u) for i, u, _ in bins)
    assert R9A_PAIRS <= pairs


def test_t7_alt_selection_rows_refuse_a_corrupted_indexed_payload_or_trial_cid_inventory_as_partition_mismatch(
        tmp_path, monkeypatch):
    s = _r9a_staged(tmp_path, monkeypatch, "pilot", 16)
    records, did, target = s["records"], s["did"], [*ALT_BASE, FAMILIES[2]]
    cid, swap = s["ids"]["S2_DEV", P_CONF[0]], [1, 0, *range(2, s["n"])]

    def corrupt(fault):
        def edit(key, arrays):
            if key != target:
                return arrays
            if fault == "permuted_paths":
                return {**arrays, "path_index": arrays["path_index"][swap]}
            mask = arrays["mask_" + cid].copy()
            mask[0, 0] = 0
            return {**arrays, "mask_" + cid: mask}
        return edit

    def inventory(fault):
        alt = json.loads(pdb.canon(records["ALT"]))
        ids = alt["derived"]["trials"][pdb.canon(target)]["calibration_ids"]
        if fault == "truncated_cells":
            ids.pop()
        elif fault == "duplicated_cell":
            ids.append(ids[0])
        else:
            ids[-1] = "0" * 16
        prior = {p: records[p] for p in pio.PHASES[:-1]}
        return {**prior, "ALT": _t7p_record(did, "ALT", prior, alt["partitions"], alt["derived"])}

    control, log, failure = _r9a_rows(monkeypatch, s)
    assert failure is None and len(control) == len(FAMILIES) * 6 and target in log["reads"]
    cases = [*((fault, records, corrupt(fault)) for fault in ("permuted_paths", "zero_mask_word")),
             *((fault, inventory(fault), None) for fault in ("truncated_cells", "duplicated_cell", "foreign_cell"))]
    for fault, held, edit in cases:
        assert (held["ALT"] == records["ALT"]) is (edit is not None), fault
        rows, log, failure = _r9a_rows(monkeypatch, s, held, edit)
        assert rows is None and isinstance(failure, pdb.PartitionMismatch), fault
        assert edit is None or target in log["reads"], fault


@pytest.mark.parametrize("factor", [1, 16])
def test_t7_alt_real_nonoracle_scan_ignores_poisoned_q_variance_covariance_metadata_with_identical_hits_and_masks(
        tmp_path, monkeypatch, factor):
    real_scan = pio.nonoracle_scan
    a = _alt_groups(tmp_path, monkeypatch, factor)
    monkeypatch.setattr(pio, "nonoracle_scan", real_scan)
    log, synthetic, touched, reached = a["log"], pio.direction_information, [], []
    poisoned_names = ("q", "variance", "covariance")

    class PoisonedMeta(dict):
        def __getitem__(self, name):
            if name in poisoned_names:
                touched.append(name)
            return dict.__getitem__(self, name)

        def get(self, name, default=None):
            if name in poisoned_names:
                touched.append(name)
            return dict.get(self, name, default)

    def poisoned_information(*args):
        info = synthetic(*args)
        return PoisonedMeta({**info, "q": np.full(3, np.nan), "variance": np.full(20, -np.inf),
                             "covariance": np.full((20, 20), np.nan)})

    def forbidden(label):
        def canary(*args, **kwargs):
            reached.append(label)
            raise AssertionError(f"the non-oracle T7 ALT reached {label}")
        return canary

    for name in ("oracle_masks", "_t7_alt_selection_rows"):
        monkeypatch.setattr(pio, name, forbidden(name))
    metas, scores, _ = a["work"](FAMILIES)
    staged = {}
    for label, information in (("alt-clean", synthetic), ("alt-poisoned", poisoned_information)):
        monkeypatch.setattr(pio, "direction_information", information)
        a["clear"]()
        staged[label] = a["clone"](label)
        a["run"](staged[label])
        assert log["guard"] == FAMILIES and log["meta"] == metas and log["score"] == scores and log["scan"] == []
        assert log["forbidden"] == a["seen"] == []
    assert touched == reached == [] and len(a["cids"]) == (3 if factor == 1 else 6)
    for key in a["keys"]:
        clean, dirty = (a["verify"](staged[label], a["did"], a["upstream"], key)[2] for label in staged)
        for name in (prefix + cid for cid in a["cids"] for prefix in ("first_", "mask_")):
            assert (clean[name].dtype, clean[name].shape) == (dirty[name].dtype, dirty[name].shape)
            assert clean[name].tobytes() == dirty[name].tobytes()


R10_HEADER = ("design_id,setup_id,application,phase,family,policy_label,policy_id,calibration_id,prior,prior_status,"
              "s2,h,setup_phase_digest,dev_phase_digest,cal_phase_digest,phase_digest,partition_inventory_sha256,n,H,"
              "K,axis_denominator,pc_axes,axis_counts,axis_frequencies,d_counts,mean_dimension,switch_count,"
              "switch_denominator,switch_rate,jaccard_status,jaccard_counts,jaccard_sum,jaccard_denominator,"
              "jaccard_mean").split(",")
R10_LISTS = ("pc_axes", "axis_counts", "axis_frequencies", "d_counts", "jaccard_counts")
R10_INTS = ("n", "H", "K", "axis_denominator", "switch_count", "switch_denominator", "jaccard_denominator")
R10_FLOATS = ("s2", "h", "mean_dimension", "switch_rate", "jaccard_sum", "jaccard_mean")
R10_TEXT = tuple(k for k in R10_HEADER if k not in (*R10_LISTS, *R10_INTS, *R10_FLOATS))
R10_JACCARD = ("jaccard_counts", "jaccard_sum", "jaccard_denominator", "jaccard_mean")
R10_SID, R10_PID, R10_CID = "0" * 12 + "4096", "0" * 8 + "31415926", "0" * 13 + "1e5"
R10_CSV = "selection_dynamics.csv"
R10_LEGACY = {"export_alt_selections": "selections.csv", "export_trial_summaries": "trials_summary.csv",
              "export_calibration": "calibration.csv", "export_aggregates": "aggregates.csv"}
R10_NAMES = (*R10_LEGACY.values(), "issues.csv")
R10_STATS = {"n": 3, "H": 2, "K": R9_K, "axis_denominator": 6, "pc_axes": list(R9_PCS),
             "axis_counts": [4, 3] + [0] * (R9_K - 2), "axis_frequencies": [4 / 6, 3 / 6] + [0.0] * (R9_K - 2),
             "d_counts": [0, 5, 1] + [0] * (R9_K - 2), "mean_dimension": 7 / 6, "switch_count": 1,
             "switch_denominator": 3, "switch_rate": 1 / 3}
R10_ALT_JACCARD = {"jaccard_counts": [[0, 2, 2], [1, 1, 3], [1, 2, 1]], "jaccard_sum": 3.5,
                   "jaccard_denominator": 6, "jaccard_mean": 3.5 / 6}


def _r10_row(did, records, phase):
    hold = phase == "HOLD"
    row = {"design_id": did, "setup_id": R10_SID, "application": "RESIDUAL", "phase": phase,
           "family": None if hold else FAMILIES[1], "policy_label": P_CONF[0], "policy_id": R10_PID,
           "calibration_id": R10_CID, "prior": "COMMON", "prior_status": "S2_DEV_DISTINCT", "s2": PRIOR,
           "h": 0.1 + 0.2, **{p.lower() + "_phase_digest": records[p]["phase_digest"] for p in ("SETUP", "DEV", "CAL")},
           "phase_digest": records[phase]["phase_digest"],
           "partition_inventory_sha256": hashlib.sha256(f"r10-{phase}".encode()).hexdigest(), **R10_STATS,
           "jaccard_status": "NOT_APPLICABLE_H0" if hold else "COMPUTED",
           **(dict.fromkeys(R10_JACCARD) if hold else R10_ALT_JACCARD)}
    assert list(row) == R10_HEADER
    return dict(reversed(list(row.items())))


def _r10_stage(tmp_path, monkeypatch, desc):
    did = pio.design_id(desc)
    staging, records, out = pio.open_staging(tmp_path / "log", desc, False), _r8_records(did), tmp_path / "out"
    records["HOLD"]["derived"] = {"null_checks": {R10_CID: {"setup_id": R10_SID, "policy_id": R10_PID,
                                                            "status": "NULL_INCONCLUSIVE", "n": 3}}}
    out.mkdir()
    rows, log, saves, real = [_r10_row(did, records, p) for p in ("HOLD", "ALT")], [], [], pio.pipelines.save_fair_csv

    def iterator(phase, row):
        def rows_of(path, ident, given, design):
            log.append((phase, path, ident, given, pdb.canon(design)))
            return iter([json.loads(json.dumps(row, allow_nan=False))])
        return rows_of

    def fair(frame, path):
        saves.append((path, list(frame.columns)))
        real(frame, path)

    monkeypatch.setattr(pio, "_t7_hold_selection_rows", iterator("HOLD", rows[0]))
    monkeypatch.setattr(pio, "_t7_alt_selection_rows", iterator("ALT", rows[1]))
    monkeypatch.setattr(pio.pipelines, "save_fair_csv", fair)
    return {"desc": desc, "did": did, "staging": staging, "records": records, "out": out, "rows": rows, "log": log,
            "saves": saves, "frozen": pdb.canon(records), "tree": _tree(staging),
            "staged": pdb.canon(pio._staged_design(staging)[1])}


def _r10_payloads(s, monkeypatch):
    calls, real = [], getattr(pio, "export_selection_dynamics", None)

    def legacy(name):
        def write(out_dir, *args, **kwargs):
            calls.append(name)
            path = out_dir / R10_LEGACY[name]
            path.write_bytes(f"{name}\n".encode())
            return pdb.file_sha256(path)
        return write

    def selection(out_dir, staging, did, records):
        calls.append(("export_selection_dynamics", out_dir, staging, did, records))
        return real(out_dir, staging, did, records)

    for name in R10_LEGACY:
        monkeypatch.setattr(pio, name, legacy(name))
    monkeypatch.setattr(pio, "export_selection_dynamics", selection, raising=False)
    return calls


def test_t7_selection_dynamics_writer_exports_staged_hold_then_alt_rows_as_one_fair_csv_with_blank_h0_jaccard(
        tmp_path, monkeypatch):
    s = _r10_stage(tmp_path, monkeypatch, pio.design_descriptor(_cfg("full"), "full"))
    path, again = s["out"] / R10_CSV, tmp_path / "again"
    again.mkdir()
    sha = pio.export_selection_dynamics(s["out"], s["staging"], s["did"], s["records"])
    data = path.read_bytes()
    assert sha == hashlib.sha256(data).hexdigest() == pdb.file_sha256(path) and _tree(s["out"]) == {R10_CSV: data}
    assert [(str(p), columns) for p, columns in s["saves"]] == [(str(path), R10_HEADER)]
    assert [(phase, staged, ident, given is s["records"], design) for phase, staged, ident, given, design in s["log"]] == [
        (phase, s["staging"], s["did"], True, s["staged"]) for phase in ("HOLD", "ALT")]
    assert pdb.canon(s["records"]) == s["frozen"] and _tree(s["staging"]) == s["tree"]
    assert pio.export_selection_dynamics(again, s["staging"], s["did"], s["records"]) == sha
    assert _tree(again) == {R10_CSV: data} and len(s["saves"]) == 2 and len(s["log"]) == 4
    assert not any(token in data for token in (b"mask", b"path_index", b"first_", b"I_joint"))
    header, *body = csv.reader(io.StringIO(data.decode("utf-8"), newline=""))
    assert header == R10_HEADER and data.endswith(b"\n") and b"\r" not in data
    assert len(body) == 2 and all(len(fields) == len(R10_HEADER) for fields in body)
    cells = [dict(zip(header, fields)) for fields in body]
    assert [c["phase"] for c in cells] == ["HOLD", "ALT"]
    assert {k: cells[0][k] for k in ("family", *R10_JACCARD)} == dict.fromkeys(("family", *R10_JACCARD), "")
    assert (cells[0]["jaccard_status"], cells[1]["jaccard_status"]) == ("NOT_APPLICABLE_H0", "COMPUTED")
    text = pd.read_csv(path, dtype=str, keep_default_na=False)
    numeric = pd.read_csv(path, float_precision="round_trip")
    assert (list(text["setup_id"]), list(text["policy_id"]), list(text["calibration_id"])) == (
        [R10_SID] * 2, [R10_PID] * 2, [R10_CID] * 2)
    for i, row in enumerate(s["rows"]):
        assert text.iloc[i].to_dict() == cells[i]
        assert all(cells[i][k] == ("" if row[k] is None else row[k]) for k in R10_TEXT)
        for k in R10_LISTS:
            if row[k] is None:
                assert cells[i][k] == ""
            else:
                assert cells[i][k] == json.dumps(row[k], separators=(",", ":"), allow_nan=False)
                assert json.loads(cells[i][k]) == row[k]
        for k in R10_INTS:
            assert cells[i][k] == ("" if row[k] is None else str(row[k]))
            assert math.isnan(numeric.loc[i, k]) if row[k] is None else numeric.loc[i, k] == row[k]
        for k in R10_FLOATS:
            if row[k] is None:
                assert cells[i][k] == "" and math.isnan(numeric.loc[i, k])
            else:
                assert float(cells[i][k]) == row[k] and numeric.loc[i, k] == row[k]


def test_t7_export_payloads_routes_selection_dynamics_beside_the_five_legacy_payloads_with_a_byte_linked_digest(
        tmp_path, monkeypatch):
    s = _r10_stage(tmp_path, monkeypatch, pio.design_descriptor(_cfg("full"), "full"))
    calls, written, planned = _r10_payloads(s, monkeypatch), [], []

    def placeholder(out_dir, staging, did, records):
        written.append((out_dir, staging, did, records is s["records"]))
        path = out_dir / R10D_CSV
        path.write_bytes(b"export_dev_summary\n")
        return pdb.file_sha256(path)

    def null_plan(out_dir, staging, did, records):
        planned.append((out_dir, staging, did, records is s["records"]))
        path = out_dir / R10N_CSV
        path.write_bytes(b"export_null_plan_summary\n")
        return pdb.file_sha256(path)

    monkeypatch.setattr(pio, "export_dev_summary", placeholder)
    monkeypatch.setattr(pio, "export_null_plan_summary", null_plan)
    shas = pio.export_payloads(s["out"], s["staging"], s["did"], s["records"])
    tree = _tree(s["out"])
    assert sorted(shas) == sorted(tree) == sorted([*R10_NAMES, R10_CSV, R10D_CSV, R10N_CSV])
    assert all(shas[name] == hashlib.sha256(data).hexdigest() for name, data in tree.items())
    assert tree[R10D_CSV] == b"export_dev_summary\n" and written == [(tmp_path / "out", s["staging"], s["did"], True)]
    assert tree[R10N_CSV] == b"export_null_plan_summary\n"
    assert planned == [(tmp_path / "out", s["staging"], s["did"], True)]
    assert [c for c in calls if isinstance(c, str)] == list(R10_LEGACY)
    assert [(*c[:4], c[4] is s["records"]) for c in calls if isinstance(c, tuple)] == [
        ("export_selection_dynamics", s["out"], s["staging"], s["did"], True)]
    assert [entry[0] for entry in s["log"]] == ["HOLD", "ALT"]
    assert tree[R10_CSV].split(b"\n", 1)[0] == ",".join(R10_HEADER).encode()
    assert {str(p) for p, _ in s["saves"]} == {str(s["out"] / "issues.csv"), str(s["out"] / R10_CSV)}
    assert pdb.canon(s["records"]) == s["frozen"] and _tree(s["staging"]) == s["tree"]


def test_historical_export_payloads_keeps_exactly_the_five_legacy_payloads_without_the_selection_dynamics_writer(
        tmp_path, monkeypatch):
    desc = pio.design_descriptor(pio.load_config(pio.REPO_ROOT / "configs" / "pca_info_online.yaml"), "smoke")
    assert desc["schema_version"] == pio.SCHEMA_VERSION and "allocation" not in desc
    s = _r10_stage(tmp_path, monkeypatch, desc)
    calls = _r10_payloads(s, monkeypatch)
    shas = pio.export_payloads(s["out"], s["staging"], s["did"], s["records"])
    tree = _tree(s["out"])
    assert sorted(shas) == sorted(tree) == sorted(R10_NAMES)
    assert all(shas[name] == hashlib.sha256(data).hexdigest() for name, data in tree.items())
    assert calls == list(R10_LEGACY) and s["log"] == []
    assert [str(p) for p, _ in s["saves"]] == [str(s["out"] / "issues.csv")]


R10D_CSV = "dev_summary.csv"
R10D_HEADER = ("design_id,setup_id,application,dev_id,prior_status,candidate_kind,d,multiplier,policy_label,"
               "policy_rule_id,policy_id,dev_calibration_id,calibration_id,family,J,RMST,h_dev,r_dev,cal_alarms,"
               "n_dev_null,n_dev_alt,s2_common,s2_candidate,s2_dev,selected,dev_null_key,dev_null_sha256,"
               "dev_alt_key,dev_alt_sha256,setup_phase_digest,dev_phase_digest,cal_phase_digest").split(",")
R10D_INTS = ("d", "multiplier", "r_dev", "cal_alarms", "n_dev_null", "n_dev_alt")
R10D_FLOATS = ("J", "RMST", "h_dev", "s2_common", "s2_candidate", "s2_dev")
R10D_TEXT = tuple(k for k in R10D_HEADER if k not in (*R10D_INTS, *R10D_FLOATS, "selected"))
R10D_DEPTHS = (1, 2, 4, 8, 16, 20)
R10D_SID = "5" * 16
R10D_TRAPS = ("dev_choices", "_dev_candidate", "nonoracle_scan", "oracle_scan", "calibrate_nonoracle",
              "calibrate_oracle", "_score_requests", "score_path_batch", "path_scores", "exact_scores",
              "direction_information", "direction_draws", "null_returns", "population_frame", "dev_library_block",
              "dev_library_cache", "dev_qbar", "best_sets", "setup_phase", "dev_phase", "cal_phase",
              "null_plan_phase", "hold_phase", "alt_phase", "partition", "guarded_partition", "_write_atomic")


def _r10d_trap(name, hits):
    def trap(*args, **kwargs):
        hits.append(name)
        raise AssertionError(f"the dev_summary export reached {name}")
    return trap


def _r10d_stage(tmp_path, monkeypatch, factor):
    c = _cal_groups(tmp_path, monkeypatch, factor)
    desc, did, staging = _design("smoke"), c["did"], c["staging"](f"dev-summary-{factor}")
    cal, name, out = c["run"](staging), pdb.canon([ARM, 239, 0]), tmp_path / "out"
    records = pio._lineage(staging, desc, did, "NULL_PLAN")
    dev, prior, real = records["DEV"], pio._verify_partition, pio.pipelines.save_fair_csv
    sealed, reads, saves, hits = {pdb.canon(row["key"]): row for row in dev["partitions"]}, [], [], []
    assert pio.design_id(desc) == did and list(records) == ["SETUP", "DEV", "CAL"] and records["CAL"] == cal
    assert cal["derived"] == c["expected"](("PRIMARY",) if factor == 1 else ("PRIMARY", "S2_DEV"))
    assert desc["science"]["dev"]["d_grid"] == list(R10D_DEPTHS) and desc["science"]["dev"]["s2_grid"] == list(GRID)
    assert sorted((row["key"][0], row["n_rows"]) for row in dev["partitions"]) == sorted(
        [("DEV_NULL", 39)] + [("DEV_ALT", 4)] * 4 + [("DEV_LIB", 8)] * 4)

    def read(path, ident, up, key):
        reads.append(list(key))
        row = sealed.get(pdb.canon(list(key)))
        if row is None:
            return prior(path, ident, up, key)
        if (str(path), ident, pdb.canon(up)) != (str(staging), did, pdb.canon(dev["upstream"])):
            hits.append("_verify_partition")
            raise AssertionError(f"the sealed DEV partition {key} was read under another staging, design or lineage")
        n_rows = row["n_rows"]
        if key[0] == "DEV_LIB":
            q = np.arange(n_rows * 20, dtype=np.float64).reshape(n_rows, 20)
            return row["sha256"], n_rows, {"q": q / (160.0 * (FAMILIES.index(key[5]) + 1))}
        return row["sha256"], n_rows, {"Y": np.zeros((n_rows, 250, 20))}

    def fair(frame, path):
        saves.append((path, list(frame.columns)))
        real(frame, path)

    out.mkdir()
    monkeypatch.setattr(pio, "_verify_partition", read)
    monkeypatch.setattr(pio.pipelines, "save_fair_csv", fair)
    for fn in R10D_TRAPS:
        monkeypatch.setattr(pio, fn, _r10d_trap(fn, hits))
    return {"desc": desc, "did": did, "staging": staging, "records": records, "out": out, "rows": c["rows"],
            "cell": dev["derived"]["setups"][name]["RESIDUAL"], "reads": reads, "saves": saves, "hits": hits,
            "seen": _canary(monkeypatch), "frozen": pdb.canon(records), "tree": _tree(staging)}


def _r10d_expected(d, factor):
    desc, records, cell = d["desc"], d["records"], d["cell"]
    choice, campaign = cell["choices"], desc["campaign"]
    parts = {pdb.canon(row["key"]): row for row in records["DEV"]["partitions"]}
    null_key = pdb.canon(["DEV_NULL", campaign, ARM, 239, 0])
    status = "S2_DEV_EQUALS_COMMON" if factor == 1 else "S2_DEV_DISTINCT"
    joined = {(row["setup_id"], row["policy_id"]): cid for cid, row in records["CAL"]["derived"]["thresholds"].items()}
    assert (choice["d_dev"], choice["s2_dev"], cell["s2_common"], cell["multiplier"]) == (1, factor * PRIOR, PRIOR,
                                                                                          factor)
    assert cell["s2_status"] == status and cell["setup_id"] == R10D_SID
    assert cell["dev_id"] == records["DEV"]["derived"]["dev_ids"][pdb.canon([ARM, 239, 0, "RESIDUAL"])]
    assert [c["d"] for c in choice["d_candidates"]] == list(R10D_DEPTHS)
    assert [c["s2"] for c in choice["s2_candidates"]] == [m * PRIOR for m in GRID]
    prefix = pio.policy_rule(desc, "FIXED_DEV_PREFIX")["policy_rule_id"]

    def identity(rule, subset, s2):
        return pdb.sha16({"policy_rule_id": rule, "subset": subset, "prior": pio.DEV_PRIOR, "s2": s2})

    candidates = []
    for c in choice["d_candidates"]:
        pid = identity(prefix, list(range(2, 2 + c["d"])), PRIOR)
        candidates.append(({"candidate_kind": "DEPTH", "d": c["d"], "multiplier": None,
                            "policy_label": "FIXED_DEV_PREFIX", "policy_rule_id": prefix, "policy_id": pid,
                            "J": c["J"], "s2_candidate": PRIOR, "selected": c["d"] == 1}, c))
    for m, c in zip(GRID, choice["s2_candidates"]):
        for label in P_CONF:
            rule = pio.policy_rule(desc, label, s2_sensitivity=m != 1)["policy_rule_id"]
            pid = identity(rule, cell["policies"]["PRIMARY"][label]["subset"], m * PRIOR)
            assert m not in (1, factor) or pid == d["rows"]["PRIMARY" if m == 1 else "S2_DEV"][label][0]
            candidates.append(({"candidate_kind": "S2_MULTIPLIER", "d": None, "multiplier": m,
                                "policy_label": label, "policy_rule_id": rule, "policy_id": pid, "J": c["J"],
                                "s2_candidate": m * PRIOR, "selected": m == factor}, c["policies"][label]))
    rows = []
    for fields, scored in candidates:
        provisional = pdb.sha16({"setup_id": R10D_SID, "dev_null_sha": parts[null_key]["sha256"],
                                 "policy_id": fields["policy_id"], "rule": "GE", "n": 39, "h": scored["h"],
                                 "r": scored["r"], "alarms": scored["alarms"]})
        for family in FAMILIES:
            alt_key = pdb.canon(["DEV_ALT", campaign, ARM, 239, 0, family])
            row = {"design_id": d["did"], "setup_id": R10D_SID, "application": "RESIDUAL", "dev_id": cell["dev_id"],
                   "prior_status": status, **fields, "dev_calibration_id": provisional,
                   "calibration_id": joined.get((R10D_SID, fields["policy_id"])), "family": family,
                   "RMST": scored["rmst_by_family"][family], "h_dev": scored["h"], "r_dev": scored["r"],
                   "cal_alarms": scored["alarms"], "n_dev_null": 39, "n_dev_alt": 4, "s2_common": PRIOR,
                   "s2_dev": factor * PRIOR, "dev_null_key": null_key, "dev_null_sha256": parts[null_key]["sha256"],
                   "dev_alt_key": alt_key, "dev_alt_sha256": parts[alt_key]["sha256"],
                   **{p.lower() + "_phase_digest": records[p]["phase_digest"] for p in ("SETUP", "DEV", "CAL")}}
            assert sorted(row) == sorted(R10D_HEADER)
            rows.append({k: row[k] for k in R10D_HEADER})
    assert sorted({row["dev_calibration_id"] for row in rows}) == cell["dev_calibration_ids"]
    return rows


@pytest.mark.parametrize("factor", [1, 16])
def test_t7_dev_summary_writer_exports_depth_provenance_and_s2_candidates_joined_to_effective_cal_ids(
        tmp_path, monkeypatch, factor):
    d = _r10d_stage(tmp_path, monkeypatch, factor)
    expected, path, again = _r10d_expected(d, factor), d["out"] / R10D_CSV, tmp_path / "again"
    parts = {pdb.canon(row["key"]): row for row in d["records"]["DEV"]["partitions"]}
    again.mkdir()
    sha = pio.export_dev_summary(d["out"], d["staging"], d["did"], d["records"])
    data = path.read_bytes()
    assert sha == hashlib.sha256(data).hexdigest() == pdb.file_sha256(path) and _tree(d["out"]) == {R10D_CSV: data}
    assert [(str(p), columns) for p, columns in d["saves"]] == [(str(path), R10D_HEADER)]
    assert pio.export_dev_summary(again, d["staging"], d["did"], d["records"]) == sha
    assert _tree(again) == {R10D_CSV: data} and len(d["saves"]) == 2
    assert d["hits"] == d["seen"] == [] and pdb.canon(d["records"]) == d["frozen"] and _tree(d["staging"]) == d["tree"]
    assert {key[0] for key in d["reads"]} <= {"DEV_LIB", "DEV_NULL", "DEV_ALT", "CAL_NULL", "frame", "fit"}
    assert not any(token in data for token in (b"qbar", b"mask", b"path_index"))
    header, *body = csv.reader(io.StringIO(data.decode("utf-8"), newline=""))
    assert header == R10D_HEADER and data.endswith(b"\n") and b"\r" not in data
    assert len(body) == len(expected) == len(R10D_DEPTHS) * len(FAMILIES) + len(GRID) * len(P_CONF) * len(FAMILIES)
    assert len(expected) == 72 and all(len(fields) == len(header) for fields in body)
    cells = [dict(zip(header, fields)) for fields in body]
    text = pd.read_csv(path, dtype=str, keep_default_na=False)
    numeric = pd.read_csv(path, float_precision="round_trip")
    for i, row in enumerate(expected):
        assert text.iloc[i].to_dict() == cells[i]
        assert {k: cells[i][k] for k in R10D_TEXT} == {k: "" if row[k] is None else row[k] for k in R10D_TEXT}
        assert cells[i]["selected"] == str(row["selected"]) and bool(numeric.loc[i, "selected"]) is row["selected"]
        for k in R10D_INTS:
            assert cells[i][k] == ("" if row[k] is None else str(row[k]))
            assert math.isnan(numeric.loc[i, k]) if row[k] is None else numeric.loc[i, k] == row[k]
        for k in R10D_FLOATS:
            assert float(cells[i][k]) == row[k] and numeric.loc[i, k] == row[k]
    depth = [c for c in cells if c["candidate_kind"] == "DEPTH"]
    mult = [c for c in cells if c["candidate_kind"] == "S2_MULTIPLIER"]
    grain = {(c["candidate_kind"], c["d"], c["multiplier"], c["policy_label"], c["family"]) for c in cells}
    assert len(grain) == len(cells) == len(depth) + len(mult)
    assert [(int(c["d"]), c["family"]) for c in depth] == list(itertools.product(R10D_DEPTHS, FAMILIES))
    assert [(int(c["multiplier"]), c["policy_label"], c["family"]) for c in mult] == list(
        itertools.product(GRID, P_CONF, FAMILIES))
    assert {(c["multiplier"], c["policy_label"], c["calibration_id"]) for c in depth} == {("", "FIXED_DEV_PREFIX", "")}
    assert {c["d"] for c in mult} == {""} and len({c["dev_calibration_id"] for c in depth}) == len(R10D_DEPTHS)
    assert [c["selected"] for c in depth] == [str(k == 1) for k, _ in itertools.product(R10D_DEPTHS, FAMILIES)]
    assert [c["selected"] for c in mult] == [str(m == factor) for m, _, _ in itertools.product(GRID, P_CONF, FAMILIES)]
    assert {(c["dev_id"], c["prior_status"], float(c["s2_common"]), float(c["s2_dev"])) for c in cells} == {
        (d["cell"]["dev_id"], "S2_DEV_EQUALS_COMMON" if factor == 1 else "S2_DEV_DISTINCT", PRIOR, factor * PRIOR)}
    for block, n in ((depth, len(FAMILIES)), (mult, len(P_CONF) * len(FAMILIES))):
        for start in range(0, len(block), n):
            members = block[start:start + n]
            assert len({c["J"] for c in members}) == 1
            assert float(members[0]["J"]) == math.fsum(float(c["RMST"]) for c in members) / n
    thresholds = d["records"]["CAL"]["derived"]["thresholds"]
    group = {variant: {cid for cid, row in thresholds.items()
                       if row["policy_id"] in {pid for pid, _ in d["rows"][variant].values()}}
             for variant in ("PRIMARY", "S2_DEV")}
    assert {m: {c["calibration_id"] for c in mult if c["multiplier"] == str(m)} for m in GRID} == {
        m: group["PRIMARY"] if m == 1 else group["S2_DEV"] if m == factor else {""} for m in GRID}
    assert {c["calibration_id"] for c in cells} - {""} == set(thresholds)
    assert len(thresholds) == len(group["PRIMARY"] | group["S2_DEV"]) == (3 if factor == 1 else 6)
    common = [c for c in mult if c["multiplier"] == "1"]
    assert {(c["selected"], c["calibration_id"] in group["PRIMARY"]) for c in common} == {(str(factor == 1), True)}
    for c in cells:
        if c["calibration_id"]:
            joined = thresholds[c["calibration_id"]]
            assert (joined["setup_id"], joined["policy_id"]) == (c["setup_id"], c["policy_id"])
        null, alt = json.loads(c["dev_null_key"]), json.loads(c["dev_alt_key"])
        assert (pdb.canon(null), pdb.canon(alt)) == (c["dev_null_key"], c["dev_alt_key"])
        assert null == ["DEV_NULL", d["desc"]["campaign"], ARM, 239, 0] and alt == ["DEV_ALT", *null[1:], c["family"]]
        assert (parts[c["dev_null_key"]]["sha256"], parts[c["dev_alt_key"]]["sha256"]) == (
            c["dev_null_sha256"], c["dev_alt_sha256"])
    [sample] = [c for c in mult if (c["multiplier"], c["policy_label"], c["family"]) == (str(factor), P_CONF[2],
                                                                                       FAMILIES[3])]
    witness = {"setup_id": sample["setup_id"], "dev_null_sha": sample["dev_null_sha256"],
               "policy_id": sample["policy_id"], "rule": "GE", "n": int(sample["n_dev_null"]),
               "h": float(sample["h_dev"]), "r": int(sample["r_dev"]), "alarms": int(sample["cal_alarms"])}
    blob = json.dumps(witness, sort_keys=True, separators=(",", ":")).encode()
    assert sample["dev_calibration_id"] == hashlib.sha256(blob).hexdigest()[:16]
    assert (sample["selected"], sample["policy_id"]) == ("True", d["rows"]["S2_DEV"][P_CONF[2]][0])
    assert (float(sample["RMST"]), float(sample["J"]), sample["calibration_id"] in group["S2_DEV"]) == (58.0, 14.0, True)


def test_t7_export_payloads_routes_dev_summary_through_its_writer_with_a_byte_linked_digest(tmp_path, monkeypatch):
    d, again = _r10d_stage(tmp_path, monkeypatch, 16), tmp_path / "again"
    later = {"NULL_PLAN": {"status": "PLAN_ADEQUATE", "n_hold": 200, "plan_id": "9" * 64},
             "HOLD": {"null_checks": {}}, "ALT": {}}
    records = {**d["records"], **{p: {"design_id": d["did"], "phase": p, "derived": derived,
                                      "phase_digest": hashlib.sha256(f"r10d-{p}".encode()).hexdigest()}
                                  for p, derived in later.items()}}
    frozen, calls, real = pdb.canon(records), [], getattr(pio, "export_dev_summary", None)

    def placeholder(name, filename):
        def write(out_dir, *args, **kwargs):
            calls.append(name)
            target = out_dir / filename
            target.write_bytes(f"{name}\n".encode())
            return pdb.file_sha256(target)
        return write

    def summary(out_dir, staging, did, given):
        calls.append(("export_dev_summary", out_dir, staging, did, given))
        return real(out_dir, staging, did, given)

    for name, filename in {**R10_LEGACY, "export_selection_dynamics": R10_CSV,
                           "export_null_plan_summary": R10N_CSV}.items():
        monkeypatch.setattr(pio, name, placeholder(name, filename))
    monkeypatch.setattr(pio, "export_dev_summary", summary, raising=False)
    shas = pio.export_payloads(d["out"], d["staging"], d["did"], records)
    assert R10D_CSV in shas
    data = (d["out"] / R10D_CSV).read_bytes()
    assert shas[R10D_CSV] == hashlib.sha256(data).hexdigest()
    assert shas[R10N_CSV] == pdb.file_sha256(d["out"] / R10N_CSV)
    assert [(*c[:4], c[4] is records) for c in calls if isinstance(c, tuple)] == [
        ("export_dev_summary", d["out"], d["staging"], d["did"], True)]
    again.mkdir()
    assert real(again, d["staging"], d["did"], d["records"]) == shas[R10D_CSV] and _tree(again) == {R10D_CSV: data}
    assert d["hits"] == d["seen"] == [] and pdb.canon(records) == frozen and _tree(d["staging"]) == d["tree"]


def test_historical_design_refuses_the_t7_dev_summary_writer_before_any_read_or_output(tmp_path, monkeypatch):
    desc = pio.design_descriptor(pio.load_config(pio.REPO_ROOT / "configs" / "pca_info_online.yaml"), "smoke")
    did, out, hits = pio.design_id(desc), tmp_path / "out", []
    staging = pio.open_staging(tmp_path / "log", desc, False)
    out.mkdir()
    assert desc["schema_version"] == pio.SCHEMA_VERSION != SCHEMA and pio._staged_design(staging)[0] == did
    for name in ("_verify_partition", "_partition_rows", "_load_phase", "_lineage"):
        monkeypatch.setattr(pio, name, _r10d_trap(name, hits))
    monkeypatch.setattr(pio.pipelines, "save_fair_csv", _r10d_trap("save_fair_csv", hits))
    with pytest.raises(ValueError):
        pio.export_dev_summary(out, staging, did, _r8_records(did))
    assert hits == [] and _tree(out) == {} and sorted(p.name for p in staging.iterdir()) == ["design.json"]


R10N_CSV = "null_plan_summary.csv"
R10N_HEADER = ("design_id,setup_id,application,record_kind,prior,prior_status,policy_label,policy_id,calibration_id,"
               "peer_policy_label,peer_policy_id,peer_calibration_id,plan_id,n_plan,m,alpha,eps,eps_v,eta,beta,k,b,c,"
               "D_plus,delta_abs_plus,F_plus,n_eq,n_eq_status,n_v,n_v_status,n_req,n_req_status,n_hold,n_min,n_cap,"
               "at_cap,status,raw_plan_status,z_a,z_eq,z_b,z_v,null_plan_key,null_plan_sha256,setup_phase_digest,"
               "dev_phase_digest,cal_phase_digest,null_plan_phase_digest").split(",")
R10N_INTS = ("n_plan", "m", "k", "b", "c", "n_eq", "n_v", "n_req", "n_hold", "n_min", "n_cap")
R10N_FLOATS = ("alpha", "eps", "eps_v", "eta", "beta", "D_plus", "delta_abs_plus", "F_plus", "z_a", "z_eq", "z_b",
               "z_v")
R10N_TEXT = tuple(k for k in R10N_HEADER if k not in (*R10N_INTS, *R10N_FLOATS, "at_cap"))
R10N_CAPPED = "PLAN_CAPPED_EXPECT_INCONCLUSIVE"
R10N_MARGINS = {"COMMON": (9, 10, 11), "S2_DEV": (12, 13, 14)}
R10N_ORIENTED = {"COMMON": ((9, 10), (9, 11)), "S2_DEV": ((12, 13), (12, 14))}
R10N_FULL = {"finite": (16, PLAN_SPANS, False, PLAN_MARGINS, PLAN_DISCORDANT),
             "alias": (1, {j: PLAN_SPANS[j] for j in range(3)}, False, PLAN_MARGINS, PLAN_DISCORDANT),
             "mixed": (16, {j: [(0, 130)] for j in (3, 4, 5)}, False,
                       {"COMMON": (0, 0, 0), "S2_DEV": (130, 130, 130)}, dict.fromkeys(PLAN_CIDS, ((0, 0), (0, 0)))),
             "equal_cap": (16, PLAN_SPANS, True, PLAN_MARGINS, PLAN_DISCORDANT)}
R10N_STATES = {"finite": ("PLAN_ADEQUATE", "PLAN_ADEQUATE", "False", "FINITE"),
               "alias": ("PLAN_ADEQUATE", "PLAN_ADEQUATE", "False", "FINITE"),
               "mixed": (R10N_CAPPED, R10N_CAPPED, "True", "INFINITE"),
               "equal_cap": ("PLAN_ADEQUATE", R10N_CAPPED, "True", "FINITE")}
R10N_TRAPS = ("setup_phase", "dev_phase", "cal_phase", "null_plan_phase", "hold_phase", "alt_phase", "open_staging",
              "partition", "guarded_partition", "phase_record", "_write_atomic", "require_budget", "charge_cpu",
              "_score_requests", "nonoracle_scan", "oracle_scan", "calibrate_nonoracle", "calibrate_oracle",
              "direction_information", "direction_draws", "null_returns", "population_frame", "path_scores",
              "score_path_batch", "_bootstrap_indices", "_staged_hold_cells", "_staged_descriptive_rows")
R10N_PILOT_TRAPS = ("_partition_rows", "_load_phase", "_lineage", "plan_holdout", "_null_plan_derived",
                    "_null_plan_alarms", "cp_bounds", "tango_interval")
R10N_FAULTS = ("plan_id", "partition_sha256", "partition_n_rows", "swapped_columns")


def _r10n_size(value):
    return "INFINITE" if value is None else "FINITE"


def _r10n_kernel(real):
    def kernel(counts, alpha, m, eps, eps_v, beta, eta, n_min, n_cap):
        details = real(counts, alpha, m, eps, eps_v, beta, eta, n_min, n_cap)[2]
        assert details["n_req"] is not None and details["n_req"] < n_cap
        return n_cap, "PLAN_ADEQUATE", {**details, "n_req": n_cap}
    return kernel


def _r10n_groups(tmp_path, monkeypatch, factor):
    p = _null_plan_groups(tmp_path, monkeypatch, factor)
    record = p["run"]()
    records = pio._lineage(p["staging"], p["desc"], p["did"], "HOLD")
    assert list(records) == ["SETUP", "DEV", "CAL", "NULL_PLAN"] and records["NULL_PLAN"] == record
    assert [row["key"] for row in record["partitions"]] == [NULL_PLAN_KEY] and record["derived"] == p["derived"]
    _, n_rows, arrays = pio._verify_partition(p["staging"], p["did"], record["upstream"], NULL_PLAN_KEY)
    assert (n_rows, set(arrays)) == (200, {"alarm"}) and np.array_equal(arrays["alarm"], p["alarm"])
    assert p["seen"] == p["oracle"] == []
    for entries in (*p["log"].values(), p["guard"], p["reads"]):
        entries.clear()
    return {**p, "records": records, "verified": arrays["alarm"]}


def _r10n_full(tmp_path, monkeypatch, case):
    factor, spans, equal = R10N_FULL[case][:3]
    desc, alias = pio.design_descriptor(_cfg("full"), "full"), factor == 1
    did, name = pio.design_id(desc), pdb.canon([ARM, 239, 0])
    groups = ("COMMON",) if alias else ("COMMON", "S2_DEV")
    assert (desc["mode"], pio._plan_applies(desc), pio.partition_plan(desc)["NULL_PLAN"]) == (
        "full", True, [NULL_PLAN_KEY])
    if equal:
        monkeypatch.setattr(pio, "plan_holdout", _r10n_kernel(pio.plan_holdout))
    policies = {"PRIMARY": {}, "GAMMA_M": {}, "S2_DEV": {}}
    for variant, m in (("PRIMARY", 1), ("S2_DEV", factor)):
        for label in P_CONF:
            rule = pio.policy_rule(desc, label, s2_sensitivity=m != 1)["policy_rule_id"]
            subset = list(range(2, 22)) if label == "FULL_K" else None
            policies[variant][label] = pio._dev_row(rule, "RUNNABLE", subset, m * PRIOR)
    cell = {"setup_id": R10_SID, "s2_status": T7_STATUS[alias], "s2_common": PRIOR, "multiplier": factor,
            "policies": policies}
    thresholds, ids = {}, {}
    for g in groups:
        for i, label in enumerate(P_CONF):
            base = {"setup_id": R10_SID, "policy_id": policies[T7_VARIANT[g]][label]["policy_id"], "n_cal": 10000,
                    "maxima_sha256": hashlib.sha256(f"r10n-{g}-{label}".encode()).hexdigest()}
            ids.setdefault(g, {})[label] = cid = pdb.sha16({**base, "rule": "GE"})
            thresholds[cid] = {**base, "h": T7_H[g][i], "r": 500, "alarms": 500}
    cal_rows = sorted(({"key": key, "sha256": hashlib.sha256(pdb.canon(key).encode()).hexdigest(), "n_rows": 10000}
                       for key in _cal(desc)[:len(groups)]), key=lambda row: pdb.canon(row["key"]))
    derived = {"SETUP": {"setups": {name: {"applications": {"RESIDUAL": {"setup_id": R10_SID}}}}},
               "DEV": {"setups": {name: {"RESIDUAL": cell}}}, "CAL": {"rule": pio.CAL_RULE, "thresholds": thresholds}}
    records = {}
    for phase in pio.PHASES[:3]:
        records[phase] = _t7p_record(did, phase, records, cal_rows if phase == "CAL" else [], derived[phase])
    staging, alarm = pio.open_staging(tmp_path / "log", desc, False), _alarm(3 * len(groups), spans)
    upstream = {p: r["phase_digest"] for p, r in records.items()}
    with monkeypatch.context() as mp:
        mp.setattr(pio, "_lineage", lambda path, design, ident, phase: dict(records))
        pio.partition(staging, "NULL_PLAN", dict(upstream), list(NULL_PLAN_KEY), lambda: {"alarm": alarm.copy()})
    rows = pio._partition_rows(staging, did, upstream, [list(NULL_PLAN_KEY)])
    plan = pio._null_plan_derived(desc, records["CAL"]["phase_digest"], ids, alarm)
    assert pio._check_plan(desc, plan, [NULL_PLAN_KEY]) is None and rows[0]["n_rows"] == 2000
    records["NULL_PLAN"] = _t7p_record(did, "NULL_PLAN", records, rows, plan)
    return {"desc": desc, "did": did, "staging": staging, "records": records, "ids": ids, "alarm": alarm}


def _r10n_expected(desc, did, records, ids, alarm):
    plan, sealed, name = desc["null_plan"], records["NULL_PLAN"]["derived"], pdb.canon([ARM, 239, 0])
    cell, alpha = records["DEV"]["derived"]["setups"][name]["RESIDUAL"], desc["science"]["parameters"]["alpha"]
    sid = records["SETUP"]["derived"]["setups"][name]["applications"]["RESIDUAL"]["setup_id"]
    groups = list(ids)
    effective = [(g, label) for g in groups for label in P_CONF]
    assert groups == ["COMMON", "S2_DEV"][:len(groups)] and cell["setup_id"] == sid and plan["m"] == 3
    assert alarm.dtype == np.bool_ and alarm.shape == (plan["n_plan"], len(effective))
    column = {e: alarm[:, j].tolist() for j, e in enumerate(effective)}
    cid = {e: ids[e[0]][e[1]] for e in effective}
    pid = {e: cell["policies"][T7_VARIANT[e[0]]][e[1]]["policy_id"] for e in effective}
    margins = {e: sum(column[e]) for e in effective}
    oriented = {(g, peer): (sum(a and not z for a, z in zip(column[g, P_CONF[0]], column[g, peer])),
                            sum(z and not a for a, z in zip(column[g, P_CONF[0]], column[g, peer])))
                for g in groups for peer in P_CONF[1:]}
    pairs = {f"{cid[g, P_CONF[0]]}|{cid[g, peer]}": {"b": b, "c": c} for (g, peer), (b, c) in oriented.items()}
    counts = {"n": plan["n_plan"], "pairs": pairs, "alarms": {cid[e]: margins[e] for e in effective}}
    n_hold, raw, details = pio.plan_holdout(counts, alpha, 3, plan["eps"], plan["eps_v"], plan["beta"], plan["eta"],
                                            plan["n_min"], plan["n_cap"])
    at_cap = n_hold == plan["n_cap"]
    status = R10N_CAPPED if desc["mode"] == "full" and at_cap else raw
    content = {"cal_digest": records["CAL"]["phase_digest"], "calibration_ids": [[*e, cid[e]] for e in effective],
               "counts": counts, "details": details, "raw_plan_status": raw, "at_cap": at_cap, "status": status,
               "n_hold": n_hold}
    assert sealed == {"status": status, "n_hold": n_hold,
                      "plan_id": hashlib.sha256(pdb.canon(content).encode()).hexdigest()}
    assert tuple(details[z] for z in ("z_a", "z_eq", "z_b", "z_v")) == tuple(
        float(norm.isf(q)) for q in (alpha / 3, 0.1, 0.2, 0.05))
    shared = {"design_id": did, "setup_id": sid, "application": "RESIDUAL", "prior_status": cell["s2_status"],
              "plan_id": sealed["plan_id"], "n_plan": plan["n_plan"], "m": 3, "alpha": alpha, "eps": plan["eps"],
              "eps_v": plan["eps_v"], "eta": plan["eta"], "beta": plan["beta"], "n_req": details["n_req"],
              "n_req_status": _r10n_size(details["n_req"]), "n_hold": n_hold, "n_min": plan["n_min"],
              "n_cap": plan["n_cap"], "at_cap": at_cap, "status": status, "raw_plan_status": raw,
              **{z: details[z] for z in ("z_a", "z_eq", "z_b", "z_v")}, "null_plan_key": pdb.canon(NULL_PLAN_KEY),
              "null_plan_sha256": records["NULL_PLAN"]["partitions"][0]["sha256"],
              **{p.lower() + "_phase_digest": records[p]["phase_digest"] for p in pio.PHASES[:4]}}
    rows = []
    for g in groups:
        info = (g, P_CONF[0])
        for label in P_CONF:
            e = (g, label)
            policy = details["policies"][cid[e]]
            rows.append({**dict.fromkeys(R10N_HEADER), **shared, "record_kind": "POLICY", "prior": g,
                         "policy_label": label, "policy_id": pid[e], "calibration_id": cid[e], "k": margins[e],
                         "F_plus": policy["F_plus"], "n_v": policy["n_v"], "n_v_status": _r10n_size(policy["n_v"])})
        for peer in P_CONF[1:]:
            e = (g, peer)
            pair = details["pairs"][f"{cid[info]}|{cid[e]}"]
            rows.append({**dict.fromkeys(R10N_HEADER), **shared, "record_kind": "PAIR", "prior": g,
                         "policy_label": P_CONF[0], "policy_id": pid[info], "calibration_id": cid[info],
                         "peer_policy_label": peer, "peer_policy_id": pid[e], "peer_calibration_id": cid[e],
                         "b": oriented[e][0], "c": oriented[e][1], "D_plus": pair["D_plus"],
                         "delta_abs_plus": pair["delta_abs_plus"], "n_eq": pair["n_eq"],
                         "n_eq_status": _r10n_size(pair["n_eq"])})
    return rows, margins, oriented


def _r10n_write(monkeypatch, staging, did, records, out, allowed=(pdb.canon(NULL_PLAN_KEY),), extra=()):
    reads, saves, hits, real_read, real_save = [], [], [], pio._verify_partition, pio.pipelines.save_fair_csv
    frozen, tree, sha, failure = pdb.canon(records), _tree(staging), None, None

    def read(path, ident, up, key):
        reads.append(list(key))
        if pdb.canon(list(key)) not in allowed:
            hits.append("_verify_partition")
            raise AssertionError(f"the null_plan_summary export read the partition {key}")
        return real_read(path, ident, up, key)

    def fair(frame, path):
        saves.append((str(path), list(frame.columns)))
        real_save(frame, path)

    with monkeypatch.context() as mp:
        for name in (*R10N_TRAPS, *extra):
            mp.setattr(pio, name, _r10d_trap(name, hits))
        for name in ("SeedSequence", "default_rng"):
            mp.setattr(np.random, name, _r10d_trap(name, hits))
        mp.setattr(pio, "_verify_partition", read)
        mp.setattr(pio.pipelines, "save_fair_csv", fair)
        try:
            sha = pio.export_null_plan_summary(out, staging, did, records)
        except pdb.PartitionMismatch as exc:
            failure = exc
    assert hits == [] and pdb.canon(records) == frozen and _tree(staging) == tree
    return sha, failure, reads, saves


def _r10n_check(path, data, expected):
    head, body = data.split(b"\n", 1)
    header, *fields = csv.reader(io.StringIO(data.decode("utf-8"), newline=""))
    assert header == R10N_HEADER and head == ",".join(R10N_HEADER).encode() and data.endswith(b"\n")
    assert b"\r" not in data and len(fields) == len(expected) and all(len(f) == len(header) for f in fields)
    assert not any(token in body for token in (b"NaN", b"nan", b"None", b"null", b"inf"))
    cells = [dict(zip(header, f)) for f in fields]
    text = pd.read_csv(path, dtype=str, keep_default_na=False)
    numeric = pd.read_csv(path, float_precision="round_trip")
    assert list(text.columns) == list(numeric.columns) == R10N_HEADER
    for i, row in enumerate(expected):
        assert list(row) == R10N_HEADER and text.iloc[i].to_dict() == cells[i]
        assert {k: cells[i][k] for k in R10N_TEXT} == {k: "" if row[k] is None else row[k] for k in R10N_TEXT}
        assert cells[i]["at_cap"] == ("" if row["at_cap"] is None else str(row["at_cap"]))
        for k in R10N_INTS:
            assert cells[i][k] == ("" if row[k] is None else str(row[k]))
            assert math.isnan(numeric.loc[i, k]) if row[k] is None else numeric.loc[i, k] == row[k]
        for k in R10N_FLOATS:
            if row[k] is None:
                assert cells[i][k] == "" and math.isnan(numeric.loc[i, k])
            else:
                assert float(cells[i][k]) == row[k] and numeric.loc[i, k] == row[k]
    return cells


@pytest.mark.parametrize("factor", [1, 16], ids=["alias", "distinct"])
def test_t7_null_plan_summary_writer_exports_policy_and_pair_rows_of_the_verified_staged_alarms_as_one_fair_csv(
        tmp_path, monkeypatch, factor):
    g, out, again = _r10n_groups(tmp_path, monkeypatch, factor), tmp_path / "out", tmp_path / "again"
    out.mkdir()
    again.mkdir()
    rows, margins, oriented = _r10n_expected(g["desc"], g["did"], g["records"], g["ids"], g["verified"])
    groups, path = list(g["ids"]), out / R10N_CSV
    assert groups == ["COMMON", "S2_DEV"][:1 if factor == 1 else 2]
    assert margins == {(grp, label): k for grp in groups for label, k in zip(P_CONF, R10N_MARGINS[grp])}
    assert oriented == {(grp, peer): bc for grp in groups for peer, bc in zip(P_CONF[1:], R10N_ORIENTED[grp])}
    sha, failure, reads, saves = _r10n_write(monkeypatch, g["staging"], g["did"], g["records"], out)
    data = path.read_bytes()
    assert failure is None and sha == hashlib.sha256(data).hexdigest() == pdb.file_sha256(path)
    assert _tree(out) == {R10N_CSV: data} and saves == [(str(path), R10N_HEADER)]
    assert reads and {pdb.canon(key) for key in reads} == {pdb.canon(NULL_PLAN_KEY)}
    assert g["log"]["score"] == g["log"]["scan"] == g["guard"] == g["oracle"] == g["seen"] == []
    assert not any(token in data for token in (b"mask", b"path_index", b"first_"))
    cells = _r10n_check(path, data, rows)
    assert [c["record_kind"] for c in cells] == ["POLICY", "POLICY", "POLICY", "PAIR", "PAIR"] * len(groups)
    assert {c["m"] for c in cells} == {"3"} and len({c["calibration_id"] for c in cells}) == 3 * len(groups)
    assert {(c["n_req_status"], c["n_req"], c["n_hold"], c["at_cap"], c["raw_plan_status"], c["status"])
            for c in cells} == {("INFINITE", "", "400", "True", R10N_CAPPED, R10N_CAPPED)}
    assert {(c["record_kind"], c["n_eq_status"], c["n_v_status"]) for c in cells} == {
        ("POLICY", "", "INFINITE"), ("PAIR", "INFINITE", "")}
    assert {c["plan_id"] for c in cells} == {g["records"]["NULL_PLAN"]["derived"]["plan_id"]}
    assert _r10n_write(monkeypatch, g["staging"], g["did"], g["records"], again)[0] == sha
    assert _tree(again) == {R10N_CSV: data}


@pytest.mark.parametrize("case", list(R10N_FULL))
def test_t7_full_null_plan_summary_keeps_finite_and_infinite_sizes_and_the_raw_kernel_status_beside_the_sealed_cap(
        tmp_path, monkeypatch, case):
    f, out = _r10n_full(tmp_path, monkeypatch, case), tmp_path / "out"
    out.mkdir()
    margins_by_group, discordant = R10N_FULL[case][3:]
    record, path, groups = f["records"]["NULL_PLAN"], out / R10N_CSV, list(f["ids"])
    _, n_rows, arrays = pio._verify_partition(f["staging"], f["did"], record["upstream"], NULL_PLAN_KEY)
    assert (n_rows, set(arrays), arrays["alarm"].dtype) == (2000, {"alarm"}, np.bool_)
    assert np.array_equal(arrays["alarm"], f["alarm"]) and record["partitions"][0]["n_rows"] == 2000
    rows, margins, oriented = _r10n_expected(f["desc"], f["did"], f["records"], f["ids"], arrays["alarm"])
    assert margins == {(grp, label): k for grp in groups for label, k in zip(P_CONF, margins_by_group[grp])}
    assert oriented == {(grp, peer): bc for grp in groups for peer, bc in zip(P_CONF[1:], discordant[grp])}
    sha, failure, reads, saves = _r10n_write(monkeypatch, f["staging"], f["did"], f["records"], out)
    data = path.read_bytes()
    assert failure is None and sha == hashlib.sha256(data).hexdigest() and _tree(out) == {R10N_CSV: data}
    assert saves == [(str(path), R10N_HEADER)] and {pdb.canon(key) for key in reads} == {pdb.canon(NULL_PLAN_KEY)}
    cells = _r10n_check(path, data, rows)
    raw, status, at_cap, need = R10N_STATES[case]
    n_hold = record["derived"]["n_hold"]
    assert record["derived"]["status"] == status and len(cells) == 5 * len(groups)
    assert {(c["raw_plan_status"], c["status"], c["at_cap"], c["n_req_status"], c["m"]) for c in cells} == {
        (raw, status, at_cap, need, "3")}
    assert (at_cap == "True") is (n_hold == 20000) and {c["n_hold"] for c in cells} == {str(n_hold)}
    assert {c["n_req"] for c in cells} == {"" if need == "INFINITE" else str(n_hold)}
    infinite = {(c["prior"], c["record_kind"]) for c in cells if "INFINITE" in (c["n_eq_status"], c["n_v_status"])}
    assert infinite == ({("S2_DEV", "POLICY")} if case == "mixed" else set())
    assert {(c["setup_id"], c["prior_status"]) for c in cells} == {(R10_SID, T7_STATUS[case == "alias"])}


@pytest.mark.parametrize("factor", [16, 1], ids=["distinct", "alias"])
def test_t7_pilot_null_plan_summary_emits_one_not_applicable_row_with_scoped_identity_and_no_partition_read(
        tmp_path, monkeypatch, factor):
    s, out = _t7p_staged(tmp_path, monkeypatch, factor), tmp_path / "out"
    out.mkdir()
    records, path = s["records"], out / R10N_CSV
    assert (records["NULL_PLAN"]["derived"], records["NULL_PLAN"]["partitions"]) == ({"status": "NOT_APPLICABLE"}, [])
    assert s["desc"]["null_plan"] is None and pio._plan_applies(s["desc"]) is False
    digests = {p.lower() + "_phase_digest": records[p]["phase_digest"] for p in pio.PHASES[:4]}
    row = {**dict.fromkeys(R10N_HEADER), "design_id": s["did"], "setup_id": T7P_SID, "application": "RESIDUAL",
           "record_kind": "NOT_APPLICABLE", "status": "NOT_APPLICABLE", **digests}
    sha, failure, reads, saves = _r10n_write(monkeypatch, s["staging"], s["did"], records, out, (), R10N_PILOT_TRAPS)
    data = path.read_bytes()
    assert failure is None and reads == [] and sha == hashlib.sha256(data).hexdigest() == pdb.file_sha256(path)
    assert _tree(out) == {R10N_CSV: data} and saves == [(str(path), R10N_HEADER)]
    [cell] = _r10n_check(path, data, [row])
    assert [k for k in R10N_HEADER if cell[k]] == ["design_id", "setup_id", "application", "record_kind", "status",
                                                   *digests]


@pytest.mark.parametrize("factor", [1, 16], ids=["alias", "distinct"])
def test_t7_null_plan_summary_refuses_a_resealed_plan_id_or_forged_alarm_evidence_as_partition_mismatch(
        tmp_path, monkeypatch, factor):
    g = _r10n_groups(tmp_path, monkeypatch, factor)
    did, sealed, alarm = g["did"], g["records"]["NULL_PLAN"], g["verified"]
    for fault in R10N_FAULTS:
        records, staging, out = json.loads(pdb.canon(g["records"])), g["staging"], tmp_path / f"out-{fault}"
        null = records["NULL_PLAN"]
        row = null["partitions"][0]
        if fault == "plan_id":
            null["derived"]["plan_id"] = hashlib.sha256(b"r10n-forged-plan").hexdigest()
        elif fault == "partition_sha256":
            row["sha256"] = hashlib.sha256(b"r10n-forged-alarm").hexdigest()
        elif fault == "partition_n_rows":
            row["n_rows"] -= 1
        else:
            staging = tmp_path / "forged" / "staging" / did[:16]
            shutil.copytree(g["staging"], staging)
            stem = pio._partition_path(staging, did, null["upstream"], NULL_PLAN_KEY)
            swapped = alarm[:, [1, 0, *range(2, alarm.shape[1])]]
            payload, n_rows = pio._npz_payload({"alarm": swapped})
            sidecar = json.loads(stem.with_suffix(".json").read_text(encoding="utf-8"))
            sidecar["payload_sha256"] = row["sha256"] = hashlib.sha256(payload).hexdigest()
            stem.with_suffix(".npz").write_bytes(payload)
            stem.with_suffix(".json").write_text(pdb.canon(sidecar) + "\n", encoding="utf-8")
            assert n_rows == 200 and not np.array_equal(swapped, alarm)
            assert pio._verify_partition(staging, did, null["upstream"], NULL_PLAN_KEY)[0] == row["sha256"]
        null["phase_digest"] = pio._phase_digest(did, "NULL_PLAN", null["upstream"], null["partitions"], null["derived"])
        assert pdb.canon(null) != pdb.canon(sealed)
        out.mkdir()
        sha, failure, _, saves = _r10n_write(monkeypatch, staging, did, records, out)
        assert (sha, saves, _tree(out)) == (None, [], {}) and isinstance(failure, pdb.PartitionMismatch), fault


def test_t7_export_payloads_routes_null_plan_summary_through_its_writer_with_a_byte_linked_digest(
        tmp_path, monkeypatch):
    f, out, again = _r10n_full(tmp_path, monkeypatch, "finite"), tmp_path / "out", tmp_path / "again"
    out.mkdir()
    again.mkdir()
    later = {"HOLD": {"null_checks": {}}, "ALT": {}}
    records = {**f["records"], **{p: {"design_id": f["did"], "phase": p, "derived": derived,
                                      "phase_digest": hashlib.sha256(f"r10n-{p}".encode()).hexdigest()}
                                  for p, derived in later.items()}}
    frozen, tree, calls = pdb.canon(records), _tree(f["staging"]), []
    real = getattr(pio, "export_null_plan_summary", None)

    def placeholder(name, filename):
        def write(out_dir, *args, **kwargs):
            calls.append(name)
            target = out_dir / filename
            target.write_bytes(f"{name}\n".encode())
            return pdb.file_sha256(target)
        return write

    def summary(out_dir, staging, did, given):
        calls.append(("export_null_plan_summary", out_dir, staging, did, given))
        return real(out_dir, staging, did, given)

    writers = {**R10_LEGACY, "export_selection_dynamics": R10_CSV, "export_dev_summary": R10D_CSV}
    for name, filename in writers.items():
        monkeypatch.setattr(pio, name, placeholder(name, filename))
    monkeypatch.setattr(pio, "export_null_plan_summary", summary, raising=False)
    shas = pio.export_payloads(out, f["staging"], f["did"], records)
    produced = _tree(out)
    assert sorted(shas) == sorted(produced) == sorted([*R10_NAMES, R10_CSV, R10D_CSV, R10N_CSV])
    assert all(shas[name] == hashlib.sha256(data).hexdigest() for name, data in produced.items())
    assert [c for c in calls if isinstance(c, str)] == list(writers)
    assert [(*c[:4], c[4] is records) for c in calls if isinstance(c, tuple)] == [
        ("export_null_plan_summary", out, f["staging"], f["did"], True)]
    assert produced[R10N_CSV].split(b"\n", 1)[0] == ",".join(R10N_HEADER).encode()
    assert real(again, f["staging"], f["did"], f["records"]) == shas[R10N_CSV]
    assert _tree(again) == {R10N_CSV: produced[R10N_CSV]}
    assert pdb.canon(records) == frozen and _tree(f["staging"]) == tree


def test_historical_design_never_routes_or_admits_the_t7_null_plan_summary_writer(tmp_path, monkeypatch):
    desc = pio.design_descriptor(pio.load_config(pio.REPO_ROOT / "configs" / "pca_info_online.yaml"), "smoke")
    assert desc["schema_version"] == pio.SCHEMA_VERSION != SCHEMA and "allocation" not in desc
    s, hits, refused = _r10_stage(tmp_path, monkeypatch, desc), [], tmp_path / "refused"
    calls = _r10_payloads(s, monkeypatch)
    with monkeypatch.context() as mp:
        mp.setattr(pio, "export_null_plan_summary", _r10d_trap("export_null_plan_summary", hits), raising=False)
        shas = pio.export_payloads(s["out"], s["staging"], s["did"], s["records"])
    assert sorted(shas) == sorted(_tree(s["out"])) == sorted(R10_NAMES) and calls == list(R10_LEGACY) and hits == []
    refused.mkdir()
    with monkeypatch.context() as mp:
        for name in ("_verify_partition", "_partition_rows", "_load_phase", "_lineage", "plan_holdout",
                     "_null_plan_derived"):
            mp.setattr(pio, name, _r10d_trap(name, hits))
        mp.setattr(pio.pipelines, "save_fair_csv", _r10d_trap("save_fair_csv", hits))
        with pytest.raises(ValueError):
            pio.export_null_plan_summary(refused, s["staging"], s["did"], s["records"])
    assert hits == [] and _tree(refused) == {} and sorted(p.name for p in s["staging"].iterdir()) == ["design.json"]


def test_t7_finalize_publishes_eight_csv_payloads_and_resumes_a_renamed_publication_before_final_without_rebuild(
        tmp_path, monkeypatch):
    p = _pub_stage(tmp_path, monkeypatch, "csv")
    did, records, names = p["did"], p["records"], sorted([*R10_NAMES, R10_CSV, R10D_CSV, R10N_CSV])
    before, calls, trips, real_write = _tree(p["staging"]), [], [], pio._write_atomic
    private = (b"realization", b"mask", b"path_index", b"first_", b"I_joint", b".npz")

    def canon(obj):
        return json.dumps(obj, sort_keys=True, separators=(",", ":"))

    def frame(ident, given, name, bump):
        rows = [{"design_id": ident, "payload": name, "alt_phase_digest": given["ALT"]["phase_digest"],
                 "value": (i + bump) / 8} for i in range(3)]
        return pd.DataFrame(rows, columns=["design_id", "payload", "alt_phase_digest", "value"])

    def build(temp, ident, given):
        calls.append(ident)
        assert canon(given) == canon(records) and [x.name for x in temp.iterdir()] == [".owner.json"]
        for name in names:
            pio.pipelines.save_fair_csv(frame(ident, given, name, 0), temp / name)
        return {"wall_seconds": 0.25}

    def tripwire(path, data):
        if path == p["final"]:
            trips.append((p["out"].is_dir(), p["temp"].exists(), p["final"].exists()))
            raise _Stop
        return real_write(path, data)

    with monkeypatch.context() as mp:
        mp.setattr(pio, "_write_atomic", tripwire)
        with pytest.raises(_Stop):
            pio.finalize(p["staging"], p["out"], p["authority"], build)
    sealed = _tree(p["out"])
    assert trips == [(True, False, False)] and calls == [did] and not p["final"].exists()
    assert sorted(x.name for x in tmp_path.iterdir()) == ["log", "out"] and _tree(p["staging"]) == before
    assert len(set(names)) == 8 and sorted(sealed) == sorted([*names, "manifest.json", "summary.md", "telemetry.json"])
    shas, data = {name: hashlib.sha256(sealed[name]).hexdigest() for name in names}, sealed["manifest.json"]
    [row], digests = records["SETUP"]["partitions"], {}
    for phase in pio.PHASES:
        r = records[phase]
        pairs = sorted([canon(x["key"]), x["sha256"]] for x in r["partitions"])
        body = {"design_id": did, "phase": phase, "upstream": digests, "partitions": pairs, "derived": r["derived"]}
        assert r["upstream"] == digests and r["phase_digest"] == hashlib.sha256(canon(body).encode()).hexdigest()
        assert r["partitions"] == ([row] if phase == "SETUP" else [])
        digests = {**digests, phase: r["phase_digest"]}
    dev_ids, thresholds = {canon([ARM, 239, 0]): "1" * 16}, records["CAL"]["derived"]["thresholds"]
    assert (records["DEV"]["derived"]["dev_ids"], records["NULL_PLAN"]["derived"]) == (
        dev_ids, {"status": "NOT_APPLICABLE"})
    real = {"design_id": did, "phase_digests": {**digests, "NULL_PLAN": "NOT_APPLICABLE"}, "dev_ids": dev_ids,
            "thresholds_sha": hashlib.sha256(canon(thresholds).encode()).hexdigest(), "plan_id": None,
            "n_hold": None, "payloads": shas}
    rid = hashlib.sha256(canon(real).encode()).hexdigest()
    local = hashlib.sha256(canon({"design_id": did, "key": row["key"], "upstream": {}}).encode()).hexdigest()
    payloads = {**{n: {"status": "PUBLISHED", "sha256": s} for n, s in shas.items()},
                f"partitions/{local}.npz": {"status": "LOCAL_HASHED_ONLY", "sha256": row["sha256"]}}
    manifest = json.loads(data)
    assert data == (canon(manifest) + "\n").encode() and sealed["telemetry.json"] == b'{"wall_seconds":0.25}\n'
    assert manifest == {"status": "COMPLETE", "design_id": did, "design_descriptor": p["desc"], "realization_id": rid,
                        "realization_descriptor": real, "authority": p["authority"], "payloads": payloads}
    for name in names:
        assert sealed[name].startswith(b"design_id,payload,alt_phase_digest,value\n") and did.encode() in sealed[name]
        assert rid.encode() not in sealed[name] and not any(token in sealed[name] for token in private)
    stale = p["out"] / R10D_CSV
    pio.pipelines.save_fair_csv(frame(did, records, R10D_CSV, 1), stale)
    assert stale.read_bytes() != sealed[R10D_CSV]
    with pytest.raises(pdb.PartitionMismatch, match="disagrees"):
        pio.finalize(p["staging"], p["out"], p["authority"], _rebuild)
    assert _tree(p["out"]) == {**sealed, R10D_CSV: stale.read_bytes()} and _tree(p["staging"]) == before
    assert not p["final"].exists() and calls == [did]
    stale.write_bytes(sealed[R10D_CSV])
    record = {"status": "PUBLISHED", "design_id": did, "realization_id": rid,
              "manifest_sha256": hashlib.sha256(data).hexdigest()}
    written = (canon(record) + "\n").encode()
    assert pio.finalize(p["staging"], p["out"], p["authority"], _rebuild) == record
    assert p["final"].read_bytes() == written and _tree(p["out"]) == sealed and calls == [did]
    assert _tree(p["staging"]) == {**before, "phases/FINAL.json": written}
    assert pio.finalize(p["staging"], p["out"], p["authority"], _rebuild) == record and _tree(p["out"]) == sealed
    with monkeypatch.context() as mp:
        c = _pub_stage(tmp_path / "clean", mp, "csv")
        assert (c["did"], canon(c["records"]), c["authority"]) == (did, canon(records), p["authority"])
        assert pio.finalize(c["staging"], c["out"], c["authority"], build) == record
    assert _tree(c["out"]) == sealed and c["final"].read_bytes() == written and calls == [did, did]


A2_SETUP = [ARM, 239, 0]


def _a2_inputs(mode):
    rng = np.random.default_rng(239)
    V, lam = np.linalg.qr(rng.standard_normal((239, 239)))[0], np.geomspace(16.0, 0.05, 239)
    frame = {"V": V, "lam": lam, "mean": np.zeros(239)}
    fit = {"V": V, "lam": 1.25 * lam, "mean": np.full(239, 0.01)}
    return pio.design_descriptor(_cfg(mode), mode), frame, fit, rng.standard_normal((1000, 239))


@pytest.mark.parametrize("mode, role", [("full", "ALT"), ("pilot", "DEV_ALT")])
def test_t7_setup_bundle_and_direction_information_admit_the_accepted_t7_descriptor_as_a_gaussian_proxy(
        monkeypatch, mode, role):
    desc, frame, fit, rows = _a2_inputs(mode)
    calls, universe = [], list(range(2, 22))

    def fitted(X_fit, K):
        calls.append((X_fit is rows, K, type(K)))
        return fit

    monkeypatch.setattr(pio, "fit_record", fitted)
    bundle = pio.setup_bundle(desc, frame, rows, list(A2_SETUP))
    metadata, did = bundle["metadata"], pio.design_id(desc)
    basis, fit_hash = pdb.array_sha256(*frame.values()), pdb.array_sha256(*fit.values())
    entry = metadata["applications"].get("RESIDUAL")
    identity = {"design_id": did, "arm": ARM, "N": 239, "fit_id": 0, "application": "RESIDUAL",
                "universe_pcs": universe, "basis_sha": basis, "fit_hash": fit_hash}
    assert calls == [(True, 20, int)] and all(bundle["fit"][k] is fit[k] for k in fit)
    assert metadata == {"design_id": did, "setup": A2_SETUP, "basis_sha": basis, "fit_hash": fit_hash,
                        "information_basis": "GAUSSIAN_PROXY", "applications": {"RESIDUAL": entry}}
    head, geometry = entry["head"], entry["head"]["geometry"]
    assert entry["universe"] == universe and entry["setup_id"] == pdb.sha16(identity)
    assert (head["status"], head["kappa_geo"], geometry["support"]) == ("GEOMETRY_ALIGNED", 0.8, [2, 3, 4, 5])
    assert sorted(map(tuple, geometry["signs"])) == sorted(itertools.product((-1, 1), repeat=4))
    assert geometry["all_I_E_positive"] is True and "delta" not in geometry
    profiles = [geometry[k] for k in ("I_E", "I_P4", "f_E", "f_pop")]
    assert all(len(v) == 16 and all(map(math.isfinite, v)) for v in profiles)
    key = ("meta", desc["campaign"], *A2_SETUP, role, "F_HEAD_RESIDUAL", CAPS[mode][role] - 1)
    info = pio.direction_information(desc, frame, bundle["fit"], list(A2_SETUP), "RESIDUAL", key)
    q = np.asarray(info["q"])
    assert (info["status"], info["family"], info["support"]) == ("SUPPORTED", "F_HEAD_RESIDUAL", [2, 3, 4, 5])
    assert info["oracle_basis"] == "ORACLE_DIAGONAL_GAUSSIAN_PROXY" and q.shape == (20,) and np.isfinite(q).all()
    assert (q >= 0).all() and math.isfinite(info["I_joint"]) and info["I_joint"] > 0


@pytest.mark.parametrize("forge", ["gaussian_arm", "market_application"])
def test_t7_setup_guard_refuses_a_forged_t7_setup_or_application_before_any_fit_draw_or_projection(
        monkeypatch, forge):
    desc, frame, fit, rows = _a2_inputs("full")
    setup = ["FITTED_LW_GAUSSIAN", 239, 0] if forge == "gaussian_arm" else list(A2_SETUP)
    desc["scope"]["setups"] = [setup]
    if forge == "market_application":
        desc["scope"]["applications"], desc["science"]["applications"]["MARKET"] = ["RESIDUAL", "MARKET"], [1, 20]
    key, hits = ("meta", desc["campaign"], *setup, "ALT", "F_HEAD_RESIDUAL", 0), []
    for name in ("fit_record", "head_geometry", "direction_draws", "population_drift", "projection_diagnostics"):
        monkeypatch.setattr(pio, name, _r8_trap(name, hits))
    calls = ((pio.setup_bundle, (desc, frame, rows, setup)), (pio._setup_metadata, (desc, frame, fit, setup)),
             (pio.direction_information, (desc, frame, fit, setup, "RESIDUAL", key)))
    for call, args in calls:
        with pytest.raises(ValueError):
            call(*args)
    assert hits == []
