import hashlib
import json

import numpy as np
import pytest

from experiments import jepa_gaussian_data as historical
from experiments import jr_gaussian_data as jr
from jepadrift.jepa import gaussian_adapter as adapter


ROOT = 2026121001
FIT = 900
FAMILIES = {
    "F0_ISOTROPIC_RESIDUAL": tuple(range(2, 22)),
    "F1_TAIL_RESIDUAL": (18, 19, 20, 21),
    "F2_STRUCTURED_RESIDUAL": (3, 9, 17, 21),
    "F_HEAD_RESIDUAL": (2, 3, 4, 5),
}
SIGMA = np.array([[2, .5, .5, .3], [.5, 1.8, .4, .2], [.5, .4, 1.8, .7], [.3, .2, .7, 1.4]])
LOADING = np.array([1., -2., 3., 4.]) / np.sqrt(30)
LAMBDA = .001


def key(role, purpose, *, ordinal=0, family="NONE", network=0):
    return ["jepa-gaussian-repair/1", ROOT, "QUAL", role, FIT, network, family, ordinal, purpose]


def oracle_words(address):
    digest = hashlib.sha256(json.dumps(address, ensure_ascii=True, separators=(",", ":")).encode("ascii")).digest()
    return [0x4A523031, ROOT, *[int.from_bytes(digest[i:i + 4], "little") for i in range(0, 32, 4)]]


def oracle_maps(cov, loading, visible):
    left = np.flatnonzero(visible)
    right = np.flatnonzero(~visible)
    factor = np.zeros(len(loading))
    factor[left] = loading[left] / (sum(loading[i] ** 2 for i in left) + LAMBDA)
    lift = np.array([[int(i == j) - loading[i] * factor[j] for j in range(len(loading))]
                     for i in range(len(loading))])
    transformed = lift @ cov @ lift.T
    return lift[left], lift[right], transformed[np.ix_(left, left)], transformed[np.ix_(right, left)]


def test_jr_seed_role_pairing():
    requests = [key("QUAL_TRAIN", "rows"), key("QUAL_VALID", "rows"), key("QUAL_TRAIN", "mask_bank"),
                key("QUAL_SCAN_SHIFT", "rows", family="F2_STRUCTURED_RESIDUAL", ordinal=1),
                key("QUAL_SCAN_SHIFT", "shift", family="F2_STRUCTURED_RESIDUAL", ordinal=1)]
    expected = [oracle_words(address) for address in requests]
    assert [jr.seed_words(address) for address in requests] == expected, "canonical QUAL seed derivation"
    assert [jr.seed_words(address) for address in reversed(requests)] == expected[::-1]
    assert len({tuple(words) for words in expected}) == len(requests)
    invalid = key("QUAL_TRAIN", "rows", ordinal=True)
    with pytest.raises(ValueError):
        jr.seed_words(invalid)


def test_jr_refuses_invalid_fixture_grant_before_population(monkeypatch):
    def forbidden(*_args):
        pytest.fail("an invalid grant reached the population loader")

    monkeypatch.setattr(historical, "population", forbidden)
    with pytest.raises(jr.RoleRefused):
        jr.draw(jr.QualGrant("QUAL", ROOT, "UNREGISTERED", 4), FIT, None, 0)
    with pytest.raises(jr.RoleRefused):
        jr.draw("QUAL_TRAIN", FIT, None, 0)
    with pytest.raises(ValueError):
        jr.draw(jr.QualGrant("QUAL", ROOT, "QUAL_SCAN_NULL", 4), FIT, None, 24)


@pytest.mark.parametrize("family", list(FAMILIES))
def test_jr_frame_mask_and_shift(family):
    grant = jr.QualGrant("QUAL", ROOT, "QUAL_SCAN_SHIFT", 4, 2)
    rows, delta = jr.draw(grant, FIT, family, 1)
    frame, spectrum = historical.population(32)
    whitened = (frame.T @ delta) / np.sqrt(spectrum)
    np.testing.assert_allclose(whitened @ whitened / 2, .25, rtol=1e-10, atol=1e-12)
    np.testing.assert_array_equal(np.flatnonzero(np.abs(whitened) > 1e-12) + 1, FAMILIES[family])
    if family != "F0_ISOTROPIC_RESIDUAL":
        np.testing.assert_allclose(np.abs(whitened[np.array(FAMILIES[family]) - 1]), np.sqrt(.5 / 4))
    rng = np.random.default_rng(np.random.SeedSequence(oracle_words(key(grant.role, "rows", ordinal=1, family=family))))
    background = (rng.standard_normal((4, 32)) * np.sqrt(spectrum)) @ frame.T
    np.testing.assert_array_equal(rows[0], background[0])
    np.testing.assert_allclose(rows[1:] - background[1:], np.broadcast_to(delta, (3, 32)), atol=1e-12)
    repeated = jr.draw(grant, FIT, family, 1)
    np.testing.assert_array_equal(repeated[0], rows)
    np.testing.assert_array_equal(repeated[1], delta)


