"""Focused L09 checks; run `python -m pytest` from the repository root."""
import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l08 as l08
from experiments import dec26_l4_l09 as l09
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as m0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.dec26_l4_l01 import PROTOCOL

CELL, PROFILE, ALPHA = d0.LINEAR_SHARED, r0.SMOKE.profile, 0.05
CONDITIONS = l09.make_conditions(PROFILE.world_id)
MASKED = {name: found for name, found in CONDITIONS.items() if found.absent}


def _spy(patch, owner, name, calls):
    """Record the name, arguments and result of every call of one module function."""
    real = getattr(owner, name)

    def logged(*args, **options):
        """Call the real function and keep what it received and returned."""
        calls.append((name, args, options, real(*args, **options)))
        return calls[-1][3]

    patch.setattr(owner, name, logged)


def _levels(values):
    """(n, 375) scores constant per path from the first scored tick, -inf before it."""
    scores = np.repeat(np.array(values, dtype=float)[:, None], d0.TICKS, axis=1)
    scores[:, :m0.FIRST_TICK - 1] = -np.inf
    return scores


def _pool(rows):
    """Eight-column toy representation that fails on any unavailable value."""
    assert np.isfinite(rows).all()
    return rows.reshape(-1, 8, 8).mean(axis=1)


def _toy_encoders(shift):
    """Complete and observed-column toy encoders, the latter moved by a constant shift."""
    def observed(absent):
        """Toy encoder of one mask that requires NaN in every absent column."""
        def encode(rows):
            """Pool the visible columns of rows that hide the absent ones."""
            assert np.isnan(rows[:, list(absent)]).all()
            return _pool(np.where(np.isnan(rows), 0.0, rows)) + shift
        return encode
    return {(): _pool, **{found.absent: observed(found.absent) for found in MASKED.values()}}


@pytest.fixture(scope="module")
def toy():
    """Toy reference, three random paths and their clock, without any trained encoder."""
    rng = np.random.default_rng(0)
    reference = m0.fit_reference(_pool(rng.normal(size=(256, d0.OBS_DIM))), d0.NORM)
    ticks = {l09.FIXED: np.full(3, 126), l09.HIDDEN: np.array([97, 130, 155])}
    return reference, rng.normal(size=(3, d0.TICKS, d0.OBS_DIM)), ticks


@pytest.fixture(scope="module")
def smoke(tmp_path_factory):
    """Smoke table of the linear cell and the logged calls behind it."""
    calls, path = [], tmp_path_factory.mktemp("l09") / "l09.csv"
    with pytest.MonkeyPatch.context() as patch:
        _spy(patch, l08, "fit_arm", calls)
        for name in ("switch_ticks", "draw_paths", "calibrate_arm", "audit_arm"):
            _spy(patch, l09, name, calls)
        assert l09.main(["--smoke", "--cell", CELL, "--device", "cpu", "--output", str(path)]) == 0
    return pd.read_csv(path, float_precision="round_trip"), calls


def test_clock_and_path_keys_are_separate(monkeypatch):
    """The clock has its own seed domain, and neither cell nor path data can enter it."""
    world_id, calls = PROTOCOL.pilot.world_id, []
    for role in (d0.CAL, d0.HOLD, d0.ALT):
        found = l09.switch_ticks(world_id, role, 2000)
        code = d0.ROLES.index(role)
        keys = [np.random.SeedSequence(e0.SEED, spawn_key=(15, world_id, code, 40000 + base))
                for base in range(4)]
        expected = [np.random.Generator(np.random.PCG64(key)).integers(97, 156) for key in keys]
        assert found[l09.HIDDEN][:4].tolist() == expected
        assert (found[l09.HIDDEN].min(), found[l09.HIDDEN].max()) == (97, 155)
        assert set(found[l09.FIXED].tolist()) == {126}
    for name in ("sample_rows", "sample_pair"):
        _spy(monkeypatch, l09, name, calls)
    worlds = [d0.make_world(e0.SEED, world_id, nonlinear=flag) for flag in (False, True)]
    for role in (d0.CAL, d0.HOLD, d0.ALT):
        calls.clear()
        linear, nonlinear = (l09.draw_paths(world, role, 2) for world in worlds)
        assert [options["replicate"] for _, _, options, _ in calls] == [40000, 40001] * 2
        np.testing.assert_array_equal(linear[..., ::2], nonlinear[..., ::2])
    target = calls[0][1][1]
    assert (target.kind, target.kl_alt_null) == (d0.MEAN, d0.KL_LEVELS[1])


