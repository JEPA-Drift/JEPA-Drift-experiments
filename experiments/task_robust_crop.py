import argparse
from collections import defaultdict
from functools import partial
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.pca_ia_continuous import (
    ALPHAS, CLOCKS, DOWNCROSS_REARMED, AlarmPolicy, ScoredStream, _runs, covered_onsets,
    evaluate_recording, exposure_maxima, match_onsets, policy_alarms, strict_cutoff, summarize,
)
from experiments.pca_ia_hapt_bridge import lag_windows
from experiments.pca_ia_pamap2_coverage import TRIADS, _features, bin_samples, common_support
from experiments.pca_ia_real_next import _onsets, feature_segments, fit_pca
from experiments.pca_ia_recordings import iter_hai, iter_hapt, iter_pamap2
from experiments.pca_ia_risk_study import _quiet, _quiet_blocks
from experiments.robust_hapt_contrast import fit_contrast
from experiments.task_robust_eegmmidb import EEGMMIDB_CLOCK, eegmmidb_annotations, iter_eegmmidb
from experiments.task_robust_mhealth import MOTION_ACC, iter_mhealth, mhealth_annotations
from experiments.task_robust_temporal import fit_difference_logit, fit_temporal
from jepadrift.pipelines import save_fair_csv


DIMENSION = 4
EPS = 1e-12
LOADERS = {"HAPT": iter_hapt, "MHEALTH": iter_mhealth, "HAI": iter_hai, "PAMAP2": iter_pamap2,
           "EEGMMIDB": iter_eegmmidb}
PAMAP2_INPUTS = {"COMPLETE_27": (np.arange(27), 1.), "ACC_9_AVAILABLE_80": (TRIADS[:, 0].ravel(), .8)}


def crop_distance(parts, window, spherical, *, weights=None):
    """Score consecutive nonoverlapping crops at the latest observation of the second crop."""
    burn = 2 * window - 1
    chunks = []
    if weights is not None:
        weights = np.asarray(weights, dtype=float)
        if weights.ndim != 1 or not np.isfinite(weights).all():
            raise ValueError("crop-distance weights must form a finite vector")
    for run, (times, z) in enumerate(parts):
        if z.ndim != 2 or len(z) != max(0, len(times) - window + 1) or not np.isfinite(z).all():
            raise ValueError("crop coordinates must be finite and aligned to the original run")
        if spherical:
            z = z / np.maximum(np.linalg.norm(z, axis=1, keepdims=True), EPS)
        index = np.arange(len(times))
        score = np.full(len(times), -np.inf)
        squared = np.square(z[window:] - z[:-window])
        score[burn:] = squared.sum(axis=1) if weights is None else squared @ weights
        chunks.append((times, score, index >= burn, np.full(len(times), run), index))
    if not chunks:
        return ScoredStream(*(np.empty(0, dtype=t) for t in (float, float, bool, int, int)))
    return ScoredStream(*(np.concatenate(column) for column in zip(*chunks, strict=True)))


def fit_maps(fit_raw, window, *, rearm_study=False, primary_only=False):
    """Freeze raw, analytic and matched learned maps using only FIT samples and triplets.

    ``primary_only`` keeps only the leading raw PCA crop mean and the learned aligned linear map
    with its adjacent-shuffled counterpart, each at rank DIMENSION.
    """
    location, scale, basis = fit_pca(np.concatenate(fit_raw))
    fit = [(x - location) / scale for x in fit_raw]
    crop_maps = {}
    mean_maps = {"RAW_HEAD_MEAN": basis[:, :DIMENSION]}
    schedule = [("CONTRAST_LINEAR", 300, False)]
    if primary_only:
        schedule.append(("SHUFFLED_LINEAR", 300, True))
    elif not rearm_study:
        crop_center, temporal, _, _ = fit_temporal(fit, window, DIMENSION)
        whitened = temporal["LAG_PCA"]
        lag_axes = whitened / np.linalg.norm(whitened, axis=0)
        crop_maps.update(LAG_PCA=(lag_axes, -crop_center @ lag_axes),
                         LAG_WHITENED=(whitened, -crop_center @ whitened),
                         NEAR_FAR_EIGEN=(temporal["NEAR_FAR_EIGEN"], -crop_center @ temporal["NEAR_FAR_EIGEN"]))
        spread = np.linspace(0, len(location) - 1, DIMENSION, dtype=int)
        mean_maps.update(RAW_SPREAD_MEAN=basis[:, spread], RAW_FULL_MEAN=np.eye(len(location)))
        schedule.extend((("UNTRAINED_LINEAR", 0, False), ("SHUFFLED_LINEAR", 300, True)))
    for name, steps, shuffle in schedule:
        model = fit_contrast(fit, DIMENSION, window=window, steps=steps, arms=("CONTRAST_LINEAR",),
                             shuffle_adjacent=shuffle)
        layer = model.encoders["CONTRAST_LINEAR"][1]
        crop_maps[name] = (layer.weight.detach().double().numpy().T, layer.bias.detach().double().numpy())
    return location, scale, mean_maps, crop_maps


