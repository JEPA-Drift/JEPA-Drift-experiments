"""Independent component calibration and public EEG recording adapter."""
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from experiments.pca_ia_risk_transport import transport_scorer


@dataclass(frozen=True)
class JointNormalizer:
    """Frozen positive component scales learned from independent NORM paths."""
    scales: dict[str, float]

    @classmethod
    def fit(cls, scorer, norm_paths):
        raw = scorer(np.asarray(norm_paths, dtype=float))
        scales = {}
        for name, values in raw.items():
            value = float(np.quantile(np.asarray(values, dtype=float), 0.95))
            if not np.isfinite(value) or value <= 0:
                raise ValueError(f"NORM scale is not positive for {name}: {value!r}")
            scales[name] = value
        if not scales:
            raise ValueError("scorer returned no components")
        return cls(scales)

    def score(self, scorer, paths):
        raw = scorer(np.asarray(paths, dtype=float))
        if set(raw) != set(self.scales):
            raise ValueError("component names differ from frozen NORM contract")
        scaled = {name: values / self.scales[name] for name, values in raw.items()}
        return {"JOINT": np.maximum.reduce(tuple(scaled.values())), **scaled}


def financial_joint_normalizer(basis, variance, norm_paths):
    """Build the public joint bank from a separate NORM role."""
    scorer = transport_scorer(basis, variance, adaptive_arms=("FULL",))
    return JointNormalizer.fit(scorer, norm_paths), scorer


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
