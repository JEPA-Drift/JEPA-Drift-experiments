"""Focused L4-INNOV checks on stub encoders and Gaussian fixtures; run `python -m pytest`."""
import contextlib
import io
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_innov as innov
from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l17 as l17
from experiments import dec26_l4_l18 as l18
from experiments import dec26_l4_risk as risk
from experiments import dec26_l4_temp as temp
from experiments import masked_night_data as d0
from experiments import masked_night_mask_ablation as a1
from experiments import masked_night_monitor as m0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_linear import PCA
from experiments.masked_night_reconstruction import JEPA, array_sha256

PROFILE, KL, WIDTH = r0.SMOKE.profile, d0.KL_LEVELS[1], 8
PLAN = risk.Plan(
    l03.SMOKE_ONLY, PROFILE.world_id,
    {d0.HEAD_TRAIN: 5, d0.NORM: 2, d0.DIAG: 2, d0.CAL: 20, d0.HOLD: 4, d0.ALT: 3},
    innov.FINAL.first)
WORLD = d0.make_world(e0.SEED, PROFILE.world_id)
TARGET = d0.make_target(WORLD, d0.MEAN, KL)
SHIFT = d0.target_moments(WORLD, TARGET)[0]
DRAWS = temp.Draws(WORLD, PLAN, TARGET, SHIFT)
STUDY = l12.Study(r0.SMOKE, 0, "cpu", 0, "")
PROVENANCE = dict.fromkeys(l17.PROVENANCE, "stub")
OUTCOMES = {r0.ALARM: "hold_risk", r0.LOSS: "mean_loss", r0.USEFUL: "useful_recall",
            r0.PREALARM: "prealarm_rate"}


def make_families():
    """Random linear tokens of the four encoders, and the real linear controls."""
    rng, families = np.random.default_rng(7), []
    pretrain = a1._fit_rows(l12.CELL, PROFILE)[d0.PRETRAIN]
    for arm in l12.ENCODERS:
        weights = rng.standard_normal((d0.OBS_DIM, l12.TOKEN_DIM))
        families.append(l12.token_family(
            arm, lambda rows, weights=weights: rows @ weights, pretrain,
            {"state_sha256": f"state {arm}"}))
    return [*families, l12.linear_family(pretrain)]


def run_case(patch, families):
    """Table of one run on stub families, without any file."""
    patch.setattr(l12, "freeze_families", lambda *args: (families, PROVENANCE))
    return innov.run(STUDY, PLAN, None, None, device="cpu")[0]


def spy(patch, owner, name, events, describe):
    """Log describe(args, options) of every call of one function of a module."""
    real = getattr(owner, name)

    def logged(*args, **options):
        """Log, then call the real function."""
        events.append(describe(args, options))
        return real(*args, **options)

    patch.setattr(owner, name, logged)


def of(table, record):
    """Rows of one record type."""
    return table[table["record"] == record]


def refuse(*args, **options):
    """Stand-in for a draw that must not happen."""
    pytest.fail("drew a path")


def autoregression(n, width, seed=3):
    """Unit innovations and their L18 AR(0.6) levels, each (n, 375, width)."""
    null = np.random.default_rng(seed).standard_normal((n, d0.TICKS, width))
    return null, l18.autoregress(null)


def operators():
    """One fitted raw filter and one fitted latent filter, with nonzero centers."""
    raw = innov.fit_raw(autoregression(6, d0.OBS_DIM)[1] + 2.0)
    latent = innov.fit_latent(autoregression(6, WIDTH)[1] - 3.0)
    return (raw.operator, d0.OBS_DIM), (latent.operator, WIDTH)


@pytest.fixture(scope="module")
def families():
    """Stub families shared by every run."""
    return make_families()