def test_jr_n239_profile_fixture():
    grant = jr.QualGrant("QUAL", ROOT, "QUAL_PROFILE", 3, profile_part="path")
    rows, delta = jr.draw(grant, FIT, None, 0)
    frame, spectrum = historical.population(239)
    rng = np.random.default_rng(np.random.SeedSequence(oracle_words(key(grant.role, "rows"))))
    assert delta is None
    np.testing.assert_array_equal(rows, (rng.standard_normal((3, 239)) * np.sqrt(spectrum)) @ frame.T)
    with pytest.raises(ValueError):
        jr.draw(jr.QualGrant("QUAL", ROOT, "QUAL_PROFILE", 65, profile_part="extract"), FIT, None, 0)


@pytest.mark.parametrize(("n", "lo", "hi", "width"), [(32, 10, 16, 12), (239, 72, 119, 95)])
def test_jr_banked_and_historical_masks(n, lo, hi, width):
    words = oracle_words(key("QUAL_TRAIN", "mask_bank"))
    bank = jr.mask_bank(n, words)
    np.testing.assert_array_equal(bank.sum(1), np.full(8, width))
    assert bank.sum(0).min() >= 3
    assert not bank.flags.writeable
    words = oracle_words(key("QUAL_TRAIN", "mask_train", network=901))
    groups = (4, 1, 3)
    masks = jr.day_masks(n, groups, words)
    rng = np.random.default_rng(np.random.SeedSequence(words))
    np.testing.assert_array_equal(masks, np.vstack([adapter.draw_masks(n, g, rng).numpy() for g in groups]))
    assert lo <= masks.sum(1).min() <= masks.sum(1).max() <= hi


def test_jr_visible_poison_and_controls():
    x = np.arange(64, dtype=np.float64).reshape(2, 32) / 8
    scale = np.linspace(1., 2., 32)
    loading = np.full(32, 1 / np.sqrt(32))
    visible = np.arange(32) % 2 == 0
    r, factor = jr.neutralize(x, scale, loading, visible)
    u = x / scale
    expected = u[:, visible] @ loading[visible] / (loading[visible] @ loading[visible] + LAMBDA)
    np.testing.assert_allclose(factor, expected, rtol=1e-13)
    poisoned = x.copy()
    poisoned[:, ~visible] += 1e10
    poisoned_r, poisoned_factor = jr.neutralize(poisoned, scale, loading, visible)
    np.testing.assert_array_equal(poisoned_factor, factor)
    np.testing.assert_array_equal(poisoned_r[:, visible], r[:, visible])
    assert not np.array_equal(poisoned_r[:, ~visible], r[:, ~visible])
    q = np.array([[1., 1., 1., 1.], [1., -1., 1., -1.], [1., 1., -1., -1.], [1., -1., -1., 1.]]) / 2
    spectrum = np.array([4., 3., 2., 1.])
    market = jr.market_rows((q, spectrum), np.array([[2.], [-1.]]), np.zeros((2, 4)))
    np.testing.assert_allclose(market, [[2., 2., 2., 2.], [-1., -1., -1., -1.]])
    independent = jr.market_rows((q, spectrum), np.zeros((4, 1)), np.eye(4))
    np.testing.assert_allclose(independent, np.sqrt(1.5) * np.eye(4))


@pytest.mark.parametrize("visible", [[True, False, True, False], [False, False, True, False]])
def test_jr_gaussian_schur_and_rank_bound(visible):
    visible = np.array(visible)
    scale = np.array([2., .75, .5, 1.25])
    cov = SIGMA / np.outer(scale, scale)
    cross = cov[np.ix_(~visible, visible)]
    vv = cov[np.ix_(visible, visible)]
    small_gain = np.linalg.solve(vv, cross.T).T
    k = small_gain - np.outer(LOADING[~visible], LOADING[visible]) / (LOADING[visible] @ LOADING[visible] + LAMBDA)
    schur = cov[np.ix_(~visible, ~visible)] - small_gain @ cross.T
    out = jr.conditional_blocks(SIGMA, LOADING, visible, scale)
    np.testing.assert_allclose(out["K"], k, rtol=1e-12, atol=1e-13)
    np.testing.assert_allclose(out["S"], schur, rtol=1e-12, atol=1e-13)
    np.testing.assert_allclose(out["E"], k @ vv @ k.T, rtol=1e-12, atol=1e-13)
    maps = oracle_maps(cov, LOADING, visible)
    np.testing.assert_allclose(out["L_V"], maps[0])
    np.testing.assert_allclose(out["L_M"], maps[1])
    ranks = jr.rank_bound(out, np.ones((~visible).sum()), ranks=(0, 1, 2, 4))
    assert ranks[0] > ranks[4] > 0
    assert ranks[0] >= ranks[1] >= ranks[2] >= ranks[4]
    assert ranks[4] == pytest.approx(np.trace(schur) / (~visible).sum())


