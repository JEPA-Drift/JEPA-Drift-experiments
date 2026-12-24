"""IA-P1: equal-J signed targets from day 126 only, previsible transforms, the pair bank and one reduced run."""
import numpy as np
import pandas as pd
import pytest

from experiments import audit_shape_transport as ia1
from experiments import robust_sensors_p1 as p1

PRE = p1.ONSET - 1


@pytest.fixture(scope="module")
def world():
    """(latent, fitted) of a small width-8 Gaussian world."""
    patch = pytest.MonkeyPatch()
    patch.setattr(p1, "FIT_DAYS", 1024)
    fitted = p1.fit_world(7, "GAUSSIAN", 8)
    patch.undo()
    return np.stack([p1.draw(7, "GAUSSIAN", 8, "ALT", base, p1.LENGTH) for base in range(3)]), fitted


@pytest.mark.parametrize("width", p1.WIDTHS)
def test_targets_share_j_and_keep_marginal_variances(width):
    zero, units = np.zeros((1, p1.LENGTH, width)), p1.units(width)
    for shape, side in ((shape, side) for shape in p1.SHAPES for side in ia1.SIDES):
        mean = p1.transform(zero, "LOCATION", shape, side)[0]
        assert not mean[:PRE].any() and (mean[PRE:] * side >= 0).all()
        np.testing.assert_allclose((mean[PRE:] ** 2).sum(axis=1) / 2, p1.J)
        root = p1.correlation_root(width, 1 if shape == "SPARSE" else width // 2, side)
        corr = root @ root
        assert np.linalg.eigvalsh(root).min() > 0 and corr[0, 1] * side > 0
        np.testing.assert_allclose(np.diag(corr), 1)
        np.testing.assert_allclose(-np.linalg.slogdet(corr)[1] / 2, p1.J)
        np.testing.assert_allclose(np.diag(units.T @ corr @ units), np.diag(units.T @ units))


def test_changes_start_at_onset_on_matched_draws(world):
    latent, fitted = world
    null = p1.deliver(latent, "CLEAN")
    scaled = p1.deliver(latent, "SCALE_X2")
    np.testing.assert_array_equal(scaled[:, :PRE], null[:, :PRE])
    np.testing.assert_array_equal(scaled[:, PRE:, :-1], null[:, PRE:, :-1])
    np.testing.assert_array_equal(scaled[:, PRE:, -1], 2 * null[:, PRE:, -1])
    before = p1.statistics(null, fitted)
    for target in p1.TARGETS:
        rows = p1.deliver(latent, "SCALE_X2", target)
        np.testing.assert_allclose(rows[:, :PRE], null[:, :PRE])
        assert not np.allclose(rows[:, PRE:], scaled[:, PRE:])
        for arm, w in p1.statistics(rows, fitted).items():
            np.testing.assert_allclose(w[:, :PRE], before[arm][:, :PRE])


def test_previsible_transform_ignores_today_and_the_future():
    rows = np.random.default_rng(3).standard_normal((2, 90, 2))
    changed = rows.copy()
    changed[:, 40:] *= 50
    states = p1.ewma_states(rows)
    np.testing.assert_allclose(states, ia1.ewma_states(rows))
    np.testing.assert_array_equal(p1.ewma_states(changed)[:, :41], states[:, :41])
    assert (p1.ewma_states(changed)[:, 41] != states[:, 41]).all()
    np.testing.assert_allclose(p1.previsible(changed, .01)[:, 40], 50 * p1.previsible(rows, .01)[:, 40])


def test_pair_bank_is_the_largest_trailing_mean_product(world):
    latent, fitted = world
    rows = p1.deliver(latent, "CLEAN")
    matrix, floor, mean, sd = fitted.dependence[p1.DEP_ZCA]
    scores = p1.previsible((rows - fitted.center) / fitted.scale @ matrix, floor)
    w = p1.statistics(rows, fitted)[p1.DEP_ZCA]
    for day in (p1.SCAN_START, 200, p1.LENGTH):
        window = p1.pair_products(scores[:, day - p1.BANK_WINDOW:day])
        expected = np.abs(((window - mean) / sd).sum(axis=1)).max(axis=1) / np.sqrt(p1.BANK_WINDOW)
        np.testing.assert_allclose(w[:, day - 1], expected)
    assert np.isnan(w[:, :p1.INIT_DAYS]).all()


def test_reduced_run_writes_complete_tables(tmp_path, monkeypatch):
    monkeypatch.setattr(p1, "FIT_DAYS", 1024)
    out = tmp_path / "run"
    assert p1.main(["--output", str(out), "--namespace", "7", "--width", "8", "--n-cal", "39", "--n-hold", "4",
                    "--n-alt", "2"]) == 0
    risk, power, paired = (pd.read_csv(out / f"{table}.csv", float_precision="round_trip") for table in ("RISK", "POWER", "PAIRED"))
    assert (len(risk), len(power), len(paired)) == (24, 96, 48)
    assert risk["attainable"].all()
    assert (risk["threshold"] == risk[["cutoff_clean", "cutoff_scale_x2"]].max(axis=1)).all()
    counts = power[["count_useful", "count_pre_onset", "count_late", "count_none"]].sum(axis=1)
    assert (counts == 2 * power["n_base"]).all()
    assert (power["on_target"] == (power["objective"] == power["family"])).all()


def test_bounded_location_is_clipped_causal_and_location_only(tmp_path, monkeypatch):
    monkeypatch.setattr(p1, "FIT_DAYS", 1024)
    fitted = p1.fit_world(7, "GAUSSIAN", 8, bounded=True)
    rows = p1.deliver(np.stack([p1.draw(7, "GAUSSIAN", 8, "ALT", base, p1.LENGTH) for base in range(2)]), "CLEAN")
    changed = rows.copy()
    changed[:, PRE:] *= 1e6
    center, sd = fitted.location[p1.LOC_CLIP][2:]
    scores = p1.location_scores((changed - fitted.center) / fitted.scale, fitted)[p1.LOC_CLIP]
    assert (np.abs(scores * sd + center) <= p1.CLIP + 1e-9).all()
    before, after = (p1.statistics(x, fitted)[p1.LOC_CLIP] for x in (rows, changed))
    assert np.isfinite(after[:, p1.INIT_DAYS:]).all()
    np.testing.assert_allclose(after[:, :PRE], before[:, :PRE])
    out = tmp_path / "run"
    assert p1.main(["--output", str(out), "--namespace", "7", "--width", "8", "--n-cal", "39", "--n-hold", "4",
                    "--n-alt", "2", "--bounded-location"]) == 0
    risk, power, paired = (pd.read_csv(out / f"{table}.csv", float_precision="round_trip")
                           for table in ("RISK", "POWER", "PAIRED"))
    assert (len(risk), len(power), len(paired)) == (18, 36, 48)
    assert set(risk["method"]) == set(power["method"]) == set(p1.BOUNDED_ARMS)
    assert set(power["family"]) == {"LOCATION"}
    assert set(zip(paired["method"], paired["minus"])) == {(p1.LOC_EWMA, p1.LOC_FIXED), (p1.LOC_CLIP, p1.LOC_EWMA)}
