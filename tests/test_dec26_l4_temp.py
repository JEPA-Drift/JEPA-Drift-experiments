"""Focused L4-TEMP checks on stub encoders and a synthetic L05 table; run `python -m pytest`."""
import contextlib
import io
from collections import Counter
from dataclasses import replace
from itertools import product
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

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
from experiments.masked_night_reconstruction import JEPA, RECONSTRUCTION, array_sha256

SCREEN, PROFILE, KL = r0.SMOKE, r0.SMOKE.profile, d0.KL_LEVELS[1]
PLAN = risk.Plan(l03.SMOKE_ONLY, PROFILE.world_id,
                 {d0.NORM: 2, d0.CAL: 20, d0.HOLD: 4, d0.ALT: 3}, temp.FINAL.first)
WORLD = d0.make_world(e0.SEED, PROFILE.world_id)
TARGET = d0.make_target(WORLD, d0.MEAN, KL)
SHIFT = d0.target_moments(WORLD, TARGET)[0]
DRAWS = temp.Draws(WORLD, PLAN, TARGET, SHIFT)
THRESHOLD = m0.Threshold(1.0, 0.05, 0.05, (), {}, 19, d0.TICKS)
PROVENANCE = dict.fromkeys(l17.PROVENANCE, "stub")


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


def source_table(families):
    """L05 CAL rows of the three views, measured by the original R0 screen."""
    norm = d0.sample_rows(WORLD, d0.NORM, SCREEN.n_norm, replicate=1)
    cal = np.stack([d0.sample_rows(WORLD, d0.CAL, d0.TICKS, replicate=base)
                    for base in range(SCREEN.n_cal)])
    sets = {r0.CAL_COHORT: {"n_base": len(cal), "rows_sha256": array_sha256(cal)}}
    shared = {"norm_sha256": array_sha256(norm), "norm_replicate": 1, "n_norm": len(norm),
              "n_cal": len(cal)}
    rows = []
    for family in families:
        for key in filter(temp.VIEWS.__contains__, family.views):
            view = family.views[key]
            screened = r0._measure(
                lambda x, family=family, view=view: view.project(family.encode(x)),
                {"dim": key[2], "state_sha256": view.fields["state_sha256"]}, norm,
                {r0.CAL_COHORT: cal}, False, SCREEN.alphas)
            rows.extend({**shared, "readout": key[0], **row}
                        for row in r0._arm_rows(key[1], screened, sets, SCREEN.alphas))
    return pd.DataFrame(rows, columns=list(l03.COLUMNS))


def write_source(table, path):
    """Write a source table and return the study that declares its digest."""
    data = table.to_csv(index=False).encode()
    path.write_bytes(data)
    return l12.Study(SCREEN, 0, "cpu", len(table), e0._sha256(data))


@pytest.fixture(scope="module")
def case(tmp_path_factory):
    """Stub families with their synthetic L05 table, file and study."""
    families, path = make_families(), tmp_path_factory.mktemp("temp") / "l05.csv"
    table = source_table(families)
    return SimpleNamespace(
        families=families, table=table, path=path, study=write_source(table, path))


def run_case(patch, case, **changes):
    """Table of one run on the stub case with replaced families, path or study."""
    found = SimpleNamespace(**{**vars(case), **changes})
    patch.setattr(l12, "freeze_families", lambda *args: (found.families, PROVENANCE))
    return temp.run(found.study, PLAN, found.path, None, device="cpu")[0]


def spy(patch, name, events, describe):
    """Log describe(args, options) of every call of one function of the module."""
    real = getattr(temp, name)

    def logged(*args, **options):
        """Log, then call the real function."""
        events.append(describe(args, options))
        return real(*args, **options)

    patch.setattr(temp, name, logged)


def counted(family, sizes):
    """The same family, logging how many rows each encode call reads."""
    def encode(rows):
        """Log, then encode."""
        sizes.append(len(rows))
        return family.encode(rows)

    return family._replace(encode=encode)


