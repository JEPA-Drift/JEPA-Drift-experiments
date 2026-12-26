"""Focused L17 checks on stub encoders and a synthetic L05 table; run `python -m pytest`."""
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
from experiments import masked_night_data as d0
from experiments import masked_night_mask_ablation as a1
from experiments import masked_night_monitor as m0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_linear import RAW
from experiments.masked_night_reconstruction import array_sha256

SCREEN, PROFILE, ALPHA = r0.SMOKE, r0.SMOKE.profile, 0.05
X3, X3_EVEN = l17.PRIVATE_SCALE_X3, l17.PRIVATE_SCALE_X3_EVEN
BROKEN = l12.ENCODERS[0]
PROVENANCE = dict.fromkeys(l17.PROVENANCE, "stub")


def _spy(patch, name, calls):
    """Record the name and arguments of every call of one l17 function."""
    real = getattr(l17, name)

    def logged(*args, **options):
        """Call the real function and keep what it received."""
        calls.append((name, args, options))
        return real(*args, **options)

    patch.setattr(l17, name, logged)


def _levels(values):
    """(n, 375) scores constant per path from the first scored tick, -inf before it."""
    scores = np.repeat(np.array(values, dtype=float)[:, None], d0.TICKS, axis=1)
    scores[:, :m0.FIRST_TICK - 1] = -np.inf
    return scores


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
    """L05 CAL rows of the six views, measured by the original R0 screen."""
    world = d0.make_world(e0.SEED, PROFILE.world_id)
    norm = d0.sample_rows(world, d0.NORM, SCREEN.n_norm, replicate=1)
    cal = np.stack([d0.sample_rows(world, d0.CAL, d0.TICKS, replicate=base)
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
    families, path = make_families(), tmp_path_factory.mktemp("l17") / "l05.csv"
    table = source_table(families)
    return SimpleNamespace(
        families=families, table=table, path=path, study=write_source(table, path))


def run_case(patch, case, **changes):
    """Table of one run on the stub case with replaced families, path or study."""
    found = SimpleNamespace(**{**vars(case), **changes})
    patch.setattr(l12, "freeze_families", lambda *args: (found.families, PROVENANCE))
    return l17.run(found.study, found.path, None, device="cpu")[0]


@pytest.fixture(scope="module")
def smoke(case, tmp_path_factory):
    """Published CLI table, printed text and logged calls of one run."""
    output, printed, calls = tmp_path_factory.mktemp("published") / "l17.csv", io.StringIO(), []
    argv = ["--checkpoint-dir", "private-states", "--source-csv", str(case.path),
            "--device", "cpu", "--output", str(output)]
    with pytest.MonkeyPatch.context() as patch, contextlib.redirect_stdout(printed):
        patch.setattr(l12, "freeze_families", lambda *args: (case.families, PROVENANCE))
        patch.setattr(l17, "PRIMARY", case.study)
        for name in ("sample_rows", "sample_pair", "calibrate_scores", "first_alarms"):
            _spy(patch, name, calls)
        assert l17.main(argv) == 0
        with pytest.raises(FileExistsError):
            l17.main(argv)
    return SimpleNamespace(output=output, printed=printed.getvalue(), calls=calls,
                           table=pd.read_csv(output, float_precision="round_trip"))


def of(table, record):
    """Rows of one record type."""
    return table[table["record"] == record]


def test_production_choices_are_fixed():
    """One unit, six views, three alphas and four declared conditions."""
    study, screen = l17.PRIMARY, l17.PRIMARY.screen
    assert study.source_sha256 == (
        "d185e9bb12703d0d207ec4a7de76fb8534dee1f2a09979a262da608333bfcb78")
    assert (study.init_id, study.device, screen.profile.world_id) == (0, "cuda:0", 101)
    assert (screen.n_norm, screen.n_cal, screen.n_hold, screen.n_alt) == (4096, 128, 256, 64)
    assert screen.alphas == (0.01, 0.025, 0.05) and r0.NORM_REPLICATE == 1
    assert l17.FIRST_REPLICATE == {d0.CAL: 82000, d0.HOLD: 83000, d0.ALT: 83000}
    assert [key[2] for key in l17.VIEWS] == [8, 8, 8, 8, 8, 64]
    private = tuple(range(48, 64))
    assert {name: (found.factor, found.columns) for name, found in l17.CONDITIONS.items()} == {
        d0.CLEAN: (1.0, ()), d0.PRIVATE_SCALE_X2: (2.0, private), X3: (3.0, private),
        X3_EVEN: (3.0, (48, 50, 52, 54, 56, 58, 60, 62))}


def test_conditions_change_only_their_support_from_onset():
    """The prefix, the other columns and the base rows stay exact, and X2 is the R0 stratum."""
    paths = np.random.default_rng(1).standard_normal((4, d0.TICKS, d0.OBS_DIM))
    saved = paths.copy()
    cohort = l17.derive(paths)
    for name, condition in l17.CONDITIONS.items():
        rows, columns = cohort[name], list(condition.columns)
        others = [column for column in range(d0.OBS_DIM) if column not in columns]
        np.testing.assert_array_equal(rows[:, :125], saved[:, :125])
        np.testing.assert_array_equal(rows[..., others], saved[..., others])
        np.testing.assert_array_equal(
            rows[:, 125:, columns], condition.factor * saved[:, 125:, columns])
    expected = r0.apply_stratum(saved, d0.PRIVATE_SCALE_X2, False)
    np.testing.assert_array_equal(cohort[d0.PRIVATE_SCALE_X2], expected)
    np.testing.assert_array_equal(paths, saved)


def test_conditions_share_prefix_scores_and_prealarms(case):
    """A prealarm is the same first hit in every condition and costs the full cap."""
    rng = np.random.default_rng(2)
    cohort = l17.derive(rng.standard_normal((4, d0.TICKS, d0.OBS_DIM)))
    norm = rng.standard_normal((64, d0.OBS_DIM))
    for family in (case.families[0], case.families[-1]):
        key = next(filter(l17.VIEWS.__contains__, family.views))
        reference = m0.fit_reference(family.views[key].project(family.encode(norm)), d0.NORM)
        found = l17.score_conditions(family, {key: reference}, cohort)
        clean = found[key, d0.CLEAN][0]
        boundary = float(np.median(clean[:, :125].max(axis=1)))
        threshold = m0.Threshold(boundary, ALPHA, ALPHA, (), {}, 19, d0.TICKS)
        expected = m0.first_alarms(clean, threshold)
        for name in l17.CONDITIONS:
            scores, status = found[key, name]
            assert set(status) == {m0.OK}
            np.testing.assert_array_equal(scores[:, :125], clean[:, :125])
            assert np.array_equal(scores, clean) == (name == d0.CLEAN)
            hits = m0.first_alarms(scores, threshold)
            early = (hits > 0) & (hits < 126)
            assert early.sum() == 2
            np.testing.assert_array_equal(hits[early], expected[early])
            assert (r0._base_values(d0.ALT, hits)[r0.LOSS][early] == 125).all()


def test_old_thresholds_are_the_published_rows(case, monkeypatch):
    """Component cutoffs, binding strata, levels and cohort digests come from the CSV alone."""
    monkeypatch.setattr(l17, "calibrate_scores", lambda *args, **options: pytest.fail("refit"))
    views = {key: view.fields for family in case.families for key, view in family.views.items()
             if key in l17.VIEWS}
    old, digests = l17.import_source(case.path, case.study, views)
    cal = case.table[case.table["bank"] == m0.MEAN_BANK]
    assert digests == {name: cal[name].iloc[0] for name in ("norm_sha256", "rows_sha256")}
    assert set(old) == set(l17.VIEWS)
    for (_, arm, width), source in old.items():
        rows = cal[cal["arm"] == arm].set_index("stratum")
        found = source.monitors[ALPHA].threshold
        assert found.stratum_boundaries == rows["stratum_boundary"].to_dict()
        assert (found.boundary, found.alpha) == (rows["boundary"].iloc[0], ALPHA)
        assert found.binding == tuple(rows.index[rows["binding"].astype(bool)])
        assert (found.rank_level, found.n_base, found.ticks) == (0.05, 19, 375)
        assert source.n_active == width


@pytest.mark.parametrize("column, value, message", (
    ("boundary", 1e9, "composite boundary"), ("binding", None, "binding strata"),
    ("rank_level", 0.5, "rank level"), ("state_sha256", "x", "state_sha256"),
    ("rows_sha256", "x", "source rows_sha256"), ("norm_sha256", "x", "source norm_sha256"),
    ("norm_replicate", 2, "norm_replicate"), ("n_base", 18, "n_base"),
    ("n_active", 7, "n_active"), ("stratum", "OTHER", "CAL rows")))
def test_changed_source_rows_are_rejected_before_cal(
        case, tmp_path, monkeypatch, column, value, message):
    """One altered CLEAN row fails even when the file digest is the declared one."""
    table, path = case.table.copy(), tmp_path / "l05.csv"
    changed = (table["arm"] == BROKEN) & (table["stratum"] == d0.CLEAN)
    table.loc[changed, column] = (
        ~table.loc[changed, column].astype(bool) if value is None else value)
    monkeypatch.setattr(l17, "draw", lambda *args: pytest.fail("drew a path"))
    with pytest.raises(ValueError, match=message):
        run_case(monkeypatch, case, path=path, study=write_source(table, path))


def test_file_and_norm_identity_are_exact(case, tmp_path, monkeypatch):
    """The declared file digest and the regenerated NORM digest must both match."""
    monkeypatch.setattr(l17, "draw", lambda *args: pytest.fail("drew a path"))
    with pytest.raises(ValueError, match="source CSV sha256"):
        run_case(monkeypatch, case, study=replace(case.study, source_sha256="x"))
    path = tmp_path / "l05.csv"
    study = write_source(case.table.assign(norm_sha256="x"), path)
    with pytest.raises(ValueError, match="regenerated NORM sha256"):
        run_case(monkeypatch, case, path=path, study=study)


def test_new_cutoff_is_the_maximum_over_all_conditions():
    """Ties keep every binding condition, and one failed condition withholds the composite."""
    gains = dict(zip(l17.CONDITIONS, (1.0, 2.0, 3.0, 3.0)))
    scores = {name: gain * _levels(range(1, 20)) for name, gain in gains.items()}
    strata = dict.fromkeys(gains, r0.COMPLETE)
    cuts, monitor = l17.calibrate_composite(scores, strata, ALPHA)
    assert cuts == {name: 19.0 * gain for name, gain in gains.items()}
    assert (monitor.threshold.boundary, monitor.threshold.binding) == (57.0, (X3, X3_EVEN))
    assert monitor.threshold.stratum_boundaries == cuts
    cuts, monitor = l17.calibrate_composite(scores, {**strata, X3: r0.CAL_INVALID}, ALPHA)
    assert (monitor.status, monitor.threshold) == (r0.CAL_INVALID, None)
    assert set(cuts) == set(l17.CONDITIONS) - {X3}


def test_roles_are_fresh_and_thresholds_are_sealed_first(smoke):
    """NORM replicate 1 and a new CAL fix every threshold before HOLD and ALT are drawn."""
    events = []
    for name, args, options in smoke.calls:
        if name == "sample_rows":
            events.append((args[1], options["replicate"], args[2]))
        elif name == "sample_pair":
            events.append((d0.ALT, options["replicate"], args[1].kind, args[1].kl_alt_null))
        else:
            events.append(options.get("role", name))
    n_cuts, n_reads = 6 * 4, 6 * 4 * 2 * 2
    assert events == [
        (d0.NORM, 1, SCREEN.n_norm),
        *((d0.CAL, 82000 + base, 375) for base in range(SCREEN.n_cal)), *[d0.CAL] * n_cuts,
        *((d0.HOLD, 83000 + base, 375) for base in range(SCREEN.n_hold)),
        *((d0.ALT, 83000 + base, d0.MEAN, d0.KL_LEVELS[1]) for base in range(SCREEN.n_alt)),
        *["first_alarms"] * n_reads]


def test_both_rules_read_the_same_scores_and_rows(smoke):
    """Every scored cohort is read once per rule, and every view sees the same paths."""
    reads = {}
    for name, args, _ in smoke.calls:
        if name == "first_alarms":
            reads.setdefault(id(args[0]), []).append(len(args[1].stratum_boundaries))
    assert len(reads) == 48 and all(sorted(found) == [2, 4] for found in reads.values())
    arms = of(smoke.table, r0.ARM)
    assert (arms.groupby(["role", "condition"])["rows_sha256"].nunique() == 1).all()
    assert (arms.groupby("role")["base_sha256"].nunique() == 1).all()
    assert arms["rows_sha256"].nunique() == 8


def test_published_table_keeps_cutoffs_partitions_and_pairs(case, smoke):
    """The CLI table holds both thresholds, complete partitions and exact paired differences."""
    table = smoke.table
    assert list(table) == list(l17.COLUMNS) and set(table["status"]) == {r0.COMPLETE}
    assert e0._sha256(smoke.output.read_bytes()) in smoke.printed
    assert "private-states" not in smoke.printed + smoke.output.read_text()
    assert table["record"].value_counts().to_dict() == {
        l03.FIT: 6, l17.CUT: 36, r0.ARM: 96, r0.CONTRAST: 96}
    cuts, arms, contrasts = (of(table, name) for name in (l17.CUT, r0.ARM, r0.CONTRAST))
    for (arm, rule), rows in cuts.groupby(["arm", "rule"]):
        used = arms[(arms["arm"] == arm) & (arms["rule"] == rule)]
        assert set(used["boundary"]) == {rows["stratum_boundary"].max()} == set(rows["boundary"])
        assert len(rows) == (2 if rule == l17.OLD else 4)
    cal = case.table[case.table["bank"] == m0.MEAN_BANK]
    old, new = (cuts[cuts["rule"] == rule] for rule in (l17.OLD, l17.NEW))
    assert old.groupby("arm")["boundary"].first().to_dict() == pytest.approx(
        cal.groupby("arm")["boundary"].first().to_dict())
    assert set(old["base_sha256"]) == set(cal["rows_sha256"])
    assert not set(old["base_sha256"]) & set(new["base_sha256"])
    assert new["rows_sha256"].nunique() == 4 and old["rows_sha256"].isna().all()
    alt = arms[arms["role"] == d0.ALT]
    parts = alt[["n_prealarm", "n_useful", "n_late", "n_no_alarm", "n_invalid"]].sum(axis=1)
    assert (parts == SCREEN.n_alt).all()
    assert (alt.groupby(["arm", "rule"])["n_prealarm"].nunique() == 1).all()
    metrics = {r0.ALARM: "hold_risk", r0.LOSS: "mean_loss", r0.USEFUL: "useful_recall",
               r0.PREALARM: "prealarm_rate"}
    sides = arms.set_index(["arm", "condition", "role", "rule"])
    for row in contrasts.to_dict("records"):
        left, right = (sides.loc[(row["arm"], row["condition"], row["role"], rule)]
                       for rule in (l17.NEW, l17.OLD))
        name = metrics[row["metric"]]
        assert row["delta"] == pytest.approx(left[name] - right[name])
        assert (row["hold_risk"], row["reference_hold_risk"]) == (
            left["hold_risk"], right["hold_risk"])
        assert (row["deff"], row["n_pairs"]) == (1.0, row["n_base"])


def test_private_scale_alarms_old_and_stays_bounded_for_new(case, monkeypatch):
    """HOLD repeats the new CAL slightly shrunken, so only the L05 cutoff can be exceeded."""
    def rows(world, role, n, *, replicate):
        """Every other role keeps its own draw."""
        if role != d0.HOLD:
            return d0.sample_rows(world, role, n, replicate=replicate)
        return 0.999 * d0.sample_rows(world, d0.CAL, n, replicate=replicate - 1000)

    monkeypatch.setattr(l17, "sample_rows", rows)
    table = run_case(monkeypatch, case)
    hold = table[table["role"] == d0.HOLD]
    arms = of(hold, r0.ARM)
    assert (arms.loc[arms["rule"] == l17.NEW, "hold_risk"] == 0.0).all()
    raw = arms[(arms["arm"] == RAW) & (arms["rule"] == l17.OLD)].set_index("condition")
    assert raw.loc[X3, "hold_risk"] > raw.loc[d0.CLEAN, "hold_risk"]
    paired = of(hold, r0.CONTRAST).set_index(["arm", "condition"])
    assert paired.loc[(RAW, X3), "delta"] < 0.0


def test_invalid_paths_withhold_the_new_rule_and_every_pair(case, monkeypatch):
    """Nonfinite paths keep their rows, status and counts, and other views stay usable."""
    family = case.families[0]

    def encode(rows):
        """Finite NORM tokens and nonfinite path tokens."""
        tokens = family.encode(rows)
        return tokens if len(rows) == SCREEN.n_norm else np.full_like(tokens, np.nan)

    families = [family._replace(encode=encode), *case.families[1:]]
    table = run_case(monkeypatch, case, families=families)
    assert set(table.loc[table["arm"] != BROKEN, "status"]) == {r0.COMPLETE}
    failed = table[table["arm"] == BROKEN]
    new, old = (failed[failed["rule"] == rule] for rule in (l17.NEW, l17.OLD))
    fresh, audited = of(new, l17.CUT), of(new, r0.ARM)
    assert set(fresh["status"]) == set(audited["status"]) == {r0.CAL_INVALID}
    assert (fresh["n_failed"] == SCREEN.n_cal).all() and audited["boundary"].isna().all()
    kept = of(old, r0.ARM)
    assert set(kept["status"]) == {r0.COMPLETE} and kept["boundary"].notna().all()
    for name in ("n_invalid", "n_failed"):
        assert (kept[name] == kept["n_base"]).all()
    assert kept["hold_risk"].isna().all()
    pairs = of(failed, r0.CONTRAST)
    assert set(pairs["status"]) == {r0.PAIR_UNUSABLE} and pairs["delta"].isna().all()


def test_contrasts_are_matched_new_minus_old():
    """Known first hits give known paired metrics, and one failed path withholds its pair."""
    hits = {l17.NEW: ([-1, -1, 200, -1], [100, 130, -1, 251]),
            l17.OLD: ([100, -1, 200, 130], [100, 126, 150, -1])}
    key, threshold = l17.VIEWS[0], m0.Threshold(1.0, ALPHA, ALPHA, (), {}, 19, d0.TICKS)
    audited = {(key, rule, ALPHA): r0.Monitor(r0.COMPLETE, threshold, {
        (role, name): np.array(values) for role, values in zip(l17.AUDITED, found)
        for name in l17.CONDITIONS}) for rule, found in hits.items()}
    sets = {(role, name): {"role": role} for role in l17.AUDITED for name in l17.CONDITIONS}
    expected = {r0.ALARM: -0.5, r0.LOSS: 26.0, r0.USEFUL: -0.25, r0.PREALARM: 0.0}
    rows = list(l17.contrast_rows({key: {}}, audited, sets, (ALPHA,)))
    assert len(rows) == 16
    for row in rows:
        assert (row["status"], row["deff"], row["n_pairs"]) == (r0.COMPLETE, 1.0, 4)
        assert row["delta"] == pytest.approx(expected[row["metric"]])
        assert (row["hold_risk"], row["reference_hold_risk"]) == (0.25, 0.75)
        if row["metric"] == r0.LOSS:
            assert row["se"] == pytest.approx(np.std([0, 4, 100, 0], ddof=1) / 2)
    audited[key, l17.OLD, ALPHA].hits[d0.ALT, d0.CLEAN][3] = m0.INVALID
    failed = [row for row in l17.contrast_rows({key: {}}, audited, sets, (ALPHA,))
              if row["status"] == r0.PAIR_INVALID]
    assert [(row["condition"], row["n_pairs"]) for row in failed] == [(d0.CLEAN, 3)] * 3
    assert not any("delta" in row for row in failed)
