"""Focused L4-RISK checks on stub encoders; run `python -m pytest` from the repository root."""
import contextlib
import io
from dataclasses import replace
from itertools import product
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l17 as l17
from experiments import dec26_l4_risk as risk
from experiments import masked_night_data as d0
from experiments import masked_night_mask_ablation as a1
from experiments import masked_night_monitor as m0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.jepa_cond.audit_metrics import rank_boundary
from experiments.masked_night_linear import PCA
from experiments.masked_night_reconstruction import (
    JEPA, RECONSTRUCTION, SHUFFLED_JEPA, array_sha256)

X2, PROFILE = d0.PRIVATE_SCALE_X2, r0.SMOKE.profile
STUDY = l12.Study(r0.SMOKE, 0, "cpu", 0, "")
PLAN = risk.Plan(l03.SMOKE_ONLY, PROFILE.world_id,
                 {d0.NORM: 64, d0.CAL: 19, d0.HOLD: 4, d0.ALT: 3},
                 {d0.NORM: 9, d0.CAL: 90000, d0.HOLD: 95000, d0.ALT: 100000})
THRESHOLD = m0.Threshold(1.0, 0.05, 0.05, (), {}, 19, d0.TICKS)


@pytest.fixture(scope="module")
def families():
    """Random linear tokens of the four encoders, and the real linear controls."""
    rng, found = np.random.default_rng(7), []
    pretrain = a1._fit_rows(l12.CELL, PROFILE)[d0.PRETRAIN]
    for arm in l12.ENCODERS:
        weights = rng.standard_normal((d0.OBS_DIM, l12.TOKEN_DIM))
        found.append(l12.token_family(
            arm, lambda rows, weights=weights: rows @ weights, pretrain,
            {"state_sha256": f"state {arm}"}))
    return [*found, l12.linear_family(pretrain)]


def freeze(patch, families):
    """Replace the L12 verification by stub families."""
    patch.setattr(l12, "freeze_families",
                  lambda *args: (families, dict.fromkeys(l17.PROVENANCE, "stub")))


def run_stub(patch, families):
    """(table, base table) of one run on stub families."""
    freeze(patch, families)
    return risk.run(STUDY, PLAN, None, None, device="cpu")[:2]


def spy(patch, name, events, describe):
    """Log describe(args, options) of every call of one function of the module."""
    real = getattr(risk, name)

    def logged(*args, **options):
        """Log, then call the real function."""
        events.append(describe(args, options))
        return real(*args, **options)

    patch.setattr(risk, name, logged)


@pytest.fixture(scope="module")
def smoke(families, tmp_path_factory):
    """Both published tables, the printed text and the logged calls of one CLI run."""
    root, printed, events = tmp_path_factory.mktemp("risk"), io.StringIO(), []
    argv = ["--checkpoint-dir", "private-states", "--source-csv", "l05.csv", "--device", "cpu",
            "--output", str(root / "table.csv"), "--base-output", str(root / "bases.csv")]
    with pytest.MonkeyPatch.context() as patch, contextlib.redirect_stdout(printed):
        freeze(patch, families)
        patch.setattr(risk, "PRIMARY", STUDY)
        patch.setattr(risk, "FINAL", PLAN)
        spy(patch, "make_target", events, lambda args, kw: args[1:])
        spy(patch, "sample_rows", events, lambda args, kw: (args[1], kw["replicate"]))
        spy(patch, "sample_pair", events, lambda args, kw: (args[1].kind, kw["replicate"]))
        spy(patch, "calibrate", events, lambda args, kw: "calibrate")
        spy(patch, "first_alarms", events, lambda args, kw: "read")
        assert risk.main(argv) == 0
        with pytest.raises(FileExistsError):
            risk.main(argv)
    table, bases = (pd.read_csv(root / name, float_precision="round_trip")
                    for name in ("table.csv", "bases.csv"))
    return SimpleNamespace(root=root, printed=printed.getvalue(), events=events, table=table,
                           bases=bases)


def of(table, record):
    """Rows of one record type."""
    return table[table["record"] == record]


