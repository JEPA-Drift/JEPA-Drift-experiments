"""Focused B12 checks on synthetic linear views; run `python -m pytest` from the root."""
from functools import partial
from types import MappingProxyType

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_innov as innov
from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l18 as l18
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec26_l4_temp as temp
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03_scores as kernels
from experiments import dec27_l4_b12 as b12
from experiments import dec27_l4_c04_reference as c04
from experiments import masked_night_data as d0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_train import COMPLETE

STUDY, KL = l12.Study(r0.SMOKE, 0, "cpu", 0, ""), d0.KL_LEVELS[1]
PLAN = risk.Plan(
    "DEV_ONLY", r0.SMOKE.profile.world_id, {d0.HEAD_TRAIN: 4, d0.NORM: 2, d0.DIAG: 2},
    b12.PLAN.first)
WORLD = d0.make_world(e0.SEED, PLAN.world_id)
TARGET = d0.make_target(WORLD, d0.MEAN, KL)
SHIFT = d0.target_moments(WORLD, TARGET)[0]
DRAWS = temp.Draws(WORLD, PLAN, TARGET, SHIFT)
JEPA, SCALE = b12.VIEWS[0][1], (20.84 / 0.64 / 125) ** 0.5


def linear(index, rows):
    """Codes (n, 8) of one fixed random linear map with an offset."""
    weights = np.random.default_rng(index).standard_normal((d0.OBS_DIM, 8))
    return rows @ weights + index


def noncausal(rows):
    """Codes that also read the last row of the batch."""
    return linear(1, rows) + rows[-1, 0]


def make_views(encode=partial(linear, 1)):
    """{view: FrozenView} of three synthetic views, the first one with the given encoder."""
    encoders, views = (encode, partial(linear, 2), partial(linear, 3)), {}
    for key, function in zip(b12.VIEWS, encoders):
        fields = {**dict(zip(("readout", "arm", "width"), key)), "seed": WORLD.seed,
                  "world_id": WORLD.world_id, "state_sha256": f"state {key[1]}"}
        views[key] = l24.FrozenView(MappingProxyType(fields), function, np.asarray)
    return views


def of(table, record):
    """Rows of one record type."""
    return table[table["record"] == record]


def fitted():
    """(encoders, FILTER_FIT paths, NORM paths, DEV null paths, arms) of the synthetic views."""
    embed = {key: partial(b12._encode, view) for key, view in make_views().items()}
    paths = innov.collect(DRAWS, d0.HEAD_TRAIN)[0]
    norm = innov.collect(DRAWS, d0.NORM, innov.NORM_TICKS)[0]
    null = l18.autoregress(innov.collect(DRAWS, d0.DIAG)[0])
    return embed, paths, norm, null, b12.fit_arms(embed, paths, norm)


@pytest.fixture(scope="module")
def smoke():
    """Check table of one run on the synthetic views."""
    return b12.run(make_views(), PLAN)[0]


def test_fixed_choices():
    """World 101, the B03 kernel, nine arms without an oracle, and three DEV-only roles."""
    assert (kernels.WINDOWS, kernels.RADIAL_CAP) == ((16, 32, 64, 128), 1.0)
    assert kernels.FIRST_TICK == l12.HORIZON["first_score_tick"] == 65
    assert b12.VIEWS is innov.VIEWS and {key[2] for key in b12.VIEWS} == {8}
    assert b12.FILTERS == ("UNFILTERED", "RAW_FITTED", "LATENT_FITTED")
    plan = b12.PLAN
    assert (plan.world_id, plan.scope) == (101, "DEV_ONLY")
    assert plan.n == {d0.HEAD_TRAIN: 32, d0.NORM: 16, d0.DIAG: 8}
    assert plan.first == {d0.HEAD_TRAIN: 5730000, d0.NORM: 5740000, d0.DIAG: 5750000}