@pytest.fixture(scope="module")
def smoke(families, tmp_path_factory):
    """Published CLI table, printed text and the logged order of draws, fits and reads."""
    output, printed = tmp_path_factory.mktemp("published") / "innov.csv", io.StringIO()
    argv = ["--checkpoint-dir", "private-states", "--source-csv", "l05.csv", "--device", "cpu",
            "--output", str(output)]
    events = []
    with pytest.MonkeyPatch.context() as patch, contextlib.redirect_stdout(printed):
        patch.setattr(l12, "freeze_families", lambda *args: (families, PROVENANCE))
        patch.setattr(innov, "PRIMARY", STUDY)
        patch.setattr(innov, "FINAL", PLAN)
        spy(patch, temp, "sample_rows", events, lambda args, kw: (args[1], kw["replicate"]))
        spy(patch, temp, "sample_pair", events, lambda args, kw: (d0.ALT, kw["replicate"]))
        spy(patch, temp, "rank_boundary", events, lambda args, kw: "cut")
        for name in ("fit_raw", "fit_latent", "fit_reference", "first_alarms"):
            spy(patch, innov, name, events, lambda args, kw, name=name: name)
        assert innov.main(argv) == 0
        with pytest.raises(FileExistsError):
            innov.main(argv)
    return SimpleNamespace(output=output, printed=printed.getvalue(), events=events,
                           table=pd.read_csv(output, float_precision="round_trip"))


def test_production_choices_are_fixed():
    """One frozen unit, three views, four filters and disjoint fresh counters."""
    study, plan, smoke_plan = innov.PRIMARY, innov.FINAL, innov.SMOKE
    assert study is l12.PRIMARY and study.source_sha256 == (
        "d185e9bb12703d0d207ec4a7de76fb8534dee1f2a09979a262da608333bfcb78")
    assert (plan.world_id, study.init_id, plan.scope) == (101, 0, l03.PILOT_MECHANISTIC)
    assert innov.VIEWS == temp.VIEWS and innov.ALPHA == 0.05 and innov.NORM_TICKS == 256
    assert tuple(innov.FILTERS) == ("UNFILTERED", "RAW_FITTED", "LATENT_FITTED", "RAW_ORACLE")
    assert plan.n == {d0.HEAD_TRAIN: 32, d0.NORM: 16, d0.DIAG: 8, d0.CAL: 2048, d0.HOLD: 4096,
                      d0.ALT: 256}
    assert plan.first == {d0.HEAD_TRAIN: 150000, d0.NORM: 155000, d0.DIAG: 180000,
                          d0.CAL: 160000, d0.HOLD: 165000, d0.ALT: 170000}
    assert (smoke_plan.world_id, smoke_plan.scope) == (990001, l03.SMOKE_ONLY)
    assert min(smoke_plan.first.values()) > 180007 and set(smoke_plan.n) == set(plan.n)
    ranks = np.arange(float(smoke_plan.n[d0.CAL]))
    assert temp.fresh_cut(innov.AR_NULL, ranks).threshold.alpha == 0.05
    for chosen in (plan, smoke_plan):
        spans = sorted((first, first + chosen.n[role]) for role, first in chosen.first.items())
        assert all(left[1] <= right[0] for left, right in zip(spans, spans[1:]))


def test_only_the_exact_frozen_sources_are_accepted(families, tmp_path, monkeypatch):
    """A wrong L05 file, a missing manifest or a missing view fails before any path is drawn."""
    monkeypatch.setattr(temp, "batches", refuse)
    study, path = replace(innov.PRIMARY, device="cpu"), tmp_path / "l05.csv"
    path.write_text("record\n")
    with pytest.raises(ValueError, match="source CSV sha256"):
        innov.run(study, innov.FINAL, path, tmp_path, device="cpu")
    with monkeypatch.context() as patch:
        patch.setattr(l12, "load_source", lambda *args: {})
        with pytest.raises(ValueError, match="manifest.json is not a regular file"):
            innov.run(study, innov.FINAL, path, tmp_path, device="cpu")
    with pytest.raises(ValueError, match="frozen views"):
        run_case(monkeypatch, families[1:])


def test_roles_are_separate_and_sealed_before_the_final_paths(smoke):
    """Filters read FIT, references NORM and cutoffs CAL, all before HOLD and ALT are drawn."""
    def draws(role):
        """Every draw of one role."""
        return [(role, PLAN.first[role] + base) for base in range(PLAN.n[role])]

    assert smoke.events == [
        *draws(d0.HEAD_TRAIN), "fit_raw", *["fit_latent"] * 3, *draws(d0.NORM),
        *["fit_reference"] * 12, *draws(d0.DIAG), *draws(d0.CAL), *["cut"] * 12,
        *draws(d0.HOLD), *["first_alarms"] * 12, *draws(d0.ALT), *["first_alarms"] * 24]
    order = [smoke.printed.index(text) for text in (
        "target_lock_sha256=", "CAL paths=", "seal_sha256=", "HOLD paths=", "ALT paths=")]
    assert order == sorted(order)
    assert len({event for event in smoke.events if isinstance(event, tuple)}) == 36


