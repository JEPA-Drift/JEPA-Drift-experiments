"""Focused B04 checks on the smoke plan; run `python -m pytest` from the root."""
from itertools import groupby

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_access as access
from experiments import dec26_l4_l12 as l12
from experiments import dec27_l4_b04 as b04
from experiments import masked_night_conditional_data as y0
from experiments import masked_night_conditional_screen as y2
from experiments import masked_night_data as d0
from experiments import masked_night_monitor_run as r0
from experiments.masked_night_conditional_run import oracle_increments
from experiments.masked_night_monitor import Threshold, first_alarms

PLAN, LABELED = b04.SMOKE, (d0.HEAD_TRAIN, d0.HEAD_DEV, d0.NORM, d0.CAL, d0.HOLD)


@pytest.fixture(scope="module")
def sources():
    """Concept and shared raw head of the smoke plan."""
    return b04.make_sources(PLAN)[0]


@pytest.fixture(scope="module")
def sealed(sources):
    """NORM references and CAL cutoffs of the smoke plan."""
    return b04.seal(sources, PLAN, {})


@pytest.fixture(scope="module")
def law(sources):
    """Labels, p0, p1 and h of null rows from the generator."""
    x, y = y0.sample_labeled(sources.concept, d0.NORM, 512, replicate=PLAN.first[d0.NORM])
    h = y0._features(x, sources.concept.center, sources.concept.scale)[1]
    return y, *y0.oracle_probabilities(sources.concept, x), h


def test_plans_are_fixed_and_disjoint():
    """World, sizes, counters, clock and grids are the declared ones."""
    rows = {d0.HEAD_TRAIN: 8192, d0.HEAD_DEV: 2048}
    assert b04.FINAL.world_id == b04.SMOKE.world_id == 101 and access.KL_TARGET == 0.02
    assert b04.FINAL.n == {**rows, d0.NORM: 4096, d0.CAL: 512, d0.HOLD: 1024, d0.ALT: 128}
    assert b04.SMOKE.n == {**rows, d0.NORM: 512, d0.CAL: 64, d0.HOLD: 32, d0.ALT: 16}
    assert list(b04.FINAL.first.values()) == [
        3350000, 3350000, 3351000, 3360000, 3370000, 3380000]
    assert list(b04.SMOKE.first.values()) == [
        3390000, 3390000, 3391000, 3392000, 3393000, 3394000]
    assert tuple(l12.HORIZON.values()) == (375, 65, 125, 126, 250, 125)
    assert b04.ALPHAS == (0.05, 0.025) and b04.THETAS == (-1.0, -0.5, 0.5, 1.0)
    assert len(b04.ARMS) == 8 and len(set(b04.COLUMNS)) == len(b04.COLUMNS)


def test_tilt_matches_the_direct_likelihood_and_stays_finite(sources, law):
    """The lam h shift is the generator log LR, and extreme shifts keep their exact limits."""
    y, p0, p1, h = law
    found = b04.tilt_increments(y, p0, sources.concept.lam * h)
    np.testing.assert_allclose(found, oracle_increments(y, p0, p1), rtol=0.0, atol=1e-12)
    labels, p = np.array([1, 0, 1, 0]), np.full(4, 0.3)
    extreme = b04.tilt_increments(labels, p, np.array([800.0, 800.0, -800.0, -800.0]))
    np.testing.assert_allclose(extreme, [
        -np.log(0.3), -800.0 - np.log(0.3), -800.0 - np.log(0.7), -np.log(0.7)], rtol=1e-12)


@pytest.mark.parametrize("labels, p0, shift", (
    ([2], [0.5], [1.0]), ([1], [0.0], [1.0]), ([1], [1.0], [1.0]), ([1], [np.nan], [1.0]),
    ([1], [0.5], [np.inf]), ([1], [0.5], [1.0, 1.0]), ([1, 0], [0.5], [1.0, 1.0])))
def test_invalid_tilt_inputs_raise(labels, p0, shift):
    """Labels outside {0, 1}, boundary or NaN p0, infinite shifts and shapes are refused."""
    with pytest.raises(ValueError):
        b04.tilt_increments(np.array(labels), np.array(p0), np.array(shift))


def test_every_tilt_has_unit_null_mean_given_x(sources, law):
    """p0 exp(l(1)) + (1 - p0) exp(l(0)) is 1 for the lam shift and every theta of the bank."""
    _, p0, _, h = law
    ones = np.ones(len(p0), dtype=np.int64)
    for strength in (sources.concept.lam, *b04.THETAS):
        up, down = (b04.tilt_increments(label * ones, p0, strength * h) for label in (1, 0))
        np.testing.assert_allclose(p0 * np.exp(up) + (1.0 - p0) * np.exp(down), 1.0, rtol=1e-12)


