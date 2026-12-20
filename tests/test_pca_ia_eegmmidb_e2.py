import numpy as np
import pytest

from experiments.pca_ia_continuous import ScoredStream
from experiments.pca_ia_eegmmidb import CHANNELS, band_log_energy, common_support
from experiments.pca_ia_eegmmidb_e2 import (
    COMPARATOR_BANDS, CONDITION_BOUND, MONTAGE, SHRINKAGE, VARIANCE_FLOOR, arm_features, central_energy,
    covariance_windows, fit_reference, log_map, montage_indices, score_arms, shrunk_covariance,
)
from experiments.pca_ia_real_next import fit_pca

SLOTS = (40, 8, 3, 61, 17, 25, 50, 33, 12)


def _channels():
    channels = [f"X{i:02d}." for i in range(CHANNELS)]
    for slot, label in zip(SLOTS, MONTAGE):
        channels[slot] = label
    return channels


def test_montage_needs_exact_unique_labels():
    channels = _channels()
    assert montage_indices(channels) == list(SLOTS)
    stripped = [c.rstrip(".") if c in MONTAGE else c for c in channels]
    collided = channels[:-1] + ["c3"]
    missing = ["X99." if c == "Cz.." else c for c in channels]
    for bad in (stripped, collided, missing):
        with pytest.raises(ValueError):
            montage_indices(bad)


def test_features_and_scores_ignore_future_samples_and_container_and_share_one_warm_up():
    channels = _channels()
    montage = montage_indices(channels)
    rng = np.random.default_rng(np.random.SeedSequence(91))
    x = rng.normal(scale=1e-5, size=(4800, CHANNELS))
    x[:, montage[0]] += 2e-5 * np.sin(2 * np.pi * 11 * np.arange(4800) / 160)
    fit_x = rng.normal(scale=1e-5, size=(9600, CHANNELS))
    reference = fit_reference([covariance_windows(fit_x, montage)[1]])

    def arms(values, labels):
        indices = montage_indices(labels)
        times, cov, _ = covariance_windows(values, indices)
        return arm_features(times, cov, reference, central_energy(values, indices))

    times, cov, floored = covariance_windows(x, montage)
    np.testing.assert_array_equal(times, np.arange(479, 4800, 80) / 160)
    assert not floored.any()
    cut = 2600
    n = int((times < cut / 160).sum())
    changed = x.copy()
    changed[cut:] *= 50
    order = np.random.default_rng(np.random.SeedSequence(92)).permutation(CHANNELS)
    container = x[:, order]
    container[:, ~np.isin(order, montage)] = 1.0
    base = arms(x, channels)
    variants = dict(prefix=arms(x[:cut], channels), future=arms(changed, channels),
                    container=arms(container, [channels[i] for i in order]))
    for name, feats in variants.items():
        rows = len(times) if name == "container" else n
        for key, (t, v) in base.items():
            assert len(feats[key][0]) == (n if name == "prefix" else len(times))
            np.testing.assert_array_equal(feats[key][0][:rows], t[:rows])
            np.testing.assert_allclose(feats[key][1][:rows], v[:rows], rtol=1e-12, atol=1e-12)

    frames = {k: fit_pca(v) for k, (_, v) in arms(fit_x, channels).items()}
    scored = common_support(dict(score_arms(base, frames)))
    prefix = common_support(dict(score_arms(variants["prefix"], frames)))
    assert sorted((k[0], k[2], k[5]) for k in scored) == sorted([
        ("LOG_DIAG", "HEAD", 4), ("LOG_DIAG", "FULL", 9), ("SHAPE", "HEAD", 4), ("SHAPE", "FULL", 45),
        ("LOG_TRACE", "FULL", 1), ("CENTRAL_ENERGY", "HEAD", 4), ("CENTRAL_ENERGY", "FULL", 9)])
    for key, s in scored.items():
        np.testing.assert_array_equal(s.supported, np.arange(len(times)) >= 3)
        assert s.times[s.supported][0] == 719 / 160
        np.testing.assert_allclose(prefix[key].score, s.score[:n], rtol=1e-10, atol=1e-10)

    untrimmed = band_log_energy(x[:, montage], 0.5, "RAW", bands=COMPARATOR_BANDS)
    np.testing.assert_array_equal(central_energy(x, montage)[1], untrimmed[1][4:])
    with pytest.raises(ValueError):
        arm_features(times, cov, reference, untrimmed)
    key, s = list(scored.items())[-1]
    late = ScoredStream(s.times, s.score, np.arange(len(s.times)) >= 5, s.run, s.offset)
    with pytest.raises(ValueError):
        common_support({**scored, key: late})