def crop_coordinates(segments, window, transforms):
    """Apply each frozen map to the same causal crop support."""
    location, scale, mean_maps, crop_maps = transforms
    parts = {name: [] for name in (*mean_maps, *crop_maps)}
    for times, raw in segments:
        crops = lag_windows((raw - location) / scale, window)
        mean = crops.mean(axis=1)
        flat = crops.reshape(len(crops), window * len(location))
        for name, matrix in mean_maps.items():
            parts[name].append((times, mean @ matrix))
        for name, (matrix, bias) in crop_maps.items():
            parts[name].append((times, flat @ matrix + bias))
    return parts


def score_segments(segments, window, transforms, *, direct_weights=None):
    """Score each frozen map with both radial and unit-sphere geometry."""
    parts = crop_coordinates(segments, window, transforms)
    if direct_weights is not None:
        chunks = parts["LAG_WHITENED"]
        return {("LAG_WHITENED", "EUCLIDEAN"): crop_distance(chunks, window, False),
                ("LAG_LOGISTIC", "EUCLIDEAN"): crop_distance(chunks, window, False, weights=direct_weights)}
    return {(name, geometry): crop_distance(chunks, window, geometry == "SPHERE")
            for name, chunks in parts.items() for geometry in ("EUCLIDEAN", "SPHERE")}


def match_covariance_spectrum(source, target):
    """Rescale source principal axes to the target spectrum while preserving the source mean."""
    source, target = np.asarray(source, dtype=float), np.asarray(target, dtype=float)
    if (source.ndim != 2 or source.shape != target.shape or min(source.shape) < 2
            or not np.isfinite(source).all() or not np.isfinite(target).all()):
        raise ValueError("spectrum matching needs finite aligned crop matrices")
    source_eigenvalues, axes = np.linalg.eigh(np.cov(source, rowvar=False))
    eigenvalues = np.linalg.eigvalsh(np.cov(target, rowvar=False))
    if min(source_eigenvalues[0], eigenvalues[0]) <= 0:
        raise ValueError("spectrum matching requires full-rank FIT covariance matrices")
    mapping = (axes * np.sqrt(eigenvalues / source_eigenvalues)) @ axes.T
    location = source.mean(axis=0)
    return mapping, location - location @ mapping


def average_lag_weights(weights, window):
    """Keep the spatial map of a constant crop and assign it uniform lag weights."""
    by_lag = weights.reshape(window, -1, weights.shape[-1])
    return np.tile(by_lag.mean(axis=0), (window, 1))