def test_production_choices_are_fixed():
    """One frozen unit, four views, two locked targets, one alpha and fresh counters."""
    study, plan = risk.PRIMARY, risk.FINAL
    assert study is l12.PRIMARY and study.source_sha256 == (
        "d185e9bb12703d0d207ec4a7de76fb8534dee1f2a09979a262da608333bfcb78")
    profile = study.screen.profile
    assert (profile.world_id, study.init_id, profile.recipe.epochs, study.device) == (
        101, 0, 40, "cuda:0")
    assert (plan.world_id, plan.scope) == (101, l03.PILOT_MECHANISTIC)
    assert plan.n == {d0.NORM: 4096, d0.CAL: 2048, d0.HOLD: 4096, d0.ALT: 256}
    assert plan.first == {d0.NORM: 9, d0.CAL: 90000, d0.HOLD: 95000, d0.ALT: 100000}
    assert (risk.ALPHA, risk.KL) == (0.05, d0.KL_LEVELS[1])
    assert risk.BANK_OF == {d0.MEAN: m0.MEAN_BANK, d0.COVARIANCE: m0.SECOND_MOMENT_BANK}
    assert risk.VIEWS == (
        ("TOKEN_PCA", JEPA, 8), ("TOKEN_PCA", RECONSTRUCTION, 8),
        ("TOKEN_PCA", SHUFFLED_JEPA, 8), ("DIRECT", PCA, 8))
    assert [(left[1], right[1]) for left, right in risk.PAIRS] == [
        (JEPA, RECONSTRUCTION), (JEPA, SHUFFLED_JEPA)]
    for role, first in plan.first.items():
        size = 1 if role == d0.NORM else plan.n[role]
        assert risk.SMOKE.first[role] >= first + size
    assert risk.SMOKE.world_id == 990001


def test_foreign_source_is_rejected_before_any_draw(families, tmp_path, monkeypatch):
    """The exact L05 bytes, its rows and all four views are checked before evaluation."""
    for name in ("sample_rows", "sample_pair", "make_target"):
        monkeypatch.setattr(risk, name, lambda *args, **options: pytest.fail("drew a row"))
    path, data = tmp_path / "l05.csv", b"record,arm,readout\nFIT,JEPA,TOKEN_PCA\n"
    path.write_bytes(data)
    study = replace(risk.PRIMARY, device="cpu")
    with pytest.raises(ValueError, match="source CSV sha256"):
        risk.run(study, risk.FINAL, path, tmp_path, device="cpu")
    declared = replace(study, source_sha256=e0._sha256(data), source_rows=1)
    with pytest.raises(ValueError, match="source FIT rows"):
        risk.run(declared, risk.FINAL, path, tmp_path, device="cpu")
    with pytest.raises(ValueError, match="device"):
        risk.run(risk.PRIMARY, risk.FINAL, path, tmp_path, device="cpu")
    with pytest.raises(ValueError, match="frozen views"):
        run_stub(monkeypatch, families[1:])


def test_cutoffs_are_sealed_before_any_final_path(smoke):
    """Targets, NORM, CAL and eight cutoffs come first, then HOLD and both paired targets."""
    kl, alt = d0.KL_LEVELS[1], range(100000, 100003)
    assert smoke.events == [
        (d0.MEAN, kl), (d0.COVARIANCE, kl), (d0.NORM, 9),
        *((d0.CAL, base) for base in range(90000, 90019)), *["calibrate"] * 8,
        *((d0.HOLD, base) for base in range(95000, 95004)), *["read"] * 16,
        *((d0.MEAN, base) for base in alt), *["read"] * 8,
        *((d0.COVARIANCE, base) for base in alt), *["read"] * 8]
    assert smoke.printed.index("seal_sha256=") < smoke.printed.index("HOLD_FINAL")


@pytest.mark.parametrize("tick, loss, useful, prealarm", (
    (100, 125.0, 0.0, 1.0), (126, 1.0, 1.0, 0.0)))
