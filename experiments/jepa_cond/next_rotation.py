import argparse
from pathlib import Path
from time import perf_counter

from . import night_run as night
from .next_a import RANK5, SCENARIOS, SPECTRAL, _readout_arms, _warmup, publish
from .next_a4 import HMM
from .next_hmm import fit_hmm
from .night_forecasts import GROUPED, valid_qml
from .night_source import NightSource


NAMESPACE, PANEL, SEED = 2026121930, 1, 102


def run(axes, device, store):
    """Compare two matched readouts when the hidden regimes share or rotate eigenvectors."""
    night._configure(device)
    source = NightSource(night.F3, PANEL, NAMESPACE, rotate_f3=axes == 'rotated')
    panel = night.Panel(source, source.draw('TRAIN', *night.TRAIN_FULL), source.draw('VALID', *night.VALID),
                        device, historical=False)
    block = night.Block(f'E_F3_{axes.upper()}', (night.F3,), (PANEL,), (SEED,))
    cell = night._cell(block, 'NIGHT_SIZE', panel, SEED)
    static = night.Arm(night.STATIC, night.NONE, (night.SPREAD8,), night.static_forecast(panel))
    grouped, = night.tuned_arms(panel, (GROUPED,))
    known, _ = night.oracle_arms(panel)
    common = panel.data.common
    started = perf_counter()
    fitted = fit_hmm(common.residual(panel.data.raw), common.covariance)
    elapsed = perf_counter() - started
    valid = common.residual(panel.valid)
    info = dict(input='past innovations', head='GROUPED_GAUSSIAN_HMM', base=night.STATIC, state_width=2,
                valid_qml=valid_qml(valid, fitted.forecast(valid)), fit_wall_seconds=elapsed, chosen_init=fitted.init)
    learned = night.Arm(HMM, night.NONE, (night.SPREAD8,), lambda batch: fitted.forecast(batch.innovation), info=info)
    arms = [static, *(_warmup(panel, arm) for arm in (grouped, learned, known)), *_readout_arms(panel, store, cell, 400)]
    contrasts = ((SPECTRAL, RANK5), (SPECTRAL, GROUPED), (RANK5, GROUPED),
                 (HMM, night.STATIC), (HMM, GROUPED), (night.ORACLE_FILTER, HMM))
    pairs = night.resolve_pairs(arms, [(a, night.SPREAD8, b, night.SPREAD8) for a, b in contrasts])
    night.evaluate(panel, cell, arms, SCENARIOS, pairs, night.OFFICIAL, store)


def main(argv=None):
    """Run the F3 covariance-axis sensitivity experiment on a matched NIGHT-size design."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument('--axes', choices=('shared', 'rotated'), required=True)
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cuda')
    parser.add_argument('--root', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--publish-run', type=Path)
    args = parser.parse_args(argv)
    if args.publish_run is not None:
        block = f'E_F3_{args.axes.upper()}'
        tables = {'METRICS': (block, 75), 'ORACLES': (f'{block}_DIAGNOSTICS', 15),
                  'PAIRED': (f'{block}_PAIRED', 168), 'TRAINING': (f'{block}_TRAINING', 6)}
        publish(args.publish_run, args.output, block=block, design=tables)
        return
    if args.root is None:
        parser.error('evaluation requires --root')
    run(args.axes, args.device, night.Store(args.output, args.root))


if __name__ == '__main__':
    main()
