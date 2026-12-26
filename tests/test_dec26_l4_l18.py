"""Focused L18 checks on stub encoders and a synthetic L05 table; run `python -m pytest`."""
import contextlib
import io
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l17 as l17
from experiments import dec26_l4_l18 as l18
from experiments import masked_night_data as d0
from experiments import masked_night_mask_ablation as a1
from experiments import masked_night_monitor as m0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_linear import RAW
from experiments.masked_night_reconstruction import array_sha256

SCREEN = replace(r0.SMOKE, n_cal=99, alphas=m0.ALPHAS)
PROFILE, ALPHA, BROKEN = SCREEN.profile, 0.05, l12.ENCODERS[0]
WORLD = d0.make_world(e0.SEED, PROFILE.world_id)
TARGET = d0.make_target(WORLD, d0.MEAN, d0.KL_LEVELS[1])
SHIFT, SD = d0.target_moments(WORLD, TARGET)[0], np.sqrt(d0.source_covariance(WORLD)[0, 0])
PROVENANCE = dict.fromkeys(l17.PROVENANCE, "stub")


def make_families():
    """Random linear tokens of the four encoders, and the real linear controls."""
    rng, families = np.random.default_rng(7), []
    pretrain = a1._fit_rows(l12.CELL, PROFILE)[d0.PRETRAIN]
    for arm in l12.ENCODERS:
        weights = rng.standard_normal((d0.OBS_DIM, l12.TOKEN_DIM))
        identity = {"state_sha256": f"state {arm}", "normalizer_sha256": "stub",
                    "initial_encoder_sha256": "stub", "checkpoint_epoch": 2}
        families.append(l12.token_family(
            arm, lambda rows, weights=weights: rows @ weights, pretrain, identity))
    return [*families, l12.linear_family(pretrain)]


def source_table(families):
    """L05 CAL rows of the six views at three alphas, measured by the original R0 screen."""
    norm = d0.sample_rows(WORLD, d0.NORM, SCREEN.n_norm, replicate=1)
    cal = np.stack([d0.sample_rows(WORLD, d0.CAL, d0.TICKS, replicate=base)
                    for base in range(SCREEN.n_cal)])
    sets = {r0.CAL_COHORT: {"n_base": len(cal), "rows_sha256": array_sha256(cal)}}
    shared = {"norm_sha256": array_sha256(norm), "norm_replicate": 1, "n_norm": len(norm),
              "n_cal": len(cal)}
    rows = []
    for family in families:
        for key in filter(l17.VIEWS.__contains__, family.views):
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
    families, path = make_families(), tmp_path_factory.mktemp("l18") / "l05.csv"
    table = source_table(families)
    return SimpleNamespace(
        families=families, table=table, path=path, study=write_source(table, path))


def run_case(patch, case, **changes):
    """Table of one run on the stub case with replaced families, path or study."""
    found = SimpleNamespace(**{**vars(case), **changes})
    patch.setattr(l12, "freeze_families", lambda *args: (found.families, PROVENANCE))
    return l18.run(found.study, found.path, None, device="cpu")[0]


def refuse(*args, **options):
    """Stand-in for a sampler or calibration that must not run."""
    pytest.fail("drew a path or fitted a threshold")


@pytest.fixture(scope="module")
def smoke(case, tmp_path_factory):
    """Published CLI table, printed text and logged draws of one run without any calibration."""
    output, printed, events = tmp_path_factory.mktemp("published") / "l18.csv", io.StringIO(), []

    def rows(world, role, n, *, replicate):
        """Log one null draw."""
        events.append((role, replicate, n))
        return d0.sample_rows(world, role, n, replicate=replicate)

    def pair(world, target, *, replicate):
        """Log one ALT draw."""
        events.append((d0.ALT, replicate, target.kind, target.kl_alt_null))
        return d0.sample_pair(world, target, replicate=replicate)

    def alarms(scores, threshold):
        """Log one threshold read."""
        events.append("first_alarms")
        return m0.first_alarms(scores, threshold)

    argv = ["--checkpoint-dir", "private-states", "--source-csv", str(case.path),
            "--device", "cpu", "--output", str(output)]
    with pytest.MonkeyPatch.context() as patch, contextlib.redirect_stdout(printed):
        patch.setattr(l12, "freeze_families", lambda *args: (case.families, PROVENANCE))
        patch.setattr(l18, "PRIMARY", case.study)
        for name, stub in (("sample_rows", rows), ("sample_pair", pair), ("first_alarms", alarms)):
            patch.setattr(l18, name, stub)
        for module, name in ((r0, "calibrate"), (l12, "calibrate_scores"),
                             (l17, "calibrate_scores"), (l17, "sample_rows")):
            patch.setattr(module, name, refuse)
        assert l18.main(argv) == 0
        with pytest.raises(FileExistsError):
            l18.main(argv)
    return SimpleNamespace(output=output, printed=printed.getvalue(), events=events,
                           table=pd.read_csv(output, float_precision="round_trip"))