def test_filters_read_one_past_tick_of_their_own_path():
    """A changed level moves its tick and the next one only, and tick 0 is returned unchanged."""
    for operator, width in operators():
        paths = autoregression(3, width, seed=5)[1]
        changed = paths.copy()
        changed[1, 200] += 1.0
        before, after = (innov.apply_filter(operator, rows) for rows in (paths, changed))
        moved = (before != after).any(axis=2)
        assert np.argwhere(moved).tolist() == [[1, 200], [1, 201]]
        np.testing.assert_array_equal(before[:, 0], paths[:, 0])
        alone = np.concatenate([innov.apply_filter(operator, path[None]) for path in paths])
        np.testing.assert_allclose(alone, before, atol=1e-10)
        lag = operator.lag if np.ndim(operator.lag) else operator.lag * np.eye(width)
        residual = (paths[:, 1:] - operator.center) - (paths[:, :-1] - operator.center) @ lag
        np.testing.assert_allclose(
            before[:, 1:], operator.center + operator.gain * residual, atol=1e-10)


def test_fits_use_within_path_pairs_only():
    """The coefficients equal explicit sums over paths, and path order does not matter."""
    paths = autoregression(4, WIDTH)[1] + np.arange(4.0)[:, None, None] * 10.0
    center = paths.mean(axis=(0, 1))
    cross, gram = np.zeros((2, WIDTH, WIDTH))
    for path in paths - center:
        gram += path[:-1].T @ path[:-1]
        cross += path[:-1].T @ path[1:]
    raw, latent = innov.fit_raw(paths), innov.fit_latent(paths)
    assert raw.lag_coefficient == pytest.approx(np.trace(cross) / np.trace(gram))
    np.testing.assert_allclose(latent.operator.lag, np.linalg.solve(gram, cross), atol=1e-8)
    shuffled = innov.fit_latent(paths[[2, 0, 3, 1]])
    np.testing.assert_allclose(shuffled.operator.lag, latent.operator.lag, atol=1e-8)
    joined = paths.reshape(1, -1, WIDTH)
    assert abs(innov.fit_raw(joined).lag_coefficient - raw.lag_coefficient) > 1e-4


def test_zero_lag_is_an_exact_identity(smoke):
    """Zero lag returns the same bits, so the frozen codes and scores are unchanged too."""
    for width, lag, gain in ((d0.OBS_DIM, 0.0, 1.0),
                             (WIDTH, np.zeros((WIDTH, WIDTH)), np.ones(WIDTH))):
        paths = autoregression(2, width)[0]
        operator = innov.LagFilter(np.linspace(-3.0, 7.0, width), lag, gain)
        np.testing.assert_array_equal(innov.apply_filter(operator, paths), paths)
    rows = of(smoke.table, innov.IDENTITY)
    assert len(rows) == 6 and set(rows["status"]) == {r0.COMPLETE}
    assert set(rows["role"]) == {d0.DIAG} and set(rows["cohort"]) == {"IID_FIXTURE"}
    assert set(rows["base_sha256"]) == set(rows["rows_sha256"])
    for name in ("transform_equal", "codes_equal", "scores_equal"):
        assert set(rows[name].astype(str)) == {"True"}
    assert (rows["max_code_difference"] == 0.0).all()


def test_both_alternatives_share_a_prefix_and_one_innovation_base(smoke):
    """One step enters after the recursion and one before it, on the same null innovations."""
    [(null, cohorts)] = innov.batches(DRAWS, d0.ALT)
    background, shifted = l18.autoregress(null), null.copy()
    shifted[:, d0.ONSET:] += SHIFT
    step, ramp = cohorts[innov.OBSERVED_STEP], cohorts[innov.INNOVATION_SHIFT]
    for rows in (step, ramp):
        np.testing.assert_array_equal(rows[:, :d0.ONSET], background[:, :d0.ONSET])
    np.testing.assert_array_equal(step, l18.derive(WORLD, null, SHIFT)[l18.AR])
    np.testing.assert_array_equal(ramp, l18.autoregress(shifted))
    moved = ramp - background
    np.testing.assert_allclose(moved[:, d0.ONSET], np.tile(0.8 * SHIFT, (3, 1)), atol=1e-10)
    np.testing.assert_allclose(moved[:, -1], np.tile(2.0 * SHIFT, (3, 1)), atol=1e-10)
    arms = of(smoke.table, r0.ARM)
    alt = arms[arms["role"] == d0.ALT].set_index("cohort")
    assert set(alt["base_sha256"]) == {array_sha256(null)}
    for name, rows in cohorts.items():
        assert set(alt.loc[name, "rows_sha256"]) == {array_sha256(rows)}
    gains = alt.groupby("cohort")[["level_gain_first", "level_gain_limit"]].first()
    np.testing.assert_allclose(gains.loc[innov.OBSERVED_STEP], [1.0, 1.0])
    np.testing.assert_allclose(gains.loc[innov.INNOVATION_SHIFT], [0.8, 2.0])


