"""Convert public EEGMMIDB EDF runs to causal log-energy features."""
import argparse
import os
from pathlib import Path
import tempfile

import numpy as np


SOURCE = "PhysioNet EEGMMIDB 1.0.0"
SUBJECTS = tuple(range(25, 49))
RUNS = (3, 7, 11)
CHANNELS = 64
RATE_HZ = 160
BIN_SAMPLES = 80
FLOOR_UV2 = 1e-2
EVENT_LABELS = ("T0", "T1", "T2")
MICROVOLTS = ("uV", "\u00b5V", "\u03bcV")
KEYS = ("features", "times", "event_labels", "event_onsets", "event_durations", "channels", "samples",
        "rate_hz", "bin_samples", "floor_uv2", "subject", "run", "source")
DEFAULT_OUTPUT = Path("data/raw/eegmmidb-derived")


def record_name(subject, run):
    return f"S{subject:03d}R{run:02d}"


def edf_path(source, subject, run):
    return Path(source) / f"S{subject:03d}" / f"{record_name(subject, run)}.edf"


def check_header(labels, rates, counts, units, duration_s):
    """Return (stripped labels, samples) after the per-run channel, clock and unit checks."""
    labels = tuple(str(label).strip() for label in labels)
    if len(labels) != CHANNELS or len(set(labels)) != CHANNELS or not all(labels):
        raise ValueError(f"need {CHANNELS} distinct nonempty channel labels, got {len(labels)}")
    rates, counts = np.asarray(rates, dtype=float), np.asarray(counts)
    if rates.shape != (CHANNELS,) or (rates != RATE_HZ).any():
        raise ValueError(f"every channel must be sampled at {RATE_HZ} Hz")
    if counts.shape != (CHANNELS,) or len(set(counts.tolist())) != 1 or counts[0] < BIN_SAMPLES:
        raise ValueError("every channel needs one common sample count of at least one bin")
    samples = int(counts[0])
    if not np.isclose(float(duration_s) * RATE_HZ, samples, rtol=0, atol=1e-6):
        raise ValueError("sample count disagrees with the header duration")
    if len(units) != CHANNELS or any(str(unit).strip() not in MICROVOLTS for unit in units):
        raise ValueError("every channel must be recorded in microvolts")
    return labels, samples


def log_energy(signal):
    """Causal (times, rows x channels) log mean-squared energy of complete 0.5 s bins."""
    signal = np.asarray(signal, dtype=float)
    if signal.ndim != 2 or signal.shape[0] != CHANNELS or not np.isfinite(signal).all():
        raise ValueError(f"signal must be a finite ({CHANNELS}, samples) microvolt array")
    bins = signal.shape[1] // BIN_SAMPLES
    if not bins:
        raise ValueError("signal is shorter than one bin")
    blocks = signal[:, :bins * BIN_SAMPLES].reshape(CHANNELS, bins, BIN_SAMPLES)
    with np.errstate(over="raise", invalid="raise"):
        features = np.log(np.square(blocks).mean(axis=2) + FLOOR_UV2).T
    times = (np.arange(bins) * BIN_SAMPLES + BIN_SAMPLES - 1) / RATE_HZ
    return times, np.ascontiguousarray(features)


def check_events(onsets, durations, descriptions, samples):
    """Validate one run's EDF annotations and return (labels, onsets, durations) in seconds."""
    labels = [(item.decode() if isinstance(item, bytes) else str(item)).strip() for item in descriptions]
    onsets, durations = np.asarray(onsets, dtype=float), np.asarray(durations, dtype=float)
    if (not labels or onsets.shape != (len(labels),) or durations.shape != onsets.shape
            or set(labels) != set(EVENT_LABELS)):
        raise ValueError(f"annotations must align and use exactly the codes {EVENT_LABELS}")
    if (not np.isfinite(onsets).all() or not np.isfinite(durations).all() or (durations <= 0).any()
            or (np.diff(onsets) <= 0).any() or onsets[0] < 0 or onsets[-1] >= samples / RATE_HZ
            or (onsets[:-1] + durations[:-1] > onsets[1:] + 1 / RATE_HZ).any()):
        raise ValueError("annotations need finite increasing in-run onsets, positive durations and no overlap")
    return np.array(labels, dtype="<U2"), onsets, durations