def test_final_paths_change_outcomes_but_no_cutoff(
        families, smoke, monkeypatch, tick, loss, useful, prealarm):
    """A shift before onset is a prealarm at full cost, and quiet HOLD paths never alarm."""
    def quiet(world, role, n, *, replicate):
        """HOLD repeats CAL paths at half scale."""
        if role != d0.HOLD:
            return d0.sample_rows(world, role, n, replicate=replicate)
        return 0.5 * d0.sample_rows(world, d0.CAL, n, replicate=replicate - 5000)

    def shifted(world, target, *, replicate):
        """The same quiet path without and with a large shift from one tick on."""
        null = quiet(world, d0.HOLD, d0.TICKS, replicate=replicate - 5000)
        alt = null.copy()
        alt[tick - 1:] += 1000.0
        return null, alt

    monkeypatch.setattr(risk, "sample_rows", quiet)
    monkeypatch.setattr(risk, "sample_pair", shifted)
    table, bases = run_stub(monkeypatch, families)
    assert set(table["seal_sha256"]) == set(smoke.table["seal_sha256"])
    cutoffs = [of(found, l17.CUT)["stratum_boundary"].tolist() for found in (table, smoke.table)]
    assert cutoffs[0] == cutoffs[1]
    arms, contrasts = of(table, r0.ARM), of(table, r0.CONTRAST)
    alt = arms[arms["role"] == d0.ALT]
    assert set(arms["status"]) == {r0.COMPLETE} and (arms["hold_risk"] == 0.0).all()
    for name, value in (("mean_loss", loss), ("useful_recall", useful),
                        ("prealarm_rate", prealarm)):
        assert (alt[name] == value).all()
    hits = bases[bases["role"] == d0.ALT]
    assert set(hits["first_hit"]) == {tick} and set(hits["status"]) == {risk.ALARM}
    assert (contrasts["delta"] == 0.0).all() and contrasts["se"].isna().all()
    assert set(contrasts["interval"]) == {"DEGENERATE_NO_INTERVAL"}


def test_crossing_is_strict_at_the_larger_component():
    """A score at the composite cutoff stays quiet, and the smaller component never alarms."""
    ranks = np.arange(1.0, 20.0)
    cut = risk.seal_cut(r0.COMPLETE, {d0.CLEAN: ranks, X2: 2.0 * ranks})
    assert cut.cuts == {d0.CLEAN: (19.0, 0.05), X2: (38.0, 0.05)}
    threshold = cut.monitor.threshold
    assert (threshold.boundary, threshold.binding, threshold.n_base) == (38.0, (X2,), 19)
    scores = np.full((3, d0.TICKS), -np.inf)
    scores[:, m0.FIRST_TICK - 1:] = np.array([[38.0], [np.nextafter(38.0, np.inf)], [19.5]])
    assert m0.first_alarms(scores, threshold).tolist() == [m0.NO_ALARM, 65, m0.NO_ALARM]
    boundary, level = rank_boundary(np.arange(2048.0), risk.ALPHA)
    assert (boundary, level) == (1946.0, 102 / 2049)


def test_failed_components_withhold_the_composite():
    """Nonfinite, constant and NORM failures keep their status and any usable component."""
    ranks = np.arange(1.0, 20.0)
    for bad, status in ((np.append(ranks[1:], np.nan), r0.CAL_INVALID),
                        (np.ones(19), r0.CAL_DEGENERATE)):
        cut = risk.seal_cut(r0.COMPLETE, {d0.CLEAN: ranks, X2: bad})
        assert cut.strata == {d0.CLEAN: r0.COMPLETE, X2: status}
        assert set(cut.cuts) == {d0.CLEAN}
        assert (cut.monitor.status, cut.monitor.threshold) == (status, None)
    cut = risk.seal_cut(r0.NORM_CONSTANT, {})
    assert set(cut.strata.values()) == {r0.NORM_CONSTANT} and not cut.cuts


def test_streamed_batches_keep_banks_conditions_and_digests(families, monkeypatch):
    """Batches reproduce whole-cohort digests and R0 scores, and conditions share their prefix."""
    monkeypatch.setattr(r0, "PATH_BATCH", 8)
    world = d0.make_world(e0.SEED, PLAN.world_id)
    draws = risk.Draws(world, PLAN, {})
    rows = np.stack([d0.sample_rows(world, d0.CAL, d0.TICKS, replicate=90000 + base)
                     for base in range(19)])
    family, key = families[0], risk.VIEWS[0]
    project = family.views[key].project
    norm = d0.sample_rows(world, d0.NORM, 64, replicate=9)
    references = {key: m0.fit_reference(project(family.encode(norm)), d0.NORM)}
    readers = {(key, bank): risk._path_maxima for bank in m0.BANKS}
    maxima, sets, failed = risk.scan([family], references, readers, draws, r0.CAL_COHORT)
    conditions = {name: r0.apply_stratum(rows, name, False) for name in m0.STRATA}
    scored = risk.score_batch(family, references, conditions)
    for name, paths in conditions.items():
        fields, scores = sets[r0.CAL_COHORT, name], scored[key, name][0]
        assert fields["base_sha256"] == array_sha256(rows)
        assert fields["rows_sha256"] == array_sha256(paths)
        assert failed[r0.CAL_COHORT, key, name] == 0
        expected = r0._score(lambda x: project(family.encode(x)), references[key], rows, name,
                             False)[0]
        for bank in m0.BANKS:
            np.testing.assert_allclose(scores[bank], expected[bank], rtol=1e-6, atol=1e-9)
            np.testing.assert_allclose(
                maxima[key, bank, name], expected[bank].max(axis=1), rtol=1e-6)
            np.testing.assert_array_equal(
                scores[bank][:, :125], scored[key, d0.CLEAN][0][bank][:, :125])
    assert not np.allclose(maxima[key, m0.MEAN_BANK, X2], maxima[key, m0.SECOND_MOMENT_BANK, X2])