def test_both_raw_block_kls_match_the_gaussian_law():
    """The KL of 125 changed ticks given the prefix is checked for both constructions."""
    prefix, step = 3, 0.7
    size = prefix + m0.LOSS_CAP
    response = l18.autoregress(np.eye(size)[:, :, None])[:, :, 0].T
    block, zero = response[prefix:, prefix:], np.zeros(m0.LOSS_CAP)
    covariance, per_tick = block @ block.T, step ** 2 / 2
    for mean, expected in (
            (zero + step, temp.block_kl(per_tick, 0.6)),
            (block @ (zero + step), innov.innovation_block_kl(per_tick))):
        measured = d0.gaussian_kl(mean, covariance, zero, covariance)
        assert expected == pytest.approx(measured)
    locked = innov.lock_targets(DRAWS)
    observed, innovation = (locked[name] for name in (
        innov.OBSERVED_STEP, innov.INNOVATION_SHIFT))
    assert observed["raw_block_kl"] == pytest.approx(KL * (1 + 124 * 0.4 ** 2) / 0.64)
    assert innovation["raw_block_kl"] == pytest.approx(125 * KL)
    for fields in locked.values():
        assert fields["kl_comparison"] == "NOT_INFORMATION_MATCHED"
        assert fields["encoded_block_kl_status"] == temp.UNAVAILABLE


def test_known_coefficients_are_recovered():
    """The raw fit finds 0.6, the oracle inverts the recursion, and a known VAR is recovered."""
    null, paths = autoregression(16, d0.OBS_DIM)
    fitted = innov.fit_raw(paths + 5.0)
    assert fitted.status == r0.COMPLETE
    assert fitted.lag_coefficient == pytest.approx(0.6, abs=0.01)
    np.testing.assert_allclose(fitted.center, 5.0, atol=0.2)
    assert fitted.operator.gain == pytest.approx(1 / np.sqrt(1 - fitted.lag_coefficient ** 2))
    white = innov.apply_filter(fitted.operator, paths + 5.0)
    assert abs(innov.fit_raw(white).lag_coefficient) < 0.01
    assert white.std() == pytest.approx(1.0, abs=0.02)
    oracle = innov.raw_filter(np.zeros(d0.OBS_DIM), l18.AR_PHI).operator
    np.testing.assert_allclose(innov.apply_filter(oracle, paths), null, atol=1e-10)
    lag = 0.5 * np.eye(WIDTH) + 0.1 * np.eye(WIDTH, k=1)
    codes = np.random.default_rng(4).standard_normal((200, d0.TICKS, WIDTH))
    codes *= np.linspace(1.0, 2.0, WIDTH)
    for tick in range(1, d0.TICKS):
        codes[:, tick] += codes[:, tick - 1] @ lag
    latent = innov.fit_latent(codes)
    assert (latent.status, latent.lag_rank) == (r0.COMPLETE, WIDTH)
    np.testing.assert_allclose(latent.operator.lag, lag, atol=0.04)
    moved = innov.apply_filter(latent.operator, codes)[:, 1:]
    np.testing.assert_allclose(moved.std(axis=(0, 1)), codes.std(axis=(0, 1)))
    pairs = np.einsum("nti,ntj->ij", codes[:, :-1] - latent.center, moved - latent.center)
    np.testing.assert_allclose(pairs / moved[..., 0].size, 0.0, atol=1e-8)


