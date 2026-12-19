import argparse
from dataclasses import replace
from pathlib import Path

from . import night_run as night
from .next_a import NAMESPACE, SCENARIOS, _warmup, publish
from .next_a4 import HMM, hmm_arm
from .next_b import _b_arm, fixed_training, load_fixed
from .next_emissions import FULL_HMM, full_emission_arm
from .night_forecasts import GROUPED
from .night_source import F3_PROFILES, NightSource


EVAL_NAMESPACE = 2026121936


def run(profile, fixed_run, device, store):
    """Keep normal F3 fits frozen and recalibrate each deployment law independently."""
    night._configure(device)
    generator, panel_id, seed = night.F3, 0, 101
    panel = night.Panel.build(generator, panel_id, device, namespace=NAMESPACE, historical=False)
    panel.source = NightSource(generator, panel_id, EVAL_NAMESPACE, f3_profile=profile)
    static = night.Arm(night.STATIC, night.NONE, (night.SPREAD8,), night.static_forecast(panel))
    ewma, = night.tuned_arms(panel, (GROUPED,))
    grouped, fitted = hmm_arm(panel)
    known, _ = night.oracle_arms(panel)
    full = full_emission_arm(panel, grouped, fitted)
    arms = [static, *(_warmup(panel, arm) for arm in (ewma, grouped, full, known))]
    fixed = fixed_training(fixed_run, generator, panel_id, seed)
    for method in ('ALIGNED', 'SHUFFLED'):
        row = fixed.loc[method]
        model = load_fixed(panel, fixed_run, method, seed, row['qml_step'])
        arms.append(_b_arm(panel, method, model, row['qml_step'], row['valid_qml'], row['end_to_end_fit_seconds'],
                           fit_namespace=NAMESPACE))
    stay, contrast = F3_PROFILES[profile]
    arms = [replace(arm, info=dict(arm.info, eval_state_stay=stay, eval_regime_contrast=contrast)) for arm in arms]
    contrasts = ((FULL_HMM, HMM), (FULL_HMM, 'ALIGNED'), (FULL_HMM, 'SHUFFLED'),
                 (HMM, GROUPED), (night.ORACLE_FILTER, FULL_HMM), ('ALIGNED', 'SHUFFLED'))
    pairs = night.resolve_pairs(arms, [(a, night.SPREAD8, b, night.SPREAD8) for a, b in contrasts])
    block = night.Block(f'F3_TRANSFER_{profile.upper()}', (generator,), (panel_id,), (seed,))
    cell = night._cell(block, 'NIGHT_SIZE', panel, seed)
    night.evaluate(panel, cell, arms, SCENARIOS, pairs, night.OFFICIAL, store)


def main(argv=None):
    """Test faster switching and weaker regime contrast with standard F3 training held fixed."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument('--profile', choices=tuple(F3_PROFILES), required=True)
    parser.add_argument('--fixed-run', type=Path)
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cuda')
    parser.add_argument('--root', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--publish-run', type=Path)
    args = parser.parse_args(argv)
    if args.publish_run is not None:
        block = f'F3_TRANSFER_{args.profile.upper()}'
        tables = {'METRICS': (block, 90), 'ORACLES': (f'{block}_DIAGNOSTICS', 15), 'PAIRED': (f'{block}_PAIRED', 168)}
        publish(args.publish_run, args.output, block=block, design=tables)
        return
    if args.fixed_run is None or args.root is None:
        parser.error('evaluation requires --fixed-run and --root')
    run(args.profile, args.fixed_run, args.device, night.Store(args.output, args.root))


if __name__ == '__main__':
    main()
