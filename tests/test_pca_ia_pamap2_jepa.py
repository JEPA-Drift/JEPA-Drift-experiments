import numpy as np

from experiments.pca_ia_hapt_bridge import Unit, build_representations
from experiments.pca_ia_pamap2_jepa import _streams
from experiments.pca_ia_real_next import fit_pca


def test_pamap2_bridge_keeps_matched_width_and_causal_common_support():
    rng = np.random.default_rng(np.random.SeedSequence(481))
    time = np.arange(100) / 5
    fitted, units = {}, {}
    for width in (9, 27):
        name = f"policy-{width}"
        x = rng.normal(size=(len(time), width))
        segment = [(time, x)] if width == 9 else [(time[:45], x[:45]), (time[47:], x[47:])]
        units[name] = Unit(name, width, time[-1], np.empty(0), (), segment)
        frame = fit_pca(x)
        reps, rows = build_representations([units[name]], [units[name]], frame, steps=2,
                                           dimensions=(4,), dataset="PAMAP2")
        fitted[name] = frame, reps
        assert ("RAW_FULL", width) in reps
        assert {row["target_dim"] for row in rows} == {width * 2}
        assert {row["dimension"] for row in rows} == {4}
    native, common = _streams(units, fitted)
    shared = next(iter(common.values())).times
    assert 0 < len(shared) < max(s.supported.sum() for s in native.values())
    assert not np.isin(time[45:47], shared).any()
    for key in native:
        np.testing.assert_array_equal(common[key].times, shared)
        assert np.isin(shared, native[key].times[native[key].supported]).all()