@pytest.mark.parametrize("fit, name, status", (
    ("fit_raw", "missing", innov.FILTER_NONFINITE),
    ("fit_raw", "constant", innov.FILTER_ZERO_LAG),
    ("fit_raw", "growing", innov.FILTER_UNSTABLE),
    ("fit_latent", "missing", innov.FILTER_NONFINITE),
    ("fit_latent", "constant", innov.FILTER_RANK_DEFICIENT),
    ("fit_latent", "repeated", innov.FILTER_RANK_DEFICIENT),
    ("fit_latent", "rotated", innov.FILTER_ZERO_SCALE)))
def test_unusable_fits_are_labeled(fit, name, status):
    """Nonfinite, unstable, rank deficient and residual-free fits return no operator."""
    rng = np.random.default_rng(6)
    start, paths = rng.standard_normal((16, WIDTH)), rng.standard_normal((4, 30, WIDTH))
    start = np.concatenate([start, -start])
    rotation = np.linalg.qr(rng.standard_normal((WIDTH, WIDTH)))[0]
    turns = [np.linalg.matrix_power(rotation, tick) for tick in range(20)]
    missing, repeated = paths.copy(), paths.copy()
    missing[1, 4, 2], repeated[..., 3] = np.nan, paths[..., 5]
    cases = {"missing": missing, "constant": np.full((4, 30, WIDTH), 0.1), "repeated": repeated,
             "growing": np.stack([2.0 ** tick * start for tick in range(10)], axis=1),
             "rotated": np.stack([start @ turn for turn in turns], axis=1)}
    found = getattr(innov, fit)(cases[name])
    assert found.status == status and found.operator is None
    if status == innov.FILTER_RANK_DEFICIENT:
        assert found.lag_rank < WIDTH


def test_each_arm_has_its_own_norm_reference(families, smoke):
    """The raw fitted PCA reference is the one of its filtered first 256 NORM ticks."""
    [(_, fit)], [(_, norm)] = (innov.batches(DRAWS, role) for role in (d0.HEAD_TRAIN, d0.NORM))
    fitted = innov.fit_raw(fit[innov.AR_NULL])
    rows = innov.apply_filter(fitted.operator, norm[innov.AR_NULL])[:, :256]
    view = families[-1].views[innov.VIEWS[-1]]
    reference = m0.fit_reference(view.project(rows.reshape(-1, d0.OBS_DIM)), d0.NORM)
    fits = of(smoke.table, l03.FIT)
    assert len(fits) == 12 and fits["monitor_reference_sha256"].nunique() == 12
    row = fits[(fits["arm"] == PCA) & (fits["filter"] == innov.RAW_FITTED)].iloc[0]
    assert row["monitor_reference_sha256"] == risk._reference_sha256(reference)
    assert row["lag_coefficient"] == fitted.lag_coefficient
    assert row["filter_fit_sha256"] == array_sha256(fit[innov.AR_NULL])
    assert (row["role"], row["n_fit_paths"], row["n_lag_pairs"]) == (d0.HEAD_TRAIN, 5, 5 * 374)
    assert row["norm_rows_sha256"] == array_sha256(norm[innov.AR_NULL][:, :256])
    assert (fits.loc[fits["filter"] == innov.LATENT_FITTED, "lag_rank"] == WIDTH).all()
    oracle = fits[fits["filter"] == innov.RAW_ORACLE]
    assert set(oracle["filter_class"]) == {"ORACLE_DIAGNOSTIC"}
    assert (oracle["lag_coefficient"] == 0.6).all() and oracle["n_lag_pairs"].isna().all()


def test_published_table_is_complete_and_paired(smoke):
    """Record counts, digests, and every contrast as the difference of two ARM rows."""
    table = smoke.table
    assert list(table) == list(innov.COLUMNS) and set(table["status"]) == {r0.COMPLETE}
    assert table["record"].value_counts().to_dict() == {
        l03.FIT: 12, innov.IDENTITY: 6, l17.CUT: 12, r0.ARM: 36, r0.CONTRAST: 63}
    assert e0._sha256(smoke.output.read_bytes()) in smoke.printed
    assert "peak_rss_kib" in smoke.printed and "seconds" in smoke.printed
    assert "private-states" not in smoke.printed + smoke.output.read_text()
    assert set(of(table, l17.CUT)["n_cal"]) == {20} and table["boundary"].nunique() == 12
    sides = of(table, r0.ARM).set_index(["arm", "filter", "cohort"])
    for row in of(table, r0.CONTRAST).to_dict("records"):
        left, right = (sides.loc[(row["arm"], name, row["cohort"])]
                       for name in (row["filter"], innov.UNFILTERED))
        column = OUTCOMES[row["metric"]]
        assert row["delta"] == pytest.approx(left[column] - right[column])
        assert (row["hold_risk"], row["reference_hold_risk"]) == (
            left["hold_risk"], right["hold_risk"])
        assert (row["boundary"], row["reference_boundary"]) == (
            left["boundary"], right["boundary"])
        assert (row["reference_filter"], row["contrast"]) == (
            innov.UNFILTERED, "FILTER_MINUS_UNFILTERED")
        assert (row["deff"], row["n_pairs"]) == (1.0, row["n_base"])


