import argparse
from hashlib import sha256
from itertools import combinations_with_replacement
import json
from math import ceil
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.pca_ia_matched_transfer import _rng, pca_scores
from experiments.pca_ia_real_next import feature_segments
from experiments.pca_ia_recordings import iter_pamap2
from jepadrift.pipelines import save_fair_csv


def export(out, name, rows):
    """Seal one aggregate table and its file hash."""
    path = out / f"{name}.csv"
    temp = path.with_suffix(".tmp")
    save_fair_csv(pd.DataFrame(rows), temp)
    temp.replace(path)
    print(sha256(path.read_bytes()).hexdigest(), path.name, len(rows), flush=True)


def incidence(dates, values, names, bounds):
    """Report public D1 null moments by split and calendar year."""
    rows = []
    for role, lo, hi in bounds:
        years = dates[lo:hi].astype("datetime64[Y]").astype(str)
        finite = np.isfinite(values[lo:hi]).all(axis=1)
        for year in ("ALL", *np.unique(years)):
            keep = finite if year == "ALL" else finite & (years == year)
            chunk = values[lo:hi][keep]
            if len(chunk) < 2:
                continue
            cov = np.cov(chunk, rowvar=False)
            vol = np.sqrt(np.diag(cov))
            mean = chunk.mean(axis=0)
            for a, b in combinations_with_replacement(range(len(names)), 2):
                rows.append(dict(role=role, year=year, days=len(chunk), a=names[a], b=names[b],
                                 mean_a=mean[a], sd_a=vol[a], covariance=cov[a, b],
                                 correlation=cov[a, b] / (vol[a] * vol[b])))
    return rows


