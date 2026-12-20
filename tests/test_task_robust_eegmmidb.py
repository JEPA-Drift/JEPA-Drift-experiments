import numpy as np
import pytest

from experiments import eegmmidb_to_npz as convert
from experiments.pca_ia_continuous import _runs, evaluate_recording, exposure_maxima
from experiments.pca_ia_risk_study import _quiet_blocks
from experiments.task_robust_crop import LOADERS, score_segments
from experiments.task_robust_eegmmidb import (
    BIN_SAMPLES, CHANNEL_COUNT, EEGMMIDB_CLOCK, EEGMMIDB_SPLITS, FLOOR_UV2, KEYS, RUNS, SOURCE, SOURCE_RATE_HZ,
    eegmmidb_annotations, iter_eegmmidb, load_feature_record,
)


SAMPLES = 21 * 160 + 17
LABELS = tuple(f"E{i:02d}." for i in range(64))
EVENTS = ([0., 4.2, 8.3, 12.5, 16.6], [4.2, 4.1, 4.2, 4.1, 4.1], ["T0", "T1", "T0", "T2", "T2"])
SPLITS = {"FIT": (25,), "DEV": (), "CAL": (37,), "HOLD": (), "EVAL": ()}


def _signal(seed):
    """Tiny synthetic microvolt fixture; no EDF is read anywhere in these tests."""
    return np.random.default_rng(seed).normal(scale=20., size=(64, SAMPLES))


def _write(directory, subject, labels=LABELS, **changes):
    arrays = convert.record_arrays(_signal(subject), labels, EVENTS, subject, 3)
    arrays.update(changes)
    directory.mkdir(parents=True, exist_ok=True)
    np.savez(directory / f"S{subject:03d}R03.npz", **arrays)


def test_protocol_is_fixed_and_shared_by_converter_and_loader():
    assert EEGMMIDB_SPLITS == {"FIT": tuple(range(25, 33)), "DEV": tuple(range(33, 37)),
                               "CAL": tuple(range(37, 41)), "HOLD": tuple(range(41, 45)),
                               "EVAL": tuple(range(45, 49))}
    assert RUNS == convert.RUNS == (3, 7, 11)
    assert set(convert.KEYS) == KEYS and len(convert.KEYS) == len(KEYS) and convert.SOURCE == SOURCE
    assert (convert.SUBJECTS, convert.CHANNELS, convert.RATE_HZ, convert.BIN_SAMPLES, convert.FLOOR_UV2) == (
        tuple(range(25, 49)), CHANNEL_COUNT, SOURCE_RATE_HZ, BIN_SAMPLES, FLOOR_UV2)
    assert EEGMMIDB_CLOCK == (2, 4, 4, 3.)
    assert LOADERS["EEGMMIDB"] is iter_eegmmidb


def test_log_energy_is_causal_binned_and_floored():
    signal = _signal(0)[:, :3 * BIN_SAMPLES + 17]
    times, features = convert.log_energy(signal)
    np.testing.assert_array_equal(times, np.array([79, 159, 239]) / 160)
    assert features.shape == (3, 64)
    np.testing.assert_allclose(features[1, 5], np.log(np.mean(signal[5, 80:160] ** 2) + FLOOR_UV2))
    future = signal.copy()
    future[:, 2 * BIN_SAMPLES:] = 1e4
    np.testing.assert_array_equal(convert.log_energy(future)[1][:2], features[:2])
    np.testing.assert_array_equal(convert.log_energy(np.zeros((64, 80)))[1], np.full((1, 64), np.log(FLOOR_UV2)))
    with pytest.raises(ValueError):
        convert.log_energy(np.r_[signal[:1] * np.nan, signal[1:]])


