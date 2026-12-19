import argparse
from pathlib import Path

import numpy as np
import torch
from torch import nn

from . import night_run as night
from . import night_train as training
from .next_a import BATCH, NAMESPACE, SCENARIOS, _fit, _forecast, _warmup, publish
from .next_a3 import STATES, _state_providers
from .next_a4 import hmm_arm
from .next_b import fixed_training
from .next_c2 import COUNTS
from .next_emissions import FULL_HMM, full_emission_covariances, full_emission_forecast
from .night_forecasts import GROUPED, valid_qml
from .night_source import NightSource
from .temporal import CONTEXT, STATE, _readout_state


PROFILES = {'standard': 2026121940, 'weak': 2026121941}
PANEL, SEED, STEPS = 0, 101, 400
MIDPOINT, HEAD = 'FULL_EMISSION_MIDPOINT', 'TWO_PROTOTYPE_LOGISTIC'
SUPPORTS = SCENARIOS[:3]
PAIRS = tuple(('ALIGNED_PRE', name) for name in (*STATES, FULL_HMM, MIDPOINT, GROUPED, night.STATIC)
              if name != 'ALIGNED_PRE') + ((FULL_HMM, GROUPED),)


class CodebookGate(nn.Module):
    """Mix two fixed TRAIN emission covariances through a TRAIN-standardized logistic gate."""

    def __init__(self, train_states, emissions):
        super().__init__()
        if train_states.ndim != 3 or train_states.shape[1] <= CONTEXT:
            raise ValueError('gate fit requires TRAIN paths with scored states')
        self.weight = nn.Parameter(train_states.new_zeros(STATE, dtype=torch.float64))
        self.bias = nn.Parameter(self.weight.new_zeros(()))
        scored = _readout_state(train_states[:, CONTEXT:].flatten(0, 1), self)
        bank = torch.as_tensor(emissions, device=scored.device, dtype=scored.dtype).detach().clone()
        if (bank.ndim != 3 or bank.shape[0] != 2 or not bank.shape[-1] or bank.shape[-1] != bank.shape[-2]
                or not torch.isfinite(bank).all() or not torch.allclose(bank, bank.mT, rtol=0, atol=1e-12)):
            raise ValueError('gate requires two finite symmetric emission covariances')
        bank = (bank + bank.mT) / 2
        if torch.linalg.cholesky_ex(bank)[1].any() or torch.equal(bank[0], bank[1]):
            raise ValueError('gate requires distinct positive definite emission covariances')
        spread = scored.std(dim=0, correction=0)
        self.register_buffer('mean', scored.mean(dim=0))
        self.register_buffer('scale', torch.where(spread > spread.max() * 1e-6, spread, 1.))
        self.register_buffer('bank', bank)

    def probability(self, state):
        """Return the weight of the second emission from the frozen TRAIN transform."""
        z = (_readout_state(state, self) - self.mean) / self.scale
        logit = z @ self.weight + self.bias
        if not torch.isfinite(logit).all():
            raise FloatingPointError('nonfinite gate logit')
        return torch.sigmoid(logit)

    def forward(self, state):
        """Return the convex covariance mixture for a batch of past-only states."""
        weight = self.probability(state)[:, None, None]
        return (1 - weight) * self.bank[0] + weight * self.bank[1]


def _store(output, profile):
    return night.Store(output / profile / 'tables', output / profile / 'artifacts')