def test_visible_prefix_is_exact_and_hides_the_future(toy):
    """Scores before the switch equal the complete ones and ignore where the switch will be."""
    reference, paths, ticks = toy
    encoders = _toy_encoders(1.0)
    scores, _ = l09.score_streams(encoders, reference, paths, ticks, CONDITIONS)
    later = {name: clock + 40 for name, clock in ticks.items()}
    moved, _ = l09.score_streams(encoders, reference, paths, later, CONDITIONS)
    for name, condition in MASKED.items():
        visible = l09.visibility(ticks[condition.schedule], condition.absent)
        for base, tick in enumerate(ticks[condition.schedule]):
            assert visible[base, :tick - 1].all()
            hidden = {tuple(np.flatnonzero(~row)) for row in visible[base, tick - 1:]}
            assert hidden == {condition.absent}
            for other in (scores[l09.COMPLETE_PATH], moved[name]):
                np.testing.assert_array_equal(
                    scores[name][base, :tick - 1], other[base, :tick - 1])
            assert scores[name][base, tick - 1] != scores[l09.COMPLETE_PATH][base, tick - 1]


def test_switch_does_not_reset_the_detector(monkeypatch, toy):
    """One kernel call covers the whole path, so windows keep the rows before the switch."""
    (reference, paths, ticks), calls = toy, []
    encoders, name = _toy_encoders(5.0), f"{l08.PATTERN_0}_{l09.HIDDEN}"
    _spy(monkeypatch, l09, "score_paths", calls)
    only = {key: CONDITIONS[key] for key in (l09.COMPLETE_PATH, name)}
    scores, _ = l09.score_streams(encoders, reference, paths, ticks, only)
    assert [args[1].shape for _, args, *_ in calls] == [(3, d0.TICKS, 8)] * 2
    assert all(args[0] is reference for _, args, *_ in calls)
    blank = paths.copy()
    blank[..., list(CONDITIONS[name].absent)] = 0.0
    for base, tick in enumerate(ticks[l09.HIDDEN]):
        rows = np.concatenate([_pool(paths[base, :tick - 1]), _pool(blank[base, tick - 1:]) + 5.0])
        expected, _ = m0.score_paths(reference, rows[None])
        np.testing.assert_allclose(scores[name][base], expected[m0.MEAN_BANK][0])
        assert np.isfinite(scores[name][base, tick - 1:]).all()
        assert scores[name][base, tick + 14] > 10 * scores[l09.COMPLETE_PATH][base, tick + 14]


def test_unavailable_suffix_values_reach_no_score(monkeypatch):
    """Poisoned hidden values change no masked score, and scoring updates no weight."""
    calls = []
    _spy(monkeypatch, l08, "fit_encoder", calls)
    readouts = l09.freeze_encoders(CELL, PROFILE, 0, CONDITIONS, device="cpu")
    models = [result[1] for *_, result in calls]
    saved = [{key: value.clone() for key, value in model.state_dict().items()}
             for model in models]
    world = d0.make_world(e0.SEED, PROFILE.world_id)
    norm = d0.sample_rows(world, d0.NORM, 64, replicate=l09.NORM_REPLICATE)
    paths, ticks = l09.draw_paths(world, d0.ALT, 2), l09.switch_ticks(PROFILE.world_id, d0.ALT, 2)
    for arm in l09.ARMS:
        complete = readouts[arm][l09.NO_ABSENCE][1]
        encoders = {found.absent: readouts[arm][found.pattern][1] for found in CONDITIONS.values()}
        reference = m0.fit_reference(complete(norm), d0.NORM)
        for name, condition in MASKED.items():
            only = {l09.COMPLETE_PATH: CONDITIONS[l09.COMPLETE_PATH], name: condition}
            visible = l09.visibility(ticks[condition.schedule], condition.absent)
            clean, changed = (
                l09.score_streams(encoders, reference, rows, ticks, only)[0]
                for rows in (paths, np.where(visible, paths, 1e3)))
            np.testing.assert_array_equal(clean[name], changed[name])
            assert not np.array_equal(clean[l09.COMPLETE_PATH], changed[l09.COMPLETE_PATH])
            for base, tick in enumerate(ticks[condition.schedule]):
                np.testing.assert_array_equal(
                    clean[name][base, :tick - 1], clean[l09.COMPLETE_PATH][base, :tick - 1])
    for model, state in zip(models, saved):
        assert all(value.equal(state[key]) for key, value in model.state_dict().items())


