"""Focused L23 checks on untrained stub views; run `python -m pytest` from the root."""
import contextlib
import io
import math
from dataclasses import replace
from itertools import groupby
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_access as access
from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l23 as l23
from experiments import dec26_l4_temp as temp
from experiments import masked_night_conditional_data as y0
from experiments import masked_night_conditional_run as k0
from experiments import masked_night_conditional_screen as y2
from experiments import masked_night_data as d0
from experiments import masked_night_heads as h1
from experiments import masked_night_mask_ablation as a1
from experiments import masked_night_monitor as m0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_linear import RAW
from experiments.masked_night_reconstruction import JEPA, array_sha256

COMPLETE, STUDY = e0.COMPLETE, replace(l12.PRIMARY, screen=r0.SMOKE, device="cpu")
FIRST = l23.SMOKE.first
PLAN = replace(l23.SMOKE, n={
    **l23.SMOKE.n, d0.NORM: 512, d0.CAL: 19, d0.HOLD: 6, d0.ALT: 4})
RESIDUALS, LIKELIHOOD = (l23.JEPA_RESIDUAL, l23.RAW_RESIDUAL), l23.LIKELIHOOD
WEIGHTS = np.random.default_rng(7).standard_normal((d0.OBS_DIM, l12.TOKEN_DIM))
STEP = math.log(0.7 / 0.3)


@pytest.fixture(scope="module")
def families():
    """Linear stub tokens for JEPA beside the real linear views, both from smoke PRETRAIN rows."""
    pretrain = a1._fit_rows(l12.CELL, r0.SMOKE.profile)[d0.PRETRAIN]
    return [l12.token_family(JEPA, lambda rows: rows @ WEIGHTS, pretrain, {}),
            l12.linear_family(pretrain)]


