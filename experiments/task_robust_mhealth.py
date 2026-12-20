from zipfile import ZipFile

import numpy as np

from experiments.pca_ia_recordings import Recording, _role


MHEALTH_SPLITS = {"FIT": (1, 2, 3), "DEV": (4,), "CAL": (5, 6), "HOLD": (7, 8), "EVAL": (9, 10)}
ACC = (0, 1, 2, 5, 6, 7, 14, 15, 16)
CHANNELS = tuple(f"{site}_acc_{axis}" for site in ("chest", "ankle", "arm") for axis in "xyz")
MOTION = (*range(3), *range(5, 23))
MOTION_ACC = tuple(MOTION.index(column) for column in ACC)
MOTION_CHANNELS = CHANNELS[:3] + tuple(f"{site}_{sensor}_{axis}" for site in ("ankle", "arm")
                                      for sensor in ("acc", "gyro", "mag") for axis in "xyz")


def iter_mhealth(archive, role, *, motion=False):
    """Yield subject-isolated native samples with a 50 Hz sample-index clock."""
    columns, channels = (MOTION, MOTION_CHANNELS) if motion else (ACC, CHANNELS)
    with ZipFile(archive) as source:
        for subject in MHEALTH_SPLITS[role]:
            name = f"mHealth_subject{subject}"
            with source.open(f"MHEALTHDATASET/{name}.log") as body:
                rows = np.loadtxt(body, ndmin=2)
            if rows.shape[1] != 24 or not np.isfinite(rows).all():
                raise ValueError(f"{name} must have 24 finite columns")
            labels = rows[:, -1]
            if np.any((labels < 0) | (labels > 12) | (labels != np.floor(labels))):
                raise ValueError(f"{name} contains invalid activity codes")
            edges = np.r_[0, np.flatnonzero(labels[1:] != labels[:-1]) + 1, len(labels)]
            intervals = np.column_stack((labels[edges[:-1]], edges[:-1], edges[1:])).astype(int)
            yield Recording(name, subject, _role(subject, MHEALTH_SPLITS), 50, channels,
                            np.arange(len(rows)) / 50, rows[:, columns], intervals)


def mhealth_annotations(record):
    """Return activity starts, start subtypes and buffered nonzero quiet intervals."""
    labels, left, right = record.intervals.T
    observed = (labels > 0) & (left > 0)
    quiet = (labels > 0) & (right - left > 100)
    starts = record.timestamps[left[observed]]
    direct = np.roll(labels, 1)[observed] > 0
    blocks = record.timestamps[np.column_stack((left[quiet] + 50, right[quiet] - 51))]
    return starts, direct, blocks