def test_accumulation_starts_at_tick_65_and_only_page_resets():
    """Both match direct recursions, ignore earlier increments and cannot see later ones."""
    increments = np.random.default_rng(3).normal(-0.05, 1.0, (3, d0.TICKS))
    total, floor = np.zeros(3), np.zeros(3)
    fixed, page = b04.fixed_scores(increments), b04.page_scores(increments)
    for tick in range(64, d0.TICKS):
        total, floor = total + increments[:, tick], np.maximum(0.0, floor + increments[:, tick])
        np.testing.assert_allclose(fixed[:, tick], total, atol=1e-10)
        np.testing.assert_allclose(page[:, tick], floor, atol=1e-10)
    assert (fixed[:, 64:] < 0.0).any() and (page[:, 64:] == 0.0).any()
    changed = increments.copy()
    changed[:, :64] += 5.0
    changed[:, 200:] -= 3.0
    for accumulate, scores in ((b04.fixed_scores, fixed), (b04.page_scores, page)):
        assert np.isneginf(scores[:, :64]).all()
        assert np.array_equal(accumulate(changed)[:, :200], scores[:, :200])
        with pytest.raises(ValueError, match="375 ticks"):
            accumulate(increments[:, :100])


def test_bank_is_one_joint_maximum_with_one_cutoff(sources, sealed):
    """The bank equals the largest of its four Page paths and is ranked as one statistic."""
    maxima = []
    for (x, y), _ in access.batches(sources.concept, PLAN, d0.CAL):
        observed = access.observe(sources, x)
        p0 = observed.p0[access.TRUE].values
        pages = np.stack([b04.page_scores(b04.tilt_increments(y, p0, theta * observed.h))
                          for theta in (-1.0, -0.5, 0.5, 1.0)])
        bank = b04.bank_scores(y, p0, observed.h)
        assert np.array_equal(bank, pages.max(axis=0))
        assert len(set(pages[:, :, 64:].argmax(axis=0).ravel())) == 4
        maxima.append(bank.max(axis=1))
    maxima = np.concatenate(maxima)
    for alpha in b04.ALPHAS:
        cell = f"TRUE_P0_{b04.BANK}", alpha
        boundary = sealed.cuts[cell]["boundary"]
        above = int((maxima > boundary).sum())
        assert boundary in maxima and (above + 1) / 65 <= alpha
        assert sealed.cuts[cell]["cutoff_rank"] == 64 - above
        assert sealed.monitors[cell].threshold.boundary == boundary


def test_twins_share_every_prefix_and_no_score_reads_p1(monkeypatch, sources, sealed):
    """Labels and all eight scores agree before tick 126, without access to the changed law."""
    (rows, twin), = access.batches(sources.concept, PLAN, d0.ALT)
    assert rows[0].tobytes() == twin[0].tobytes()
    assert np.array_equal(rows[1][:, :125], twin[1][:, :125]) and (rows[1] != twin[1]).any()
    real = y0.oracle_probabilities
    monkeypatch.setattr(y0, "oracle_probabilities", lambda *args: (real(*args)[0], None))
    observed, lam = access.observe(sources, rows[0]), sources.concept.lam
    for name, arm in b04.ARMS.items():
        alt, null = (b04.score(arm, sealed.kernels[name], lam, observed, part[1])[0]
                     for part in (rows, twin))
        assert np.array_equal(alt[:, :125], null[:, :125]) and (alt != null).any()
        assert np.isneginf(alt[:, :64]).all() and np.isfinite(alt[:, 64:]).all()


