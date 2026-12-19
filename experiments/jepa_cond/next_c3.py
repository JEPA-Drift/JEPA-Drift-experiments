import argparse
from pathlib import Path

from . import night_run as night
from .next_a import NAMESPACE, _warmup
from .next_a4 import HMM, hmm_arm
from .next_b import _b_arm, fixed_training, load_fixed
from .next_c2 import SCENARIOS, publish, standard_arms
from .night_forecasts import GROUPED
from .night_info import BANK, FULL, INFO, pca_info_arm
from .night_source import NightSource


EVAL_NAMESPACE = 2026121923
HMM_NAMESPACE = 2026121931
METHODS = ('TEMP', 'ALIGNED', 'SHUFFLED')


def run(fixed_run, seed, device, store, *, with_hmm=False):
    """Compare identical C2 selectors and guards using fitted forecasts on new F3 evaluation draws."""
    night._configure(device)
    generator, panel_id = night.F3, 0
    fixed = fixed_training(fixed_run, generator, panel_id, seed)
    panel = night.Panel.build(generator, panel_id, device, namespace=NAMESPACE, historical=False)
    panel.source = NightSource(generator, panel_id, HMM_NAMESPACE if with_hmm else EVAL_NAMESPACE)
    arms = standard_arms(panel)
    for method in METHODS:
        row = fixed.loc[method]
        model = load_fixed(panel, fixed_run, method, seed, row['qml_step'])
        arm = _b_arm(panel, method, model, row['qml_step'], row['valid_qml'], row['end_to_end_fit_seconds'],
                     fit_namespace=NAMESPACE)
        arms.append(pca_info_arm(panel, arm))
    if with_hmm:
        learned, _ = hmm_arm(panel)
        arms.append(pca_info_arm(panel, _warmup(panel, learned)))
    comparisons = [(arm.name, basis, arm.name, FULL) for arm in arms for basis in (INFO, BANK)]
    comparisons += [('ALIGNED', basis, reference, basis) for basis in (INFO, BANK, FULL)
                    for reference in (night.STATIC, GROUPED, 'TEMP', 'SHUFFLED')]
    comparisons += [(GROUPED, basis, night.STATIC, basis) for basis in (INFO, BANK, FULL)]
    if with_hmm:
        comparisons += [(HMM, basis, reference, basis) for basis in (INFO, BANK, FULL)
                        for reference in (night.STATIC, GROUPED, *METHODS)]
    name, cohort, counts = (('C3_HMM_INFO', 'NIGHT_SIZE', night.OFFICIAL) if with_hmm
                            else ('C3_CONDITIONED_INFO', 'PILOT_SMALL', night.PILOT))
    block = night.Block(name, (generator,), (panel_id,), (seed,))
    cell = night._cell(block, cohort, panel, seed)
    night.evaluate(panel, cell, arms, SCENARIOS, night.resolve_pairs(arms, comparisons), counts, store, sub_batch=16)


def main(argv=None):
    """Evaluate the same guarded information selector with frozen temporal forecasts."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument('--fixed-run', type=Path)
    parser.add_argument('--seed', type=int, default=101)
    parser.add_argument('--with-hmm', action='store_true')
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cuda')
    parser.add_argument('--root', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--publish-run', type=Path)
    parser.add_argument('--figures', type=Path, default=Path('figures/jepa_next_23h'))
    args = parser.parse_args(argv)
    if args.publish_run is not None:
        label, counts = ('C3_HMM', (360, 1302)) if args.with_hmm else ('C3', (300, 775))
        publish(args.publish_run, args.output, args.figures, label=label, counts=counts, curve_bases=(BANK,))
        return
    if args.fixed_run is None or args.root is None:
        parser.error('evaluation requires --fixed-run and --root')
    run(args.fixed_run, args.seed, args.device, night.Store(args.output, args.root), with_hmm=args.with_hmm)


if __name__ == '__main__':
    main()
