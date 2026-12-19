from dataclasses import replace
from zipfile import ZipFile

import numpy as np
import pandas as pd
import torch

from experiments.pca_ia_hapt_bridge import (
    ALPHAS, BURN, DIMENSIONS, LAG, SCORES, build_representations, eligible, epoch_slices, evaluate, lag_windows,
    score_unit, to_unit,
)
from experiments.pca_ia_real_next import EPOCH, HORIZONS, fit_pca
from experiments.pca_ia_recordings import HAPT_CHANNELS, Recording

LEARNED = {"SCRATCH", "ALIGNED", "SHUFFLED", "MOMENT"}
FAMILIES = {"RAW_HEAD", "RAW_SPREAD", "RAW_TAIL", "RAW_RANDOM", "LAG_PCA", *LEARNED}


def test_clock_epochs_drop_only_the_incomplete_first_history():
    assert list(epoch_slices(120)) == [(LAG - 1, EPOCH), (EPOCH, 2 * EPOCH), (2 * EPOCH, 120)]
    assert list(epoch_slices(118))[-1] == (EPOCH, 2 * EPOCH)
    assert not list(epoch_slices(LAG - 1 + BURN))
    values = np.arange(48.0).reshape(8, 6)
    windows = lag_windows(values)
    assert windows.shape == (8 - LAG + 1, LAG, 6)
    for i, window in enumerate(windows):
        np.testing.assert_array_equal(window, values[i:i + LAG])


def test_eligibility_uses_common_support():
    supports = [(10 + np.arange(51) / 5, 20.0)]
    np.testing.assert_array_equal(eligible(np.array([5.0, 10.0, 17.0, 19.0]), supports, 2), [0, 1, 1, 0])


def _recording(rng, n=6000, gap=3000):
    t = np.arange(n) / 50
    t[gap:] += 7.0
    x = rng.normal(size=(n, 6)) + np.sin(np.arange(n) / 40)[:, None]
    return Recording("exp99", 1, "FIT", 50, HAPT_CHANNELS, t, x, np.array([[1, 0, n]]))


def test_causal_prefix_gap_and_common_support_for_every_representation():
    unit = to_unit(_recording(np.random.default_rng(np.random.SeedSequence(7))))
    (t1, v1), (t2, v2) = unit.segments
    frame = fit_pca(np.concatenate([v1, v2]))
    rng_before = torch.get_rng_state()
    reps, rows = build_representations([unit], [unit], frame, steps=3, seed=0)
    torch.testing.assert_close(torch.get_rng_state(), rng_before)
    assert set(reps) == {("RAW_FULL", 6)} | {(name, d) for name in FAMILIES for d in DIMENSIONS}
    assert {row["representation"] for row in rows} == LEARNED
    epochs, supports = score_unit(unit, reps, frame)
    assert [len(t) for t, _ in epochs] == 2 * ([EPOCH - LAG + 1] + [EPOCH] * 5)
    assert [s[0] for s, _ in supports] == [t1[LAG - 1 + BURN], t2[LAG - 1 + BURN]]
    for times, scores in epochs:
        assert set(scores) == {(*key, score) for key in reps for score in SCORES}
        for row in scores.values():
            np.testing.assert_array_equal(np.isfinite(row), np.arange(len(times)) >= BURN)
    k = 123
    altered = v1.copy()
    altered[k:] += 3.0
    changed, _ = score_unit(replace(unit, segments=((t1, altered), (t2, v2))), reps, frame)
    for (times, before), (_, after) in zip(epochs, changed):
        keep = times < t1[k]
        for key in before:
            np.testing.assert_array_equal(before[key][keep], after[key][keep])
            if times[0] > t1[-1]:
                np.testing.assert_array_equal(before[key], after[key])
    key = "RAW_FULL", 6, "TWO_WINDOW_MEAN"
    assert not np.array_equal(epochs[2][1][key], changed[2][1][key])


def test_evaluate_exports_risk_and_event_tables_on_common_support(tmp_path):
    rng = np.random.default_rng(np.random.SeedSequence(11))
    archive, n, labels = tmp_path / "hapt.zip", 15000, []
    with ZipFile(archive, "w") as zipped:
        for exp, subject in enumerate((1, 16, 21, 27, 2), start=1):
            x = rng.normal(size=(n, 6))
            if subject == 2:
                x[6300:6800] += 2.0
                labels += [f"{exp} 2 1 0 6299", f"{exp} 2 7 6300 6799", f"{exp} 2 4 6800 {n - 1}"]
            else:
                labels.append(f"{exp} {subject} 1 0 {n - 1}")
            for sensor, block in (("acc", x[:, :3]), ("gyro", x[:, 3:])):
                zipped.writestr(f"RawData/{sensor}_exp{exp:02d}_user{subject:02d}.txt",
                                "\n".join(" ".join(f"{v:.4f}" for v in row) for row in block))
        zipped.writestr("RawData/labels.txt", "\n".join(labels))
    evaluate(archive, tmp_path / "out", steps=2, seed=0)
    risk, events, training = (pd.read_csv(tmp_path / "out" / f"hapt_bridge_{name}.csv", float_precision="round_trip")
                              for name in ("risk", "events", "training"))
    assert len(risk) == (1 + len(FAMILIES) * len(DIMENSIONS)) * len(SCORES) * len(ALPHAS)
    assert len(events) == len(risk) * len(HORIZONS)
    assert (risk.cal_blocks == 28).all() and (risk.hold_blocks == 28).all()
    assert risk.hold_stream_scored_hours.nunique() == 1
    common = ["annotated", "eligible", "scored_seconds", "eval_seconds"]
    assert (events.groupby("horizon_s")[common].nunique() == 1).all().all()
    assert (events.annotated == 1).all() and (events.eligible == 1).all()
    assert set(training.representation) == LEARNED
