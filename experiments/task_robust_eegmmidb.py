"""Load validated EEGMMIDB feature records and annotations."""
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from experiments.eegmmidb_to_npz import (
    BIN_SAMPLES, CHANNELS as CHANNEL_COUNT, EVENT_LABELS, FLOOR_UV2, KEYS as FIELDS,
    RATE_HZ as SOURCE_RATE_HZ, RUNS, SOURCE, record_name,
)
from experiments.pca_ia_recordings import _check_role, _role


EEGMMIDB_SPLITS = {
    "FIT": tuple(range(25, 33)),
    "DEV": tuple(range(33, 37)),
    "CAL": tuple(range(37, 41)),
    "HOLD": tuple(range(41, 45)),
    "EVAL": tuple(range(45, 49)),
}
KEYS = frozenset(FIELDS)
FEATURE_HZ = SOURCE_RATE_HZ // BIN_SAMPLES
CROP_ROWS = 2 * FEATURE_HZ
BLOCK_ROWS = 2 * FEATURE_HZ
HORIZON_S = 3.
BUFFER_S = .5
EEGMMIDB_CLOCK = (FEATURE_HZ, CROP_ROWS, BLOCK_ROWS, HORIZON_S)
SAMPLE_TOLERANCE = 1e-6


@dataclass(frozen=True)
class FeatureRecord:
    """One EDF run as 2 Hz log-energy rows stamped at the last sample of each 0.5 s bin."""
    unit_id: str
    subject_id: int
    run: int
    role: str
    samples: int
    channel_names: tuple[str, ...]
    timestamps: np.ndarray
    values: np.ndarray
    event_labels: np.ndarray
    event_onsets: np.ndarray
    event_durations: np.ndarray

    @property
    def elapsed_s(self):
        """Elapsed exposure of the whole run, including a trailing partial bin."""
        return self.samples / SOURCE_RATE_HZ


def load_feature_record(directory, subject, run, splits=EEGMMIDB_SPLITS):
    """Load and validate one converted run with allow_pickle=False."""
    name = record_name(subject, run)
    with np.load(Path(directory) / f"{name}.npz", allow_pickle=False) as data:
        if set(data.files) != KEYS:
            raise ValueError(f"{name} must hold exactly {sorted(KEYS)}, found {sorted(data.files)}")
        arrays = {key: data[key] for key in KEYS}

    def scalar(key, kind):
        value = arrays[key]
        if value.shape != () or value.dtype.kind != kind:
            raise ValueError(f"{name}: {key} must be a scalar of kind {kind!r}")
        return value.item()

    header = (scalar("subject", "i"), scalar("run", "i"), scalar("rate_hz", "i"), scalar("bin_samples", "i"),
              scalar("floor_uv2", "f"), scalar("source", "U"))
    if header != (subject, run, SOURCE_RATE_HZ, BIN_SAMPLES, FLOOR_UV2, SOURCE):
        raise ValueError(f"{name}: identity, clock, floor or source differs from the fixed protocol")
    samples = scalar("samples", "i")
    rows = samples // BIN_SAMPLES
    features, times, channels = arrays["features"], arrays["times"], arrays["channels"]
    expected = (np.arange(rows) * BIN_SAMPLES + BIN_SAMPLES - 1) / SOURCE_RATE_HZ
    if (rows < 1 or features.dtype != np.float64 or features.shape != (rows, CHANNEL_COUNT)
            or not np.isfinite(features).all() or times.dtype != np.float64 or not np.array_equal(times, expected)):
        raise ValueError(f"{name}: features must be finite ({rows}, {CHANNEL_COUNT}) rows on the bin clock")
    names = channels.tolist()
    if (channels.dtype.kind != "U" or channels.shape != (CHANNEL_COUNT,) or len(set(names)) != CHANNEL_COUNT
            or not all(label and label == label.strip() for label in names)):
        raise ValueError(f"{name}: channels must be {CHANNEL_COUNT} distinct stripped labels")
    labels, onsets, durations = arrays["event_labels"], arrays["event_onsets"], arrays["event_durations"]
    if (labels.dtype.kind != "U" or labels.ndim != 1 or set(labels.tolist()) != set(EVENT_LABELS)
            or onsets.dtype != np.float64 or durations.dtype != np.float64
            or onsets.shape != labels.shape or durations.shape != labels.shape
            or not np.isfinite(onsets).all() or not np.isfinite(durations).all() or (durations <= 0).any()
            or (np.diff(onsets) <= 0).any() or onsets[0] < 0 or onsets[-1] >= samples / SOURCE_RATE_HZ
            or (onsets[:-1] + durations[:-1] > onsets[1:] + 1 / SOURCE_RATE_HZ).any()):
        raise ValueError(f"{name}: events must be ordered, nonoverlapping T0/T1/T2 annotations inside the run")
    for array in (times, features, labels, onsets, durations):
        array.setflags(write=False)
    return FeatureRecord(name, subject, run, _role(subject, splits), samples, tuple(names),
                         times, features, labels, onsets, durations)


