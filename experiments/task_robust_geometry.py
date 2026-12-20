import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.pca_ia_continuous import CLOCKS, _runs
from experiments.pca_ia_real_next import feature_segments
from experiments.pca_ia_recordings import iter_hapt
from experiments.task_robust_crop import crop_coordinates, crop_distance, fit_maps
from jepadrift.pipelines import save_fair_csv


RAW = 'RAW_HEAD_MEAN'


def radial_squared(z, window):
    """Return the squared radial difference of consecutive disjoint crops."""
    radius = np.linalg.norm(z, axis=1)
    return np.square(radius[window:] - radius[:-window])


def centered_distance(x):
    """Double-center the pairwise distances of a scalar sequence."""
    distance = np.abs(x[:, None] - x)
    mean = distance.mean(axis=0)
    return distance - mean[:, None] - mean + mean.mean()


def distance_correlation(a, b):
    """Return the biased sample distance correlation of two centered distance matrices."""
    scale = np.linalg.norm(a) * np.linalg.norm(b)
    return np.sqrt(np.clip(np.sum(a * b) / scale, 0, 1)) if scale else np.nan


def run(archive, output):
    """Diagnose the frozen HAPT crop maps on FIT and DEV."""
    hz, window, *_ = CLOCKS['HAPT']
    segments = {
        role: [segment for record in iter_hapt(archive, role)
               for segment in _runs(feature_segments(record, hz), 1 / hz)]
        for role in ('FIT', 'DEV')
    }
    transforms = fit_maps([x for _, x in segments['FIT']], window, primary_only=True)
    _, _, mean_maps, crop_maps = transforms
    rows = []
    for role, inputs in segments.items():
        parts = crop_coordinates(inputs, window, transforms)
        pairs = {}
        for name, chunks in parts.items():
            radial = np.concatenate([radial_squared(z, window) for _, z in chunks])
            euclidean = crop_distance(chunks, window, False)
            sphere = crop_distance(chunks, window, True)
            pairs[name] = radial, euclidean.score[euclidean.supported], sphere.score[sphere.supported]
        size = len(pairs[RAW][0])
        if size < 2:
            raise ValueError(f'not enough {role} crop pairs: {size}')
        sample = np.linspace(0, size - 1, min(size, 512), dtype=int)
        raw_euclidean, raw_sphere = (centered_distance(x[sample]) for x in pairs[RAW][1:])
        for name, (radial, euclidean, sphere) in pairs.items():
            z = np.concatenate([z for _, z in parts[name]])
            variance = np.square(np.linalg.svd(z - z.mean(axis=0), compute_uv=False))
            positive = variance[variance > 0]
            probability = positive / positive.sum()
            energy = euclidean.sum()
            radial_share = np.clip(radial.sum() / energy, 0, 1) if energy else np.nan
            effective_rank = np.exp(-np.dot(probability, np.log(probability))) if probability.size else 0.
            sphere_distance = centered_distance(sphere[sample])
            euclidean_distance = centered_distance(euclidean[sample])
            rows.append(dict(role=role, map=name, dimension=z.shape[1], crop_pairs=size,
                             distance_correlation_pairs=len(sample), radial_share=radial_share,
                             angular_share=1 - radial_share,
                             effective_rank=effective_rank,
                             euclidean_vs_sphere_dcor=distance_correlation(euclidean_distance, sphere_distance),
                             euclidean_vs_raw_dcor=distance_correlation(euclidean_distance, raw_euclidean),
                             sphere_vs_raw_dcor=distance_correlation(sphere_distance, raw_sphere)))
    weights = {RAW: np.broadcast_to(mean_maps[RAW] / window, (window, *mean_maps[RAW].shape)),
               **{name: matrix.reshape(window, -1, matrix.shape[1]) for name, (matrix, _) in crop_maps.items()}}
    lags = []
    for name, matrix in weights.items():
        energy = np.square(matrix).sum(axis=(1, 2))
        uniform_lag_fraction = np.square(matrix.sum(axis=0)).sum() / (window * energy.sum())
        lags.extend(dict(map=name, lag_bins=window - i - 1, energy_fraction=fraction,
                         uniform_lag_fraction=uniform_lag_fraction)
                    for i, fraction in enumerate(energy / energy.sum()))
    save_fair_csv(pd.DataFrame(rows), output / 'a0_geometry.csv')
    save_fair_csv(pd.DataFrame(lags), output / 'a0_geometry_lags.csv')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='FIT/DEV HAPT crop geometry')
    parser.add_argument('archive', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    run(args.archive, args.output)
