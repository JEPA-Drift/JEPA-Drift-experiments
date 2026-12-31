from __future__ import annotations

import json
import math

import numpy as np
import pandas as pd
import pytest

from experiments import r4_ia_student_eval as ev
from jepadrift.monitors import r4_ia_student as kernel

REGISTRY = ev.Registry(entropy=8675309, prefix=ev.PREFIX, sha256="0" * 64)


def _cohort(name, start, stop):
    return ev.Cohort(name, name, start, stop)


def _outcomes(times, hits):
    times, hits = np.array(times, dtype=np.int64), np.array(hits, dtype=bool)
    crossings = kernel.Crossings(times=times, hits=hits, maxima=np.zeros(times.shape))
    return ev.outcome_frame(range(times.shape[1]), crossings)


def _scale(world, role, base, component):
    draws = ev.component_rng(REGISTRY, world, role, base, component).chisquare(7.0, 250)
    return np.sqrt(5.0 / draws)[:, None]


def _gaussian(world, role, base):
    return ev.component_rng(REGISTRY, world, role, base, "gaussian").standard_normal((250, 20))


@pytest.fixture
def small(monkeypatch):
    monkeypatch.setattr(ev, "CAL_SIZE", {"shared": 41, "independent": 23})
    monkeypatch.setattr(ev, "HOLD_SIZE", {name: 13 for name in ev.WORLDS})
    monkeypatch.setattr(ev, "ALT_SIZE", {"shared": 7, "independent": 5})
    monkeypatch.setattr(ev, "PILOT_SIZE", {"CAL": 21, "HOLD": 5, "ALT": 3})


def test_registry_requires_exact_identity(tmp_path):
    good = {"entropy_hex": ev.ENTROPY_HEX, "namespace": ev.NAMESPACE, "namespace_prefix": list(ev.PREFIX)}
    path = tmp_path / "registry.json"
    path.write_text(json.dumps(good))
    assert ev.load_registry(path).entropy == 0xF91AC7C818F445E983D54F00844B97D0
    for change in (
        {"entropy_hex": "0" * 32},
        {"namespace": "other"},
        {"namespace_prefix": [20261231, 4, True, 21]},
        {"namespace_prefix": [20261231, 4, 1]},
    ):
        path.write_text(json.dumps({**good, **change}))
        with pytest.raises(ValueError, match="registry"):
            ev.load_registry(path)
    path.write_text('{"entropy_hex": 1, "entropy_hex": 2}')
    with pytest.raises(ValueError, match="duplicate"):
        ev.load_registry(path)


def test_spawn_keys_are_exact_and_isolated():
    key = ev.spawn_key(REGISTRY, "independent", "HOLD", 9, "v_scale")
    assert key == (20261231, 4, 1, 21, 2, 0, 0, 2, 5, 9, 2)
    assert ev.spawn_key(REGISTRY, "transfer", "HOLD", 0, "signs")[4:] == (3, 0, 0, 1, 5, 0, 3)
    first = {
        ev.component_rng(REGISTRY, world, role, base, component).integers(2**63)
        for world in ev.WORLDS
        for role in ev.ROLES
        for base in range(3)
        for component in ev.COMPONENTS
    }
    assert len(first) == 4 * 6 * 3 * 4
    for base in (-1, True, 1.0, 2**32):
        with pytest.raises(ValueError):
            ev.spawn_key(REGISTRY, "shared", "CAL", base, "gaussian")


def test_training_role_and_entropy_isolation():
    key = ev.spawn_key(REGISTRY, "shared", "FIT", 0, "gaussian")
    assert key[5:7] == (0, 0)
    other = (*key[:5], 1, *key[6:])
    sequence = np.random.SeedSequence(REGISTRY.entropy, spawn_key=other)
    baseline = _gaussian("shared", "FIT", 0)
    assert not np.array_equal(
        baseline, np.random.default_rng(sequence).standard_normal((250, 20))
    )
    assert not np.array_equal(baseline, _gaussian("shared", "DEV", 0))
    reseeded = REGISTRY._replace(entropy=REGISTRY.entropy + 1)
    rng = ev.component_rng(reseeded, "shared", "FIT", 0, "gaussian")
    assert not np.array_equal(baseline, rng.standard_normal((250, 20)))


def test_records_ignore_batch_and_draw_order():
    cohort = _cohort("CAL", 3, 10)
    whole = ev.calibrate_cohort(REGISTRY, "shared", cohort, batch=128)
    chunked = ev.calibrate_cohort(REGISTRY, "shared", cohort, batch=2)
    pd.testing.assert_frame_equal(whole, chunked, check_exact=True)
    forward = ev.draw_null(REGISTRY, "transfer", "HOLD", [0, 1, 2])
    backward = ev.draw_null(REGISTRY, "transfer", "HOLD", [2, 1, 0])
    np.testing.assert_array_equal(forward, backward[::-1])