def test_thresholds_use_cal_only_and_rules_share_one_stream(monkeypatch):
    """COMPOSITE takes the largest CAL cutoff, and both rules read the same score array."""
    gains = dict(zip(CONDITIONS, (1.0, 1.0, 2.0, 3.0, 3.0)))
    cal = {name: gain * _levels(range(1, 20)) for name, gain in gains.items()}
    strata = dict.fromkeys(CONDITIONS, r0.COMPLETE)
    cuts, rules = l09.calibrate_rules(cal, strata, ALPHA)
    assert {name: cut.boundary for name, cut in cuts.items()} == {
        name: 19.0 * gain for name, gain in gains.items()}
    inherited, composite = (rules[rule].threshold for rule in l09.RULES)
    assert (inherited.boundary, inherited.binding) == (19.0, (l09.COMPLETE_PATH,))
    assert (composite.boundary, composite.binding) == (57.0, tuple(CONDITIONS)[3:])
    frozen = l09.FrozenArm(r0.COMPLETE, {}, strata=strata, rules={
        (rule, ALPHA): monitor for rule, monitor in rules.items()})
    streams = {role: {name: _levels([0.0, 0.0]) for name in CONDITIONS} for role in l09.AUDITED}
    for found in streams.values():
        for scores in found.values():
            scores[0, 99], scores[0, 139] = 30.0, 60.0
    calls = []
    monkeypatch.setattr(l09, "score_streams", lambda encoders, reference, role, *_: (
        streams[role], {}))
    _spy(monkeypatch, l09, "first_alarms", calls)
    clocks = dict.fromkeys(l09.AUDITED)
    monitors, _ = l09.audit_arm(
        frozen, {role: role for role in l09.AUDITED}, clocks, CONDITIONS, (ALPHA,))
    for name in CONDITIONS:
        for rule, hits in zip(l09.RULES, ([100, -1], [140, -1])):
            monitor = monitors[name, rule, ALPHA]
            assert monitor.threshold is rules[rule].threshold
            assert all(monitor.hits[role].tolist() == hits for role in l09.AUDITED)
        for role in l09.AUDITED:
            read = [args[0] for _, args, *_ in calls if args[0] is streams[role][name]]
            assert len(read) == 2


def test_unavailable_cal_has_an_explicit_status():
    """A failed masked stratum withholds COMPOSITE only, a failed complete one both rules."""
    names = tuple(CONDITIONS)
    cal = {name: _levels(range(1, 20)) for name in names}
    for broken, expected in ((names[2], [r0.COMPLETE, r0.CAL_INVALID]),
                             (names[0], [r0.CAL_INVALID] * 2)):
        strata = {**dict.fromkeys(names, r0.COMPLETE), broken: r0.CAL_INVALID}
        cuts, rules = l09.calibrate_rules(cal, strata, ALPHA)
        assert [rules[rule].status for rule in l09.RULES] == expected
        assert broken not in cuts and rules[l09.COMPOSITE].threshold is None
    hits = {role: np.array([100, -1]) for role in l09.AUDITED}
    pair = {l09.INHERITED: r0.Monitor(r0.COMPLETE, None, hits),
            l09.COMPOSITE: r0.Monitor(r0.CAL_INVALID)}
    rows = l09.base_rows(pair, d0.ALT, 2, np.array([97, 126]))
    assert [row["status"] for row in rows] == [r0.CAL_INVALID] * 2
    assert [row["inherited_hit"] for row in rows] == [100, -1]
    assert "composite_hit" not in rows[0] and rows[0]["switch_tick"] == 97
    assert l09.loss_change(pair[l09.COMPOSITE], pair[l09.INHERITED]) == {
        "status": r0.PAIR_UNUSABLE}
    rng = np.random.default_rng(1)
    paths, norm = rng.normal(size=(19, d0.TICKS, d0.OBS_DIM)), rng.normal(size=(64, d0.OBS_DIM))
    encoders, fields = _toy_encoders(0.0), {"status": r0.COMPLETE}
    readouts = {found.pattern: (fields, encoders[found.absent]) for found in CONDITIONS.values()}
    readouts[l08.PATTERN_1] = fields, lambda rows: np.full((len(rows), 8), np.nan)
    clock = l09.switch_ticks(PROFILE.world_id, d0.CAL, 19)
    frozen = l09.calibrate_arm(readouts, norm, paths, clock, CONDITIONS, (ALPHA,))
    assert list(frozen.strata.values()) == [r0.COMPLETE] * 3 + [r0.CAL_INVALID] * 2
    assert list(frozen.failed.values()) == [0, 0, 0, 19, 19]
    assert [frozen.rules[rule, ALPHA].status for rule in l09.RULES] == [
        r0.COMPLETE, r0.CAL_INVALID]


