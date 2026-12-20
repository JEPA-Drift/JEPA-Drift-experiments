import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.pca_ia_continuous import (
    evaluate_recording, exposure_maxima, policy_alarms, score_stream, strict_cutoff, summarize,
)
from experiments.pca_ia_eegmmidb import (
    ALPHA, BLOCK_S, HORIZONS, LATERAL_PAIRS, POLICY, RATE, SHA256, SPECTRAL_HOP_S,
    Entry, _local, channel_indices, compare_features, load_run, movement_cues,
    quiet_blocks, read_manifest, rest_intervals,
)
from experiments.pca_ia_policy_frontier import _timing_hits
from experiments.pca_ia_real_next import fit_pca
from jepadrift.pipelines import save_fair_csv

E1_SPLITS = {"CAL": range(25, 45), "HOLD": range(45, 65), "EVAL": range(65, 85)}
FEATURES = ("LOG_ENERGY_RAW", "BAND_CAR", "LATERAL_RAW")
FEATURE_KEYS = (("LOG_ENERGY", "RAW"), ("BAND", "CAR"), ("LATERAL", "RAW"))
PROTOCOLS = ("FIT_FROZEN", "PREFIX_MEDIAN")
PREFIX_S = 20
GROUP_BLOCKS = 5
DIMENSION = 4
STATISTIC = "TWO_WINDOW_MEAN"


def read_e1_manifest(root, channels):
    """Validate the separate, fixed S025–S084 R03 cohort before loading any runs."""
    root = Path(root).resolve()
    ready = json.loads(_local(root, "READY.json").read_text())
    manifest = json.loads(_local(root, "manifest.json").read_text())
    if not isinstance(manifest, dict):
        raise ValueError("the E1 manifest must be an object")
    accepted = manifest.get("accepted")
    if (ready != {"manifest": "manifest.json", "records": 60}
            or manifest.get("cohort") != "IA_E1_R03_SUBJECTS_025_084"
            or manifest.get("status") != "READY" or manifest.get("expected") != 60
            or manifest.get("failures") != [] or manifest.get("channels") != list(channels)
            or not isinstance(accepted, list) or len(accepted) != 60):
        raise ValueError("E1 requires the verified 60-run R03 cache and the original channel order")
    roles = {s: role for role, subjects in E1_SPLITS.items() for s in subjects}
    out = []
    for row in accepted:
        if not isinstance(row, dict):
            raise ValueError("E1 record must be an object")
        subject, rows, sha = (row.get(k) for k in ("subject", "rows", "sha256"))
        if not (type(subject) is int and subject in roles and type(rows) is int and rows > 0
                and isinstance(sha, str) and SHA256.fullmatch(sha) and row.get("sfreq") == RATE):
            raise ValueError(f"invalid E1 record identity: {subject}")
        role = roles.pop(subject)
        stem = f"S{subject:03d}/S{subject:03d}R03"
        edf, samples, events = f"{stem}.edf", f"converted/{stem}.npz", f"converted/{stem}.events.json"
        if (row.get("role"), row.get("run"), row.get("edf"), row.get("samples"), row.get("events")) != (
                role, 3, edf, samples, events):
            raise ValueError(f"incorrect E1 role, run or canonical paths for S{subject:03d}")
        out.append(Entry(subject, 3, role, rows, _local(root, samples), _local(root, events)))
    return sorted(out, key=lambda e: e.subject)


def post_prefix_scores(times, values, frame):
    """Give both protocols the same 20 s prefix exclusion and fresh score burn."""
    pre = times < PREFIX_S
    expected = round(PREFIX_S / SPECTRAL_HOP_S) - 1
    if pre.sum() != expected or not (~pre).any():
        raise ValueError("the fixed prefix lacks complete spectral rows or post-prefix exposure")
    center, scale, basis = frame
    for name, anchor in zip(PROTOCOLS, (center, np.median(values[pre], axis=0))):
        scores = ((values[~pre] - anchor) / scale) @ basis[:, :DIMENSION]
        yield name, score_stream([(times[~pre], scores)], np.arange(DIMENSION), STATISTIC,
                                 round(1 / SPECTRAL_HOP_S), SPECTRAL_HOP_S)


def subject_maximum(maxima, support):
    """Use the first five fully scored quiet blocks, or mark the subject unsupported."""
    blocks = maxima[support == round(BLOCK_S / SPECTRAL_HOP_S)]
    return float(blocks[:GROUP_BLOCKS].max()) if len(blocks) >= GROUP_BLOCKS else np.nan