def test_shrinkage_floor_rescaling_near_singular_input_and_reference_log_map():
    rng = np.random.default_rng(np.random.SeedSequence(93))
    n = len(MONTAGE)
    windows = rng.normal(scale=1e-5, size=(6, n, 160))
    windows[1, 1] = windows[1, 0]
    windows[2, 2] = 1e-9 * windows[2, 3]
    windows[3] = windows[3, :1] + 1e-12 * windows[3]
    windows[4] = 0.0
    cov, floored = shrunk_covariance(windows)
    np.testing.assert_array_equal(floored, [False, False, False, False, True, False])
    np.testing.assert_allclose(cov[4], SHRINKAGE * VARIANCE_FLOOR * np.eye(n), rtol=1e-15, atol=0)
    scale = np.trace(cov, axis1=1, axis2=2) / n
    eig = np.linalg.eigvalsh(cov)
    assert CONDITION_BOUND == pytest.approx(82)
    assert (eig[:, 0] >= SHRINKAGE * scale * (1 - 1e-9)).all()
    assert (eig[:, -1] / eig[:, 0] <= CONDITION_BOUND * (1 + 1e-9)).all()
    assert eig[3, -1] / eig[3, 0] == pytest.approx(CONDITION_BOUND, rel=1e-6)

    live = ~floored
    times = np.arange(6) / 2
    reference = fit_reference([cov[live]])
    base = arm_features(times, cov, reference, (times, np.zeros((6, n))))
    assert all(np.isfinite(v).all() for _, v in base.values())
    for factor in (2.0 ** 12, 37.5, 1e-3):
        scaled, scaled_floor = shrunk_covariance(factor * windows[live])
        assert not scaled_floor.any()
        np.testing.assert_allclose(scaled / factor ** 2, cov[live], rtol=1e-12, atol=1e-24)
        feats = arm_features(times[live], scaled, reference, (times[live], np.zeros((live.sum(), n))))
        np.testing.assert_allclose(feats["SHAPE", "RAW", 0.5][1], base["SHAPE", "RAW", 0.5][1][live], atol=1e-10)
        for family in ("LOG_DIAG", "LOG_TRACE"):
            shift = feats[family, "RAW", 0.5][1] - base[family, "RAW", 0.5][1][live]
            np.testing.assert_allclose(shift, 2 * np.log(factor), atol=1e-10)

    sym = rng.normal(size=(n, n))
    sym = (sym + sym.T) / 4
    values, vectors = np.linalg.eigh(sym)
    ref_values, ref_vectors = np.linalg.eigh(reference)
    root = (ref_vectors * np.sqrt(ref_values)) @ ref_vectors.T
    mapped = log_map((root @ ((vectors * np.exp(values)) @ vectors.T) @ root)[None], reference)[0]
    i, j = np.triu_indices(n)
    np.testing.assert_allclose(mapped, sym[i, j] * np.where(i == j, 1.0, np.sqrt(2)), atol=1e-10)
    assert np.linalg.norm(mapped) == pytest.approx(np.linalg.norm(sym))
    np.testing.assert_allclose(log_map(reference[None], reference), 0, atol=1e-12)
    np.testing.assert_allclose(np.trace(reference), n)
