"""Measure local current-innovation sensitivity and paired signed response on fresh REF bases."""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from jepadrift.pipelines import save_fair_csv

from . import night_run as night
from .next_a import NAMESPACE
from .next_innovation import ALIGNED, ENCODERS, FULL, HISTORY, PANEL, _features, fit_projection
from .night_source import NightSource
from .temporal import CONTEXT, STATE


REF_NAMESPACE, BASES, EPSILON = 2026121968, 128, 1e-3
RANKS, INTENSITIES, ANCHOR_RIDGE = (4, 8), (.05, .125), .1
SUPPORTS = ('HEAD', 'TAIL', 'DIFFUSE')


def paired_effect(paths, offsets, represent):
    """Evaluate minus/plus perturbations of only the final raw observation."""
    n, days, p = paths.shape
    offsets = np.asarray(offsets, dtype=np.float64)
    if offsets.ndim != 2 or offsets.shape[1] != p or not np.isfinite(offsets).all() or not n or not days:
        raise ValueError('perturbations need finite raw directions and nonempty paths')
    shape = n, len(offsets), 2
    paired = np.broadcast_to(paths[:, None, None], (*shape, days, p)).copy()
    paired[:, :, 0, -1] -= offsets
    paired[:, :, 1, -1] += offsets
    mapped = represent(paired.reshape(-1, days, p))
    result = {}
    for key, values in mapped.items():
        rows = np.asarray(values).reshape(*shape, -1)
        if not np.isfinite(rows).all():
            raise ValueError(f'nonfinite response for {key}')
        result[key] = (rows[:, :, 1] - rows[:, :, 0]) / 2
    return result


def signed_proxy(effects):
    """Estimate half the squared mean response with independent cross-products."""
    e = np.asarray(effects, dtype=np.float64)
    if e.ndim != 2 or len(e) < 4 or len(e) % 2 or not np.isfinite(e).all():
        raise ValueError('need an even number of at least four finite response rows')
    a, b = np.split(e, 2)
    pairs = .5 * np.einsum('nd,nd->n', a, b)
    return float(pairs.mean()), float(pairs.std(ddof=1) / np.sqrt(len(pairs)))


def gaussian_projection_kl(matrix, white_delta):
    """Return exact KL of an equal-covariance Gaussian location shift under a fixed linear map."""
    dz = matrix @ white_delta
    return .5 * float(dz @ np.linalg.solve(matrix @ matrix.T, dz))


def _anchor(inputs, targets):
    x, y = inputs.flatten(0, 1), targets.flatten(0, 1)
    eye = torch.eye(x.shape[-1], dtype=x.dtype, device=x.device)
    weights = torch.linalg.solve(x.mT @ x + ANCHOR_RIDGE * len(x) * eye, x.mT @ y)
    project, _ = fit_projection(inputs @ weights, targets.shape[-1])
    return lambda values: project(values @ weights)


def _maps(train, input_transform):
    projectors, linear = {}, {}
    device = train[FULL].device
    delta_rows = torch.as_tensor(input_transform.T, dtype=torch.float64, device=device)
    zero = torch.zeros_like(delta_rows[:1])

    def add(source, arm, rank, tail=False):
        project, _ = fit_projection(train[source], rank, tail=tail)
        projectors[arm, rank] = lambda features: project(features[source])
        if source == FULL:
            linear[arm, rank] = (project(delta_rows) - project(zero)).mT.cpu().numpy()
        return project

    raw_width = train[FULL].shape[-1]
    add(FULL, FULL, raw_width)
    add(ALIGNED, 'ALIGNED_FULL', STATE)
    white_raw, _ = fit_projection(train[FULL], raw_width)
    state_maps = {arm: fit_projection(train[arm], STATE)[0] for arm in (ALIGNED, HISTORY)}
    for rank in RANKS:
        raw_head = add(FULL, 'RAW_HEAD', rank)
        add(FULL, 'RAW_TAIL', rank, tail=True)
        for encoder in ENCODERS:
            add(encoder, encoder, rank)
        for arm, white_state in state_maps.items():
            inputs = torch.cat((white_raw(train[FULL]), white_state(train[arm])), dim=-1)
            anchor = _anchor(inputs, raw_head(train[FULL]))
            projectors[f'ANCHORED_{arm}', rank] = (
                lambda features, source=arm, state=white_state, fit=anchor:
                fit(torch.cat((white_raw(features[FULL]), state(features[source])), dim=-1)))
    return projectors, linear


