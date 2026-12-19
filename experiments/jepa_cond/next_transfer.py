import argparse
from copy import copy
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
RETUNE_NAMESPACE = 2026121939
RETUNED = (HMM, FULL_HMM, 'ALIGNED', 'SHUFFLED')


def run(profile, fixed_run, device, store, *, retune=False):
    """Keep normal F3 fits frozen and recalibrate each deployment law independently."""
    night._configure(device)
    generator, panel_id, seed = night.F3, 0, 101
    panel = night.Panel.build(generator, panel_id, device, namespace=NAMESPACE, historical=False)
    namespace = RETUNE_NAMESPACE if retune else EVAL_NAMESPACE
    panel.source = NightSource(generator, panel_id, namespace, f3_profile=profile)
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
    name = f'F3_TRANSFER_{profile.upper()}'
    if retune:
        deployment = copy(panel)
        deployment.valid = panel.source.draw('VALID', *night.VALID)
        candidates = [arm for arm in arms if arm.name in RETUNED]
        selected = night.shrinkage_arms(deployment, candidates, static)
        arms = [arm for arm in arms if arm.name not in RETUNED]
        for arm in selected:
            if arm.info['shrinkage_rule'] != 'FIXED':
                arms.append(replace(arm, info=dict(arm.info, shrinkage_valid_namespace=namespace,
                                                   shrinkage_valid_paths=len(deployment.valid))))
        suffix = night.SHRINK_VALID
        contrasts += tuple((f'{ref}{suffix}', ref) for ref in RETUNED)
        contrasts += tuple((f'{FULL_HMM}{suffix}', f'{ref}{suffix}') for ref in ('ALIGNED', 'SHUFFLED'))
        contrasts += tuple((f'{ref}{suffix}', GROUPED) for ref in (FULL_HMM, 'ALIGNED'))
        name = f'{name}_RETUNE'
    pairs = night.resolve_pairs(arms, [(a, night.SPREAD8, b, night.SPREAD8) for a, b in contrasts])
    block = night.Block(name, (generator,), (panel_id,), (seed,))
    cell = night._cell(block, 'NIGHT_SIZE', panel, seed)
    night.evaluate(panel, cell, arms, SCENARIOS, pairs, night.OFFICIAL, store)


def main(argv=None):
    """Test faster switching and weaker regime contrast with standard F3 training held fixed."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument('--profile', choices=tuple(F3_PROFILES), required=True)
    parser.add_argument('--retune', action='store_true')
    parser.add_argument('--fixed-run', type=Path)
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cuda')
    parser.add_argument('--root', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--publish-run', type=Path)
    args = parser.parse_args(argv)
    if args.publish_run is not None:
        block = f'F3_TRANSFER_{args.profile.upper()}'
        if args.retune:
            block = f'{block}_RETUNE'
        metrics, paired = (150, 392) if args.retune else (90, 168)
        tables = {'METRICS': (block, metrics), 'ORACLES': (f'{block}_DIAGNOSTICS', 15), 'PAIRED': (f'{block}_PAIRED', paired)}
        publish(args.publish_run, args.output, block=block, design=tables)
        return
    if args.fixed_run is None or args.root is None:
        parser.error('evaluation requires --fixed-run and --root')
    run(args.profile, args.fixed_run, args.device, night.Store(args.output, args.root), retune=args.retune)


if __name__ == '__main__':
    main()
