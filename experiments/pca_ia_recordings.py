from dataclasses import dataclass
from pathlib import Path
import re
from zipfile import ZipFile

import numpy as np
import pandas as pd


HAPT_SPLITS = {
    "FIT": (1, 3, 5, 6, 7, 8, 11, 14, 15),
    "DEV": (16, 17, 19),
    "CAL": (21, 22, 23, 25, 26),
    "HOLD": (27, 28, 29, 30),
    "EVAL": (2, 4, 9, 10, 12, 13, 18, 20, 24),
}
PAMAP2_SPLITS = {
    "FIT": (101, 102),
    "DEV": (103,),
    "CAL": (104, 105),
    "HOLD": (106, 107),
    "EVAL": (108, 109),
}
HAPT_CHANNELS = tuple(f"{sensor}_{axis}" for sensor in ("acc", "gyro") for axis in "xyz")
PAMAP2_CHANNELS = tuple(
    f"{site}_{sensor}_{axis}"
    for site in ("hand", "chest", "ankle")
    for sensor in ("acc", "gyro", "mag")
    for axis in "xyz"
)
HAI_CHANNELS = (
    "P1_FT01", "P1_FT02", "P1_FT03", "P1_LIT01", "P1_PIT01", "P1_PIT02",
    "P1_TIT01", "P1_TIT02", "P1_TIT03", "P2_VIBTR01", "P2_VIBTR02", "P2_VIBTR03",
    "P2_VIBTR04", "P2_VT01", "P3_FIT01", "P3_LIT01", "P3_PIT01", "P4_ST_PT01", "P4_ST_TT01",
)
HAI_FILES = {
    "FIT": ("train1", "train2"),
    "DEV": ("train3",),
    "CAL": ("train4",),
    "HOLD": ("train5", "train6"),
    "EVAL": ("test1", "test2", "test3", "test4"),
}


@dataclass(frozen=True)
class Recording:
    unit_id: str
    subject_id: int | str
    role: str
    rate_hz: int
    channel_names: tuple[str, ...]
    timestamps: np.ndarray
    values: np.ndarray
    intervals: np.ndarray


def _role(subject, splits):
    roles = [role for role, subjects in splits.items() if subject in subjects]
    if len(roles) != 1:
        raise ValueError(f"subject {subject} requires one split role, found {roles}")
    return roles[0]


def _check_role(role, splits):
    if role is not None and role not in splits:
        raise ValueError(f"unknown split role {role!r}")


def iter_hapt(zip_path, role=None):
    """Yield native HAPT pairs with half-open row intervals (activity, start, end)."""
    _check_role(role, HAPT_SPLITS)
    with ZipFile(zip_path) as archive:
        names = archive.namelist()
        if len(set(names)) != len(names):
            raise ValueError("duplicate HAPT archive member")
        with archive.open("RawData/labels.txt") as stream:
            labels = np.loadtxt(stream, dtype=int, ndmin=2)
        if labels.shape[1] != 5:
            raise ValueError("HAPT requires five label columns")
        pattern = re.compile(r"RawData/(acc|gyro)_exp([0-9]{2})_user([0-9]{2})\.txt")
        channels = {"acc": {}, "gyro": {}}
        for name in names:
            match = pattern.fullmatch(name)
            if match:
                kind, exp, subject = match.groups()
                channels[kind][(int(exp), int(subject))] = name
        identities = channels["acc"].keys()
        if not identities or identities != channels["gyro"].keys():
            raise ValueError("missing HAPT acceleration or gyroscope pair")
        if len({exp for exp, _ in identities}) != len(identities):
            raise ValueError("HAPT experiment appears under multiple subjects")
        if not set(map(tuple, labels[:, :2])).issubset(identities):
            raise ValueError("HAPT annotation has no recording")
        for exp, subject in sorted(identities):
            split = _role(subject, HAPT_SPLITS)
            if role is not None and split != role:
                continue
            axes = []
            for kind in ("acc", "gyro"):
                with archive.open(channels[kind][(exp, subject)]) as stream:
                    axes.append(np.loadtxt(stream, ndmin=2))
            if axes[0].shape != axes[1].shape or axes[0].shape[1] != 3:
                raise ValueError(f"invalid HAPT axes for experiment {exp}")
            values = np.column_stack(axes)
            if not len(values) or not np.isfinite(values).all():
                raise ValueError(f"empty or nonfinite HAPT input in experiment {exp}")
            annotations = labels[(labels[:, 0] == exp) & (labels[:, 1] == subject), 2:].copy()
            annotations[:, 2] += 1
            activity, start, end = annotations.T
            if ((activity < 1) | (activity > 12) | (start < 0) | (end <= start) |
                    (end > len(values))).any() or (start[1:] < end[:-1]).any():
                raise ValueError(f"invalid HAPT annotation in experiment {exp}")
            yield Recording(f"exp{exp:02d}", subject, split, 50, HAPT_CHANNELS,
                            np.arange(len(values)) / 50, values, annotations)