def test_jr_strict_and_induced_dependence():
    visible = np.array([True, False, True, False])
    strict = jr.conditional_blocks(np.eye(4), None, visible, np.ones(4))
    np.testing.assert_array_equal(strict["K"], np.zeros((2, 2)))
    np.testing.assert_array_equal(strict["S"], np.eye(2))
    neutral = jr.conditional_blocks(np.eye(4), LOADING, visible, np.ones(4))
    np.testing.assert_array_equal(neutral["S"], np.eye(2))
    assert np.linalg.matrix_rank(neutral["E"]) == 1


@pytest.mark.parametrize("visible", [[True, False, True, False], [False, False, True, False]])
def test_jr_exact_input_full_space_maps(visible):
    visible = np.array(visible)
    eta = .001
    want_v, want_m, want_cv, want_cmv = oracle_maps(SIGMA, LOADING, visible)
    maps = jr.witness_maps(SIGMA, LOADING, visible, eta)
    assert maps["L_V"].shape == (visible.sum(), 4)
    assert maps["L_M"].shape == ((~visible).sum(), 4)
    for actual, expected in zip((maps["L_V"], maps["L_M"], maps["C_V"], maps["C_MV"]),
                                (want_v, want_m, want_cv, want_cmv), strict=True):
        np.testing.assert_allclose(actual, expected, rtol=1e-12, atol=1e-15)
    np.testing.assert_array_equal(maps["L_V"][:, ~visible], 0.)
    np.testing.assert_array_equal(maps["L_M"][:, ~visible], np.eye((~visible).sum()))
    x, mu = np.array([2., -1., 1.5, 6.]), np.array([.2, 1., 2., -.5])
    penalty = eta * np.trace(want_cv) / visible.sum()
    want_y = want_m @ mu + want_cmv @ np.linalg.solve(want_cv + penalty * np.eye(visible.sum()), want_v @ (x - mu))
    pred, target, rv = jr.witness_mean(maps, mu, x)
    np.testing.assert_allclose(pred, want_y, rtol=1e-10, atol=1e-13)
    np.testing.assert_allclose(target, want_m @ x)
    np.testing.assert_allclose(rv, want_v @ x)


def test_jr_fit_witness_uses_train_covariance_and_visible_input():
    rng = np.random.default_rng(np.random.SeedSequence([ROOT, FIT, 17]))
    train = rng.standard_normal((96, 32)) + np.arange(32) / 20
    masks = np.arange(96)[:, None] % 2 == np.arange(32)[None, :] % 2
    s, b = np.linspace(1., 2., 32), np.full(32, 1 / np.sqrt(32))
    record = jr.fit_witness(train, masks, (s, b), ridge=.001, d=8)
    np.testing.assert_allclose(record["mu_u"], (train / s).mean(0))
    np.testing.assert_allclose(record["cov_u"], np.cov(train / s, rowvar=False), rtol=1e-13, atol=1e-15)
    assert record["axes"].shape == (32, 8)
    assert record["probe_status"] == ("OK",) * 32
    evaluation = train[:2].copy()
    prediction = jr.witness_predict(record, evaluation, masks[:2])
    evaluation[masks[:2]] += 1e8
    poisoned = jr.witness_predict(record, evaluation, masks[:2])
    np.testing.assert_array_equal(prediction["exact"], poisoned["exact"])
    np.testing.assert_array_equal(prediction["shared"], poisoned["shared"])
    assert not np.array_equal(prediction["target"], poisoned["target"])


def test_jr_daily_risk_weights_each_day_once():
    pred = np.array([[2., 99., 99.], [1., 2., 3.]])
    mask = np.array([[True, False, False], [True, True, True]])
    np.testing.assert_allclose(jr.daily_risk(pred, np.zeros_like(pred), mask), [4., 14. / 3])
