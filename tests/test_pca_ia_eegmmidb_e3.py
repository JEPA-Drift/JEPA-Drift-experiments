import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from experiments.pca_ia_continuous import ScoredStream
from experiments.pca_ia_eegmmidb import CHANNELS, CODES, Annotations, Entry
from experiments.pca_ia_eegmmidb_e2 import MONTAGE
from experiments.pca_ia_eegmmidb_e3 import (
    CLOCK, ENERGY, LDA, RUN_FAMILY, SCALE_FLOOR, assess_clock, class_masks, clock_alarms, cue_clock,
    evaluate, features, fit_model, score_run,
)
from experiments.pca_ia_robust_next import EEGMMIDB_RUNS, EEGMMIDB_SPLITS

SLOTS = [40, 8, 3, 61, 17, 25, 50, 33, 12]
ROWS = 2400
NOTES = ((0.0, 4.2, "T0"), (4.2, 4.1, "T1"), (8.3, 4.2, "T0"), (12.5, 2.5, "T2"))
SHIFTED = ((0.0, 5.0, "T0"), (5.0, 4.0, "T2"), (9.0, 4.0, "T0"), (13.0, 2.0, "T1"))


def _channels():
    channels = [f"X{i:02d}." for i in range(CHANNELS)]
    for slot, label in zip(SLOTS, MONTAGE):
        channels[slot] = label
    return channels


def _ann(notes):
    onset, duration, code = zip(*notes)
    return Annotations(np.array(onset), np.array(duration), np.array([CODES[c] for c in code]))


def _schedule(onsets, end=None):
    """Rest-to-task cues at ``onsets`` with 4 s tasks alternating T2/T1 and an optional trailing rest."""
    notes, t = [], 0.0
    for i, onset in enumerate(onsets):
        notes += [(t, onset - t, "T0"), (onset, 4.0, ("T2", "T1")[i % 2])]
        t = onset + 4.0
    return notes + ([(t, end - t, "T0")] if end else [])


def _cache(root, other):
    """Synthetic 72-run cache with the fixed roles: FIT runs carry NOTES, all other runs ``other``."""
    channels = _channels()
    rng = np.random.default_rng(np.random.SeedSequence(304))
    accepted = []
    for role, ids in EEGMMIDB_SPLITS.items():
        for s in ids:
            for r in EEGMMIDB_RUNS:
                stem = f"S{s:03d}/S{s:03d}R{r:02d}"
                accepted.append(dict(subject=s, role=role, run=r, edf=f"{stem}.edf", samples=f"converted/{stem}.npz",
                                     events=f"converted/{stem}.events.json", rows=ROWS, sfreq=160,
                                     sha256=f"{s:032x}{r:032x}"))
                values = np.zeros((ROWS, CHANNELS), dtype=np.float32)
                values[:, SLOTS] = rng.normal(scale=1e-5, size=(ROWS, len(SLOTS)))
                path = root / "converted" / stem
                path.parent.mkdir(parents=True, exist_ok=True)
                np.savez_compressed(f"{path}.npz", samples=values, channels=np.array(channels), sfreq=np.float64(160))
                chosen = NOTES if role == "FIT" else other
                meta = dict(time_reference="seconds from first sample",
                            annotations=[dict(onset_s=o, duration_s=d, description=c) for o, d, c in chosen])
                Path(f"{path}.events.json").write_text(json.dumps(meta))
    (root / "READY.json").write_text(json.dumps(dict(manifest="manifest.json", records=72)))
    manifest = dict(status="READY", expected=72, accepted=accepted, failures=[], channels=channels)
    (root / "manifest.json").write_text(json.dumps(manifest))


def test_scores_are_causal_prefixes_on_one_matched_mask_with_no_label_input():
    rng = np.random.default_rng(np.random.SeedSequence(301))
    fit = rng.normal(scale=1e-5, size=(ROWS, CHANNELS))
    fit[:672, SLOTS[0]] += 3e-5 * np.sin(2 * np.pi * 11 * np.arange(672) / 160)
    times, x = features(fit, SLOTS)
    rest, task = class_masks(times, _ann(NOTES))
    model, _ = fit_model(x, x[rest], x[task])

    run = rng.normal(scale=1e-5, size=(4800, CHANNELS))
    cut = 2600
    changed, container = run.copy(), run.copy()
    changed[cut:] *= 50
    container[:, np.setdiff1d(np.arange(CHANNELS), SLOTS)] = 1.0
    base, prefix = score_run(run, SLOTS, model), score_run(run[:cut], SLOTS, model)
    n = len(prefix[LDA].times)
    assert n == int((base[LDA].times < cut / 160).sum()) == 31
    np.testing.assert_array_equal(base[LDA].times, base[ENERGY].times)
    variants = ((prefix, n), (score_run(changed, SLOTS, model), n), (score_run(container, SLOTS, model), None))
    for arm, stream in base.items():
        np.testing.assert_array_equal(stream.supported, np.arange(len(stream.times)) >= 3)
        for other, rows in variants:
            np.testing.assert_array_equal(other[arm].times[:rows], stream.times[:rows])
            np.testing.assert_allclose(other[arm].score[:rows], stream.score[:rows], rtol=1e-12, atol=1e-12)
    assert np.isneginf(base[LDA].score[:3]).all() and np.isfinite(base[LDA].score[3:]).all()
    assert base[LDA].score[3:].std() > 0