@pytest.fixture(scope="module")
def sources(families):
    """Encoders, smoke concept and shared head, as run() fixes them."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(l12, "freeze_families", lambda *args: (families, {}))
        encoders, _, _ = access.load_views(STUDY, None, None, "cpu")
    concept = y0.make_concept(d0.make_world(e0.SEED, PLAN.world_id), l23.KL_TARGET)
    return access.Sources(encoders, concept, access.fit_shared_head(encoders, concept, PLAN)[0])


@pytest.fixture(scope="module")
def sealed(sources):
    """NORM references and CAL cutoffs of the small plan."""
    return l23.seal(sources, PLAN, {})


@pytest.fixture(scope="module")
def paths(sources):
    """Inputs and labels of three null paths."""
    x, y = y2._stack(y0.sample_labeled(sources.concept, d0.HOLD, d0.TICKS, replicate=base)
                     for base in range(3))
    return l23.observe(sources, x), y


def wall(sealed, inputs, y, cell):
    """Wall-clock scores of one (arm, delay)."""
    name, delay = cell
    return l23.delayed_scores(l23.ARMS[name], sealed.kernels[name], inputs, y, delay)[0]


def likelihood(y, delay, boundary):
    """(scores, status, first hits) of the likelihood arm at constant p0 = 0.3 and p1 = 0.7."""
    inputs = l23.Inputs(None, (np.full(y.shape, 0.3), np.full(y.shape, 0.7)))
    scores, status = l23.delayed_scores(l23.ARMS[LIKELIHOOD], None, inputs, y, delay)
    return scores, status, m0.first_alarms(scores, cutoff(boundary))


def cutoff(boundary):
    """A fixed strict cutoff over the wall horizon."""
    return m0.Threshold(boundary, 0.05, 0.05, (d0.CLEAN,), {}, 19, d0.TICKS)


def run_stub(patch, families):
    """Table of one small run on stub families, without any file."""
    patch.setattr(l12, "freeze_families", lambda *args: (families, {}))
    return l23.run(STUDY, PLAN, None, None, device="cpu")[0]


@pytest.fixture(scope="module")
def published(tmp_path_factory, families):
    """One smoke CLI run on stub families: raw table, CSV table, printed text and call order."""
    root, printed, events, kept = tmp_path_factory.mktemp("l23"), io.StringIO(), [], []
    argv = ["--checkpoint-dir", str(root / "private"), "--source-csv", str(root / "l05.csv"),
            "--device", "cpu", "--smoke", "--output", str(root / "l23.csv")]
    real = l23.run

    def keep(*args, **options):
        """Keep the table that main publishes."""
        kept.append(real(*args, **options))
        return kept[-1]

    def log(patch, owner, name, label):
        """Append label(*args, **options) to events before every call of owner.name."""
        called = getattr(owner, name)
        patch.setattr(owner, name, lambda *args, **options: (
            events.append(label(*args, **options)), called(*args, **options))[1])

    with pytest.MonkeyPatch.context() as patch, contextlib.redirect_stdout(printed):
        patch.setattr(l12, "freeze_families", lambda *args: (families, {}))
        for name, value in (("PRIMARY", STUDY), ("SMOKE", PLAN), ("run", keep)):
            patch.setattr(l23, name, value)
        log(patch, y0, "sample_labeled", lambda concept, role, n, replicate=0: (role, replicate))
        log(patch, y0, "sample_pair", lambda concept, replicate: (d0.ALT, replicate))
        log(patch, access, "fit_head", lambda *args, **options: ("HEAD", None))
        log(patch, temp, "fresh_cut", lambda *args: ("CUT", None))
        assert l23.main(argv) == 0
        with pytest.raises(FileExistsError):
            l23.main(argv)
    output = root / "l23.csv"
    return SimpleNamespace(
        table=kept[0][0], csv=pd.read_csv(output, float_precision="round_trip"), events=events,
        printed=printed.getvalue(), digest=e0._sha256(output.read_bytes()))


def test_production_choices_are_fixed():
    """Exact L05 source, world 101, L06 concept, three arms and delays, and declared counters."""
    study, plan = l23.PRIMARY, l23.FINAL
    assert study is l12.PRIMARY and study.source_sha256 == (
        "d185e9bb12703d0d207ec4a7de76fb8534dee1f2a09979a262da608333bfcb78")
    assert (plan.world_id, study.screen.profile.world_id, study.init_id) == (101, 101, 0)
    assert (l23.KL_TARGET, l23.BUDGET, l23.ALPHA, r0.DEFF) == (0.02, 8192, 0.05, 1.0)
    assert plan.n == {d0.HEAD_TRAIN: 8192, d0.HEAD_DEV: 2048, d0.NORM: 4096, d0.CAL: 2048,
                      d0.HOLD: 4096, d0.ALT: 256}
    assert plan.first == {d0.HEAD_TRAIN: 250000, d0.HEAD_DEV: 250000, d0.NORM: 250001,
                          d0.CAL: 255000, d0.HOLD: 260000, d0.ALT: 270000}
    assert [arm.view for arm in l23.ARMS.values()] == [
        (l12.TOKEN, JEPA, 8), (l12.DIRECT, RAW, 64), None]
    assert l23.DELAYS == (0, 5, 20) and len(set(l23.COLUMNS)) == len(l23.COLUMNS)
    exposure = [tuple(l23.clock(delay).values()) for delay in l23.DELAYS]
    assert exposure == [(0, 65, 65, 126, 375, 250, 250, 125, 311, 186),
                        (5, 65, 70, 131, 370, 245, 245, 120, 306, 181),
                        (20, 65, 85, 146, 355, 230, 230, 105, 291, 166)]
    assert l23.SMOKE.world_id != 101 and l23.SMOKE.n[d0.CAL] >= 19
    assert not set(l23.SMOKE.first.values()) & set(plan.first.values())


def test_foreign_source_stops_before_any_labeled_row(monkeypatch, tmp_path):
    """The real L12 check refuses another device or table, and nothing is published."""
    monkeypatch.setattr(y0, "sample_labeled", lambda *args, **options: pytest.fail("drew"))
    source, output = tmp_path / "l05.csv", tmp_path / "l23.csv"
    source.write_text("record\n")
    argv = ["--checkpoint-dir", str(tmp_path), "--source-csv", str(source), "--device", "cpu",
            "--output", str(output)]
    with pytest.raises(ValueError, match="device"):
        l23.main(argv)
    monkeypatch.setattr(l23, "PRIMARY", replace(l12.PRIMARY, device="cpu"))
    with pytest.raises(ValueError, match="source CSV sha256"):
        l23.main(argv)
    assert not output.exists()


def test_roles_replicates_and_calibration_order(published):
    """Head, NORM, CAL and all nine cutoffs precede HOLD and ALT, and every base is drawn once."""
    order = [name for name, _ in groupby(name for name, _ in published.events)]
    assert order == [d0.HEAD_TRAIN, d0.HEAD_DEV, "HEAD", d0.NORM, d0.CAL, "CUT", d0.HOLD, d0.ALT]
    assert [name for name, _ in published.events].count("CUT") == 9
    for role, at in FIRST.items():
        count = PLAN.n[role] if role in (d0.CAL, d0.HOLD, d0.ALT) else 1
        used = [base for name, base in published.events if name == role]
        assert used == list(range(at, at + count))


@pytest.mark.parametrize("name", RESIDUALS)
def test_scores_match_a_direct_event_row_computation(sealed, paths, name):
    """A wall score reads X of its own events, and X of the arrival rows gives another value."""
    (inputs, y), kernel = paths, sealed.kernels[name]
    z = inputs.observed.features[l23.ARMS[name].view][0]
    p = inputs.observed.p0[access.FITTED].values[0]

    def direct(event, shift):
        """Largest window statistic after one event, with X and p taken shift rows later."""
        at, feature, score = np.arange(event) + shift, kernel.feature, kernel.score
        bounded = (z[at][:, feature.active] - feature.center) / feature.scale
        bounded = np.clip(bounded, -3.0, 3.0) / 3.0
        rows = (y[0, :event] - p[at])[:, None] * np.column_stack([np.ones(event), bounded])
        s = (rows[:, score.active] - score.center) / score.scale
        gaps = [(w, s[event - w:event].mean(axis=0) - s[event - 2 * w:event - w].mean(axis=0))
                for w in (16, 32, 64) if event >= 2 * w]
        return max(w * (gap ** 2).sum() / (2 * s.shape[1]) for w, gap in gaps)

    for delay in l23.DELAYS:
        scores = wall(sealed, inputs, y, (name, delay))[0]
        assert np.isneginf(scores[:64 + delay]).all() and np.isfinite(scores[64 + delay:]).all()
        for tick in (65 + delay, 200, d0.TICKS):
            assert scores[tick - 1] == pytest.approx(direct(tick - delay, 0), rel=1e-8)
            if delay:
                assert scores[tick - 1] != pytest.approx(direct(tick - delay, delay), rel=1e-6)


def test_zero_delay_reproduces_the_event_helpers(sealed, paths):
    """Delay 0 equals the L06 scores bit for bit, and other delays shift their event prefix."""
    inputs, y = paths
    for name, arm in l23.ARMS.items():
        if name == LIKELIHOOD:
            event, _ = k0.oracle_scores(y, *inputs.truth)
        else:
            event, _ = access.score_arm(arm, sealed.kernels[name], inputs.observed, y)
        assert wall(sealed, inputs, y, (name, 0)).tobytes() == event.tobytes()
        for delay in l23.DELAYS[1:]:
            found = wall(sealed, inputs, y, (name, delay))
            assert np.isneginf(found[:, :64 + delay]).all()
            np.testing.assert_allclose(found[:, delay:], event[:, :-delay], rtol=1e-9)


@pytest.mark.parametrize("cell", l23.CELLS)
def test_labels_released_after_a_cutoff_cannot_change_a_score(sealed, paths, cell):
    """Later labels move nothing, the newest released one does, and the rest are never read."""
    (inputs, y), (_, delay) = paths, cell
    scores = wall(sealed, inputs, y, cell)
    for tick in (100, 130, 250, d0.TICKS):
        later, newest = y.copy(), y.copy()
        later[:, tick - delay:] ^= 1
        newest[:, tick - delay - 1] ^= 1
        assert np.array_equal(wall(sealed, inputs, later, cell)[:, :tick], scores[:, :tick])
        moved = wall(sealed, inputs, newest, cell) != scores
        assert not moved[:, :tick - 1].any() and moved[:, tick - 1].all()
    poisoned = y.copy()
    poisoned[:, d0.TICKS - delay:] = 9
    assert np.array_equal(wall(sealed, inputs, poisoned, cell), scores)
    poisoned[:, d0.TICKS - delay - 1] = 9
    with pytest.raises(ValueError, match="labels must be"):
        wall(sealed, inputs, poisoned, cell)


def test_twins_agree_until_the_first_shifted_label_arrives(sources, sealed):
    """Twins share X and early labels, and scores part when the first changed label is released."""
    (rows, twin), = access.batches(sources.concept, PLAN, d0.ALT)
    assert rows[0].tobytes() == twin[0].tobytes()
    first = np.flatnonzero((rows[1] != twin[1]).any(axis=0))[0]
    assert first >= d0.ONSET
    inputs = l23.observe(sources, rows[0])
    for cell in l23.CELLS:
        alt, null = (wall(sealed, inputs, part[1], cell) for part in (rows, twin))
        assert np.array_equal(alt[:, :d0.ONSET + cell[1]], null[:, :d0.ONSET + cell[1]])
        assert np.flatnonzero((alt != null).any(axis=0))[0] == first + cell[1]


@pytest.mark.parametrize("part, failures", (("x", (1, 0, 0)), ("y", (0, 1, 1))))
def test_failed_twin_withholds_every_alt_measurement(monkeypatch, families, part, failures):
    """A moved X bit or an early label blanks the ALT rows, and the HOLD risks stay."""
    real, base = y0.sample_pair, FIRST[d0.ALT] + 1

    def tampered(concept, *, replicate):
        """Twins with one defect in one base."""
        null, alt = real(concept, replicate=replicate)
        if replicate == base and part == "x":
            null[0][200, 5] = np.nextafter(null[0][200, 5], np.inf)
        elif replicate == base:
            alt[1][124] ^= 1
        return null, alt

    monkeypatch.setattr(y0, "sample_pair", tampered)
    table = run_stub(monkeypatch, families)
    assert set(table["gate"]) == {y2.WITHHELD} and set(table["gate_failed_bases"]) == {str(base)}
    assert tuple(table.iloc[0][list(access.GATE[1:4])]) == failures
    alt, hold = (table[table["role"] == role] for role in (d0.ALT, d0.HOLD))
    assert set(alt["status"]) == {y2.WITHHELD} and set(hold["status"]) == {COMPLETE}
    assert alt[["n_alarm", "useful_recall", "mean_loss", "delta"]].isna().all().all()
    assert alt["hold_risk"].notna().all()


def test_cutoffs_are_strict_separate_and_from_cal_alone(sources, sealed):
    """Each cell uses its own CAL wall maxima, and other HOLD and ALT counters change nothing."""
    at = FIRST[d0.CAL]
    x, y = y2._stack(y0.sample_labeled(sources.concept, d0.CAL, d0.TICKS, replicate=base)
                     for base in range(at, at + PLAN.n[d0.CAL]))
    inputs = l23.observe(sources, x)
    for cell, monitor in sealed.monitors.items():
        found, tied = monitor.threshold, np.full((2, d0.TICKS), -np.inf)
        assert found.boundary == wall(sealed, inputs, y, cell).max() and not monitor.hits
        assert (found.rank_level, found.ticks) == (0.05, d0.TICKS)
        tied[:, 299] = found.boundary, np.nextafter(found.boundary, np.inf)
        assert m0.first_alarms(tied, found).tolist() == [m0.NO_ALARM, 300]
    other = l23.seal(sources, replace(PLAN, first={**FIRST, d0.HOLD: 1, d0.ALT: 2}), {})
    fresh = l23.seal(sources, replace(PLAN, first={**FIRST, d0.CAL: 1}), {})
    assert other.fields == fresh.fields == sealed.fields
    for cell, monitor in sealed.monitors.items():
        assert other.monitors[cell].threshold == monitor.threshold
        assert fresh.monitors[cell].threshold != monitor.threshold


def test_constant_evidence_alarms_at_the_first_eligible_wall_tick():
    """The positive control crosses at 65 + delay, and a tie waits for the next tick."""
    y = np.ones((1, d0.TICKS), dtype=np.int64)
    for delay in l23.DELAYS:
        scores, status, hits = likelihood(y, delay, 0.0)
        assert status.tolist() == [m0.OK] and hits.tolist() == [65 + delay]
        assert scores[0, 64 + delay] == pytest.approx(65 * STEP)
        assert likelihood(y, delay, scores[0, 64 + delay])[2].tolist() == [66 + delay]


def test_pre_onset_labels_arriving_after_onset_earn_no_credit():
    """Evidence of events 110 to 124 alarms at wall 124 + delay and is a prealarm every time."""
    y = np.zeros((1, d0.TICKS), dtype=np.int64)
    y[0, 109:125] = 1
    for delay, after in ((0, 0), (5, 1), (20, 1)):
        _, _, hits = likelihood(y, delay, 14.5 * STEP)
        row = l23.outcome_fields(d0.ALT, hits, delay)
        assert hits.tolist() == [124 + delay]
        assert (row["n_prealarm"], row["n_prealarm_after_onset"]) == (1, after)
        assert (row["n_useful"], row["n_late"], row["mean_loss"]) == (0, 0, 125.0)


def test_nonfinite_event_row_fails_only_the_delays_that_score_it(sealed, paths):
    """A bad row invalidates its path on arrival, and a row without a mature label is not used."""
    (inputs, y), name = paths, l23.JEPA_RESIDUAL
    arm, features = l23.ARMS[name], inputs.observed.features
    for event, failed in ((201, l23.DELAYS), (372, (0,))):
        z = features[arm.view].copy()
        z[0, event - 1] = np.nan
        broken = l23.Inputs(
            inputs.observed._replace(features={**features, arm.view: z}), inputs.truth)
        for delay in l23.DELAYS:
            scores, status = l23.delayed_scores(arm, sealed.kernels[name], broken, y, delay)
            arrival = event - 1 + delay
            if delay in failed:
                assert status.tolist() == [m0.NONFINITE, m0.OK, m0.OK]
                assert np.isfinite(scores[0, 64 + delay:arrival]).all()
                assert np.isnan(scores[0, arrival:]).all()
                assert m0.first_alarms(scores, cutoff(1e9)).tolist() == [m0.INVALID, -1, -1]
            else:
                assert np.array_equal(scores, wall(sealed, inputs, y, (name, delay)))


def test_two_clock_partition_and_original_zero_delay_accounting():
    """Credit needs a post-onset event and a timely arrival, and delay 0 is the R0 partition."""
    hits = np.array([125, 126, 145, 146, 250, 251, -1])
    row = l23.outcome_fields(d0.ALT, hits, 20)
    counts = ("prealarm", "prealarm_after_onset", "useful", "late", "no_alarm", "event_window")
    assert [row[f"n_{name}"] for name in counts] == [3, 2, 2, 1, 1, 3]
    assert (row["mean_delay"], row["mean_event_delay"]) == (73.0, 53.0)
    assert row["mean_loss"] == pytest.approx((5 * 125 + 21 + 125) / 7)
    zero, original = l23.outcome_fields(d0.ALT, hits, 0), r0._outcome_fields(d0.ALT, hits)
    assert {name: zero[name] for name in original} == original
    assert zero["n_prealarm_after_onset"] == 0
    with pytest.raises(ValueError, match="eligible"):
        l23.outcome_fields(d0.ALT, np.array([84]), 20)


def test_contrasts_are_paired_by_base_beside_both_risks():
    """A delay minus delay 0 is one difference per base, with the reference risk kept."""
    late, zero = np.array([130, 135, 251, 250]), np.array([126, 130, -1, 250])
    monitors = {(name, delay): r0.Monitor(COMPLETE, None, {
        d0.HOLD: np.array([-1, 90, 90 if delay else -1, -1]), d0.ALT: late if delay else zero})
        for name, delay in l23.CELLS}
    described = {cell: {"label_delay_ticks": cell[1]} for cell in l23.CELLS}
    sets = {role: {"role": role} for role in l23.FINALS}
    rows = [row for row in l23.contrast_rows(
        described, monitors, sets, {"gate": y2.GATE_VALID}) if row["label_delay_ticks"] == 5]
    found = {row["metric"]: row for row in rows[:4]}
    assert len(rows) == 12 and found[r0.ALARM]["delta"] == 0.25
    assert [found[name]["delta"] for name in r0.METRICS[d0.ALT]] == [32.25, -0.25, 0.25]
    for row in found.values():
        assert (row["reference_label_delay_ticks"], row["deff"]) == (0, 1.0)
        assert (row["hold_risk"], row["reference_hold_risk"]) == (0.5, 0.25)


@pytest.mark.parametrize("fault, status", (
    ("constant", r0.NORM_CONSTANT), ("nan", r0.NORM_NONFINITE), ("late", r0.CAL_INVALID)))
def test_unusable_cells_keep_explicit_rows(monkeypatch, families, sources, fault, status):
    """A failed view empties its own cells, and a late bad CAL row fails delay 0 only."""
    real = families[0].encode
    path, _ = y0.sample_labeled(sources.concept, d0.CAL, d0.TICKS, replicate=FIRST[d0.CAL])

    def encode(rows):
        """Constant tokens, or NaN on every row or on event 372 of one CAL path."""
        if fault == "constant":
            return np.zeros_like(real(rows))
        return np.where((fault == "nan") | (rows[:, :1] == path[371, 0]), np.nan, real(rows))

    table = run_stub(monkeypatch, [families[0]._replace(encode=encode), families[1]])
    for row in table[table["score_arm"].notna()].itertuples():
        jepa = row.score_arm == l23.JEPA_RESIDUAL
        if row.record == r0.CONTRAST:
            assert row.status == (r0.PAIR_UNUSABLE if jepa else COMPLETE)
            assert pd.isna(row.delta) == jepa
        else:
            broken = jepa and (fault != "late" or row.label_delay_ticks == 0)
            assert row.status == (status if broken else COMPLETE)


def test_incomplete_head_blocks_the_residual_arms_only(monkeypatch, families):
    """Without a head both residual arms keep its status, and the privileged arm still runs."""
    real = access.fit_head
    monkeypatch.setattr(access, "fit_head", lambda *args, **options: replace(
        real(*args, **options), status=h1.INCOMPLETE_SOLVER, selected=None, head=None,
        train_score=None, dev_score=None))
    table = run_stub(monkeypatch, families)
    arms = table[table["record"] == r0.ARM]
    assert set(arms.loc[~arms["privileged"].astype(bool), "status"]) == {h1.INCOMPLETE_SOLVER}
    assert set(arms.loc[arms["privileged"].astype(bool), "status"]) == {COMPLETE}


def test_published_table_tracks_lineage_and_pairs_delays(published, sources):
    """Every cohort is shared, fits are reused across delays and contrasts are ARM differences."""
    table, csv = published.table, published.csv
    assert list(csv) == list(l23.COLUMNS) and len(csv) == len(table) == 54
    assert published.digest in published.printed and "peak_rss_kib" in published.printed
    assert table["record"].value_counts().to_dict() == {
        "FIT": 2, y2.HEAD: 1, l23.CUT: 9, r0.ARM: 18, r0.CONTRAST: 24}
    x, y = y2._stack(y0.sample_labeled(sources.concept, d0.HOLD, d0.TICKS, replicate=base)
                     for base in range(FIRST[d0.HOLD], FIRST[d0.HOLD] + PLAN.n[d0.HOLD]))
    hold, alt = (table[table["role"] == role] for role in (d0.HOLD, d0.ALT))
    assert set(hold["x_sha256"]) == {array_sha256(x)} and set(hold["y_sha256"]) == {array_sha256(y)}
    assert alt["x_sha256"].nunique() == 1 and (alt["x_sha256"] == alt["null_x_sha256"]).all()
    cuts = table[table["record"] == l23.CUT]
    for name, part in cuts.groupby("score_arm"):
        privileged = name == LIKELIHOOD
        assert set(part["privileged"]) == {privileged}
        assert set(part["used_head_train_labels"]) == {0 if privileged else 8192}
        assert part["score_reference_sha256"].nunique() == (0 if privileged else 1)
    arms = {(row.score_arm, row.role, row.label_delay_ticks): row
            for row in table[table["record"] == r0.ARM].itertuples()}
    losses = table[(table["record"] == r0.CONTRAST) & (table["metric"] == r0.LOSS)]
    for row in losses.itertuples():
        late, zero = (arms[row.score_arm, d0.ALT, delay] for delay in (row.label_delay_ticks, 0))
        assert row.delta == pytest.approx(late.mean_loss - zero.mean_loss)
        assert (row.hold_risk, row.reference_hold_risk) == (late.hold_risk, zero.hold_risk)