def test_invalid_path_loss_cap_and_phases():
    """Caps, failed paths and alarms on either side of the switch are counted explicitly."""
    ticks, held = np.array([110, 110, 126, 97, 155, 155]), np.array([100, 120, -1, -1, -1, 155])
    masked = np.array([100, 120, 130, 251, -1, 0])
    full = np.array([100, -1, 150, 130, 126, 140])
    monitors = [r0.Monitor(r0.COMPLETE, None, {d0.HOLD: held, d0.ALT: hits})
                for hits in (masked, full)]
    rows = l09.base_rows(dict(zip(l09.RULES, monitors)), d0.ALT, 6, ticks)
    assert [row["inherited_outcome"] for row in rows] == [
        "PREALARM", "PREALARM", "USEFUL", "LATE", "NO_ALARM", "INVALID"]
    assert [row["inherited_loss"] for row in rows[:5]] == [125.0, 125.0, 5.0, 125.0, 125.0]
    assert np.isnan(rows[5]["inherited_loss"]) and rows[5]["status"] == l09.PATH_INVALID
    assert [row["status"] for row in rows[:5]] == [r0.COMPLETE] * 5
    assert [row["inherited_phase"] for row in rows] == [
        l09.BEFORE, l09.FROM, l09.FROM, l09.FROM, l09.NOT_APPLICABLE, l09.NOT_APPLICABLE]
    assert rows[4]["composite_phase"] == l09.BEFORE
    assert l09.phase_counts(d0.ALT, masked, ticks) == {
        "n_prealarm_before_missing": 1, "n_prealarm_from_missing": 1,
        "n_useful_before_missing": 0, "n_useful_from_missing": 1}
    assert l09.phase_counts(d0.HOLD, held, ticks) == {
        "hold_n_alarm_before_missing": 1, "hold_n_alarm_from_missing": 2}
    change = l09.loss_change(*monitors)
    assert (change["status"], change["n_pairs"]) == (r0.PAIR_INVALID, 5)
    assert change["arm_n_both_cap"] == 2 and "delta" not in change
    short = [r0.Monitor(r0.COMPLETE, None, {d0.ALT: hits[:5]}) for hits in (masked, full)]
    change = l09.loss_change(*short)
    assert change["delta"] == pytest.approx((0 + 0 - 20 + 120 + 124) / 5)
    assert (change["n_headroom"], change["headroom"]) == (3, l08.HEADROOM)


def test_smoke_keeps_lineage_order_and_paired_hits(smoke):
    """The bounded run fits once per arm and calibrates every arm before HOLD or ALT exists."""
    table, calls = smoke
    assert [(name, args[1]) if name == "draw_paths" else name for name, args, *_ in calls] == [
        *["switch_ticks"] * 3, *["fit_arm"] * 4, ("draw_paths", d0.CAL), *["calibrate_arm"] * 4,
        ("draw_paths", d0.HOLD), ("draw_paths", d0.ALT), *["audit_arm"] * 4]
    assert list(table) == list(l09.COLUMNS) and set(table["status"]) == {r0.COMPLETE}
    assert table["record"].value_counts().to_dict() == {
        l03.FIT: 12, l09.CAL_STRATUM: 20, r0.ARM: 40, l09.LOSS_CHANGE: 32, l08.INTERACTION: 24,
        l09.BASE: 120}
    fits = table[table["record"] == l03.FIT]
    assert set(fits.groupby("arm")["state_sha256"].nunique()) == {1}
    strata = table[table["record"] == l09.CAL_STRATUM].groupby("arm")["stratum_boundary"]
    arms = table[table["record"] == r0.ARM].set_index(["arm", "condition", "rule"])
    for arm, name in arms.index.droplevel("rule").unique():
        assert arms.loc[(arm, name, l09.COMPOSITE), "boundary"] == strata.max()[arm]
        assert arms.loc[(arm, name, l09.INHERITED), "boundary"] == strata.first()[arm]
    bases = table[table["record"] == l09.BASE].set_index(["arm", "condition", "role", "base"])
    clocks = {role: l09.switch_ticks(PROFILE.world_id, role, 4) for role in l09.AUDITED}
    for (arm, name, role, base), row in bases.iterrows():
        if name == l09.COMPLETE_PATH:
            assert np.isnan(row["switch_tick"])
            continue
        tick = clocks[role][MASKED[name].schedule][int(base)]
        assert row["switch_tick"] == tick
        complete = bases.loc[(arm, l09.COMPLETE_PATH, role, base)]
        for rule in ("inherited", "composite"):
            hits = [found[f"{rule}_hit"] for found in (row, complete)]
            early = [hit if 0 < hit < tick else None for hit in hits]
            assert early[0] == early[1]