def evaluate(fit_root, cache_root, out):
    """Recalibrate fixed D1-fit score recipes on independent R03 subject maxima."""
    fit_entries, channels = read_manifest(fit_root)
    entries = read_e1_manifest(cache_root, channels)
    pairs = [tuple(channel_indices(channels, pair)) for pair in LATERAL_PAIRS]
    hop = SPECTRAL_HOP_S
    keys = [(*key, hop) for key in FEATURE_KEYS]

    def features(record):
        full = compare_features(record.values, pairs)
        return [full[key] for key in keys]

    fit = [features(load_run(e, channels)[0]) for e in fit_entries if e.role == "FIT"]
    frames = [fit_pca(np.concatenate([f[k][1] for f in fit])) for k in range(len(keys))]

    def score(entry):
        record, ann = load_run(entry, channels)
        quiet = rest_intervals(ann)
        blocks = quiet_blocks(entry.rows, hop, quiet)
        onsets = movement_cues(ann)
        for i, (name, (times, values)) in enumerate(zip(FEATURES, features(record))):
            for protocol, stream in post_prefix_scores(times, values, frames[i]):
                maxima, count = exposure_maxima(stream.times, stream.score, blocks)
                full = count == round(BLOCK_S / hop)
                yield ((name, protocol), stream, quiet, blocks[full], onsets, maxima[full],
                       subject_maximum(maxima, count))

    cutoffs, group_rows, event_rows, pooled = {}, [], [], {}
    for role, subjects in E1_SPLITS.items():
        cohort = [e for e in entries if e.subject in subjects]
        prepared = [(e, item) for e in cohort for item in score(e)]
        if role == "CAL":
            for key in ((f, p) for f in FEATURES for p in PROTOCOLS):
                group = [item[-1] for _, item in prepared if item[0] == key and np.isfinite(item[-1])]
                cutoffs[key] = (*strict_cutoff(group, ALPHA), len(group))
        for e, item in prepared:
            (feature, protocol), stream, quiet, blocks, onsets, maxima, group_max = item
            cutoff, rank, cal_n = cutoffs[feature, protocol]
            alarms = policy_alarms(stream, cutoff, POLICY)
            block_emitted = (np.searchsorted(alarms, blocks[:, 1], "right") >
                             np.searchsorted(alarms, blocks[:, 0], "left"))
            design = dict(role=role, feature=feature, protocol=protocol, cutoff=cutoff, rank=rank,
                          cal_subjects=cal_n, rank_admissible=rank <= cal_n)
            group_rows.append(dict(**design, subject=e.subject, quiet_blocks=len(maxima),
                                   quiet_above_blocks=int((maxima > cutoff).sum()),
                                   quiet_alarm_blocks=int(block_emitted.sum()), subject_maximum=group_max,
                                   group_exceeded=float(group_max > cutoff)
                                   if rank <= cal_n and np.isfinite(group_max) else np.nan))
            if role == "CAL":
                continue
            eligible = onsets[onsets >= PREFIX_S]
            for h in HORIZONS:
                counts = evaluate_recording(stream, alarms, eligible, h, hop, e.rows / RATE, quiet)
                seed = np.random.SeedSequence(20261220, spawn_key=(3, e.subject, int(h)))
                u, c = _timing_hits(stream, alarms, eligible, h, np.random.default_rng(seed))
                counts.update(prefix_excluded_cues=len(onsets) - len(eligible),
                              post_prefix_elapsed_s=e.rows / RATE - PREFIX_S,
                              uniform_reference_covered_hits=u, circular_reference_covered_hits=c)
                event_rows.append(dict(**design, scope=f"S{e.subject:03d}", **summarize([counts])))
                pooled.setdefault((role, feature, protocol, h), []).append(counts)
    for (role, feature, protocol, _), counts in pooled.items():
        cutoff, rank, cal_n = cutoffs[feature, protocol]
        event_rows.append(dict(role=role, feature=feature, protocol=protocol, scope="ALL",
                               cutoff=cutoff, rank=rank, cal_subjects=cal_n, rank_admissible=rank <= cal_n,
                               **summarize(counts)))
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    save_fair_csv(pd.DataFrame(group_rows), out / "eegmmidb_e1_subject_maxima.csv")
    save_fair_csv(pd.DataFrame(event_rows), out / "eegmmidb_e1_events.csv")


def main():
    parser = argparse.ArgumentParser(description="EEGMMIDB E1 R03 subject-level recalibration.")
    parser.add_argument("fit_cache", type=Path)
    parser.add_argument("e1_cache", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    evaluate(args.fit_cache, args.e1_cache, args.out)


if __name__ == "__main__":
    main()