def record_arrays(signal, labels, events, subject, run):
    """Build the NPZ payload of one run; events are pyedflib's (onsets, durations, descriptions)."""
    labels = tuple(labels)
    if len(labels) != CHANNELS or len(set(labels)) != CHANNELS or subject not in SUBJECTS or run not in RUNS:
        raise ValueError("a record needs 64 distinct channel labels and a fixed-cohort subject and run")
    times, features = log_energy(signal)
    samples = np.shape(signal)[1]
    event_labels, onsets, durations = check_events(*events, samples)
    return dict(features=features, times=times, event_labels=event_labels, event_onsets=onsets,
                event_durations=durations, channels=np.array(labels, dtype=str), samples=np.int64(samples),
                rate_hz=np.int64(RATE_HZ), bin_samples=np.int64(BIN_SAMPLES), floor_uv2=np.float64(FLOOR_UV2),
                subject=np.int64(subject), run=np.int64(run), source=np.str_(SOURCE))


def save_atomic(path, arrays):
    """Write one NPZ through a same-directory temporary file, fsync and os.replace."""
    path = Path(path)
    arrays = {key: np.asarray(value) for key, value in arrays.items()}
    if any(value.dtype.hasobject for value in arrays.values()):
        raise ValueError("feature records must load without pickle")
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".partial", dir=path.parent)
    try:
        with os.fdopen(handle, "wb") as stream:
            np.savez(stream, **arrays)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
    directory = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def read_edf(path):
    """Read one EDF run with pyedflib as (microvolt signal, labels, (onsets, durations, descriptions))."""
    import pyedflib

    reader = pyedflib.EdfReader(str(path))
    try:
        count = reader.signals_in_file
        labels, samples = check_header(reader.getSignalLabels(), reader.getSampleFrequencies(),
                                       reader.getNSamples(), [reader.getPhysicalDimension(i) for i in range(count)],
                                       reader.getFileDuration())
        signal = np.empty((CHANNELS, samples))
        for i in range(CHANNELS):
            values = np.asarray(reader.readSignal(i, digital=False), dtype=float)
            if values.shape != (samples,):
                raise ValueError(f"{path}: channel {labels[i]} returned {values.shape} for {samples} samples")
            signal[i] = values
        events = reader.readAnnotations()
    finally:
        reader.close()
    return signal, labels, events


def convert_cohort(source, output=DEFAULT_OUTPUT, *, overwrite=False):
    """Convert and cross-check every fixed-cohort run, then write one NPZ per run atomically."""
    jobs = [(subject, run) for subject in SUBJECTS for run in RUNS]
    missing = [str(edf_path(source, *job)) for job in jobs if not edf_path(source, *job).is_file()]
    if missing:
        raise FileNotFoundError(f"{len(missing)} cohort EDF files are missing, e.g. {missing[0]}")
    targets = {job: Path(output) / f"{record_name(*job)}.npz" for job in jobs}
    if not overwrite and any(target.exists() for target in targets.values()):
        raise FileExistsError(f"{output} already holds converted runs; pass --overwrite to replace them")
    records, reference = {}, None
    for job in jobs:
        signal, labels, events = read_edf(edf_path(source, *job))
        if reference is None:
            reference = labels
        elif labels != reference:
            raise ValueError(f"{record_name(*job)} channel order differs from {record_name(*jobs[0])}")
        records[job] = record_arrays(signal, labels, events, *job)
    for job, arrays in records.items():
        save_atomic(targets[job], arrays)
        codes = arrays["event_labels"]
        print(record_name(*job), f"samples={int(arrays['samples'])}", f"rows={len(arrays['times'])}",
              *(f"{label}={int((codes == label).sum())}" for label in EVENT_LABELS))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=convert_cohort.__doc__)
    parser.add_argument("source", type=Path, help="directory holding S025/S025R03.edf ... S048/S048R11.edf")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    convert_cohort(args.source, args.output, overwrite=args.overwrite)