@pytest.fixture(scope="module")
def smoke(case, tmp_path_factory):
    """Published CLI table, printed text and the logged draws, cutoffs, reads and work."""
    output, printed = tmp_path_factory.mktemp("published") / "temp.csv", io.StringIO()
    events, scored, encoded = [], [], []
    families = [counted(family, encoded) for family in case.families]
    argv = ["--checkpoint-dir", "private-states", "--source-csv", str(case.path),
            "--device", "cpu", "--output", str(output)]
    with pytest.MonkeyPatch.context() as patch, contextlib.redirect_stdout(printed):
        patch.setattr(l12, "freeze_families", lambda *args: (families, PROVENANCE))
        patch.setattr(temp, "PRIMARY", case.study)
        patch.setattr(temp, "FINAL", PLAN)
        spy(patch, "sample_rows", events, lambda args, kw: (args[1], kw["replicate"], args[2]))
        spy(patch, "sample_pair", events, lambda args, kw: (d0.ALT, kw["replicate"], d0.TICKS))
        spy(patch, "rank_boundary", events, lambda args, kw: "cut")
        spy(patch, "first_alarms", events, lambda args, kw: "read")
        spy(patch, "score_paths", scored, lambda args, kw: len(args[1]))
        assert temp.main(argv) == 0
        with pytest.raises(FileExistsError):
            temp.main(argv)
    return SimpleNamespace(output=output, printed=printed.getvalue(), events=events,
                           scored=scored, encoded=encoded,
                           table=pd.read_csv(output, float_precision="round_trip"))


def of(table, record):
    """Rows of one record type."""
    return table[table["record"] == record]


def refuse(*args, **options):
    """Stand-in for a draw that must not happen."""
    pytest.fail("drew a fresh path")


def test_production_choices_are_fixed():
    """One frozen unit, three views, one alpha, four rules and disjoint fresh counters."""
    study, plan, smoke_plan = temp.PRIMARY, temp.FINAL, temp.SMOKE
    assert study is l12.PRIMARY and study.source_sha256 == (
        "d185e9bb12703d0d207ec4a7de76fb8534dee1f2a09979a262da608333bfcb78")
    profile = study.screen.profile
    assert (profile.world_id, study.init_id, profile.recipe.epochs, study.screen.n_cal) == (
        101, 0, 40, 128)
    assert temp.VIEWS == (
        ("TOKEN_PCA", JEPA, 8), ("TOKEN_PCA", RECONSTRUCTION, 8), ("DIRECT", PCA, 8))
    assert (plan.world_id, plan.scope) == (101, l03.PILOT_MECHANISTIC)
    assert plan.n == {d0.NORM: 16, d0.CAL: 2048, d0.HOLD: 4096, d0.ALT: 256}
    assert plan.first == {d0.NORM: 120000, d0.CAL: 125000, d0.HOLD: 130000, d0.ALT: 140000}
    assert (temp.ALPHA, temp.NORM_TICKS, temp.QUANTILES) == (0.05, 256, (0.5, 0.95, 0.99))
    assert tuple(temp.RULES) == (
        "OLD", "HIST_NORM_MATCHED_CAL", "MATCHED_NORM_MATCHED_CAL", "COMPOSITE")
    assert [rule.uses_condition_label for rule in temp.RULES.values()] == [
        False, True, True, False]
    assert (smoke_plan.world_id, smoke_plan.scope) == (990001, l03.SMOKE_ONLY)
    for role, first in plan.first.items():
        assert smoke_plan.first[role] >= first + plan.n[role]
    assert temp.fresh_cut(l18.IID, np.arange(float(smoke_plan.n[d0.CAL]))).threshold is not None


