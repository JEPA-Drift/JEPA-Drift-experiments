import copy
import types

import numpy as np
import pytest

from experiments import jepa_gaussian_profile as prof
from experiments import jepa_gaussian_state as state


def pilot():
    return copy.deepcopy(prof.PILOT)


def test_pilot_arithmetic_is_exact():
    v = prof.pilot_volumes(pilot())
    assert (v["paths"], v["path_days"], v["encoded_days"], v["day_views"], v["context_calls"]) == (
        1078, 269500, 270500, 541000, 8656)
    assert v["train_batches"] == [63] * 8 + [62] * 8 and v["fits"] == 2
    assert v["role_paths"] == {"DEV_NULL": 200, "DEV_ALT": 80, "CAL": 199, "HOLD_NULL": 399, "ALT": 200}
    assert (prof.calls(250), prof.calls(1000), prof.calls(1000, 1), prof.calls(1000, 256)) == (8, 32, 2000, 8)


@pytest.mark.parametrize("path,value", [(("horizon",), 251), (("paths", "CAL"), 198), (("days", "READOUT_FIT"), 999),
                                        (("batch_days",), 32), (("max_epochs",), 100), (("n",), 32)])
def test_altered_volumes_are_refused(path, value):
    spec = pilot()
    *keys, last = path
    target = spec
    for k in keys:
        target = target[k]
    target[last] = value
    with pytest.raises(prof.ProfileError):
        prof.pilot_volumes(spec)


def test_profile_config_is_bounded_and_isolated():
    cfg = {"seeds": {"root": 1, "fit_ids": [0], "network_seed": 1}, "modes": {"pilot": pilot(), "qualification": {}}}
    spec = prof.profile_config(cfg)["modes"]
    assert list(spec) == ["profile"] and cfg["modes"]["pilot"] == prof.PILOT
    spec = spec["profile"]
    assert spec["max_epochs"] == 1 and spec["paths"]["DEV_NULL"] == 3 and spec["paths"]["HOLD_NULL"] == 1
    assert prof.bounds(spec) == {"train_steps": 16, "inference_days_b64": 2000, "micro_days": 1000}
    for bad in ({**spec, "max_epochs": 2}, {**spec, "paths": {**spec["paths"], "DEV_NULL": 5}}):
        with pytest.raises(prof.ProfileError):
            prof.bounds(bad)


def test_meter_wraps_and_restores():
    ns, m = types.SimpleNamespace(f=lambda x: x + 1), prof.Meter()
    original = ns.f
    with m.wrap("p", [(ns, "f")]):
        assert ns.f(1) == 2 and ns.f(2) == 3
    assert ns.f is original and m.t["p.f"][0] == 2 and m.last["p.f"] == 3


def test_forward_hook_counts_two_same_day_views_and_lot_invariance():
    from experiments import jepa_gaussian_data as data
    from jepadrift.jepa import gaussian_adapter as ga
    X = data.draw_path(data.population(32), 70, seed=7, mode="profile", role="DEV_NULL")[0]
    s, b = ga.fit_preprocessor(X)
    net = ga.build_network({"d_model": 64, "heads": 4, "layers": 3, "ffn": 256, "d": 8, "pred_hidden": 128}, [1, 2, 3])
    net.eval().requires_grad_(False)
    ref = None
    for size in (64, 1, 256):
        with prof.counted(net, 32) as box:
            out = ga.extract(net, X, s, b, batch_size=size)
        assert prof.expect(box, prof.calls(70, size), 140) == {"calls": prof.calls(70, size), "views": 140, "foreign": 0}
        ref = out if ref is None else ref
        assert all(np.allclose(a, r, **prof.TOL) for a, r in zip(out, ref))
    with prof.counted(net, 31) as box:
        ga.extract(net, X[:3], s, b)
    with pytest.raises(prof.ProfileError):
        prof.expect(box, 2, 6)


def test_projection_formulas_caps_and_canonical_document():
    obs = {"disk": {"checkpoint_bytes": 1000, "readout_json": 100, "record_fixed": 10, "per_path": 1, "csv_row": 2,
                    "export_rows": 50},
           "memory": {"cgroup_peak_bytes": 4000, "self_maxrss_bytes": 1, "children_maxrss_bytes": 0}}
    t = {"train.total": [1, 3.0, 3.0], "train.draw_path": [2, 1.0, 1.0], "dev.total": [1, 3.0, 6.0],
         "hold.total": [1, 1.0, 1.0]}
    for name in prof.REQUIRED_TIMINGS:
        t.setdefault(name, [1, 0.0, 0.0])
    doc = prof.document({"sources_sha256": "a" * 64}, obs, prof.pilot_volumes(pilot()), t)
    for invalid in ({k: v for k, v in t.items() if k != "hold.total"}, {**t, "hold.total": [1, float("nan"), 1]}):
        with pytest.raises(prof.ProfileError):
            prof.document({}, obs, prof.pilot_volumes(pilot()), invalid)
    ph = doc["projection"]["phases"]
    assert [ph[p]["cpu_seconds"] for p in ("TRAIN", "DEV", "CAL", "HOLD", "ALT")] == [802, 280, 199, 399, 200]
    assert ph["DEV"]["wall_seconds"] == 560 and doc["projection"]["total"]["phase_json_bytes"] == 72968
    assert doc["proposed_budget"] == {"cpu_seconds": 2820, "wall_seconds": 3539, "ram_bytes": 443808,
                                      "disk_bytes": 225054, "cpu_jobs": 1, "gpus": 0}
    obs["memory"]["self_maxrss_bytes"] = 5000
    bigger = prof.document({}, obs, prof.pilot_volumes(pilot()), t)
    assert bigger["proposed_budget"]["ram_bytes"] == doc["proposed_budget"]["ram_bytes"] + 1500
    assert state.valid_budget({**doc["proposed_budget"], "profile_sha256": "0" * 64})
    raw = prof.cli._blob(doc)
    assert raw == (state.canon(doc) + "\n").encode() and b"/home" not in raw and b"profile_sha256" not in raw
    assert doc["schema"] == "jepa_gaussian/resource_profile/1" and doc["projection"]["fits"] == 2