def test_published_tables_are_complete_and_linked(smoke):
    """Counts, digests, paired cohorts and the base-level first hits agree across both files."""
    table, bases = smoke.table, smoke.bases
    assert list(table) == list(risk.COLUMNS) and list(bases) == list(risk.BASE_COLUMNS)
    assert table["record"].value_counts().to_dict() == {
        l03.FIT: 4, l17.CUT: 16, r0.ARM: 32, r0.CONTRAST: 32}
    assert set(table["status"]) == {r0.COMPLETE} and set(table["deff"].dropna()) == {1.0}
    for name in ("table.csv", "bases.csv"):
        assert e0._sha256((smoke.root / name).read_bytes()) in smoke.printed
    assert set(table["base_csv_sha256"]) == {
        e0._sha256((smoke.root / "bases.csv").read_bytes())}
    assert "private-states" not in smoke.printed + (smoke.root / "table.csv").read_text()
    cuts, arms = of(table, l17.CUT), of(table, r0.ARM)
    composite = arms.groupby(["arm", "bank"])["boundary"].agg(["min", "max"])
    largest = cuts.groupby(["arm", "bank"])["stratum_boundary"].max()
    assert (composite["min"] == largest).all() and (composite["max"] == largest).all()
    assert len(composite) == 8 and set(cuts["rule"]) == {risk.COMPONENT}
    alt = arms[arms["role"] == d0.ALT]
    assert alt["base_sha256"].nunique() == 1 and alt["rows_sha256"].nunique() == 4
    assert dict(zip(alt["target_kind"], alt["bank"])) == risk.BANK_OF
    assert len(bases) == 4 * 2 * 2 * (4 + 3)
    assert bases.groupby("role")["base_id"].nunique().to_dict() == {d0.ALT: 3, d0.HOLD: 4}
    keys = ["arm", "bank", "role", "condition"]
    tabled = arms.set_index(keys)
    for key, rows in bases.groupby(keys):
        row = tabled.loc[key]
        assert row["n_alarm"] == rows["first_hit"].notna().sum()
        assert row["n_no_alarm"] == (rows["status"] == risk.NO_ALARM).sum()
        if key[2] == d0.ALT:
            assert row["n_prealarm"] == (rows["first_hit"] < 126).sum()


def test_contrasts_are_paired_over_bases(smoke):
    """Every LOSS row repeats the base differences and the HOLD pair of its bank and condition."""
    table, bases = smoke.table, smoke.bases
    keys = ["arm", "bank", "condition"]
    arms = of(table, r0.ARM)
    risks = arms[arms["role"] == d0.HOLD].set_index(keys)["hold_risk"]
    hits = {key: rows.set_index("base_id")["first_hit"] for key, rows
            in bases[bases["role"] == d0.ALT].groupby(keys)}
    contrasts = of(table, r0.CONTRAST)
    for row in contrasts[contrasts["metric"] == r0.LOSS].to_dict("records"):
        sides = [(arm, row["bank"], row["condition"])
                 for arm in (row["arm"], row["reference_arm"])]
        left, right = (np.where(hits[side].between(126, 250), hits[side] - 125.0, 125.0)
                       for side in sides)
        difference = left - right
        assert row["delta"] == pytest.approx(difference.mean())
        spread = difference.std(ddof=1) / np.sqrt(3)
        assert np.nan_to_num(row["se"]) == pytest.approx(spread)
        assert (row["hold_risk"], row["reference_hold_risk"]) == tuple(
            risks.loc[side] for side in sides)
        assert (row["n_pairs"], row["deff"]) == (3, 1.0)