def test_alternative_shifts_only_x_from_day_one():
    shifted, twin = ev.draw_alternative(REGISTRY, "shared", "ALT", [0, 5])
    np.testing.assert_array_equal(twin, ev.draw_null(REGISTRY, "shared", "ALT", [0, 5]))
    np.testing.assert_array_equal(shifted[:, :, 4:], twin[:, :, 4:])
    shift = shifted[:, :, :4] - twin[:, :, :4]
    np.testing.assert_allclose(np.abs(shift), math.sqrt(0.125), rtol=0, atol=1e-12)
    np.testing.assert_array_equal(np.sign(shift), np.sign(shift[:, :1, :]).repeat(250, axis=1))
    for world in ("transfer", "variance"):
        with pytest.raises(ValueError, match="no alternative"):
            ev.draw_alternative(REGISTRY, world, "ALT", [0])


def test_variance_schedule_is_inclusive():
    base = _gaussian("variance", "HOLD", 4) * _scale("variance", "HOLD", 4, "x_scale")
    path = ev.draw_null(REGISTRY, "variance", "HOLD", [4])[0]
    expected = base.copy()
    expected[80:144] *= 1.5
    np.testing.assert_array_equal(path, expected)
    for day, changed in ((80, False), (81, True), (144, True), (145, False)):
        assert np.array_equal(path[day - 1], base[day - 1]) == (not changed)


def test_block_scales_follow_the_world_law():
    laws = {"shared": "x_scale", "independent": "v_scale", "transfer": "v_scale"}
    for world, v_component in laws.items():
        expected = _gaussian(world, "HOLD", 2)
        expected[:, :4] *= _scale(world, "HOLD", 2, "x_scale")
        expected[:, 4:] *= _scale(world, "HOLD", 2, v_component)
        np.testing.assert_array_equal(ev.draw_null(REGISTRY, world, "HOLD", [2])[0], expected)


def test_cutoff_rank_ties_and_empty_rank():
    assert ev.calibration_cutoff(np.arange(18.0)) == (0, ev.NO_CROSSING)
    assert ev.calibration_cutoff(np.arange(19.0)[::-1]) == (1, 18.0)
    assert ev.calibration_cutoff(np.arange(39.0)) == (2, 37.0)
    tied = np.array([0.0] * 36 + [5.0] * 3)
    assert ev.calibration_cutoff(tied) == (2, 5.0)
    assert not (tied > 5.0).any()
    for bad in (np.array([]), np.array([1.0, np.nan]), np.arange(19)):
        with pytest.raises(ValueError):
            ev.calibration_cutoff(bad)


def test_day_250_alarm_is_not_censoring():
    scores = np.zeros((3, 2, 250))
    scores[:, 0, 249] = 2.0
    crossings = kernel.first_crossings(scores, np.array([1.0, 2.0, ev.NO_CROSSING]))
    frame = ev.outcome_frame(range(2), crossings)
    ev.check_outcomes(frame, _cohort("HOLD", 0, 2))
    table = ev.arm_table("shared", {"HOLD": frame}).set_index("arm")
    assert table["hits_day_250"].to_dict() == {"marginal": 1, "conditional": 0, "gaussian": 0}
    assert table["censored"].to_dict() == {"marginal": 1, "conditional": 2, "gaussian": 2}
    assert (table["mean_capped_time"] == 250.0).all()
    daily = ev.daily_table("shared", {"HOLD": frame})
    assert len(daily) == 3 * 250
    assert daily.loc[daily["hits"] > 0, ["arm", "day", "hits"]].values.tolist() == [
        ["marginal", 250, 1]
    ]


def test_base_ids_must_be_complete_unique_and_ordered():
    ev.check_bases(np.arange(2, 6), 2, 6)
    for bad, message in (
        ([2, 3, 3, 5], "duplicate"),
        ([2, 3, 5], "missing"),
        ([2, 4, 3, 5], "missing"),
        ([2, 3, 4, 5, 6], "missing"),
        ([2.0, 3.0, 4.0, 5.0], "integer"),
    ):
        with pytest.raises(ValueError, match=message):
            ev.check_bases(np.array(bad), 2, 6)


def test_malformed_records_are_rejected():
    cohort = _cohort("CAL", 0, 2)
    frame = pd.DataFrame({"base": [0, 1], **{arm: [1.0, 2.0] for arm in kernel.ARMS}})
    ev.check_maxima(frame, cohort)
    with pytest.raises(ValueError, match="finite"):
        ev.check_maxima(frame.assign(marginal=[1.0, np.inf]), cohort)
    with pytest.raises(ValueError, match="columns"):
        ev.check_maxima(frame.drop(columns="gaussian"), cohort)
    outcome = _outcomes([[250, 3]] * 3, [[False, True]] * 3)
    ev.check_outcomes(outcome, cohort)
    with pytest.raises(ValueError, match="censored"):
        ev.check_outcomes(outcome.assign(time_marginal=[249, 3]), cohort)
    with pytest.raises(ValueError, match="range"):
        ev.check_outcomes(outcome.assign(time_marginal=[250, 0]), cohort)