def test_production_dev_is_disjoint_from_the_c04_reservoirs():
    """The W101 DIAG keys of DEV are in none of the four C04 ranges; no row is drawn or read."""
    plan, keys = b12.PLAN, {role: c04.reservoir_key(role) for role in c04.FIRST}
    assert {role: tuple(key) for role, key in keys.items()} == {
        c04.DEV: (d0.DIAG, 4100000, 4), d0.CAL: (d0.DIAG, 4110000, 512),
        d0.HOLD: (d0.DIAG, 4120000, 1024), d0.ALT: (d0.DIAG, 4130000, 128)}
    assert plan.world_id == c04.b01.UNIT.world_id == 101
    first = plan.first[d0.DIAG]
    dev = range(first, first + plan.n[d0.DIAG])
    assert (dev[0], dev[-1]) == (5750000, 5750007)
    for key in keys.values():
        assert not set(dev) & set(range(key.first, key.first + key.n_base))


def test_matched_shift_has_the_raw_path_kl_of_the_observed_step():
    """The scalar Gaussian block given its prefix agrees with both helpers and the match."""
    prefix, step = 3, 0.7
    response = l18.autoregress(np.eye(prefix + 125)[:, :, None])[:, :, 0].T
    block, zero = response[prefix:, prefix:], np.zeros(125)
    covariance, per_tick = block @ block.T, step ** 2 / 2
    found = [d0.gaussian_kl(mean, covariance, zero, covariance) for mean in (
        zero + step, block @ (zero + step), block @ (zero + SCALE * step))]
    level = temp.block_kl(per_tick, 0.6)
    assert found == pytest.approx([level, innov.innovation_block_kl(per_tick), level])
    locked = b12.lock_design(DRAWS)
    assert tuple(locked) == b12.COHORTS[1:]
    scales, blocks, labels, encoded = zip(*(
        [fields[name] for name in (
            "shift_scale", "raw_block_kl", "kl_comparison", "encoded_block_kl_status")]
        for fields in locked.values()))
    assert scales == pytest.approx((1.0, 1.0, SCALE))
    level = KL * 20.84 / 0.64
    assert blocks == pytest.approx((level, 125 * KL, level), rel=1e-12)
    assert labels == (*["NOT_INFORMATION_MATCHED"] * 2, "RAW_PATH_KL_MATCHED_SECONDARY")
    assert set(encoded) == {temp.UNAVAILABLE}


def test_alternatives_are_paired_and_carry_the_locked_raw_kl():
    """Both shift types share the null prefix, and their own drive gives the locked raw KL."""
    locked = b12.lock_design(DRAWS)
    innovations, _, cohorts = b12.draw_dev(DRAWS, locked)
    rows = {name: part for name, (part, _) in cohorts.items()}
    null, step = rows[innov.AR_NULL], rows[innov.OBSERVED_STEP]
    assert tuple(rows) == b12.COHORTS
    np.testing.assert_array_equal(null, l18.derive(WORLD, innovations)[l18.AR])
    np.testing.assert_array_equal(step, l18.derive(WORLD, innovations, SHIFT)[l18.AR])
    np.testing.assert_array_equal(null[:, 0], innovations[:, 0])
    gains = (1.0, 1.0), (0.8, 2.0), (0.8 * SCALE, 2.0 * SCALE)
    for (name, fields), gain in zip(locked.items(), gains):
        moved = rows[name] - null
        assert not moved[:, :125].any()
        expected = np.broadcast_to(np.outer(gain, SHIFT), (2, 2, d0.OBS_DIM))
        np.testing.assert_allclose(moved[:, [125, -1]], expected, atol=1e-10)
        assert (fields["level_gain_first"], fields["level_gain_limit"]) == pytest.approx(gain)
        drive = ((moved[:, 125:250] - 0.6 * moved[:, 124:249]) / 0.8).reshape(-1, d0.OBS_DIM)
        energy = drive * np.linalg.solve(d0.source_covariance(WORLD), drive.T).T
        block = energy.reshape(2, -1).sum(axis=1) / 2
        np.testing.assert_allclose(block, fields["raw_block_kl"])