@pytest.mark.parametrize("column, value, message", (
    ("boundary", 1e9, "composite boundary"), ("rank_level", 0.5, "rank level"),
    ("state_sha256", "x", "state_sha256"), ("norm_replicate", 2, "norm_replicate"),
    ("n_active", 7, "n_active"), ("rows_sha256", "x", "source rows_sha256")))
def test_changed_source_rows_are_rejected_before_any_fresh_path(
        case, tmp_path, monkeypatch, column, value, message):
    """Altered CLEAN rows fail even when the file digest is the declared one."""
    table, path = case.table.copy(), tmp_path / "l05.csv"
    table.loc[(table["arm"] == JEPA) & (table["stratum"] == d0.CLEAN), column] = value
    monkeypatch.setattr(temp, "batches", refuse)
    with pytest.raises(ValueError, match=message):
        run_case(monkeypatch, case, path=path, study=write_source(table, path))


def test_file_and_norm_identity_are_exact(case, tmp_path, monkeypatch):
    """The L05 file digest, the regenerated NORM and all three views must match."""
    monkeypatch.setattr(temp, "batches", refuse)
    study = replace(temp.PRIMARY, device="cpu")
    with pytest.raises(ValueError, match="source CSV sha256"):
        temp.run(study, temp.FINAL, case.path, tmp_path, device="cpu")
    path = tmp_path / "l05.csv"
    study = write_source(case.table.assign(norm_sha256="x"), path)
    with pytest.raises(ValueError, match="regenerated NORM sha256"):
        run_case(monkeypatch, case, path=path, study=study)
    with pytest.raises(ValueError, match="frozen views"):
        run_case(monkeypatch, case, families=case.families[1:])


def test_every_cutoff_is_sealed_before_a_final_path(smoke):
    """L05 NORM, matched NORM, CAL and 18 rank cutoffs come first, then HOLD and ALT."""
    def draws(role):
        """Every draw of one fresh role."""
        return [(role, PLAN.first[role] + base, d0.TICKS) for base in range(PLAN.n[role])]

    reads = ["read"] * (3 * 3 * 4)
    assert smoke.events == [
        (d0.NORM, 1, SCREEN.n_norm), *draws(d0.NORM), *draws(d0.CAL), *["cut"] * (3 * 3 * 2),
        *draws(d0.HOLD), *reads, *draws(d0.ALT), *reads]
    assert smoke.printed.index("seal_sha256=") < smoke.printed.index("HOLD paths=")
    assert len({event[:2] for event in smoke.events if event not in ("cut", "read")}) == 30


def test_batches_are_encoded_and_scored_once(smoke):
    """Rules of one NORM basis share scores, and dropped encoders never run."""
    paths = [PLAN.n[role] for role in (d0.CAL, d0.HOLD, d0.ALT)]
    assert Counter(smoke.scored) == {n: 3 * 3 * 2 for n in paths}
    assert Counter(smoke.encoded) == {
        SCREEN.n_norm: 3, 2 * temp.NORM_TICKS: 3 * 3, **{n * d0.TICKS: 3 * 3 for n in paths}}


@pytest.mark.parametrize("role", temp.FINALS)
def test_final_paths_are_the_l18_transforms(smoke, monkeypatch, role):
    """L18 at the new counters gives the same rows, shift and digests, with a null prefix."""
    monkeypatch.setattr(l18, "FIRST_REPLICATE", PLAN.first[role])
    cohort, sets = l18.draw(WORLD, role, PLAN.n[role], TARGET)
    [(null, conditions)] = temp.batches(DRAWS, role)
    background, step = l18.derive(WORLD, null), SHIFT if role == d0.ALT else 0.0
    arms = of(smoke.table, r0.ARM)
    arms = arms[arms["role"] == role].set_index("condition")
    assert tuple(conditions) == tuple(cohort) == temp.CONDITIONS
    for name, rows in conditions.items():
        np.testing.assert_array_equal(rows, cohort[name])
        np.testing.assert_array_equal(rows[:, :125], background[name][:, :125])
        np.testing.assert_array_equal(rows[:, 125:], background[name][:, 125:] + step)
        for field in ("base_sha256", "rows_sha256"):
            assert set(arms.loc[name, field]) == {sets[name][field]}
    if role == d0.ALT:
        assert set(arms["shift_sha256"]) == {array_sha256(SHIFT)}
        assert set(arms["shift_rule"]) == {"RAW_FIXED"}


