"""Independent component calibration and public EEG recording adapter."""
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from experiments.pca_ia_financial_risk import financial_scorer

FINANCIAL_JOINT = ("HUBER_FULL", "STATIC_TAIL_MOMENTS")


def _checked_components(scorer, paths):
    paths = np.asarray(paths, dtype=float)
    if paths.ndim != 3 or 0 in paths.shape or not np.isfinite(paths).all():
        raise ValueError("paths must be finite non-empty (base, time, channels)")
    raw = {name: np.asarray(values, dtype=float) for name, values in scorer(paths).items()}
    if not raw or "JOINT" in raw:
        raise ValueError("scorer must provide components and omit the reserved JOINT arm")
    for name, values in raw.items():
        if values.shape != paths.shape[:2] or np.isnan(values).any() or np.isposinf(values).any():
            raise ValueError(f"{name} must hold (base, time) scores without NaN or +inf")
    return raw


@dataclass(frozen=True)
class JointNormalizer:
    """Frozen positive component scales learned from independent NORM paths."""
    scales: dict[str, float]
    arms: frozenset[str]

    @classmethod
    def fit(cls, scorer, norm_paths, components=None):
        raw = _checked_components(scorer, norm_paths)
        components = tuple(raw if components is None else components)
        if not components or len(set(components)) != len(components) or not set(components) <= raw.keys():
            raise ValueError("JOINT needs distinct components present in the scorer")
        scales = {}
        for name in components:
            maxima = raw[name].max(axis=1)
            if not np.isfinite(maxima).all():
                raise ValueError(f"NORM requires a finite maximum per path for {name}")
            value = float(np.quantile(maxima, 0.95))
            if not np.isfinite(value) or value <= 0:
                raise ValueError(f"NORM scale is not positive for {name}: {value!r}")
            scales[name] = value
        return cls(scales, frozenset(raw))

    def score(self, scorer, paths):
        raw = _checked_components(scorer, paths)
        if raw.keys() != self.arms:
            raise ValueError("component names differ from frozen NORM contract")
        joint = np.maximum.reduce([raw[name] / scale for name, scale in self.scales.items()])
        return {**raw, "JOINT": joint}


def financial_joint_normalizer(basis, variance, draw, n_norm):
    """Build the public joint bank from a separate NORM role."""
    scorer = financial_scorer(basis, variance)
    return JointNormalizer.fit(scorer, draw("NORM", n_norm), FINANCIAL_JOINT), scorer


EEGMMIDB_SPLITS = {
    "FIT": tuple(range(1, 9)), "DEV": tuple(range(9, 13)),
    "CAL": tuple(range(13, 17)), "HOLD": tuple(range(17, 21)),
    "EVAL": tuple(range(21, 25)),
}
EEGMMIDB_RUNS = (3, 7, 11)


def eegmmidb_paths(root, subjects=range(1, 25), runs=EEGMMIDB_RUNS):
    """Return the predeclared EEGMMIDB EDF paths without reading annotations."""
    root = Path(root)
    paths = []
    for subject in subjects:
        if subject < 1 or subject > 109:
            raise ValueError(f"EEGMMIDB subject out of range: {subject}")
        role = next((name for name, ids in EEGMMIDB_SPLITS.items() if subject in ids), None)
        for run in runs:
            if run not in range(1, 15):
                raise ValueError(f"EEGMMIDB run out of range: {run}")
            paths.append({"subject": subject, "role": role or "UNASSIGNED",
                          "run": run,
                          "path": root / f"S{subject:03d}" / f"S{subject:03d}R{run:02d}.edf"})
    return paths


def read_edf(path):
    """Read one EDF through the isolated optional MNE dependency."""
    try:
        import mne
    except ImportError as exc:
        raise RuntimeError("EEG adapter requires mne in an isolated environment") from exc
    raw = mne.io.read_raw_edf(path, preload=True, verbose="ERROR")
    values = raw.get_data()
    if values.ndim != 2 or not np.isfinite(values).all():
        raise ValueError("EDF data must be finite channel-by-sample values")
    return raw.info["sfreq"], tuple(raw.ch_names), values
