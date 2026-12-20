import numpy as np
import pytest

import experiments.pca_ia_extension_f14 as producer
from experiments.pca_ia_extension_f14 import (
    ARMS, CAL_STRATA, NAMESPACE, REFERENCE, SOURCE, TARGETS, contract, embed, pilot, product_scorer, role_rng,
    whiten, whitened_draw,
)
from experiments.pca_ia_financial_risk import SOURCES
from experiments.pca_ia_risk_transport import fit_geometry


def _fit(seed=71):
    rng = np.random.default_rng(np.random.SeedSequence(seed))
    return rng.normal(size=(120, 4)) * np.array([3., 1.5, 1., .4])


def _global_state():
    state = np.random.get_state(legacy=False)
    return state["state"]["key"].copy(), state["state"]["pos"], state["has_gauss"], state["gauss"]


def test_seeding_is_keyed_on_namespace_role_and_replicate_without_global_state():
    before = _global_state()
    draw = whitened_draw(4, length=80, burn=50)
    cal = draw("CAL", 3)
    np.testing.assert_array_equal(cal, whitened_draw(4, length=80, burn=50)("CAL", 3))
    assert cal.shape == (3, 80, 4) and not np.allclose(cal[0], cal[1])
    others = draw("HOLD", 3), draw("ALT", 3), whitened_draw(4, namespace=NAMESPACE + 1, length=80, burn=50)("CAL", 3)
    assert all(not np.allclose(cal, other) for other in others)
    keyed = np.random.default_rng(np.random.SeedSequence(2026122018, spawn_key=(1, 2))).standard_normal(5)
    np.testing.assert_array_equal(role_rng("HOLD", 2).standard_normal(5), keyed)
    with pytest.raises(ValueError):
        draw("TEST", 1)
    after = _global_state()
    np.testing.assert_array_equal(after[0], before[0])
    assert after[1:] == before[1:]


def test_embedding_is_recovered_exactly_by_the_fit_whitening():
    _, basis, variance = fit_geometry(_fit())
    z = whitened_draw(4, length=80, burn=50)("ALT", 4)
    physical = embed(z, basis, variance)
    np.testing.assert_allclose(whiten(physical, basis, variance), z, rtol=0, atol=1e-12)
    np.testing.assert_allclose(producer.tail_pair(physical, basis, variance), z[..., -2:], rtol=0, atol=1e-12)
    literal = (z @ basis.T) * np.sqrt(variance)
    assert not np.allclose(whiten(literal, basis, variance), z)


def test_declared_generator_has_unit_variance_and_heavier_than_gaussian_tails():
    assert producer.ALPHA_GARCH + producer.BETA_GARCH < 1 and producer.NU_DECLARED > 2
    z = whitened_draw(4, burn=200)("CAL", 48)
    assert z.shape == (48, producer.LENGTH, 4) and abs(z.mean()) < .1 and .5 < z.var() < 2.
    last = z[..., -1].ravel() - z[..., -1].mean()
    assert np.mean(last ** 4) / np.mean(last ** 2) ** 2 > 3.5


def test_clock_denominators_and_contract_are_fixed():
    fit = _fit()
    center, basis, variance = fit_geometry(fit)
    paths = embed(whitened_draw(4, burn=50)("HOLD", 3), basis, variance)
    scored = product_scorer(fit - center, basis, variance)(paths)
    assert list(scored) == list(ARMS) and set(ARMS) == set(producer.F9_ARMS)
    for arm in ARMS:
        assert scored[arm].shape == (3, producer.LENGTH) and np.isneginf(scored[arm][:, :64]).all()
        assert np.isfinite(scored[arm][:, 64:]).all()
    rows, cuts = pilot(fit, (32, 6, 3), burn=50)
    assert list(cuts.arm) == list(ARMS) and np.isfinite(cuts.threshold).all()
    assert cuts.binding_stratum.isin(CAL_STRATA).all()
    for (role, _), group in rows.groupby(["role", "reading"], sort=False):
        assert list(group.arm) == list(ARMS) and group.n_base.nunique() == 1
        assert group.n_base.iloc[0] == group.n_paths.iloc[0] == {"CAL": 32, "HOLD": 6, "ALT": 3}[role]
    assert set(rows[rows.role.eq("HOLD")].reading) == set(CAL_STRATA)
    alt = rows[rows.role.eq("ALT")]
    assert set(alt.reading) == set(TARGETS) and alt[alt.arm.eq(REFERENCE)].loss_diff_vs_angular.eq(0).all()
    row = contract()
    assert (row["source"], row["alpha_garch"], row["beta_garch"], row["nu_declared"], row["namespace"]) == (
        SOURCE, .12, .86, 4., 2026122018)
    assert SOURCE == "DECLARED_GARCH_T4_STRONG" and SOURCE not in SOURCES
    assert (row["source_kind"], row["generator_reuse"]) == ("DECLARED_NOT_PUBLISHED", "AS_PUBLISHED_UNMODIFIED")
    assert (row["first_scored_day"], row["onset"], row["loss_cap_days"], row["n_alt"]) == (65, 126, 125, 96)