def test_autoregression_starts_stationary_and_fixes_the_block_kl():
    """The impulse response of L18 gives AR(1) covariances, and the KL of the changed block."""
    prefix, step = 3, 0.7
    size = prefix + m0.LOSS_CAP
    response = l18.autoregress(np.eye(size)[:, :, None])[:, :, 0].T
    ticks = np.arange(size)
    np.testing.assert_allclose(
        response @ response.T, 0.6 ** np.abs(ticks[:, None] - ticks), atol=1e-12)
    block = response[prefix:, prefix:]
    covariance, zero = block @ block.T, np.zeros(m0.LOSS_CAP)
    measured = d0.gaussian_kl(zero + step, covariance, zero, covariance)
    assert temp.block_kl(step ** 2 / 2, 0.6) == pytest.approx(measured)
    assert temp.block_kl(KL, 0.0) == 125 * KL
    assert temp.block_kl(KL, 0.6) == pytest.approx(KL * (1 + 124 * 0.4 ** 2) / 0.64)
    source = d0.source_covariance(WORLD)
    assert d0.gaussian_kl(SHIFT, source, 0 * SHIFT, source) == pytest.approx(KL)


def test_volatility_reads_only_earlier_ticks():
    """v starts at one, and a larger row at tick 200 first moves v at tick 201."""
    [(null, _)] = temp.batches(DRAWS, d0.NORM)
    variance, changed = d0.source_covariance(WORLD)[0, 0], null.copy()
    changed[:, 200] *= 3.0
    before, after = (l18.volatility(rows, variance) for rows in (null, changed))
    assert (before[:, 0] == 1.0).all()
    np.testing.assert_array_equal(after[:, :201], before[:, :201])
    assert (after[:, 201] > before[:, 201]).all()
    expected = 0.1 + before[:, 200] * (0.15 * null[:, 200, 0] ** 2 / variance + 0.75)
    np.testing.assert_allclose(before[:, 201], expected)


def test_matched_norm_reads_the_first_ticks_of_its_own_condition(case, smoke):
    """Each matched reference is fit_reference on 256 transformed ticks, beside the L05 one."""
    [(null, conditions)] = temp.batches(DRAWS, d0.NORM)
    family, key = case.families[-1], temp.VIEWS[-1]
    cuts = of(smoke.table, l17.CUT)
    pca = cuts[(cuts["arm"] == PCA) & (cuts["rule"] == temp.NORM_CAL)].set_index("condition")
    for name, paths in conditions.items():
        rows, row = paths[:, :256], pca.loc[name]
        reference = m0.fit_reference(
            family.views[key].project(family.encode(rows.reshape(-1, d0.OBS_DIM))), d0.NORM)
        assert row["norm_rows_sha256"] == array_sha256(rows)
        assert row["norm_base_sha256"] == array_sha256(null[:, :256])
        assert row["monitor_reference_sha256"] == risk._reference_sha256(reference)
        assert (row["norm_first_replicate"], row["n_norm_paths"], row["norm_ticks"]) == (
            120000, 2, 256)
    assert pca["monitor_reference_sha256"].nunique() == 3
    others = cuts[cuts["rule"] != temp.NORM_CAL]
    assert set(others["norm_rows_sha256"]) == set(case.table["norm_sha256"])
    assert (others.groupby("arm")["monitor_reference_sha256"].nunique() == 1).all()