def iter_eegmmidb(directory, role=None, *, splits=EEGMMIDB_SPLITS, runs=RUNS):
    """Yield the role's validated runs in subject and run order after checking the whole cohort.

    Every cohort file is loaded and validated on each call so that one channel order holds within and
    across records of all roles; DEV subjects are converted and checked but unused by the crop runner.
    """
    _check_role(role, splits)
    selected, reference = [], None
    for subject in sorted(s for subjects in splits.values() for s in subjects):
        for run in runs:
            record = load_feature_record(directory, subject, run, splits)
            if reference is None:
                reference = record
            elif record.channel_names != reference.channel_names:
                raise ValueError(f"{record.unit_id} channel order differs from {reference.unit_id}")
            if role is None or record.role == role:
                selected.append(record)
    yield from selected


def eegmmidb_annotations(record):
    """Return rest-to-T1/T2 starts, start subtype counts and buffered rest exposure on the row clock.

    A primary onset is a T1 (left fist) or T2 (right fist) start whose predecessor is a T0 rest
    annotation ending at that start within one sample; other T1/T2 starts are only counted. Rest
    exposure keeps the rows whose whole 0.5 s bin lies inside one T0 annotation shrunk by BUFFER_S at
    both ends, so a (first row, last row) block spans only buffered rest samples. The crop score at
    those rows still reads up to 2 * CROP_ROWS rows of history that can precede the rest annotation.
    """
    labels, onsets, durations = record.event_labels, record.event_onsets, record.event_durations
    task = np.isin(labels, ("T1", "T2"))
    abutting = np.abs(onsets[:-1] + durations[:-1] - onsets[1:]) <= 1 / SOURCE_RATE_HZ
    primary = task & np.r_[False, (labels[:-1] == "T0") & abutting]
    counts = dict(rest_to_t1_starts=int((primary & (labels == "T1")).sum()),
                  rest_to_t2_starts=int((primary & (labels == "T2")).sum()),
                  other_task_starts=int((task & ~primary).sum()),
                  rest_annotations=int((labels == "T0").sum()))
    rest = labels == "T0"
    first = np.ceil((onsets[rest] + BUFFER_S) * SOURCE_RATE_HZ - SAMPLE_TOLERANCE).astype(np.int64)
    stop = np.minimum(np.floor((onsets[rest] + durations[rest] - BUFFER_S) * SOURCE_RATE_HZ
                               + SAMPLE_TOLERANCE).astype(np.int64), record.samples)
    quiet = np.column_stack(((first + BIN_SAMPLES - 1) / SOURCE_RATE_HZ, (stop - 1) / SOURCE_RATE_HZ))
    return onsets[primary], counts, quiet[quiet[:, 1] >= quiet[:, 0]]