@torch.no_grad()
def run(output, device, fixed_run):
    """Use existing encoders and compare independent REF responses without tuning or alarm fitting."""
    night._configure(device)
    panel = night.Panel.build(night.F3, PANEL, device, namespace=NAMESPACE, historical=False)
    common = panel.data.common
    if np.any(common.coefficient):
        raise ValueError('the retention diagnostic requires the original fixed TRAIN mean')
    source = NightSource(night.F3, PANEL, REF_NAMESPACE)
    ref = source.draw('REF', BASES, CONTEXT)
    sources = dict(_features(panel, fixed_run))
    needed = {name: sources[name] for name in (*ENCODERS, FULL, HISTORY)}

    def features(raw):
        batch = panel.batch(raw)
        return {key: function(batch) for key, function in needed.items()}

    root = np.linalg.cholesky(source.mean_covariance())
    maps, linear = _maps(features(panel.data.raw), root / common.scale[:, None])

    def represent(raw):
        x = features(raw)
        return {key: project(x)[:, -1].cpu().numpy() for key, project in maps.items()}

    jacobians = {key: value.swapaxes(-1, -2) / EPSILON
                 for key, value in paired_effect(ref, EPSILON * root.T, represent).items()}
    for key, matrix in linear.items():
        np.testing.assert_allclose(jacobians[key], np.broadcast_to(matrix, jacobians[key].shape), atol=1e-9, rtol=1e-8)
    cases = [(support, j) for support in SUPPORTS for j in INTENSITIES]
    deltas = np.stack([source.delta(j, support) for support, j in cases])
    white_deltas = np.linalg.solve(root, deltas.T).T
    effects = paired_effect(ref, deltas, represent)
    identity = dict(generator=night.F3, panel=PANEL, train_namespace=NAMESPACE, ref_namespace=REF_NAMESPACE,
                    ref_bases=BASES, window_length=CONTEXT, step_ref_white=EPSILON)
    spectral, sensitivity = [], []
    for key, derivative in jacobians.items():
        arm, rank = key
        base = dict(identity, arm=arm, rank_budget=rank, analytic_linear=key in linear)
        s = np.linalg.svd(derivative, compute_uv=False)
        ranks = (s > 1e-4 * s[:, :1]).sum(axis=1)
        for idx, values in enumerate(s.T, 1):
            low, median, high = np.quantile(values, (.10, .50, .90))
            spectral.append(dict(base, singular_index=idx, q10=low, median=median, q90=high,
                                 numeric_rank_median=float(np.median(ranks))))
        for i, (support, intensity) in enumerate(cases):
            delta = white_deltas[i]
            local = derivative @ delta
            proxy, se = signed_proxy(effects[key][:, i])
            exact = gaussian_projection_kl(linear[key], delta) if key in linear else np.nan
            sensitivity.append(dict(base, support=support, gaussian_reference_j=intensity,
                                    gaussian_projected_kl=exact, gaussian_retention=exact / intensity,
                                    local_mean_square_gain=float(np.mean(np.sum(local**2, axis=1)) / (2 * intensity)),
                                    signed_response_proxy=proxy, proxy_se=se,
                                    proxy_lo95=proxy - 1.96 * se, proxy_hi95=proxy + 1.96 * se))
    output.mkdir(parents=True, exist_ok=True)
    save_fair_csv(pd.DataFrame(spectral), output / 'l4_jacobian_spectrum.csv')
    save_fair_csv(pd.DataFrame(sensitivity), output / 'l4_retention.csv')


def main(argv=None):
    """Run the fresh REF diagnostic from existing pretext checkpoints."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cuda')
    parser.add_argument('--fixed-run', type=Path, required=True)
    args = parser.parse_args(argv)
    fixed, output = args.fixed_run.resolve(), args.output.resolve()
    if not args.fixed_run.is_absolute() or not fixed.is_dir() or fixed == output or fixed in output.parents:
        parser.error('use an absolute prior receipt path and a separate output directory')
    run(output, args.device, fixed)


if __name__ == '__main__':
    main()