def test_fit_rows_are_whole_crops_in_buffered_rest_or_pooled_tasks_and_the_discriminant_is_frozen():
    times = np.arange(159, ROWS, 80) / 160
    rest, task = class_masks(times, _ann(NOTES))
    np.testing.assert_array_equal(np.flatnonzero(rest), [1, 2, 3, 4, 5, 18, 19, 20, 21, 22])
    np.testing.assert_array_equal(np.flatnonzero(task), [9, 10, 11, 12, 13, 14, 25, 26, 27, 28])
    swapped = _ann([(o, d, {"T1": "T2", "T2": "T1"}.get(c, c)) for o, d, c in NOTES])
    np.testing.assert_array_equal(np.array(class_masks(times, swapped)), np.array([rest, task]))

    rng = np.random.default_rng(np.random.SeedSequence(302))
    fit = rng.normal(size=(400, 3))
    fit[200:, 0] += 2.0
    fit[:, 2] = 5.0
    model, info = fit_model(fit, fit[:200], fit[200:])
    assert model.scale[2] == SCALE_FLOOR and info["floored_scales"] == 1
    assert model.weights[0] > 0 and np.isfinite(model.weights).all()
    logit = ((fit - model.center) / model.scale) @ model.weights + model.bias
    assert logit[200:].mean() > 0 > logit[:200].mean()
    assert logit[:200].mean() + logit[200:].mean() == pytest.approx(0, abs=1e-10)
    with pytest.raises(ValueError):
        model.weights[0] = 0.0
    with pytest.raises(ValueError):
        fit_model(fit, fit[:1], fit[200:])


def test_cue_clock_is_fit_only_median_by_ordinal_and_emits_on_the_common_clock():
    def entry(subject, run, role="FIT"):
        return Entry(subject, run, role, 4800, Path("unused.npz"), Path("unused.events.json"))

    schedules = ((4.2, 12.5, 20.0, 28.0), (4.0, 12.7), (4.6, 12.1, 20.4))
    fit = [(entry(s, r), _ann(_schedule(onsets))) for s, r, onsets in zip((1, 2, 3), EEGMMIDB_RUNS, schedules)]
    clock = cue_clock(fit)
    family = RUN_FAMILY[EEGMMIDB_RUNS[0]]
    assert list(clock) == [family]
    np.testing.assert_allclose(clock[family], [4.2, 12.5, 20.2])
    flipped = [(e, Annotations(a.onset_s, a.duration_s, np.where(a.code > 0, 3 - a.code, 0))) for e, a in fit]
    np.testing.assert_array_equal(cue_clock(flipped)[family], clock[family])
    for role in ("DEV", "CAL", "HOLD", "EVAL"):
        with pytest.raises(ValueError):
            cue_clock(fit + [(entry(21, 3, role), fit[0][1])])

    times = np.arange(159, 4800, 80) / 160
    supported = np.arange(len(times)) >= 3
    stream = ScoredStream(times, np.where(supported, 0.0, -np.inf), supported, np.zeros(len(times), dtype=int),
                          np.arange(len(times)))
    np.testing.assert_array_equal(clock_alarms(stream, [0.2, 0.3, 4.2, 12.5, 20.2, 40.0]),
                                  np.array([399, 719, 2079, 3279]) / 160)
    alarms = clock_alarms(stream, clock[family])
    target = _ann(_schedule((4.0, 12.9), end=30.0))
    risk, events = assess_clock(stream, alarms, target, 4800, np.random.default_rng(np.random.SeedSequence(303)))
    counts = tuple(risk[k] for k in ("alarms", "quiet_alarms", "quiet_blocks", "quiet_blocks_with_alarms"))
    assert counts == (3, 1, 6, 1)
    assert np.isnan(risk["quiet_blocks_above"]) and np.isnan(risk["quiet_rows_above"])
    two = events[2.0]
    assert (two["covered"], two["matched_covered"], two["unmatched"]) == (2, 2, 1)


def test_evaluate_freezes_model_and_cue_clock_from_fit_labels_only(tmp_path):
    for name, other in (("a", NOTES), ("b", SHIFTED)):
        _cache(tmp_path / name, other)
        evaluate(tmp_path / name, tmp_path / f"out_{name}")
    for table in ("design", "fit", "cue_clock"):
        path = f"eegmmidb_e3_{table}.csv"
        assert (tmp_path / "out_a" / path).read_bytes() == (tmp_path / "out_b" / path).read_bytes()
    assert len(pd.read_csv(tmp_path / "out_a" / "eegmmidb_e3_fit.csv")) == 2 * len(MONTAGE)
    clock = pd.read_csv(tmp_path / "out_a" / "eegmmidb_e3_cue_clock.csv")
    np.testing.assert_allclose(clock["fixed_time_s"], [4.2, 12.5])
    for name, recall in (("a", 1.0), ("b", 0.0)):
        events = pd.read_csv(tmp_path / f"out_{name}" / "eegmmidb_e3_events.csv")
        assert set(events["arm"]) == {LDA, ENERGY, CLOCK} and set(events["role"]) == {"HOLD", "EVAL"}
        assert set(events["scope"]) == {"ALL", *(f"S{s:03d}" for s in range(17, 25))}
        primary = events[(events["arm"] == CLOCK) & (events["scope"] == "ALL") & (events["horizon_s"] == 2.0)]
        assert len(primary) == 2 and (primary["recall_covered"] == recall).all()