def test_threshold_artifact_is_bound_to_digest_world_and_identity(tmp_path):
    maxima = np.arange(16384.0)
    frame = pd.DataFrame({arm: maxima for arm in kernel.ARMS})
    cutoffs = ev.arm_cutoffs(frame)
    assert cutoffs.tolist() == [15565.0] * 3
    payload = ev.threshold_payload(REGISTRY, "independent", cutoffs)
    path = tmp_path / "thresholds.json"

    def load(content, world="independent", registry=REGISTRY):
        path.write_text(json.dumps(content))
        return ev.load_thresholds(path, ev._sha256(path.read_bytes()), registry, world)

    np.testing.assert_array_equal(load(payload), cutoffs)
    with pytest.raises(ValueError, match="digest"):
        ev.load_thresholds(path, "0" * 64, REGISTRY, "independent")
    for change in ({"role": 5}, {"stop": 16383}, {"stage": "pilot"}, {"k": 818}):
        with pytest.raises(ValueError, match="identity"):
            load({**payload, **change})
    for world in ("shared", "transfer", "variance"):
        with pytest.raises(ValueError, match="identity"):
            load(payload, world)
    with pytest.raises(ValueError, match="identity"):
        load(payload, registry=REGISTRY._replace(sha256="1" * 64))
    sentinel = {arm: ev.NO_CROSSING.hex() for arm in kernel.ARMS}
    with pytest.raises(ValueError, match="sentinel"):
        load({**payload, "cutoffs": sentinel})
    with pytest.raises(ValueError, match="malformed"):
        load({**payload, "cutoffs": {"marginal": sentinel["marginal"]}})


def test_paired_t_interval_handles_constant_differences():
    assert ev.paired_t_interval(np.full(7, -3)) == (-3.0, 0.0, -3.0, -3.0)
    assert ev.paired_t_interval(np.zeros(7, dtype=np.int64)) == (0.0, 0.0, 0.0, 0.0)
    mean, sd, low, high = ev.paired_t_interval(np.array([-1, 0, 1]))
    assert (mean, sd) == (0.0, 1.0)
    assert high == -low == pytest.approx(4.302652729911275 / math.sqrt(3))
    with pytest.raises(ValueError):
        ev.paired_t_interval(np.array([1]))


def test_tango_boundaries_from_paired_outcomes():
    n = 40
    none, every = [False] * n, [True] * n
    cases = (
        (none, none, 0, 0),
        (every, every, 0, 0),
        (every, none, n, 0),
        (none, every, 0, n),
        ([True, False] * 20, [False, True] * 20, 20, 20),
    )
    for conditional, marginal, b, c in cases:
        frame = _outcomes([[250] * n] * 3, [marginal, conditional, none])
        row = ev.paired_table("shared", {"HOLD": frame}).iloc[0]
        assert (row["conditional_only"], row["marginal_only"]) == (b, c)
        assert -1.0 <= row["tango_low_90"] <= (b - c) / n <= row["tango_high_90"] <= 1.0
        assert row["both"] + row["neither"] + b + c == n


def test_gates_are_strict_where_required():
    passing = ((-0.009, 0.009), 0.06, 0.06, -1e-9)
    assert all(ev.gate_outcomes(*passing).values())
    above = math.nextafter(0.06, 1.0)
    for failed, arguments in {
        "risk_difference_within_margin": ((-0.01, 0.009), 0.06, 0.06, -1.0),
        "marginal_upper_within_limit": ((-0.009, 0.009), above, 0.06, -1.0),
        "conditional_upper_within_limit": ((-0.009, 0.009), 0.06, above, -1.0),
        "time_upper_negative": ((-0.009, 0.009), 0.06, 0.06, 0.0),
    }.items():
        gates = ev.gate_outcomes(*arguments)
        assert [name for name, passed in gates.items() if not passed] == [
            failed,
            "time_benefit_established",
        ]
    assert not ev.gate_outcomes((-0.009, 0.01), 0.06, 0.06, -1.0)["risk_difference_within_margin"]
    with pytest.raises(ValueError, match="finite"):
        ev.gate_outcomes((-0.009, 0.009), math.nan, 0.06, -1.0)


