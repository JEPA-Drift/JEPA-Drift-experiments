import argparse
from dataclasses import replace
from pathlib import Path

import numpy as np

from . import night_run as night
from .next_a import NAMESPACE, _warmup
from .next_a4 import HMM, hmm_arm
from .next_b import _b_arm, fixed_training, load_fixed
from .next_c2 import SCENARIOS, publish
from .next_c3 import HMM_NAMESPACE
from .night_info import BANK, BASES, FULL, SCALED, pca_info_arm, scale_bank
from .night_source import NightSource


NAMESPACE_EVAL, BLOCK = 2026121934, 'C3_BANK_Q95'


def run(fixed_run, pilot, device, store):
    """Compare two forecasters with raw and null-scaled banks under fresh joint calibration."""
    night._configure(device)
    generator, panel_id, seed = night.F3, 0, 101
    panel = night.Panel.build(generator, panel_id, device, namespace=NAMESPACE, historical=False)
    panel.source = NightSource(generator, panel_id, NAMESPACE_EVAL)
    pilot_cell = dict(namespace=HMM_NAMESPACE, generator=generator, panel=panel_id, seed=seed,
                      cohort='NIGHT_SIZE', block='C3_HMM_INFO')
    pilot_store = night.Store(pilot / 'tables', pilot / 'artifacts')
    maxima = night._read_stage(pilot_store.cell_dir(pilot_cell), 'CAL')
    if maxima is None:
        raise ValueError('the independent C3 HMM calibration archive is required')
    fitted, _ = hmm_arm(panel)
    row = fixed_training(fixed_run, generator, panel_id, seed).loc['ALIGNED']
    model = load_fixed(panel, fixed_run, 'ALIGNED', seed, row['qml_step'])
    aligned = _b_arm(panel, 'ALIGNED', model, row['qml_step'], row['valid_qml'], row['end_to_end_fit_seconds'],
                     fit_namespace=NAMESPACE)
    arms = []
    for arm in (_warmup(panel, fitted), aligned):
        members = [maxima[arm.name, arm.snapshot, basis] for basis in BASES[:-1]]
        if any(m.shape != (night.OFFICIAL['CAL'],) or not np.isfinite(m).all() for m in members):
            raise ValueError(f'{arm.name}: invalid normalization cohort maxima')
        common = pca_info_arm(panel, arm)
        common = replace(common, info=dict(common.info, normalization_namespace=HMM_NAMESPACE))
        arms.append(scale_bank(common, np.quantile(members, .95, axis=1)))
    contrasts = [(a.name, left, a.name, right) for a in arms
                 for left, right in ((SCALED, BANK), (SCALED, FULL), (BANK, FULL))]
    contrasts += [(HMM, basis, 'ALIGNED', basis) for basis in (SCALED, BANK, FULL)]
    block = night.Block(BLOCK, (generator,), (panel_id,), (seed,))
    cell = night._cell(block, 'NIGHT_SIZE', panel, seed)
    night.evaluate(panel, cell, arms, SCENARIOS, night.resolve_pairs(arms, contrasts), night.OFFICIAL, store,
                   sub_batch=16)


def main(argv=None):
    """Test a fixed marginal score normalization with independently calibrated joint maxima."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument('--fixed-run', type=Path)
    parser.add_argument('--pilot', type=Path)
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cuda')
    parser.add_argument('--root', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--publish-run', type=Path)
    parser.add_argument('--figures', type=Path, default=Path('figures/jepa_next_23h'))
    args = parser.parse_args(argv)
    if args.publish_run is not None:
        publish(args.publish_run, args.output, args.figures, label=BLOCK, counts=(150, 279),
                curve_bases=(BANK, SCALED, FULL))
        return
    if None in (args.fixed_run, args.pilot, args.root):
        parser.error('evaluation requires --fixed-run, --pilot and --root')
    run(args.fixed_run, args.pilot, args.device, night.Store(args.output, args.root))


if __name__ == '__main__':
    main()
