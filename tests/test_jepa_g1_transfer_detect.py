import numpy as np
import pytest

from experiments import jepa_g1_transfer_detect_metrics as m


@pytest.mark.parametrize("horizon", [1, 13, 250])
def test_scan_all_starts_against_scalar(horizon):
    rng = np.random.default_rng(np.random.SeedSequence([2026121411, horizon]))
    z = rng.normal(size=(2,horizon,8))
    np.testing.assert_allclose(m.scan(z,.008517193191416238),m.scalar_scan(z,.008517193191416238),
                               atol=2e-11,rtol=0.)


def test_strict_calibration_and_terminal_hit():
    maxima = np.arange(1000,dtype=float)
    boundary, threshold, r = m.rank_threshold(maxima,.05)
    assert (boundary,r)==(950.,49)
    assert threshold == np.nextafter(boundary,np.inf)
    hits = m.first_hits(np.array([[0.,boundary,threshold],[0.,0.,boundary]]),threshold)
    np.testing.assert_array_equal(hits,[3,-1])


def test_covariance_solver_equivalent_to_projection():
    rng = np.random.default_rng(np.random.SeedSequence([2026121411, 3]))
    X = rng.normal(size=(120,12))
    centered=X-X.mean(0)
    u,t=rng.normal(size=(2,8,12))
    beta,_=m.slope(centered@u.T,centered@t.T)
    np.testing.assert_allclose(beta,m.cov_slope(u,t,np.cov(X,rowvar=False)),atol=1e-11,rtol=0.)
    with pytest.raises(ValueError,match="rank"):
        m.slope(np.ones((20,8)),np.ones((20,8)))


def test_permutation_and_mask_bank():
    rng = np.random.default_rng(np.random.SeedSequence([2026121411, 4]))
    masks=m.bank(rng.permutation(239))
    np.testing.assert_array_equal(masks.sum(1),[95]*8)
    labels=m.day_groups(rng,80)
    np.testing.assert_array_equal(np.sort(labels,axis=1),np.tile(np.arange(8),(80,1)))
    assert len({tuple(row) for row in labels})>1