def of(table, record):
    """Rows of one record type."""
    return table[table["record"] == record]


def null_paths(n):
    """(n, 375, 64) D0 null paths of the smoke world."""
    return np.stack([d0.sample_rows(WORLD, d0.HOLD, d0.TICKS, replicate=b) for b in range(n)])


def test_production_choices_are_fixed():
    """One unit, six views, three alphas and three conditions with declared parameters."""
    study, screen = l18.PRIMARY, l18.PRIMARY.screen
    assert study.source_sha256 == (
        "d185e9bb12703d0d207ec4a7de76fb8534dee1f2a09979a262da608333bfcb78")
    assert (study.init_id, study.device, screen.profile.world_id) == (0, "cuda:0", 101)
    assert (screen.n_norm, screen.n_cal, screen.n_hold, screen.n_alt) == (4096, 128, 256, 64)
    assert screen.alphas == (0.01, 0.025, 0.05) and r0.NORM_REPLICATE == 1
    assert (l18.FIRST_REPLICATE, l18.ROLES) == (84000, (d0.HOLD, d0.ALT))
    assert [key[2] for key in l18.VIEWS] == [8, 8, 8, 8, 8, 64]
    assert l18.CONDITIONS == {
        "IID": {}, "AR": {"ar_phi": 0.6},
        "VOL": {"vol_floor": 0.1, "vol_shock": 0.15, "vol_decay": 0.75}}


def test_recurrences_match_their_definition():
    """AR and the predictable volatility equal scalar recursions, and IID is the null path."""
    null = null_paths(3)
    saved, found = null.copy(), l18.derive(WORLD, null)
    np.testing.assert_array_equal(found[l18.IID], saved)
    np.testing.assert_array_equal(null, saved)
    for base, path in enumerate(saved):
        previous, v = path[0], 1.0
        for tick, row in enumerate(path):
            if tick:
                previous = 0.6 * previous + np.sqrt(1 - 0.6 ** 2) * row
                v = 0.1 + 0.15 * v * (path[tick - 1, 0] / SD) ** 2 + 0.75 * v
            np.testing.assert_allclose(found[l18.AR][base, tick], previous, atol=1e-12)
            np.testing.assert_allclose(found[l18.VOL][base, tick], np.sqrt(v) * row, atol=1e-12)


@pytest.mark.parametrize("tick", (1, 64, 125, 126, 374))
def test_future_rows_never_change_the_past(tick):
    """Later rows leave earlier outputs bit for bit equal, and v[t] does not read e[t]."""
    null = null_paths(2)
    changed = null.copy()
    changed[:, tick:] = 3.0 * changed[:, tick:] + 1.0
    before, after = (l18.volatility(rows, SD ** 2) for rows in (null, changed))
    np.testing.assert_array_equal(after[:, :tick + 1], before[:, :tick + 1])
    for shift in (None, SHIFT):
        left, right = (l18.derive(WORLD, rows, shift) for rows in (null, changed))
        for name in l18.CONDITIONS:
            np.testing.assert_array_equal(right[name][:, :tick], left[name][:, :tick])
            assert (right[name][:, tick] != left[name][:, tick]).any()