def test_cutoffs_are_strict_and_the_composite_is_the_largest_component():
    """A score at the cutoff stays quiet, and 2048 CAL maxima use rank 102."""
    ranks, gains = np.arange(1.0, 20.0), dict(zip(temp.CONDITIONS, (1.0, 3.0, 2.0)))
    parts = {name: temp.fresh_cut(name, gain * ranks) for name, gain in gains.items()}
    found = temp.composite_cut(parts).threshold
    assert found.stratum_boundaries == {name: 19.0 * gain for name, gain in gains.items()}
    assert (found.boundary, found.binding, found.rank_level, found.n_base) == (
        57.0, (l18.AR,), 0.05, 19)
    scores = np.full((3, d0.TICKS), -np.inf)
    scores[:, m0.FIRST_TICK - 1:] = np.array([[57.0], [np.nextafter(57.0, np.inf)], [40.0]])
    assert m0.first_alarms(scores, found).tolist() == [m0.NO_ALARM, 65, m0.NO_ALARM]
    full = temp.fresh_cut(l18.IID, np.arange(2048.0)).threshold
    assert (full.boundary, full.rank_level, full.n_base) == (1946.0, 102 / 2049, 2048)
    tied = temp.composite_cut({**parts, l18.VOL: temp.fresh_cut(l18.VOL, 3.0 * ranks)})
    assert tied.threshold.binding == (l18.AR, l18.VOL)
    for bad, status in ((np.append(ranks[1:], np.nan), r0.CAL_INVALID),
                        (np.ones(19), r0.CAL_DEGENERATE)):
        failed = temp.fresh_cut(l18.AR, bad)
        composite = temp.composite_cut({**parts, l18.AR: failed})
        assert (failed.status, composite.status) == (status, status)
        assert failed.threshold is None and composite.threshold is None


def test_published_table_is_complete_and_source_blind(case, smoke):
    """Counts, statuses, historical cutoffs, components and KL labels of the CLI table."""
    table = smoke.table
    assert list(table) == list(temp.COLUMNS) and set(table["status"]) == {r0.COMPLETE}
    assert table["record"].value_counts().to_dict() == {
        l03.FIT: 3, l17.CUT: 33, temp.MAXIMUM_LAW: 27, r0.ARM: 72, r0.CONTRAST: 108}
    assert e0._sha256(smoke.output.read_bytes()) in smoke.printed
    assert "peak_rss_kib" in smoke.printed and "seconds" in smoke.printed
    assert "private-states" not in smoke.printed + smoke.output.read_text()
    cuts, arms = of(table, l17.CUT), of(table, r0.ARM)
    assert set(zip(cuts["rule"] == temp.OLD, cuts["n_cal"])) == {(True, 19), (False, 20)}
    known, blind = (cuts[cuts["rule"] == rule] for rule in (temp.HIST_CAL, temp.COMPOSITE))
    limits = arms.groupby(["arm", "rule"])["boundary"].agg(["min", "max"])
    for arm, largest in known.groupby("arm")["boundary"].max().items():
        assert tuple(limits.loc[(arm, temp.COMPOSITE)]) == (largest, largest)
    assert blind["condition"].isna().all() and (blind["binding"].astype(str) == "True").sum() == 3
    assert blind["component_boundary"].tolist() == known["boundary"].tolist()
    source = case.table[case.table["bank"] == m0.MEAN_BANK].groupby("arm")["boundary"].first()
    for arm, boundary in source.items():
        assert tuple(limits.loc[(arm, temp.OLD)]) == pytest.approx((boundary, boundary))
    wide = known.pivot(index="arm", columns="condition", values="boundary")
    assert (wide[l18.AR] > wide[l18.IID]).all()
    alt = arms[arms["role"] == d0.ALT].groupby("condition")
    assert alt["raw_block_kl_status"].first().to_dict() == {
        l18.IID: temp.EXACT_RAW, l18.AR: temp.EXACT_RAW, l18.VOL: temp.UNAVAILABLE}
    kl = alt["raw_block_kl"].max()
    assert kl[l18.IID] == pytest.approx(125 * KL) and np.isnan(kl[l18.VOL])
    assert kl[l18.AR] == pytest.approx(KL * 20.84 / 0.64)
    assert set(alt["encoded_block_kl_status"].first()) == {temp.UNAVAILABLE}