def iter_pamap2(zip_path, role=None):
    """Yield native PAMAP2 Protocol recordings with NaN left explicit."""
    _check_role(role, PAMAP2_SPLITS)
    axes = [offset + i for offset in (3, 20, 37) for i in (1, 2, 3, 7, 8, 9, 10, 11, 12)]
    with ZipFile(zip_path) as archive:
        members = sorted(name for name in archive.namelist()
                         if re.fullmatch(r"(?:PAMAP2_Dataset/)?Protocol/subject10[1-9]\.dat", name))
        if not members or len({name[-7:-4] for name in members}) != len(members):
            raise ValueError("missing or duplicate PAMAP2 Protocol members")
        for name in members:
            subject = int(name[-7:-4])
            split = _role(subject, PAMAP2_SPLITS)
            if role is not None and split != role:
                continue
            with archive.open(name) as stream:
                data = np.loadtxt(stream, ndmin=2)
            if not len(data) or data.shape[1] != 54:
                raise ValueError(f"invalid PAMAP2 width for subject {subject}")
            timestamps, labels = data[:, :2].T
            values = data[:, axes]
            if (not np.isfinite(timestamps).all() or (np.diff(timestamps) <= 0).any()
                    or not np.isfinite(labels).all() or (labels != labels.astype(int)).any()
                    or not set(labels).issubset({0, 1, 2, 3, 4, 5, 6, 7, 9, 10, 11, 12, 13, 16, 17, 18, 19, 20, 24})
                    or np.isinf(values).any()):
                raise ValueError(f"invalid PAMAP2 timestamps, labels or channels for subject {subject}")
            boundaries = np.r_[0, np.flatnonzero(np.diff(labels)) + 1, len(labels)]
            annotations = np.column_stack((labels[boundaries[:-1]], boundaries[:-1], boundaries[1:])).astype(int)
            yield Recording(f"protocol-{subject}", subject, split, 100, PAMAP2_CHANNELS,
                            timestamps, values, annotations)


def iter_hai(directory, role=None):
    """Yield offline HAI 22.04 process readouts and separate binary source annotations."""
    _check_role(role, HAI_FILES)
    for split, names in HAI_FILES.items():
        if role is not None and split != role:
            continue
        for name in names:
            frame = pd.read_csv(Path(directory) / f"{name}.csv",
                                usecols=["timestamp", "Attack", *HAI_CHANNELS],
                                float_precision="round_trip")
            if frame.empty:
                raise ValueError(f"empty HAI recording {name}")
            clock = pd.to_datetime(frame["timestamp"], format="mixed", errors="raise")
            seconds = (clock - clock.iloc[0]).dt.total_seconds().to_numpy()
            values = frame[list(HAI_CHANNELS)].to_numpy(dtype=float)
            labels = frame["Attack"].to_numpy()
            if (not np.isfinite(seconds).all() or (np.diff(seconds) <= 0).any()
                    or not np.isfinite(values).all() or not np.isin(labels, (0, 1)).all()
                    or (split != "EVAL" and (labels != 0).any())):
                raise ValueError(f"invalid HAI clock, channels or annotations in {name}")
            bounds = np.r_[0, np.flatnonzero(np.diff(labels)) + 1, len(labels)]
            intervals = np.column_stack((labels[bounds[:-1]], bounds[:-1], bounds[1:])).astype(int)
            yield Recording(name, name, split, 1, HAI_CHANNELS, seconds, values, intervals)