def d1(panel, out):
    """Enumerate eligible dates and compare strict rank to the historical cutoff."""
    dates = np.load(panel / "dates.npy", mmap_mode="r")
    ends = np.searchsorted(dates, np.array(
        ["2008-01-01", "2013-01-01", "2016-01-01", "2018-01-01", "2020-01-01"], dtype="datetime64[D]"))
    dates = dates[:ends[-1]]
    values = np.load(panel / "ret_wide.npy", mmap_mode="r")[:len(dates)]
    if values.shape != (len(dates), 4) or (np.diff(dates) <= np.timedelta64(0, "D")).any():
        raise ValueError("D1 calendar or shape invalid")
    names = json.loads((panel / "assets.json").read_text())
    bounds = [(role, int(lo) + (0 if role == "FIT" else 65), int(hi))
              for role, lo, hi in zip(("FIT", "CAL", "HOLD", "ALT"), ends[:-1], ends[1:])]
    fit = values[ends[0]:ends[1]]
    fit = fit[np.isfinite(fit).all(axis=1)]
    mean = fit.mean(axis=0)
    eig, axes = np.linalg.eigh(np.cov(fit, rowvar=False))
    export(out, "d1_role_year_moments", incidence(dates, values, names, bounds))
    exposure, risk = [], []
    for length in (375, 125, 60):
        index = np.arange(length)
        maxima = {}
        for role, lo, hi in bounds[1:]:
            candidates = np.arange(lo, hi - length + 1)
            candidates = candidates[np.isfinite(values[candidates[:, None] + index]).all(axis=(1, 2))]
            disjoint = []
            for start in candidates:
                if not disjoint or start >= disjoint[-1] + length:
                    disjoint.append(int(start))
            selected = _rng("PUBLIC_D1_CONTIGUOUS", role).choice(candidates, min(48, len(candidates)), replace=False)
            sorted_selected = np.sort(selected)
            overlaps = np.maximum(0, length - np.diff(sorted_selected))
            distinct = len(np.unique(selected[:, None] + index))
            exposure.append(dict(
                role=role, clock_days=length, start=str(dates[lo]), end=str(dates[hi - 1]),
                sessions=hi - lo, finite_sessions=int(np.isfinite(values[lo:hi]).all(axis=1).sum()),
                candidate_windows=len(candidates), max_disjoint=len(disjoint),
                selected_windows=len(selected), selected_distinct_sessions=distinct,
                selected_adjacent_overlap_mean=float(overlaps.mean()) if len(overlaps) else np.nan))
            for unit, starts in (("overlapping_sample", selected), ("disjoint_calendar", np.asarray(disjoint, dtype=int))):
                paths = values[starts[:, None] + index] - mean
                maxima[role, unit] = pca_scores(paths, axes[:, ::-1], eig[::-1])
        for arm, cal in maxima["CAL", "overlapping_sample"].items():
            null_max = cal.max(axis=1)
            rank = ceil((len(null_max) + 1) * 0.95)
            finite_rank = np.sort(null_max)[rank - 1] if rank <= len(null_max) else np.inf
            historic = float(np.quantile(null_max, 0.95, method="higher"))
            for policy, gate in (("historical_ge", historic), ("strict_rank_gt", finite_rank)):
                for (role, unit), scores in maxima.items():
                    score = scores[arm]
                    peak = score.max(axis=1)
                    crossed = score > gate if policy == "strict_rank_gt" else score >= gate
                    any_alarm = crossed.any(axis=1)
                    day = crossed.argmax(axis=1) + 1
                    risk.append(dict(
                        arm=arm, role=role, unit=unit, clock_days=length, policy=policy,
                        cut=gate, n=len(score), alarms=int(any_alarm.sum()), risk=float(any_alarm.mean()),
                        ties=int((peak == gate).sum()), max_p10=float(np.quantile(peak, 0.1)),
                        max_median=float(np.median(peak)), max_p90=float(np.quantile(peak, 0.9)),
                        mean_first_day=float(day[any_alarm].mean()) if any_alarm.any() else np.nan,
                        alarm_by_day=int(length // 3),
                        alarms_by_day=int((any_alarm & (day <= length // 3)).sum())))
    export(out, "d1_calendar_exposure", exposure)
    export(out, "d1_baseline_risk_lag", risk)


def pamap2(path, out):
    """Separate timestamp availability, complete-case loss, and clock burn."""
    rows, axes = [], []
    for record in iter_pamap2(path):
        t, x = record.timestamps, record.values
        cuts = np.r_[0, np.flatnonzero(np.diff(t) > 1.5 / record.rate_hz) + 1, len(t)]
        step = record.rate_hz // 5
        bins = sum(np.diff(cuts) // step)
        segments = [len(tt) for tt, _ in feature_segments(record)]
        complete = sum(segments)
        continuous = sum(max(0, length - 19) for length in segments)
        clock = sum(31 * (length // 50) + max(0, length % 50 - 19) for length in segments)
        rows.append(dict(role=record.role, unit=record.unit_id, sample_rows=len(t),
                         elapsed_s=float(t[-1] - t[0] + 1 / record.rate_hz), gap_count=len(cuts) - 2,
                         samples_in_incomplete_bins=int(len(t) - bins * step), available_bins=int(bins),
                         bins_lost_missingness=int(bins - complete), complete_bins=complete,
                         continuous_scored_bins=continuous, fixed_clock_scored_bins=clock))
        missing = np.count_nonzero(~np.isfinite(x), axis=0)
        axes.extend(dict(role=record.role, unit=record.unit_id, channel=channel, sample_rows=len(t),
                         missing_samples=int(n)) for channel, n in zip(record.channel_names, missing))
    export(out, "pamap2_baseline_exposure", rows)
    export(out, "pamap2_baseline_missing_channels", axes)


def main():
    parser = argparse.ArgumentParser(description="Aggregate D1 risk and PAMAP2 support diagnostics.")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--pamap2", type=Path, required=True)
    parser.add_argument("--d1", type=Path, default=Path("data/derived/d1_etf4"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    d1(args.d1, args.out)
    pamap2(args.pamap2, args.out)


if __name__ == "__main__":
    main()