def test_contrasts_are_paired_differences_from_old(smoke):
    """Every row repeats the difference of two ARM rows beside both attained HOLD risks."""
    names = {r0.ALARM: "hold_risk", r0.LOSS: "mean_loss", r0.USEFUL: "useful_recall",
             r0.PREALARM: "prealarm_rate"}
    sides = of(smoke.table, r0.ARM).set_index(["arm", "condition", "role", "rule"])
    for row in of(smoke.table, r0.CONTRAST).to_dict("records"):
        left, right = (sides.loc[(row["arm"], row["condition"], row["role"], rule)]
                       for rule in (row["rule"], temp.OLD))
        column = names[row["metric"]]
        assert row["delta"] == pytest.approx(left[column] - right[column])
        assert (row["hold_risk"], row["reference_hold_risk"]) == (
            left["hold_risk"], right["hold_risk"])
        assert (row["boundary"], row["reference_boundary"]) == (
            left["boundary"], right["boundary"])
        assert (row["reference_rule"], row["n_cal"], row["reference_n_cal"]) == (
            temp.OLD, 20, 19)
        assert (row["deff"], row["n_pairs"]) == (1.0, row["n_base"])


@pytest.mark.parametrize("tick, loss, useful, prealarm", (
    (100, 125.0, 0.0, 1.0), (126, 1.0, 1.0, 0.0)))
def test_final_paths_change_outcomes_but_no_cutoff(
        case, smoke, monkeypatch, tick, loss, useful, prealarm):
    """A spike before onset is a prealarm at full cost, and the step alarms at onset."""
    shift = SHIFT if tick == 100 else np.full(d0.OBS_DIM, 1000.0)

    def quiet(world, role, n, *, replicate):
        """HOLD rows at a hundredth of their scale, and every other role unchanged."""
        rows = d0.sample_rows(world, role, n, replicate=replicate)
        return 0.01 * rows if role == d0.HOLD else rows

    def twins(world, target, *, replicate):
        """A quiet twin, with one spike before onset if asked, and its shifted path."""
        null = 0.01 * d0.sample_pair(world, target, replicate=replicate)[0]
        if tick == 100:
            null[99] += 1000.0
        alt = null.copy()
        alt[d0.ONSET:] += shift
        return null, alt

    for name, stub in (("sample_rows", quiet), ("sample_pair", twins),
                       ("target_moments", lambda *args: (shift, None))):
        monkeypatch.setattr(temp, name, stub)
    table = run_case(monkeypatch, case)
    same = set(table["seal_sha256"]) == set(smoke.table["seal_sha256"])
    assert same == (tick == 100)
    cutoffs = [of(found, l17.CUT)["component_boundary"].tolist() for found in (table, smoke.table)]
    assert cutoffs[0] == cutoffs[1]
    arms, contrasts = of(table, r0.ARM), of(table, r0.CONTRAST)
    alt = arms[arms["role"] == d0.ALT]
    assert set(arms["status"]) == {r0.COMPLETE} and (arms["hold_risk"] == 0.0).all()
    for name, value in (("mean_loss", loss), ("useful_recall", useful),
                        ("prealarm_rate", prealarm)):
        assert (alt[name] == value).all()
    assert (contrasts["delta"] == 0.0).all() and contrasts["se"].isna().all()
    assert set(contrasts["interval"]) == {"DEGENERATE_NO_INTERVAL"}