def test_each_arm_is_filtered_standardized_and_scored_as_declared():
    """Every score equals the B03 kernel on explicitly filtered codes with their own NORM fit."""
    embed, paths, norm, null, arms = fitted()
    raw = innov.fit_raw(paths).operator
    assert 0.0 < abs(raw.lag - l18.AR_PHI) < 0.05
    for key, encode in embed.items():
        latent = innov.fit_latent(encode(paths)).operator
        for name in b12.FILTERS:
            codes = []
            for rows in (norm, null):
                rows = innov.apply_filter(raw, rows) if name == b12.RAW else rows
                part = encode(rows)
                codes.append(innov.apply_filter(latent, part) if name == b12.LATENT else part)
            flat, arm = codes[0].reshape(-1, 8), arms[key, name]
            mapped = (codes[1] - flat.mean(axis=0)) / flat.std(axis=0)
            expected = kernels.score_arm(kernels.DIAGONAL, mapped).path
            found = b12.score_codes(arm.fit, codes[1])
            np.testing.assert_allclose(found, expected, rtol=1e-9, atol=1e-9)
            assert arm.status == COMPLETE and found.any()
    digests = {b02.transform_sha256(arm.fit, b02.DIAGONAL) for arm in arms.values()}
    assert len(digests) == 9


def test_filter_lookback_does_not_move_the_score_clock():
    """One changed observation reaches one later filtered row, and no earlier code or score."""
    embed, _, _, null, arms = fitted()
    changed, at = null.copy(), 199
    changed[:, at] += 1.0
    for key, encode in embed.items():
        operators = {name: arms[key, name].filter.operator for name in b12.FILTERS}
        before, after = (innov.arm_codes(encode, operators, rows) for rows in (null, changed))
        for name in b12.FILTERS:
            moved = np.flatnonzero((before[name] != after[name]).any(axis=(0, 2)))
            assert moved.tolist() == ([at] if name == b12.UNFILTERED else [at, at + 1])
            np.testing.assert_array_equal(before[name][:, 0], before[b12.UNFILTERED][:, 0])
            left, right = (b12.score_codes(arms[key, name].fit, codes[name])
                           for codes in (before, after))
            np.testing.assert_array_equal(left[:, :at], right[:, :at])
            assert (left[:, at:] != right[:, at:]).any()
            assert not left[:, :kernels.FIRST_TICK - 1].any()


def test_smoke_reports_every_arm_and_check(smoke):
    """Three targets, nine arms on four cohorts and six zero-lag identities, without outcomes."""
    assert smoke["record"].value_counts().to_dict() == {
        b12.TARGET: 3, r0.ARM: 36, innov.IDENTITY: 6}
    arms, identity = of(smoke, r0.ARM), of(smoke, innov.IDENTITY)
    assert set(arms["status"]) == set(identity["status"]) == {COMPLETE}
    for table, names in ((arms, b12.CHECKS), (identity, ("codes_equal", "scores_equal"))):
        for name in names:
            assert set(table[name]) == {True}
    assert (identity["max_code_difference"] == 0.0).all() and (arms["n_failed"] == 0).all()
    lookback = arms.groupby("filter")["filter_lookback_rows"].first().to_dict()
    assert lookback == {b12.UNFILTERED: 0, b12.RAW: 1, b12.LATENT: 1}
    assert arms["monitor_reference_sha256"].nunique() == 9
    assert arms["rows_sha256"].nunique() == 4 and smoke["base_sha256"].nunique() == 1
    assert not {"boundary", "hold_risk", "useful_recall", "mean_loss"} & set(smoke)


def test_design_is_locked_and_arms_are_frozen_before_dev(monkeypatch):
    """Only FILTER_FIT, NORM and DIAG keys are drawn, each after the step that precedes it."""
    events = []

    def spy(owner, name, describe):
        """Log describe(args, options) of every call of one function."""
        real = getattr(owner, name)

        def logged(*args, **options):
            """Log, then call the real function."""
            events.append(describe(args, options))
            return real(*args, **options)

        monkeypatch.setattr(owner, name, logged)

    spy(b12, "lock_design", lambda args, options: "lock")
    spy(b12, "fit_arms", lambda args, options: "fit")
    spy(temp, "sample_rows", lambda args, options: (args[1], options["replicate"]))
    monkeypatch.setattr(temp, "sample_pair", lambda *args, **options: pytest.fail("drew ALT"))
    b12.run(make_views(), PLAN)
    fit, norm, dev = ([(role, PLAN.first[role] + base) for base in range(PLAN.n[role])]
                      for role in (d0.HEAD_TRAIN, d0.NORM, d0.DIAG))
    assert events == ["lock", *fit, *norm, "fit", *dev]