def test_alternatives_add_one_fixed_shift_from_onset():
    """Every twin is its own background plus the D0 shift, and IID is the D0 alternative."""
    cohort, sets = l18.draw(WORLD, d0.ALT, 3, TARGET)
    pairs = [d0.sample_pair(WORLD, TARGET, replicate=84000 + base) for base in range(3)]
    null, alt = (np.stack(paths) for paths in zip(*pairs))
    background = l18.derive(WORLD, null)
    np.testing.assert_array_equal(cohort[l18.IID], alt)
    assert np.abs(SHIFT).max() > 0.1
    for name, rows in cohort.items():
        np.testing.assert_array_equal(rows[:, :125], background[name][:, :125])
        np.testing.assert_array_equal(rows[:, 125:], background[name][:, 125:] + SHIFT)
        assert sets[name]["base_sha256"] == array_sha256(null)
        assert sets[name]["rows_sha256"] == array_sha256(rows)
        assert sets[name]["shift_sha256"] == array_sha256(SHIFT)


def test_dependence_is_present_and_keeps_the_marginal_scale():
    """AR has autocorrelated levels, VOL only autocorrelated squares, and IID neither."""
    found = l18.derive(WORLD, null_paths(64))
    expected = {l18.IID: [0.0, 0.0], l18.AR: [0.6, 0.36], l18.VOL: [0.0, 0.23]}
    for name, correlations in expected.items():
        x = found[name][:, :, 0] / SD
        lagged = [np.corrcoef(y[:, 1:].ravel(), y[:, :-1].ravel())[0, 1] for y in (x, x ** 2)]
        assert lagged == pytest.approx(correlations, abs=0.12)
        assert x.var() == pytest.approx(1.0, abs=0.12)


def test_invalid_paths_and_shifts_are_rejected(monkeypatch):
    """Wrong shapes, integers, nonfinite values, overflow and a foreign shift all raise."""
    null = null_paths(2)
    missing = null.copy()
    missing[1, 374, 5] = np.nan
    for bad in (null[0], null[:, :374], null[..., :63], null.astype(int), missing, 1e200 * null):
        with pytest.raises(ValueError, match="must be finite floats"):
            l18.derive(WORLD, bad)
    for bad in (1.0, SHIFT[:63], np.where(SHIFT > 0.0, np.inf, SHIFT)):
        with pytest.raises(ValueError, match="mean shift must be finite floats"):
            l18.derive(WORLD, null, bad)
    monkeypatch.setattr(l18, "target_moments", lambda *args: (2.0 * SHIFT, None))
    with pytest.raises(ValueError, match="D0 alternative"):
        l18.draw(WORLD, d0.ALT, 2, TARGET)


def test_draws_are_fresh_and_never_open_cal(smoke):
    """NORM replicate 1, then HOLD and ALT from 84000, then one read per view, alpha and set."""
    assert smoke.events == [
        (d0.NORM, 1, SCREEN.n_norm),
        *((d0.HOLD, 84000 + base, 375) for base in range(SCREEN.n_hold)),
        *((d0.ALT, 84000 + base, d0.MEAN, d0.KL_LEVELS[1]) for base in range(SCREEN.n_alt)),
        *["first_alarms"] * (6 * 3 * 3 * 2)]


def test_published_thresholds_are_the_l05_rows(case, smoke):
    """Every condition reads the one L05 composite of its view and alpha."""
    cal = case.table[case.table["bank"] == m0.MEAN_BANK]
    measured = smoke.table[smoke.table["record"] != l03.FIT]
    for column in ("boundary", "rank_level"):
        found, expected = (rows.groupby(["arm", "alpha"])[column] for rows in (measured, cal))
        assert (found.nunique() == 1).all()
        assert found.first().to_dict() == pytest.approx(expected.first().to_dict())
    assert set(smoke.table["source_cal_sha256"]) == set(cal["rows_sha256"])
    assert set(smoke.table["norm_sha256"]) == set(cal["norm_sha256"])


@pytest.mark.parametrize("column, value, message", (
    ("boundary", 1e9, "composite boundary"), ("rank_level", 0.5, "rank level"),
    ("state_sha256", "x", "state_sha256"), ("norm_replicate", 2, "norm_replicate"),
    ("n_active", 7, "n_active"), ("norm_sha256", "x", "source norm_sha256")))
def test_changed_source_rows_are_rejected_before_any_path(
        case, tmp_path, monkeypatch, column, value, message):
    """Altered CLEAN rows fail even when the file digest is the declared one."""
    table, path = case.table.copy(), tmp_path / "l05.csv"
    changed = (table["arm"] == BROKEN) & (table["stratum"] == d0.CLEAN)
    table.loc[changed, column] = value
    monkeypatch.setattr(l18, "draw", refuse)
    with pytest.raises(ValueError, match=message):
        run_case(monkeypatch, case, path=path, study=write_source(table, path))