@pytest.mark.parametrize("part, failures", (("x", (1, 0, 0)), ("y", (0, 1, 1))))
def test_failed_twin_withholds_alt_inference(monkeypatch, part, failures):
    """One moved X bit or early label blanks ALT rows and contrasts, and HOLD risks stay."""
    real, base = y0.sample_pair, PLAN.first[d0.ALT] + 1

    def tampered(concept, *, replicate):
        """Twins with one defect in one base."""
        null, alt = real(concept, replicate=replicate)
        if replicate == base and part == "x":
            null[0][200, 5] = np.nextafter(null[0][200, 5], np.inf)
        elif replicate == base:
            alt[1][100] ^= 1
        return null, alt

    monkeypatch.setattr(y0, "sample_pair", tampered)
    table, _ = b04.run(PLAN)
    assert set(table["gate"]) == {y2.WITHHELD} and set(table["gate_failed_bases"]) == {str(base)}
    assert tuple(table.iloc[0][list(access.GATE[1:4])]) == failures
    alt, hold = (table[table["role"] == role] for role in (d0.ALT, d0.HOLD))
    assert set(alt["status"]) == {y2.WITHHELD} and set(hold["status"]) == {r0.COMPLETE}
    assert alt[["n_alarm", "n_useful", "mean_loss", "mean_delay", "delta"]].isna().all().all()
    assert alt["hold_risk"].notna().all()


def test_first_hits_are_strict_and_one_based():
    """A unit jump alarms at its own tick, a tie does not, and only ticks 126 to 250 count."""
    def threshold(boundary):
        """One CLEAN cutoff over the full horizon."""
        return Threshold(boundary, 0.05, 0.05, (d0.CLEAN,), {d0.CLEAN: boundary}, 64, d0.TICKS)

    jumps = np.array([63, 64, 124, 125, 249, 250])
    increments = np.zeros((6, d0.TICKS))
    increments[np.arange(6), jumps] = 1.0
    for accumulate in (b04.fixed_scores, b04.page_scores):
        hits = first_alarms(accumulate(increments), threshold(0.5))
        assert hits.tolist() == [-1, 65, 125, 126, 250, 251]
        assert (first_alarms(accumulate(increments), threshold(1.0)) == -1).all()
    row = r0._outcome_fields(d0.ALT, hits)
    counts = [row[f"n_{name}"] for name in ("prealarm", "useful", "late", "no_alarm")]
    assert counts == [2, 2, 1, 1]
    assert row["mean_loss"] == pytest.approx(626 / 6) and row["mean_delay"] == 63.0


def test_smoke_cli_end_to_end_without_a_checkpoint(monkeypatch, tmp_path):
    """Roles keep their order and counters, and every count, loss and risk is published once."""
    events, output = [], tmp_path / "b04.csv"
    for name in ("sample_labeled", "sample_pair"):
        def logged(concept, *args, real=getattr(y0, name), **options):
            """The real sampler after its (role, replicate) log entry."""
            events.append((args[0] if args else d0.ALT, options["replicate"]))
            return real(concept, *args, **options)

        monkeypatch.setattr(y0, name, logged)
    monkeypatch.setattr(l12, "freeze_families", lambda *args: pytest.fail("read a checkpoint"))
    assert b04.main(["--smoke", "--output", str(output)]) == 0
    before = output.read_bytes()
    with pytest.raises(FileExistsError):
        b04.main(["--smoke", "--output", str(output)])
    assert output.read_bytes() == before
    assert [role for role, _ in groupby(role for role, _ in events)] == [*LABELED, d0.ALT]
    for role in (*LABELED, d0.ALT):
        count = PLAN.n[role] if role in (d0.CAL, d0.HOLD, d0.ALT) else 1
        used = [replicate for name, replicate in events if name == role]
        assert used == list(range(PLAN.first[role], PLAN.first[role] + count))
    table = pd.read_csv(output, float_precision="round_trip")
    assert table["record"].value_counts().to_dict() == {
        r0.ARM: 32, access.CUT: 16, r0.CONTRAST: 12, y2.HEAD: 1}
    assert set(table["gate"]) == {y2.GATE_VALID} and set(table["status"]) == {r0.COMPLETE}
    arms = table[(table["record"] == r0.ARM) & (table["role"] == d0.ALT)]
    arms = arms.set_index(["score_arm", "alpha"])
    parts = arms[["n_prealarm", "n_useful", "n_late", "n_no_alarm"]]
    assert (parts.sum(axis=1) == 16).all() and arms["hold_risk"].between(0.0, 1.0).all()
    assert arms["privileged"].all() and set(arms["direction_access"]) == {access.TRUE_DIRECTION}
    for _, pair in table[table["record"] == r0.CONTRAST].iterrows():
        left, right = (arms.loc[(pair[name], pair["alpha"])]
                       for name in ("score_arm", "reference_score_arm"))
        assert left["p0_access"] == right["p0_access"]
        assert pair["delta"] == pytest.approx(left["mean_loss"] - right["mean_loss"])
        assert (pair["hold_risk"], pair["reference_hold_risk"]) == (
            left["hold_risk"], right["hold_risk"])