@pytest.mark.parametrize("tick, loss, useful, prealarm", (
    (100, 125.0, 0.0, 1.0), (126, 1.0, 1.0, 0.0)))
def test_final_paths_have_known_first_hits(
        families, smoke, monkeypatch, tick, loss, useful, prealarm):
    """A spike before onset is a prealarm at full cost, and a huge shift alarms at onset."""
    shift = SHIFT if tick == 100 else np.full(d0.OBS_DIM, 1000.0)

    def quiet(world, role, n, *, replicate):
        """HOLD rows at a hundredth of their scale, and every other role unchanged."""
        rows = d0.sample_rows(world, role, n, replicate=replicate)
        return 0.01 * rows if role == d0.HOLD else rows

    def twins(world, target, *, replicate):
        """A quiet twin, with one spike before onset if asked, and its shifted innovations."""
        null = 0.01 * d0.sample_pair(world, target, replicate=replicate)[0]
        if tick == 100:
            null[99] += 1000.0
        alt = null.copy()
        alt[d0.ONSET:] += shift
        return null, alt

    monkeypatch.setattr(temp, "sample_rows", quiet)
    monkeypatch.setattr(temp, "sample_pair", twins)
    monkeypatch.setattr(innov, "target_moments", lambda *args: (shift, None))
    table = run_case(monkeypatch, families)
    cutoffs = [of(found, l17.CUT)["boundary"].tolist() for found in (table, smoke.table)]
    assert cutoffs[0] == cutoffs[1]
    arms = of(table, r0.ARM)
    alt = arms[arms["role"] == d0.ALT]
    assert set(arms["status"]) == {r0.COMPLETE} and (arms["hold_risk"] == 0.0).all()
    for name, value in (("mean_loss", loss), ("useful_recall", useful),
                        ("prealarm_rate", prealarm)):
        assert (alt[name] == value).all()
    assert (of(table, r0.CONTRAST)["delta"] == 0.0).all()


def test_known_first_hits_give_known_contrasts():
    """Partitions and paired deltas follow from four bases, and one failed path withholds."""
    threshold = m0.Threshold(1.0, 0.05, 0.05, (), {}, 19, d0.TICKS)
    new = ([-1, -1, 200, -1], [100, 130, -1, 251], [100, 130, -1, 251])
    old = ([100, -1, 200, 130], [100, 126, 150, -1], [100, 126, 150, -1])
    monitors = {arm: r0.Monitor(r0.COMPLETE, threshold, {
        place: np.array(hits) for place, hits in zip(
            innov.FINALS, old if arm[1] == innov.UNFILTERED else new)}) for arm in innov.ARMS}
    sealed = innov.Sealed(
        None, {arm: {"filter": arm[1]} for arm in innov.ARMS}, monitors, {}, {}, {}, "")
    sets = {place: {"role": place[0], "cohort": place[1]} for place in innov.FINALS}
    expected = {r0.ALARM: -0.5, r0.LOSS: 26.0, r0.USEFUL: -0.25, r0.PREALARM: 0.0}
    rows = list(innov.contrast_rows(sealed, monitors, sets))
    assert len(rows) == 63
    for row in rows:
        assert row["delta"] == pytest.approx(expected[row["metric"]])
        assert (row["status"], row["n_pairs"], row["deff"]) == (r0.COMPLETE, 4, 1.0)
        assert (row["hold_risk"], row["reference_hold_risk"]) == (0.25, 0.75)
    arms = {(row["filter"], row["cohort"]): row
            for row in innov.arm_rows(sealed, monitors, sets, {})}
    alt = arms[innov.RAW_FITTED, innov.INNOVATION_SHIFT]
    counts = [alt[f"n_{name}"] for name in ("prealarm", "useful", "late", "no_alarm", "invalid")]
    assert counts == [1, 1, 1, 1, 0] and (alt["mean_loss"], alt["mean_delay"]) == (95.0, 5.0)
    monitors[innov.ARMS[0]].hits[d0.ALT, innov.OBSERVED_STEP][3] = m0.INVALID
    failed = [row for row in innov.contrast_rows(sealed, monitors, sets)
              if row["status"] == r0.PAIR_INVALID]
    assert len(failed) == 9 and not any("delta" in row for row in failed)
    withheld = [row for row in innov.arm_rows(sealed, monitors, sets, {})
                if row["status"] == innov.WITHHELD]
    assert [row["filter"] for row in withheld] == [innov.UNFILTERED]