def test_file_and_norm_identity_are_exact(case, tmp_path, monkeypatch):
    """The declared file digest and the regenerated NORM digest must both match."""
    monkeypatch.setattr(l18, "draw", refuse)
    with pytest.raises(ValueError, match="source CSV sha256"):
        run_case(monkeypatch, case, study=replace(case.study, source_sha256="x"))
    path = tmp_path / "l05.csv"
    study = write_source(case.table.assign(norm_sha256="x"), path)
    with pytest.raises(ValueError, match="regenerated NORM sha256"):
        run_case(monkeypatch, case, path=path, study=study)


def test_published_table_keeps_partitions_risks_and_pairs(smoke):
    """The CLI table holds cohort digests, full partitions and exact paired differences."""
    table = smoke.table
    assert list(table) == list(l18.COLUMNS) and set(table["status"]) == {r0.COMPLETE}
    assert e0._sha256(smoke.output.read_bytes()) in smoke.printed
    assert "private-states" not in smoke.printed + smoke.output.read_text()
    assert table["record"].value_counts().to_dict() == {
        l03.FIT: 6, r0.ARM: 108, r0.CONTRAST: 144}
    arms, contrasts = of(table, r0.ARM), of(table, r0.CONTRAST)
    hold, alt = (arms[arms["role"] == role] for role in l18.ROLES)
    assert (arms.groupby("role")["base_sha256"].nunique() == 1).all()
    assert (arms.groupby(["role", "condition"])["rows_sha256"].nunique() == 1).all()
    assert arms["rows_sha256"].nunique() == 6
    clean = hold[hold["condition"] == l18.IID]
    assert (clean["rows_sha256"] == clean["base_sha256"]).all()
    assert set(zip(alt["condition"], alt["kl_scope"])) == {
        (l18.IID, l18.EXACT_KL), (l18.AR, l18.REFERENCE_KL), (l18.VOL, l18.REFERENCE_KL)}
    np.testing.assert_allclose(alt["iid_design_kl"], d0.KL_LEVELS[1])
    parts = alt[["n_prealarm", "n_useful", "n_late", "n_no_alarm", "n_invalid"]].sum(axis=1)
    assert (parts == SCREEN.n_alt).all()
    names = {r0.ALARM: "hold_risk", r0.LOSS: "mean_loss", r0.USEFUL: "useful_recall",
             r0.PREALARM: "prealarm_rate"}
    sides = arms.set_index(["arm", "alpha", "condition", "role"])
    for row in contrasts.to_dict("records"):
        left, right = (sides.loc[(row["arm"], row["alpha"], condition, row["role"])]
                       for condition in (row["condition"], row["reference_condition"]))
        column = names[row["metric"]]
        assert row["delta"] == pytest.approx(left[column] - right[column])
        assert (row["hold_risk"], row["reference_hold_risk"]) == (
            left["hold_risk"], right["hold_risk"])
        assert (row["deff"], row["n_pairs"]) == (1.0, row["n_base"])


def test_autocorrelation_alarms_where_iid_stays_quiet(case, monkeypatch):
    """HOLD repeats L05 CAL paths slightly shrunken, so only dependence can cross the maximum."""
    def rows(world, role, n, *, replicate):
        """Every role but HOLD keeps its own draw."""
        if role != d0.HOLD:
            return d0.sample_rows(world, role, n, replicate=replicate)
        return 0.999 * d0.sample_rows(world, d0.CAL, n, replicate=replicate - 84000)

    monkeypatch.setattr(l18, "sample_rows", rows)
    table = run_case(monkeypatch, case)
    hold = table[(table["role"] == d0.HOLD) & (table["alpha"] == 0.01)]
    arms, paired = (of(hold, name).set_index(["arm", "condition"])
                    for name in (r0.ARM, r0.CONTRAST))
    assert (arms.xs(l18.IID, level="condition")["hold_risk"] == 0.0).all()
    assert arms.loc[(RAW, l18.AR), "hold_risk"] > 0.0
    assert paired.loc[(RAW, l18.AR), "delta"] > 0.0


