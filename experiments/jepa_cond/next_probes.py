import argparse
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd
import torch

from jepadrift.pipelines import save_fair_csv

from . import night_run as night
from .audit_metrics import paired_contrast
from .next_a import NAMESPACE
from .next_b import METHODS, fixed_training, load_fixed
from .temporal import CONTEXT, TARGET, history


RIDGE, CHUNK = .01, 1024
PRIVILEGED = 'KNOWN_FILTER_POSTERIOR'


def _future_mean(values):
    prefix = np.pad(values.cumsum(axis=1), ((0, 0), (1, 0), (0, 0)))
    return (prefix[:, CONTEXT + TARGET:] - prefix[:, CONTEXT:-TARGET]) / TARGET


def _targets(panel, raw, transform):
    common = panel.data.common
    white = common.residual(raw) @ transform
    size = white.shape[-1]
    first, second = np.split(white**2, [size // 2], axis=-1)
    groups = np.stack((first.mean(axis=-1), second.mean(axis=-1)), axis=-1)
    i, j = np.triu_indices(size, k=1)
    predicted, _ = panel.source.oracle_filter(raw, common.scale)
    posterior = predicted[:, CONTEXT:raw.shape[1] - TARGET + 1, 1:]
    return {'PCA_GROUP_ENERGIES': _future_mean(groups), 'PCA_OFF_DIAGONAL': _future_mean(white[..., i] * white[..., j]),
            PRIVILEGED: posterior}


def _standardize(train, valid):
    mean = train.mean(axis=(0, 1))
    scale = train.std(axis=(0, 1))
    scale = np.where(scale > 1e-8, scale, 1.)
    return (train - mean) / scale, (valid - mean) / scale


def _probe(states, valid_states, targets, valid_targets):
    x, y = states.reshape(-1, states.shape[-1]), targets.reshape(-1, targets.shape[-1])
    ridge = RIDGE * len(x) * np.eye(x.shape[-1])
    coefficients = np.linalg.solve(x.T @ x + ridge, x.T @ y)
    validation_error = np.square(valid_states @ coefficients - valid_targets).mean(axis=(1, 2))
    return validation_error


@torch.no_grad()
def encode_contexts(encoder, normalized, *, tail=1):
    """Encode each complete past window, optionally reserving days for a future target."""
    days = normalized.shape[1] - tail + 1 - CONTEXT
    if days < 1 or len(normalized) < 1 or tail < 1:
        raise ValueError('frozen encoding needs a complete past and a positive target width')
    chunks = torch.arange(len(normalized) * days, device=normalized.device).split(CHUNK)
    values = [encoder(history(normalized, index // days, CONTEXT + index % days)) for index in chunks]
    return torch.cat(values).reshape(len(normalized), days, -1)


def _states(encoder, raw, panel):
    normalized = torch.as_tensor(raw / panel.data.common.scale, dtype=torch.float64, device=panel.data.device)
    return encode_contexts(encoder, normalized, tail=TARGET).double().cpu().numpy()


def run(fixed_run, device, output):
    """Probe each frozen encoder before and after the shared 800-update QML phase."""
    night._configure(device)
    seed, generator = 101, night.F3
    fixed = fixed_training(fixed_run, generator, 0, seed)
    panel = night.Panel.build(generator, 0, device, namespace=NAMESPACE, historical=False)
    raw_train, raw_valid = panel.data.raw, panel.valid
    values, axes = np.linalg.eigh(panel.data.common.covariance)
    transform = axes[:, ::-1] / np.sqrt(values[::-1])
    train_targets, valid_targets = (_targets(panel, raw, transform) for raw in (raw_train, raw_valid))
    targets = {key: _standardize(train, valid_targets[key]) for key, train in train_targets.items()}
    rows = []
    for method in METHODS:
        started = perf_counter()
        model = load_fixed(panel, fixed_run, method, seed, fixed.loc[method, 'qml_step'])
        path = fixed_run / 'artifacts' / 'checkpoints' / f'B_{method}' / f'{generator}_panel0_seed{seed}_pre_qml.pt'
        by_stage = {}
        for stage in ('AFTER_QML', 'BEFORE_QML'):
            if stage == 'BEFORE_QML':
                model.encoder.load_state_dict(torch.load(path, weights_only=True, map_location=panel.data.device))
            train_states, valid_states = _standardize(*(_states(model.encoder, raw, panel) for raw in (raw_train, raw_valid)))
            by_stage[stage] = {key: _probe(train_states, valid_states, *pair) for key, pair in targets.items()}
        elapsed = perf_counter() - started
        for stage, probes in by_stage.items():
            for key, errors in probes.items():
                null = np.square(targets[key][1]).mean()
                row = dict(block='B3', method=method, stage=stage, target=key, generator=generator, panel=0, seed=seed,
                           namespace=NAMESPACE, input='frozen causal encoder', state_width=train_states.shape[-1],
                           target_width=targets[key][0].shape[-1], train_paths=len(raw_train), valid_paths=len(raw_valid),
                           ridge=RIDGE, valid_mse=errors.mean(), valid_null_mse=null, valid_r2=1 - errors.mean() / null,
                           elapsed_seconds=elapsed, cohort='NORMAL_VALID', status='COMPLETE',
                           access='PRIVILEGED_KNOWN_PARAMETERS' if key == PRIVILEGED else 'NORMAL_DATA_PROBE')
                if stage == 'AFTER_QML':
                    contrast = paired_contrast(errors, by_stage['BEFORE_QML'][key])
                    if contrast['se'] is not None:
                        contrast['interval'] = 'ASYMPTOTIC_WALD_CONDITIONAL_ON_TRAIN_AND_PANEL'
                    row.update(reference_stage='BEFORE_QML', **contrast)
                rows.append(row)
    output.mkdir(parents=True, exist_ok=True)
    for name, privileged in (('B3_PROBES', False), ('B3_DIAGNOSTICS', True)):
        save_fair_csv(pd.DataFrame([row for row in rows if (row['target'] == PRIVILEGED) == privileged]), output / f'{name}.csv')


def main(argv=None):
    """Read out normal future moments and a separately privileged F3 posterior."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument('--fixed-run', type=Path, required=True)
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cuda')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    run(args.fixed_run, args.device, args.output)


if __name__ == '__main__':
    main()