def test_time_table_orients_conditional_minus_marginal():
    frame = _outcomes([[10, 20], [7, 17], [250, 250]], [[True] * 2, [True] * 2, [False] * 2])
    table = ev.time_table("shared", frame).set_index("contrast")
    primary = table.loc["conditional_minus_marginal"]
    assert (primary["mean_change"], primary["t_low_95"], primary["t_high_95"]) == (-3.0,) * 3
    assert primary["earlier"] == 2
    assert table.loc["gaussian_minus_marginal", "use"] == "descriptive"
    assert math.isnan(table.loc["gaussian_minus_marginal", "t_high_95"])


def test_shards_combine_to_the_single_run(tmp_path, small):
    ev.run_calibrate(REGISTRY, "shared", tmp_path / "cal")
    cal = [tmp_path / f"cal{shard}" for shard in range(3)]
    for shard in (2, 0, 1):
        ev.run_calibrate(REGISTRY, "shared", cal[shard], shard=shard, shards=3, batch=4)
    ev.run_combine(REGISTRY, "calibrate", "shared", cal, tmp_path / "cal_all")
    thresholds = tmp_path / "cal" / "thresholds.json"
    assert thresholds.read_bytes() == (tmp_path / "cal_all" / "thresholds.json").read_bytes()
    digest = ev._sha256(thresholds.read_bytes())
    ev.run_evaluate(REGISTRY, "shared", thresholds, digest, tmp_path / "eval")
    parts = [tmp_path / f"eval{shard}" for shard in range(2)]
    for shard, out in enumerate(parts):
        ev.run_evaluate(REGISTRY, "shared", thresholds, digest, out, shard, 2, 3)
    ev.run_combine(
        REGISTRY, "evaluate", "shared", parts, tmp_path / "eval_all", thresholds, digest
    )
    names = {path.name for path in (tmp_path / "eval").iterdir()}
    tables = {"arms.csv", "daily.csv", "paired.csv", "times.csv"}
    assert names == tables | {"records.csv", "gates.json", "manifest.json"}
    for name in names - {"manifest.json"}:
        single = (tmp_path / "eval" / name).read_bytes()
        assert single == (tmp_path / "eval_all" / name).read_bytes()
    with pytest.raises(ValueError, match="manifest"):
        ev.run_combine(REGISTRY, "calibrate", "shared", [cal[0], cal[0], cal[2]], tmp_path / "bad")
    with pytest.raises(FileExistsError):
        ev.run_calibrate(REGISTRY, "shared", tmp_path / "cal")


def test_controls_use_the_required_thresholds(tmp_path, small):
    ev.run_calibrate(REGISTRY, "shared", tmp_path / "cal")
    thresholds = tmp_path / "cal" / "thresholds.json"
    digest = ev._sha256(thresholds.read_bytes())
    for world in ("transfer", "variance"):
        ev.run_evaluate(REGISTRY, world, thresholds, digest, tmp_path / world)
        names = {path.name for path in (tmp_path / world).iterdir()}
        assert names == {"records.csv", "arms.csv", "daily.csv", "paired.csv", "manifest.json"}
        arms = pd.read_csv(tmp_path / world / "arms.csv")
        assert set(arms["reading"]) == {"secondary"} and set(arms["cohort"]) == {"HOLD"}
    with pytest.raises(ValueError, match="identity"):
        ev.run_evaluate(REGISTRY, "independent", thresholds, digest, tmp_path / "independent")
    assert not (tmp_path / "independent").exists()


def test_pilot_ranges_are_disjoint_and_cover_a_full_batch():
    cohorts = list(ev.pilot_cohorts().values())
    assert {cohort.role for cohort in cohorts} == {"PILOT"}
    for left, right in zip(cohorts, cohorts[1:]):
        assert left.stop == right.start
    sizes = [cohort.stop - cohort.start for cohort in cohorts]
    assert max(sizes) >= ev.BATCH == 128
    assert all(size & (size - 1) for size in sizes)


def test_pilot_uses_only_its_role_and_publishes_no_outcomes(tmp_path, small, monkeypatch):
    roles = set()
    original = ev.spawn_key

    def recording(registry, world, role, base, component):
        roles.add((world, role))
        return original(registry, world, role, base, component)

    monkeypatch.setattr(ev, "spawn_key", recording)
    ev.run_pilot(REGISTRY, tmp_path / "pilot")
    assert roles == {(world, "PILOT") for world in ev.WORLDS}
    names = {path.name for path in (tmp_path / "pilot").iterdir()}
    assert names == {"pilot_timing.json", "manifest.json"}
    usage = json.loads((tmp_path / "pilot" / "pilot_timing.json").read_text())
    assert set(usage) == {"batch", "batches", "wall_seconds", "max_rss_kib"}
    assert set(usage["batches"][0]) == {
        "world",
        "cohort",
        "bases",
        "scored_paths",
        "generate_seconds",
        "score_seconds",
    }