def test_failed_paths_and_views_keep_their_rows(case, tmp_path, monkeypatch):
    """Nonfinite paths and a failed L05 CAL keep rows, status and counts without measurements."""
    family = case.families[0]

    def encode(rows):
        """Finite NORM tokens and nonfinite path tokens."""
        tokens = family.encode(rows)
        return tokens if len(rows) == SCREEN.n_norm else np.full_like(tokens, np.nan)

    families = [family._replace(encode=encode), *case.families[1:]]
    table = run_case(monkeypatch, case, families=families)
    assert set(table.loc[table["arm"] != BROKEN, "status"]) == {r0.COMPLETE}
    arms, pairs = (of(table[table["arm"] == BROKEN], name) for name in (r0.ARM, r0.CONTRAST))
    for name in ("n_invalid", "n_failed"):
        assert (arms[name] == arms["n_base"]).all()
    assert arms["boundary"].notna().all() and arms["hold_risk"].isna().all()
    assert set(pairs["status"]) == {r0.PAIR_INVALID} and pairs["delta"].isna().all()
    source, path = case.table.copy(), tmp_path / "l05.csv"
    source.loc[source["arm"] == BROKEN, "status"] = r0.CAL_INVALID
    table = run_case(monkeypatch, case, path=path, study=write_source(source, path))
    arms, pairs = (of(table[table["arm"] == BROKEN], name) for name in (r0.ARM, r0.CONTRAST))
    assert set(arms["status"]) == {r0.CAL_INVALID}
    assert arms[["boundary", "hold_risk", "mean_loss"]].isna().all().all()
    assert set(pairs["status"]) == {r0.PAIR_UNUSABLE} and pairs["delta"].isna().all()


def test_contrasts_are_conditions_minus_iid_on_known_hits():
    """Known first hits give known partitions and paired metrics; a failed path withholds."""
    hits = {l18.IID: ([100, -1, 200, 130], [100, 126, 150, -1]),
            l18.AR: ([-1, -1, 200, -1], [100, 130, -1, 251])}
    hits[l18.VOL] = hits[l18.IID]
    key, threshold = l18.VIEWS[0], m0.Threshold(1.0, ALPHA, ALPHA, (), {}, 99, d0.TICKS)
    monitor = r0.Monitor(r0.COMPLETE, threshold, {
        (role, name): np.array(values) for name, found in hits.items()
        for role, values in zip(l18.ROLES, found)})
    sets = {role: {name: {"role": role, "condition": name, "rows_sha256": name}
                   for name in l18.CONDITIONS} for role in l18.ROLES}
    known = {key: {}}, {(key, ALPHA): monitor}
    alt = list(l18.arm_rows(*known, {}, sets, (ALPHA,)))[1]
    assert [alt[name] for name in ("n_prealarm", "n_useful", "n_late", "n_no_alarm")] == [
        1, 2, 0, 1]
    assert (alt["useful_recall"], alt["mean_loss"], alt["hold_risk_se"]) == (0.5, 69.0, 0.25)
    assert alt["mean_loss_se"] == pytest.approx(np.std([125, 1, 25, 125], ddof=1) / 2)
    expected = {r0.ALARM: -0.5, r0.LOSS: 26.0, r0.USEFUL: -0.25, r0.PREALARM: 0.0}
    rows = list(l18.contrast_rows(*known, sets, (ALPHA,)))
    assert len(rows) == 8
    for row in rows:
        same = row["condition"] == l18.VOL
        assert (row["status"], row["deff"], row["n_pairs"]) == (r0.COMPLETE, 1.0, 4)
        assert row["reference_condition"] == l18.IID
        assert row["delta"] == pytest.approx(0.0 if same else expected[row["metric"]])
        assert (row["hold_risk"], row["reference_hold_risk"]) == (0.75 if same else 0.25, 0.75)
        assert (row["se"] is None) == (same or row["metric"] == r0.PREALARM)
    loss = next(row for row in rows if row["metric"] == r0.LOSS)
    assert loss["se"] == pytest.approx(np.std([0, 4, 100, 0], ddof=1) / 2)
    monitor.hits[d0.ALT, l18.VOL][3] = m0.INVALID
    failed = [row for row in l18.contrast_rows(*known, sets, (ALPHA,))
              if row["status"] == r0.PAIR_INVALID]
    assert [(row["condition"], row["n_pairs"]) for row in failed] == [(l18.VOL, 3)] * 3
    assert not any("delta" in row for row in failed)
