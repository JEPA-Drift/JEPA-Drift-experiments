import argparse
from pathlib import Path
from time import perf_counter

from . import night_run as night
from .next_a import NAMESPACE, SCENARIOS, _warmup, publish
from .next_b import _b_arm, fixed_training, load_fixed
from .next_hmm import fit_hmm
from .night_forecasts import GROUPED, valid_qml
from .night_source import NightSource


BLOCK, HMM, EVAL_NAMESPACE = 'A4_HMM', 'TRAIN_GROUPED_HMM', 2026121924
MATCHED_BLOCK, MATCHED_NAMESPACE = 'A4_HMM_MATCHED', 2026121925
TABLES = {'METRICS': ('A4', 90), 'ORACLES': ('A4_DIAGNOSTICS', 30),
          'PAIRED': ('A4_PAIRED', 168), 'HMM_FIT': ('A4_FIT', 6)}
MATCHED_TABLES = {'METRICS': ('A4_MATCHED', 90), 'ORACLES': ('A4_MATCHED_DIAGNOSTICS', 15),
                  'PAIRED': ('A4_MATCHED_PAIRED', 168), 'HMM_FIT': ('A4_MATCHED_FIT', 3)}


def hmm_arm(panel):
    """Fit the deployable grouped HMM solely from TRAIN innovations."""
    common = panel.data.common
    started = perf_counter()
    fitted = fit_hmm(common.residual(panel.data.raw), common.covariance)
    seconds = perf_counter() - started
    valid = common.residual(panel.valid)
    qml = valid_qml(valid, fitted.forecast(valid))
    info = dict(fit_namespace=panel.data.source.namespace, input='past innovations', head='GROUPED_GAUSSIAN_HMM',
                base=night.STATIC, pretext='NONE', state_width=2, valid_qml=qml, fit_wall_seconds=seconds,
                em_iterations=sum(fitted.iterations_by_init.values()), chosen_init=fitted.init)
    arm = night.Arm(HMM, night.NONE, (night.SPREAD8,), lambda batch: fitted.forecast(batch.innovation), info=info)
    return arm, fitted


def run(panel_id, device, store, fixed_run=None):
    """Evaluate the TRAIN-fitted F3 HMM under a common monitor and independent evaluation draws."""
    night._configure(device)
    panel = night.Panel.build(night.F3, panel_id, device, namespace=NAMESPACE, historical=False)
    namespace = EVAL_NAMESPACE if fixed_run is None else MATCHED_NAMESPACE
    panel.source = NightSource(night.F3, panel_id, namespace)
    block, seed = (BLOCK, night.SEED_FREE) if fixed_run is None else (MATCHED_BLOCK, 101)
    spec = night.Block(block, (night.F3,), (panel_id,), (seed,))
    cell = night._cell(spec, 'PILOT_SMALL' if fixed_run is None else 'NIGHT_SIZE', panel, seed)
    learned, fitted = hmm_arm(panel)
    fit_details = dict(fit_namespace=NAMESPACE, train_paths=len(panel.data.raw), train_days=panel.data.raw.shape[1],
                       fit_seconds=learned.info['fit_wall_seconds'], chosen_init=fitted.init,
                       initial_probabilities=fitted.initial.tolist(),
                       transition=fitted.transition.tolist(), group_scales=fitted.scales.tolist())
    rows = [dict(cell, **fit_details, initialization=name, selected=name == fitted.init,
                 train_nll_per_day=nll, iterations=fitted.iterations_by_init[name],
                 valid_qml=learned.info['valid_qml'] if name == fitted.init else None)
            for name, nll in fitted.nll_by_init.items()]
    store.upsert('HMM_FIT.csv', rows, ('block', 'namespace', 'panel', 'initialization'))
    static = night.Arm(night.STATIC, night.NONE, (night.SPREAD8,), night.static_forecast(panel))
    grouped, = night.tuned_arms(panel, (GROUPED,))
    known, _ = night.oracle_arms(panel)
    arms = [static, *(_warmup(panel, arm) for arm in (grouped, learned, known))]
    comparisons = [(a, night.SPREAD8, b, night.SPREAD8) for a, b in
                   ((HMM, night.STATIC), (HMM, GROUPED), (night.ORACLE_FILTER, HMM))]
    if fixed_run is not None:
        fixed = fixed_training(fixed_run, night.F3, panel_id, seed)
        for method in ('TEMP', 'ALIGNED', 'SHUFFLED'):
            row = fixed.loc[method]
            model = load_fixed(panel, fixed_run, method, seed, row['qml_step'])
            arms.append(_b_arm(panel, method, model, row['qml_step'], row['valid_qml'], row['end_to_end_fit_seconds']))
            comparisons.append((HMM, night.SPREAD8, method, night.SPREAD8))
    pairs = night.resolve_pairs(arms, comparisons)
    night.evaluate(panel, cell, arms, SCENARIOS, pairs, night.PILOT if fixed_run is None else night.OFFICIAL, store)


def main(argv=None):
    """Fit and score the grouped two-state HMM without simulator parameters."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument('--panel', type=int, choices=(0, 1))
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cuda')
    parser.add_argument('--root', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixed-run', type=Path)
    parser.add_argument('--publish-run', type=Path)
    parser.add_argument('--matched-publication', action='store_true')
    args = parser.parse_args(argv)
    if args.publish_run is not None:
        block, tables = (MATCHED_BLOCK, MATCHED_TABLES) if args.matched_publication else (BLOCK, TABLES)
        publish(args.publish_run, args.output, block=block, design=tables)
        return
    if args.root is None:
        parser.error('evaluation requires --root')
    if args.fixed_run is not None and args.panel != 0:
        parser.error('the available fixed checkpoints are from panel 0')
    store = night.Store(args.output, args.root)
    for panel in (0, 1) if args.panel is None else (args.panel,):
        run(panel, args.device, store, args.fixed_run)


if __name__ == '__main__':
    main()
