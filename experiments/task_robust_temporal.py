import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.linalg import eigh
from scipy.optimize import minimize
from scipy.special import expit

from experiments.pca_ia_hapt_bridge import lag_windows
from experiments.pca_ia_real_next import feature_segments
from experiments.pca_ia_recordings import iter_hai
from experiments.robust_hapt_contrast import triplet_indices
from jepadrift.pipelines import save_fair_csv


def crop_triplets(segments, window):
    """Yield the preceding contrast recipe's FIT triplets within each contiguous run."""
    for values in segments:
        anchors, targets = triplet_indices([len(values)], window)
        for first in range(0, len(anchors), 2048):
            last = min(first + 2048, len(anchors))
            right = targets[last - 1, -1] + window
            crops = lag_windows(values[first:right], window).reshape(right - first - window + 1, -1)
            yield crops[anchors[first:last] - first], crops[targets[first:last] - first]


def fit_temporal(segments, window, dimension, *, include_sfa=False):
    """Fit lag PCA and a near/far generalized eigenmap on identical anchor crops."""
    width = segments[0].shape[1] * window
    if not 1 <= dimension <= width:
        raise ValueError(f"dimension must lie in [1, {width}]")
    anchor_sum = np.zeros(width)
    scatter, adjacent, distant = np.zeros((3, width, width))
    count = 0
    for anchors, targets in crop_triplets(segments, window):
        near, far = (targets - anchors[:, None]).transpose(1, 0, 2)
        anchor_sum += anchors.sum(axis=0)
        scatter += anchors.T @ anchors
        adjacent += near.T @ near
        distant += far.T @ far
        count += len(anchors)
    if not count:
        raise ValueError("FIT has no complete temporal triplets")
    center = anchor_sum / count
    covariance = scatter / count - np.outer(center, center)
    adjacent /= count
    ridge = max(.01 * np.trace(adjacent) / width, 1e-12)
    leading = (width - dimension, width - 1)
    _, pca = eigh(covariance, subset_by_index=leading)
    _, contrast = eigh(distant / count, adjacent + ridge * np.eye(width), subset_by_index=leading)
    maps = {"LAG_PCA": pca[:, ::-1], "NEAR_FAR_EIGEN": contrast[:, ::-1]}
    if include_sfa:
        variance_ridge = max(.01 * np.trace(covariance) / width, 1e-12)
        _, slow = eigh(adjacent, covariance + variance_ridge * np.eye(width), subset_by_index=(0, dimension - 1))
        maps["SFA_RIDGE"] = slow
    return center, {name: v / np.sqrt(np.maximum(np.sum(v * (covariance @ v), axis=0), 1e-12))
                    for name, v in maps.items()}, count, ridge


def fit_difference_logit(segments, window, matrix):
    """Fit balanced temporal-proximity weights for squared differences of frozen coordinates."""
    differences = [np.square((targets - anchors[:, None]) @ matrix)
                   for anchors, targets in crop_triplets(segments, window)]
    if not differences:
        raise ValueError("FIT requires complete temporal triplets")
    pairs = np.concatenate(differences)
    rows = pairs.reshape(-1, matrix.shape[1])
    if not np.isfinite(rows).all():
        raise ValueError("FIT squared differences must be finite")
    peak = np.maximum(rows.max(axis=0), 1e-12)
    scale = np.maximum(peak * np.sqrt(np.mean((rows / peak)**2, axis=0)), 1e-12)
    design = np.column_stack((rows / scale, np.ones(len(rows))))
    sign = np.tile([-1., 1.], len(pairs))
    ridge = .01

    def objective(parameters):
        margin = -sign * (design @ parameters)
        gradient = design.T @ (-sign * expit(margin)) / len(rows)
        gradient[:-1] += ridge * parameters[:-1]
        loss = np.logaddexp(0., margin).mean() + ridge / 2 * np.square(parameters[:-1]).sum()
        return loss, gradient

    result = minimize(objective, np.zeros(design.shape[1]), method="L-BFGS-B", jac=True)
    if not result.success or not np.isfinite(result.x).all():
        raise RuntimeError(f"FIT proximity logit failed: {result.message}")
    return result.x[:-1] / scale, float(result.x[-1]), len(pairs), ridge


def hai_proxy(archive, output):
    """Measure FIT-trained near/far separation on the HAI DEV record at a fixed 30-second crop."""
    fit = [x for record in iter_hai(archive, "FIT") for _, x in feature_segments(record, 1)]
    rows = np.concatenate(fit)
    location, scale = rows.mean(axis=0), rows.std(axis=0)
    scale[scale == 0] = 1
    del rows
    window, dimension = 30, 4
    _, maps, fit_count, ridge = fit_temporal([(x - location) / scale for x in fit], window, dimension)
    results = []
    for record in iter_hai(archive, "DEV"):
        segments = [(x - location) / scale for _, x in feature_segments(record, 1)]
        totals = {name: np.zeros(3) for name in maps}
        count = 0
        for anchors, targets in crop_triplets(segments, window):
            count += len(anchors)
            for name, matrix in maps.items():
                near, far = np.square((targets - anchors[:, None]) @ matrix).sum(axis=2).T
                totals[name] += [near.sum(), far.sum(), (far > near).sum()]
        if not count:
            raise ValueError(f"{record.unit_id} has no DEV triplets")
        for name, total in totals.items():
            near, far, ranking = total / count
            results.append(dict(recording=record.unit_id, arm=name, crop_seconds=window,
                                dimension=dimension, fit_triplets=fit_count, dev_triplets=count,
                                ridge=ridge, mean_near_sq=near, mean_far_sq=far, fraction_far_gt_near=ranking))
    output.parent.mkdir(parents=True, exist_ok=True)
    save_fair_csv(pd.DataFrame(results), output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=hai_proxy.__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    hai_proxy(args.archive, args.output)