def test_matched_cutoffs_bound_repeated_cal_paths(case, monkeypatch):
    """HOLD repeats CAL slightly shrunken, so no fresh cutoff is exceeded under IID or AR."""
    def rows(world, role, n, *, replicate):
        """Every role but HOLD keeps its own draw."""
        if role != d0.HOLD:
            return d0.sample_rows(world, role, n, replicate=replicate)
        return 0.999 * d0.sample_rows(world, d0.CAL, n, replicate=replicate - 5000)

    monkeypatch.setattr(temp, "sample_rows", rows)
    arms = of(run_case(monkeypatch, case), r0.ARM)
    fresh = arms[(arms["rule"] != temp.OLD) & (arms["condition"] != l18.VOL)]
    assert len(fresh) == 36 and (fresh["hold_risk"] == 0.0).all()


def test_batch_size_changes_no_row_and_no_cutoff(case, smoke, monkeypatch):
    """Smaller R0 batches keep every digest, cutoff and quantile."""
    monkeypatch.setattr(r0, "PATH_BATCH", 3)
    table = run_case(monkeypatch, case)
    for name in ("base_sha256", "rows_sha256", "norm_rows_sha256"):
        assert table[name].dropna().tolist() == smoke.table[name].dropna().tolist()
    for name in ("boundary", "component_boundary", "maximum_quantile"):
        np.testing.assert_allclose(
            table[name].astype(float), smoke.table[name], rtol=1e-6)


@pytest.mark.parametrize("norm, path, statuses", (
    (np.nan, 1.0, {temp.NORM_CAL: r0.NORM_NONFINITE}),
    (0.0, 1.0, {temp.NORM_CAL: r0.NORM_CONSTANT}),
    (1.0, np.nan, {temp.OLD: temp.WITHHELD, temp.HIST_CAL: r0.CAL_INVALID,
                   temp.NORM_CAL: r0.CAL_INVALID, temp.COMPOSITE: r0.CAL_INVALID})))
def test_failures_keep_their_rows_and_status(case, monkeypatch, norm, path, statuses):
    """A failed matched NORM loses one rule, and failed paths withhold every rule of a view."""
    family, factors = case.families[0], {SCREEN.n_norm: 1.0, 2 * temp.NORM_TICKS: norm}

    def encode(rows):
        """JEPA tokens times one factor for matched NORM and another for paths."""
        return factors.get(len(rows), path) * family.encode(rows)

    table = run_case(monkeypatch, case, families=[
        family._replace(encode=encode), *case.families[1:]])
    failed = table[table["arm"] == JEPA]
    assert set(table.loc[table["arm"] != JEPA, "status"]) == {r0.COMPLETE}
    arms, pairs = of(failed, r0.ARM), of(failed, r0.CONTRAST)
    assert (len(arms), len(pairs)) == (24, 36)
    expected = {**dict.fromkeys(temp.RULES, r0.COMPLETE), **statuses}
    assert set(zip(arms["rule"], arms["status"])) == set(expected.items())
    lost = arms[arms["rule"].isin(list(statuses))]
    assert lost[["hold_risk", "mean_loss"]].isna().all().all()
    unpaired = pairs[pairs["rule"].isin(list(statuses))]
    assert set(unpaired["status"]) == {r0.PAIR_UNUSABLE} and unpaired["delta"].isna().all()
    law = of(failed, temp.MAXIMUM_LAW)
    assert set(law["status"]) == {temp.WITHHELD if np.isnan(path) else r0.COMPLETE}
    assert law["maximum_quantile"].isna().all() == np.isnan(path)


def stub_case(new, old):
    """(views, sealed, monitors, cohort fields) with known (HOLD, ALT) first hits."""
    monitors, norms = {}, {}
    for key, rule, name in product(temp.VIEWS, temp.RULES, temp.CONDITIONS):
        hits = {(role, name): np.array(values) for role, values in zip(
            temp.FINALS, old if rule == temp.OLD else new)}
        monitors[key, rule, name] = r0.Monitor(r0.COMPLETE, THRESHOLD, hits)
        norms[key, temp.RULES[rule].norm_basis, name] = {"norm_status": r0.COMPLETE}
    sealed = temp.Sealed({}, norms, monitors, dict.fromkeys(temp.RULES, {}), {}, {}, "")
    sets = {(role, name): {"role": role} for role, name in product(temp.FINALS, temp.CONDITIONS)}
    return dict.fromkeys(temp.VIEWS, {}), sealed, monitors, sets