def test_header_and_annotation_checks():
    good = dict(labels=LABELS, rates=[160.] * 64, counts=[20000] * 64, units=["uV"] * 64, duration_s=125.)
    assert convert.check_header(**good) == (LABELS, 20000)
    for change in (dict(labels=LABELS[:63] + LABELS[:1]), dict(rates=[160.] * 63 + [128.]),
                   dict(counts=[20000] * 63 + [19999]), dict(units=["mV"] + ["uV"] * 63), dict(duration_s=124.)):
        with pytest.raises(ValueError):
            convert.check_header(**{**good, **change})
    onsets, durations, codes = EVENTS
    labels, _, _ = convert.check_events(onsets, durations, [code.encode() for code in codes], SAMPLES)
    assert labels.tolist() == codes and labels.dtype.kind == "U"
    for bad in ((onsets, durations, codes[:-1] + ["T3"]), (onsets[::-1], durations, codes),
                (onsets, [4.3] + durations[1:], codes), (onsets, durations, ["T0", "T1", "T0", "T1", "T1"]),
                (onsets[:-1] + [30.], durations, codes)):
        with pytest.raises(ValueError):
            convert.check_events(*bad, SAMPLES)


def test_round_trip_annotations_blocks_and_crop_support(tmp_path):
    for subject in (25, 37):
        convert.save_atomic(tmp_path / f"S{subject:03d}R03.npz",
                            convert.record_arrays(_signal(subject), LABELS, EVENTS, subject, 3))
    assert sorted(path.name for path in tmp_path.iterdir()) == ["S025R03.npz", "S037R03.npz"]
    record, = iter_eegmmidb(tmp_path, "CAL", splits=SPLITS, runs=(3,))
    assert (record.unit_id, record.subject_id, record.run, record.role) == ("S037R03", 37, 3, "CAL")
    assert record.channel_names == LABELS and record.elapsed_s == SAMPLES / 160
    np.testing.assert_array_equal(record.values, convert.log_energy(_signal(37))[1])
    shifted = (np.add(EVENTS[0], 1.), EVENTS[1], EVENTS[2])
    np.testing.assert_array_equal(convert.record_arrays(_signal(37), LABELS, shifted, 37, 3)["features"],
                                  record.values)

    onsets, counts, quiet = eegmmidb_annotations(record)
    np.testing.assert_array_equal(onsets, [4.2, 12.5])
    assert counts == dict(rest_to_t1_starts=1, rest_to_t2_starts=1, other_task_starts=1, rest_annotations=2)
    np.testing.assert_array_equal(quiet, np.array([[159, 591], [1487, 1919]]) / 160)

    hz, window, rows, horizon = EEGMMIDB_CLOCK
    segments = list(_runs([(record.timestamps, record.values)], 1 / hz))
    blocks = _quiet_blocks(segments, quiet, rows)
    np.testing.assert_array_equal(blocks, np.array([[1679, 1919]]) / 160)
    transforms = (np.zeros(64), np.ones(64), {"RAW_HEAD_MEAN": np.eye(64)[:, :4]}, {})
    stream = score_segments(segments, window, transforms)["RAW_HEAD_MEAN", "EUCLIDEAN"]
    assert stream.times[stream.supported][0] == 639 / 160
    assert exposure_maxima(stream.times, stream.score, blocks)[1].tolist() == [4]
    measures = evaluate_recording(stream, np.empty(0), onsets, horizon, 1 / hz, record.elapsed_s, quiet)
    assert (measures["covered"], measures["supported_s"], measures["elapsed_s"]) == (2, 17.5, SAMPLES / 160)


def test_loader_rejects_pickles_extra_keys_off_clock_rows_and_mixed_channel_order(tmp_path):
    cases = {"pickled": dict(source=np.array([convert.SOURCE], dtype=object)),
             "extra": dict(label_hint=np.zeros(1)),
             "clock": dict(times=convert.log_energy(_signal(25))[0] + 1 / 160)}
    for case, change in cases.items():
        _write(tmp_path / case, 25, **change)
        with pytest.raises(ValueError):
            load_feature_record(tmp_path / case, 25, 3, SPLITS)
    _write(tmp_path / "mixed", 25)
    _write(tmp_path / "mixed", 37, labels=LABELS[::-1])
    assert load_feature_record(tmp_path / "mixed", 37, 3, SPLITS).role == "CAL"
    with pytest.raises(ValueError, match="channel order"):
        list(iter_eegmmidb(tmp_path / "mixed", "FIT", splits=SPLITS, runs=(3,)))