def test_the_generator_direction_reaches_no_arm(smoke, monkeypatch):
    """Another shift changes the lock, and neither the frozen arms nor the DEV null."""
    monkeypatch.setattr(b12, "target_moments", lambda *args: (-3.0 * SHIFT, None))
    table = b12.run(make_views(), PLAN)[0]
    assert set(table["frozen_sha256"]) == set(smoke["frozen_sha256"])
    assert set(table["target_lock_sha256"]) != set(smoke["target_lock_sha256"])
    same = table["rows_sha256"].fillna("") == smoke["rows_sha256"].fillna("")
    assert set(table.loc[~same, "cohort"]) == set(b12.COHORTS[1:])


@pytest.mark.parametrize("kept, status", (
    (7, COMPLETE), (2, b12.TOO_FEW_ACTIVE), (0, r0.NORM_CONSTANT)))
def test_unusable_arms_keep_their_rows(kept, status, tmp_path, monkeypatch):
    """Dead columns lose the filter or geometry of their own view, and the CLI exits with 1."""
    def encode(rows):
        """Synthetic codes with zero columns from kept on."""
        codes = linear(1, rows)
        codes[:, kept:] = 0.0
        return codes

    monkeypatch.setattr(b12, "PLAN", PLAN)
    monkeypatch.setattr(b12, "load_frozen", lambda *args: make_views(encode))
    output = tmp_path / "b12.csv"
    assert b12.main(["--output", str(output)]) == 1
    table = pd.read_csv(output)
    assert len(table) == 45
    arms, identity = (of(table, name) for name in (r0.ARM, innov.IDENTITY))
    own = arms["arm"] == JEPA
    assert set(arms.loc[~own, "status"]) == {COMPLETE} and own.sum() == 12
    assert arms[own].groupby("filter")["status"].unique().map(list).to_dict() == {
        b12.UNFILTERED: [status], b12.RAW: [status],
        b12.LATENT: [innov.FILTER_RANK_DEFICIENT]}
    assert set(identity.loc[identity["arm"] == JEPA, "status"]) == {status}


def test_cli_reports_missing_views_and_failed_checks(tmp_path, monkeypatch, capsys):
    """Without inputs only PCA runs, nothing is overwritten, and a noncausal view exits with 1."""
    monkeypatch.setattr(b12, "PRIMARY", STUDY)
    monkeypatch.setattr(b12, "PLAN", PLAN)
    output, other = tmp_path / "b12.csv", tmp_path / "other.csv"
    assert b12.main(["--output", str(output)]) == 0
    table, printed = pd.read_csv(output), capsys.readouterr().out
    assert list(table) == list(b12.COLUMNS) and table["manifest_sha256"].isna().all()
    assert e0._sha256(output.read_bytes()) in printed and '"total"' in printed
    assert of(table, r0.ARM).groupby("arm")["status"].unique().map(list).to_dict() == {
        key[1]: [COMPLETE if key == b12.VIEWS[-1] else b12.NOT_SUPPLIED] for key in b12.VIEWS}
    assert len(of(table, innov.IDENTITY)) == 2
    with pytest.raises(FileExistsError):
        b12.main(["--output", str(output)])
    with pytest.raises(SystemExit):
        b12.main(["--output", str(other), "--device", "cpu"])
    monkeypatch.setattr(b12, "load_frozen", lambda *args: make_views(noncausal))
    assert b12.main(["--output", str(other)]) == 1
    arms = of(pd.read_csv(other), r0.ARM)
    failed = arms[arms["status"] == b02.CHECK_FAILED]
    assert set(failed["arm"]) == {JEPA} and len(failed) == 12
    assert set(failed["causal_prefix"].astype(str)) == {"False"}