def test_known_first_hits_give_known_outcomes():
    """Partitions, paired deltas and SEM follow from four bases, and one failure withholds."""
    case = stub_case(([-1, -1, 200, -1], [100, 130, -1, 251]),
                     ([100, -1, 200, 130], [100, 126, 150, -1]))
    expected = {r0.ALARM: -0.5, r0.LOSS: 26.0, r0.USEFUL: -0.25, r0.PREALARM: 0.0}
    rows = list(temp.contrast_rows(*case))
    assert len(rows) == 108
    for row in rows:
        assert row["delta"] == pytest.approx(expected[row["metric"]])
        assert (row["status"], row["n_pairs"], row["deff"]) == (r0.COMPLETE, 4, 1.0)
        assert (row["hold_risk"], row["reference_hold_risk"]) == (0.25, 0.75)
        if row["metric"] == r0.LOSS:
            assert row["se"] == pytest.approx(np.std([0, 4, 100, 0], ddof=1) / 2)
    arms = {(row["role"], row["rule"]): row for row in temp.arm_rows(*case, {})}
    alt = arms[d0.ALT, temp.COMPOSITE]
    counts = [alt[f"n_{name}"] for name in ("prealarm", "useful", "late", "no_alarm", "invalid")]
    assert counts == [1, 1, 1, 1, 0] and (alt["mean_loss"], alt["mean_delay"]) == (95.0, 5.0)
    _, _, monitors, _ = case
    monitors[temp.VIEWS[0], temp.OLD, l18.AR].hits[d0.ALT, l18.AR][3] = m0.INVALID
    failed = [row for row in temp.contrast_rows(*case) if row["status"] == r0.PAIR_INVALID]
    assert len(failed) == 9 and not any("delta" in row for row in failed)
    assert {(row["condition"], row["n_pairs"]) for row in failed} == {(l18.AR, 3)}
    withheld = [row for row in temp.arm_rows(*case, {}) if row["status"] == temp.WITHHELD]
    assert [(row["role"], row["condition"], row["rule"]) for row in withheld] == [
        (d0.ALT, l18.AR, temp.OLD)]


def test_maximum_quantiles_are_descriptive_order_statistics():
    """Known maxima give known order statistics, and unusable maxima keep labeled rows."""
    views, sealed, _, sets = stub_case(([-1, -1], [-1, -1]), ([-1, -1], [-1, -1]))
    maxima = {(key, name): np.arange(1.0, 101.0)
              for key, name in product(temp.VIEWS, temp.CONDITIONS)}
    maxima[temp.VIEWS[0], l18.AR][7] = np.nan
    del maxima[temp.VIEWS[1], l18.VOL]
    sealed.norms[temp.VIEWS[1], temp.HISTORICAL, l18.VOL]["norm_status"] = r0.NORM_CONSTANT
    found = {}
    for row in temp.maximum_rows(views, sealed, maxima, sets, {}):
        assert row["quantile_use"] == temp.DESCRIPTIVE
        found.setdefault((row["status"], row["condition"]), []).append(row.get("maximum_quantile"))
    assert found.pop((temp.WITHHELD, l18.AR)) == [None] * 3
    assert found.pop((r0.NORM_CONSTANT, l18.VOL)) == [None] * 3
    assert found == {(r0.COMPLETE, l18.IID): [50.0, 95.0, 99.0] * 3,
                     (r0.COMPLETE, l18.AR): [50.0, 95.0, 99.0] * 2,
                     (r0.COMPLETE, l18.VOL): [50.0, 95.0, 99.0] * 2}