def run(fixed_run, device, output):
    """Fit on standard F3 once, then calibrate and evaluate each deployment law independently."""
    night._configure(device)
    generator = night.F3
    panel = night.Panel.build(generator, PANEL, device, namespace=NAMESPACE, historical=False)
    fixed = fixed_training(fixed_run, generator, PANEL, SEED)
    train, valid = panel.batch(panel.data.raw), panel.batch(panel.valid)
    target, valid_target = (torch.as_tensor(batch.innovation, device=panel.data.device) for batch in (train, valid))
    grouped_hmm, fitted = hmm_arm(panel)
    bank = full_emission_covariances(train.innovation, fitted)
    hmm = full_emission_forecast(fitted, bank)
    full = night.Arm(FULL_HMM, night.NONE, (night.SPREAD8,), lambda batch: hmm(batch.innovation),
                     info=dict(grouped_hmm.info, head='FULL_GAUSSIAN_EMISSIONS',
                               valid_qml=valid_qml(valid.innovation, hmm(valid.innovation))))
    midpoint = bank.mean(axis=0)
    constant = night.Arm(MIDPOINT, night.NONE, (night.SPREAD8,),
                         lambda batch: np.broadcast_to(midpoint, (*batch.innovation.shape[:2], *midpoint.shape)).copy(),
                         info=dict(input='constant', head='EQUAL_WEIGHT_EMISSIONS', fit_namespace=NAMESPACE,
                                   valid_qml=valid_qml(valid.innovation, midpoint)))
    ewma, = night.tuned_arms(panel, (GROUPED,))
    arms = [night.Arm(night.STATIC, night.NONE, (night.SPREAD8,), night.static_forecast(panel)),
            *(_warmup(panel, arm) for arm in (ewma, full, constant))]
    rng = training.stream_generator(panel.data.source, SEED, 'qml')
    batches = training.draw_batches(rng, len(train.raw), train.raw.shape[1], STEPS, BATCH, 1)
    batches = tuple(torch.as_tensor(index, device=panel.data.device) for index in batches)
    training_rows = []
    for name, provider in _state_providers(panel, fixed_run, fixed, SEED, train):
        states, valid_states = provider(train), provider(valid)
        gate = CodebookGate(states, bank)
        marks, best, qml = _fit(gate, gate, states, target, valid_states, valid_target, batches)
        training_rows.extend(dict(arm=name, selected=row['updates'] == best, **row) for row in marks)
        info = dict(input=name, head=HEAD, base=night.STATIC, state_width=STATE,
                    fit_namespace=NAMESPACE, fit_updates=STEPS, selected_updates=best,
                    valid_qml=qml, fit_wall_seconds=marks[-1]['elapsed_seconds'])
        arms.append(night.Arm(name, night.SELECTED, (night.SPREAD8,), _forecast(panel, provider, name, gate), info=info))

    pairs = night.resolve_pairs(arms, [(a, night.SPREAD8, b, night.SPREAD8) for a, b in PAIRS])
    for profile, namespace in PROFILES.items():
        panel.source = NightSource(generator, PANEL, namespace, f3_profile=profile)
        block = night.Block(_block(profile), (generator,), (PANEL,), (SEED,))
        cell = night._cell(block, 'PILOT_512', panel, SEED)
        store = _store(output, profile)
        if profile == 'standard':
            store.upsert('TRAINING.csv', [dict(cell, **row) for row in training_rows],
                         ('namespace', 'panel', 'seed', 'arm', 'updates'))
        night.evaluate(panel, cell, arms, SUPPORTS, pairs, COUNTS, store, alphas=(night.MAIN_ALPHA,))


def _block(profile):
    return f'P0_CODEBOOK_{profile.upper()}'


def _plot(output, figures):
    import matplotlib.pyplot as plt
    import pandas as pd

    refs = ('TEMP_PRE', 'SHUFFLED_PRE', 'MOMENT_CROSS_PRE', FULL_HMM)
    labels = ('TEMP pre-QML', 'SHUFFLED pre-QML', 'MOMENT CROSS', 'Full HMM')
    fig, axes = plt.subplots(1, 2, sharex=True, sharey=True, figsize=(9.0, 3.8))
    for (profile, axis) in zip(PROFILES, axes, strict=True):
        table = pd.read_csv(output / f'{_block(profile)}_PAIRED.csv', float_precision='round_trip')
        loss = table[(table['arm'] == 'ALIGNED_PRE') & (table['metric'] == 'LOSS')]
        for i, (ref, label) in enumerate(zip(refs, labels, strict=True)):
            rows = loss[loss['reference_arm'] == ref].set_index('scenario').loc[list(SUPPORTS)]
            y = np.arange(len(SUPPORTS)) + (i - 1.5) * .17
            axis.errorbar(rows['delta'], y, xerr=[rows['delta'] - rows['lo95'], rows['hi95'] - rows['delta']],
                          fmt='o', capsize=2, label=label)
        axis.set_title({'standard': 'Standard F3', 'weak': 'Weak F3'}[profile])
        axis.set_yticks(range(len(SUPPORTS)), ('HEAD', 'TAIL', 'Diffuse'))
        axis.axvline(0, color='.55', lw=.8)
        axis.set_xlabel('ALIGNED minus reference (capped days)')
    axes[0].invert_yaxis()
    axes[1].legend(frameon=False, fontsize=8)
    fig.tight_layout()
    figures.mkdir(parents=True, exist_ok=True)
    for suffix in ('png', 'pdf'):
        fig.savefig(figures / f'P0_CODEBOOK_LOSS.{suffix}', dpi=160)
    plt.close(fig)


def main(argv=None):
    """Evaluate gated TRAIN emissions with frozen F3 states."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument('--fixed-run', type=Path)
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cuda')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--publish-run', type=Path)
    parser.add_argument('--figures', type=Path)
    args = parser.parse_args(argv)
    if args.publish_run is not None:
        for profile in PROFILES:
            block = _block(profile)
            design = {'METRICS': (block, (len(STATES) + 4) * (1 + len(SUPPORTS))),
                      'PAIRED': (f'{block}_PAIRED', len(PAIRS) * (3 + 2 * len(SUPPORTS)))}
            if profile == 'standard':
                design['TRAINING'] = ('P0_CODEBOOK_TRAINING', len(STATES) * 3)
            publish(args.publish_run / profile, args.output, block=block, design=design)
        if args.figures is not None:
            _plot(args.output, args.figures)
        return
    if args.fixed_run is None:
        parser.error('evaluation requires --fixed-run')
    run(args.fixed_run, args.device, args.output)


if __name__ == '__main__':
    main()