def run(dataset, archive, output, *, rearm_study=False, direct_study=False, analytic_study=False,
        horizon_study=False, spectrum_study=False, sensor_study=False, lag_ablation=False, pooled_study=False):
    """Evaluate fixed-role crop comparisons with matched support and CAL-only thresholds."""
    load = LOADERS[dataset]
    if dataset == "EEGMMIDB":
        hz, window, block, horizon = EEGMMIDB_CLOCK
    else:
        hz, window, block, horizons = CLOCKS.get(dataset, CLOCKS["HAPT"])
        horizon = horizons[1]
    cooldown_grid = {"HAPT": (1., 2.), "HAI": (30., 60.)}
    if rearm_study and dataset not in cooldown_grid:
        raise ValueError("the rearm study has frozen policies for HAPT and HAI only")
    if direct_study and (rearm_study or dataset not in ("HAPT", "MHEALTH")):
        raise ValueError("the direct study uses the fixed HAPT or MHEALTH clock without a rearm study")
    if analytic_study and (rearm_study or direct_study or dataset not in ("HAPT", "HAI")):
        raise ValueError("the analytic study uses the original HAPT or HAI clock")
    if horizon_study and (rearm_study or direct_study or analytic_study or dataset not in ("MHEALTH", "PAMAP2")):
        raise ValueError("the horizon study uses frozen MHEALTH or PAMAP2 scores")
    spectrum_control = spectrum_study or lag_ablation
    crop_controls = sum((spectrum_study, lag_ablation, pooled_study))
    control_datasets = ("HAPT", "MHEALTH") if pooled_study else ("HAPT",)
    if crop_controls and (dataset not in control_datasets or any((rearm_study, direct_study, analytic_study, horizon_study))
                          or crop_controls != 1):
        raise ValueError("crop controls use one fixed study and its original dataset clock")
    if sensor_study:
        if dataset != "MHEALTH" or any((rearm_study, direct_study, analytic_study, horizon_study, crop_controls)):
            raise ValueError("the sensor study uses the original MHEALTH clock")
        load = partial(iter_mhealth, motion=True)
    alphas = (.05,) if rearm_study or horizon_study or crop_controls or sensor_study else ALPHAS
    evaluation_horizons = horizons if horizon_study else (horizon,)
    alarm_policies = [DOWNCROSS_REARMED]
    if rearm_study:
        alarm_policies.extend(
            AlarmPolicy(f"DOWNCROSS_{delay:g}S", True, delay) for delay in cooldown_grid[dataset])

    def feature_inputs(record):
        if dataset == "EEGMMIDB":
            segments = list(_runs([(record.timestamps, record.values)], 1 / hz))
            return segments, {"DEFAULT": segments}
        if dataset != "PAMAP2":
            segments = list(_runs(feature_segments(record, hz), 1 / hz))
            if sensor_study:
                acc = [(times, values[:, MOTION_ACC]) for times, values in segments]
                return segments, {"ACCEL_9": acc, "MOTION_21": segments}
            return segments, {"DEFAULT": segments}
        raw = list(bin_samples(record.timestamps, record.values, record.rate_hz, hz))
        return raw, {key: _features(raw, axes, floor)[0] for key, (axes, floor) in PAMAP2_INPUTS.items()}

    fit = defaultdict(list)
    for record in load(archive, "FIT"):
        _, feature_policies = feature_inputs(record)
        for key, segments in feature_policies.items():
            fit[key].extend(x for _, x in segments)
    direct_weights = None
    if direct_study or analytic_study:
        inputs = fit["DEFAULT"]
        center, scale, _ = fit_pca(np.concatenate(inputs))
        standardized = [(x - center) / scale for x in inputs]
        crop_center, temporal, _, _ = fit_temporal(standardized, window, DIMENSION, include_sfa=analytic_study)
        maps = {"LAG_WHITENED": temporal["LAG_PCA"]}
        if direct_study:
            direct_weights, intercept, pairs, ridge = fit_difference_logit(standardized, window, maps["LAG_WHITENED"])
        else:
            maps.update(NEAR_FAR_EIGEN=temporal["NEAR_FAR_EIGEN"], SFA_RIDGE=temporal["SFA_RIDGE"])
        transforms = {"DEFAULT": (center, scale, {}, {name: (matrix, -crop_center @ matrix) for name, matrix in maps.items()})}
    else:
        transforms = {key: fit_maps(inputs, window, rearm_study=rearm_study or horizon_study or lag_ablation or pooled_study,
                                    primary_only=spectrum_study or sensor_study or dataset == "EEGMMIDB")
                      for key, inputs in fit.items()}
    if spectrum_control:
        location, scale, _, maps = transforms["DEFAULT"]
        crops = np.concatenate([lag_windows((x - location) / scale, window) for x in fit["DEFAULT"]])
        flat = crops.reshape(len(crops), window * len(location))
        aligned, aligned_bias = maps["CONTRAST_LINEAR"]
        if lag_ablation:
            name, matrix, bias = "CONTRAST_UNIFORM_LAGS", average_lag_weights(aligned, window), aligned_bias
        else:
            name = "SHUFFLED_MATCHED_SPECTRUM"
            matrix, bias = maps["SHUFFLED_LINEAR"]
        control, target = flat @ matrix + bias, flat @ aligned + aligned_bias
        mapping, offset = match_covariance_spectrum(control, target)
        if lag_ablation:
            offset += target.mean(axis=0) - control.mean(axis=0)
        maps[name] = (matrix @ mapping, bias @ mapping + offset)
    if pooled_study:
        location, scale, _, maps = transforms["DEFAULT"]
        inputs = [(x - location) / scale for x in fit["DEFAULT"]]
        model = fit_contrast(inputs, DIMENSION, window=window, arms=("CONTRAST_LINEAR",), pool_lags=True)
        layer = model.encoders["CONTRAST_LINEAR"][-1]
        weight = layer.weight.double().numpy().T / window
        maps["CONTRAST_TRAINED_ON_CROP_MEAN"] = (np.tile(weight, (window, 1)), layer.bias.double().numpy())
    if dataset == "PAMAP2":
        retained = {"NEAR_FAR_EIGEN", "CONTRAST_LINEAR", "SHUFFLED_LINEAR"}
        transforms = {key: (center, scale, {"RAW_HEAD_MEAN": means["RAW_HEAD_MEAN"]},
                            {name: matrix for name, matrix in maps.items() if name in retained})
                      for key, (center, scale, means, maps) in transforms.items()}

    def identify(arm, policy):
        name, geometry, *coverage = arm
        result = dict(arm=name, geometry=geometry)
        if coverage:
            result.update(input_policy=coverage[0], support=coverage[1])
        if rearm_study:
            result.update(cooldown_s=policy.cooldown_s)
        return result

    def prepared(role):
        for record in load(archive, role):
            if dataset == "MHEALTH":
                onsets, direct, quiet = mhealth_annotations(record)
                counts = dict(direct_activity_starts=int(direct.sum()))
            elif dataset == "EEGMMIDB":
                onsets, counts, quiet = eegmmidb_annotations(record)
            else:
                onsets, quiet = _onsets(record, dataset), _quiet(record, dataset)
                counts = dict(direct_activity_starts=0)
            blocks, policies = feature_inputs(record)
            if dataset == "PAMAP2":
                native = {(*arm, key): stream for key, segments in policies.items()
                          for arm, stream in score_segments(segments, window, transforms[key]).items()}
                common = common_support(native, 1 / hz)
                streams = {(*arm, "NATIVE"): (stream, stream) for arm, stream in native.items()}
                streams.update({(*arm, "COMMON"): (stream, native[arm]) for arm, stream in common.items()})
            elif sensor_study:
                streams = {(*arm, key, "COMMON"): (stream, stream) for key, segments in policies.items()
                           for arm, stream in score_segments(segments, window, transforms[key]).items()}
            else:
                scored = score_segments(policies["DEFAULT"], window, transforms["DEFAULT"], direct_weights=direct_weights)
                streams = {arm: (stream, stream) for arm, stream in scored.items()
                           if not rearm_study or arm[1] == "EUCLIDEAN"}
            yield record, onsets, counts, quiet, _quiet_blocks(blocks, quiet, block), streams

    maxima_fit = defaultdict(list)
    cal = list(prepared("CAL"))
    for _, _, _, _, blocks, streams in cal:
        for arm, (stream, _) in streams.items():
            maxima, n = exposure_maxima(stream.times, stream.score, blocks)
            maxima_fit[arm].extend(maxima[n > 0])
    cutoffs = {(arm, alpha): strict_cutoff(samples, alpha)[0]
               for arm, samples in maxima_fit.items() for alpha in alphas}
    rows, totals = [], defaultdict(list)
    for role, records in (("CAL", cal), ("HOLD", prepared("HOLD")), ("EVAL", prepared("EVAL"))):
        for record, onsets, counts, quiet, blocks, streams in records:
            elapsed = (record.elapsed_s if dataset == "EEGMMIDB" else
                       float(record.timestamps[-1] - record.timestamps[0] + 1 / record.rate_hz))
            for arm, (stream, source) in streams.items():
                maxima, supported = exposure_maxima(stream.times, stream.score, blocks)
                quiet_count = int((supported > 0).sum())
                active_blocks = blocks[supported > 0]
                for alpha in alphas:
                    cutoff = cutoffs[arm, alpha]
                    observed = int((maxima > cutoff).sum())
                    for policy in alarm_policies:
                        alarms = policy_alarms(source, cutoff, policy)
                        if source is not stream:
                            alarms = alarms[np.isin(alarms, stream.times)]
                        emitted = int(np.count_nonzero(np.searchsorted(alarms, active_blocks[:, 1], "right") >
                                                       np.searchsorted(alarms, active_blocks[:, 0], "left")))
                        for evaluation_horizon in evaluation_horizons:
                            measures = evaluate_recording(stream, alarms, onsets, evaluation_horizon, 1 / hz, elapsed, quiet)
                            if dataset == "EEGMMIDB":
                                covered = covered_onsets(stream, onsets, evaluation_horizon)
                                hit = match_onsets(onsets[covered], alarms, evaluation_horizon) >= 0
                                kinds = record.event_labels[np.searchsorted(record.event_onsets, onsets)][covered]
                                for label in ("T1", "T2"):
                                    mask = kinds == label
                                    measures[f"covered_{label.lower()}"] = int(mask.sum())
                                    measures[f"matched_covered_{label.lower()}"] = int((mask & hit).sum())
                            totals[role, arm, alpha, policy, evaluation_horizon].append(
                                (quiet_count, observed, emitted, counts, measures))
                            rows.append(dict(role=role, recording=record.unit_id, subject=record.subject_id,
                                             **identify(arm, policy), alpha=alpha, cutoff=cutoff,
                                             quiet_blocks=quiet_count, quiet_above=observed, quiet_emitted=emitted,
                                             **counts, **summarize([measures])))
    summaries = []
    for (role, arm, alpha, policy, _), items in totals.items():
        blocks, above, emitted, counts, measures = zip(*items, strict=True)
        n = sum(blocks)
        width = len(transforms["DEFAULT"][0]) if arm[0] == "RAW_FULL_MEAN" else DIMENSION
        summaries.append(dict(role=role, **identify(arm, policy), dimension=width, alpha=alpha,
                              cutoff=cutoffs[arm, alpha], cal_blocks=len(maxima_fit[arm]), quiet_blocks=n,
                              quiet_risk=sum(above) / n if n else np.nan,
                              quiet_emission_risk=sum(emitted) / n if n else np.nan,
                              **{key: sum(c[key] for c in counts) for key in counts[0]},
                              **summarize(list(measures))))
    output.mkdir(parents=True, exist_ok=True)
    prefix = ("a0_crop_mean" if pooled_study else "a2_sensors" if sensor_study else
              "a0_lag_ablation" if lag_ablation else "a0_spectrum" if spectrum_study else
              "a2_horizon" if horizon_study else "a1_analytic" if analytic_study else
              "d_direct" if direct_study else "d_rearm" if rearm_study else "a0")
    if direct_study:
        save_fair_csv(pd.DataFrame(dict(coordinate=np.arange(1, DIMENSION + 1), coefficient=direct_weights,
                                       intercept=intercept, fit_triplets=pairs, ridge=ridge)),
                      output / f"{prefix}_{dataset.lower()}_fit.csv")
    save_fair_csv(pd.DataFrame(rows), output / f"{prefix}_{dataset.lower()}_recordings.csv")
    save_fair_csv(pd.DataFrame(summaries), output / f"{prefix}_{dataset.lower()}_summary.csv")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=run.__doc__)
    parser.add_argument("dataset", choices=tuple(LOADERS))
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    study = parser.add_mutually_exclusive_group()
    study.add_argument("--rearm-study", action="store_true")
    study.add_argument("--direct-study", action="store_true")
    study.add_argument("--analytic-study", action="store_true")
    study.add_argument("--horizon-study", action="store_true")
    study.add_argument("--spectrum-study", action="store_true")
    study.add_argument("--sensor-study", action="store_true")
    study.add_argument("--lag-ablation", action="store_true")
    study.add_argument("--pooled-study", action="store_true")
    args = parser.parse_args()
    run(args.dataset, args.archive, args.output, rearm_study=args.rearm_study, direct_study=args.direct_study,
        analytic_study=args.analytic_study, horizon_study=args.horizon_study, spectrum_study=args.spectrum_study,
        sensor_study=args.sensor_study, lag_ablation=args.lag_ablation, pooled_study=args.pooled_study)