def test_a_rank_deficient_view_loses_its_latent_filter_only(families, monkeypatch):
    """A dead code column withholds the latent filter and keeps every other arm of the view."""
    view = families[0].views[innov.VIEWS[0]]

    def project(features):
        """Codes with a constant last column."""
        codes = view.project(features).copy()
        codes[:, -1] = 0.0
        return codes

    family = families[0]._replace(views={innov.VIEWS[0]: view._replace(project=project)})
    table = run_case(monkeypatch, [family, *families[1:]])
    failed = (table["arm"] == JEPA) & (table["filter"] == innov.LATENT_FITTED)
    assert set(table.loc[~failed, "status"]) == {r0.COMPLETE}
    lost = table[failed]
    arms, pairs = of(lost, r0.ARM), of(lost, r0.CONTRAST)
    assert set(of(lost, l03.FIT)["lag_rank"]) == {WIDTH - 1}
    assert set(arms["status"]) == {innov.FILTER_RANK_DEFICIENT}
    assert arms[["boundary", "hold_risk", "mean_loss"]].isna().all().all()
    assert set(pairs["status"]) == {r0.PAIR_UNUSABLE} and pairs["delta"].isna().all()
    assert set(pairs["reference_cut_status"]) == {r0.COMPLETE}


def test_failed_hold_paths_withhold_risk_without_moving_a_cutoff(families, smoke, monkeypatch):
    """Nonfinite HOLD codes are counted and withheld, and the sealed cutoffs stay the same."""
    def encode(rows):
        """JEPA tokens, nonfinite on the HOLD batch only."""
        tokens = families[0].encode(rows)
        return np.nan * tokens if len(rows) == PLAN.n[d0.HOLD] * d0.TICKS else tokens

    table = run_case(monkeypatch, [families[0]._replace(encode=encode), *families[1:]])
    assert set(table["seal_sha256"]) == set(smoke.table["seal_sha256"])
    arms, pairs = (of(table, name) for name in (r0.ARM, r0.CONTRAST))
    lost = arms[(arms["arm"] == JEPA) & (arms["role"] == d0.HOLD)]
    assert len(lost) == 4 and set(lost["status"]) == {innov.WITHHELD}
    assert (lost["n_invalid"] == 4).all() and (lost["n_failed"] == 4).all()
    assert arms.loc[arms["arm"] == JEPA, "hold_risk"].isna().all()
    assert set(arms.loc[arms["role"] == d0.ALT, "status"]) == {r0.COMPLETE}
    assert arms.loc[arms["arm"] != JEPA, "hold_risk"].notna().all()
    broken = pairs[(pairs["arm"] == JEPA) & (pairs["role"] == d0.HOLD)]
    assert set(broken["status"]) == {r0.PAIR_INVALID} and broken["delta"].isna().all()


def test_batch_size_changes_no_path_and_no_cutoff(families, smoke, monkeypatch):
    """Smaller R0 batches keep every digest, and the cutoffs up to rounding."""
    monkeypatch.setattr(r0, "PATH_BATCH", 3)
    table = run_case(monkeypatch, families)
    for name in ("base_sha256", "rows_sha256", "norm_rows_sha256", "cal_rows_sha256"):
        assert table[name].dropna().tolist() == smoke.table[name].dropna().tolist()
    for name in ("boundary", "lag_coefficient"):
        np.testing.assert_allclose(table[name].astype(float), smoke.table[name], rtol=1e-6)