def test_known_first_hits_give_known_outcomes():
    """Partitions, paired deltas and SEM follow from four bases, and one failure withholds."""
    jepa = [-1, -1, 200, -1], [100, 130, -1, 251]
    control = [100, -1, 200, 130], [100, 126, 150, -1]
    monitors, sets = {}, {}
    for key, (cohort, bank), name in product(risk.VIEWS, risk.FINALS, m0.STRATA):
        values = (jepa if key[1] == JEPA else control)[cohort[0] == d0.ALT]
        monitor = monitors.setdefault((key, bank), r0.Monitor(r0.COMPLETE, THRESHOLD, {}))
        monitor.hits[cohort, name], sets[cohort, name] = np.array(values), {}
    views = dict.fromkeys(risk.VIEWS, {})
    expected = {r0.ALARM: -0.5, r0.LOSS: 26.0, r0.USEFUL: -0.25, r0.PREALARM: 0.0}
    rows = list(risk.contrast_rows(views, monitors, sets))
    assert len(rows) == 32
    for row in rows:
        assert row["delta"] == pytest.approx(expected[row["metric"]])
        assert (row["status"], row["n_pairs"], row["deff"]) == (r0.COMPLETE, 4, 1.0)
        assert (row["hold_risk"], row["reference_hold_risk"]) == (0.25, 0.75)
        if row["metric"] == r0.LOSS:
            assert row["se"] == pytest.approx(np.std([0, 4, 100, 0], ddof=1) / 2)
    arm = next(row for row in risk.arm_rows(views, monitors, sets, {}) if row["role"] == d0.ALT)
    counts = [arm[f"n_{name}"] for name in ("prealarm", "useful", "late", "no_alarm", "invalid")]
    assert counts == [1, 1, 1, 1, 0] and (arm["mean_loss"], arm["mean_delay"]) == (95.0, 5.0)
    cohort, bank = risk.FINALS[1]
    monitors[risk.VIEWS[1], bank].hits[cohort, X2][3] = m0.INVALID
    failed = [row for row in risk.contrast_rows(views, monitors, sets)
              if row["status"] == r0.PAIR_INVALID]
    assert [(row["condition"], row["n_pairs"]) for row in failed] == [(X2, 3)] * 3
    assert not any("delta" in row for row in failed)
    withheld = [row for row in risk.arm_rows(views, monitors, sets, {})
                if row["status"] == risk.WITHHELD]
    assert [(row["role"], row["condition"], row["n_invalid"]) for row in withheld] == [
        (d0.ALT, X2, 1)]
    bases = risk.base_table(monitors, PLAN)
    counts = bases["status"].value_counts()
    assert counts[risk.PATH_INVALID] == 1
    assert bases["first_hit"].isna().sum() == 1 + counts[risk.NO_ALARM]


@pytest.mark.parametrize("norm, path, status", (
    (np.nan, np.nan, r0.NORM_NONFINITE), (0.0, 0.0, r0.NORM_CONSTANT),
    (1.0, np.nan, r0.CAL_INVALID)))
def test_failed_view_keeps_rows_without_measurements(families, monkeypatch, norm, path, status):
    """A failed JEPA keeps its rows and status, and withholds both contrasts only."""
    def encode(rows):
        """JEPA tokens times one factor for NORM and another for paths."""
        return families[0].encode(rows) * (norm if len(rows) == PLAN.n[d0.NORM] else path)

    table, bases = run_stub(
        monkeypatch, [families[0]._replace(encode=encode), *families[1:]])
    failed = table["arm"] == JEPA
    assert set(of(table[~failed], r0.ARM)["status"]) == {r0.COMPLETE}
    for record in (l17.CUT, r0.ARM):
        assert set(of(table[failed], record)["status"]) == {status}
    empty = ["boundary", "stratum_boundary", "hold_risk", "useful_recall", "mean_loss"]
    assert table.loc[failed, empty].isna().all().all()
    pairs = of(table, r0.CONTRAST)
    assert len(pairs) == 32 and set(pairs["status"]) == {r0.PAIR_UNUSABLE}
    assert pairs["delta"].isna().all() and len(bases) == 112
    lost = bases[bases["arm"] == JEPA]
    assert set(lost["status"]) == {status} and lost["first_hit"].isna().all()
