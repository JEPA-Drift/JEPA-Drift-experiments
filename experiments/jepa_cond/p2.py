import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from experiments.jepa_fast.train import FitSpec
from jepadrift.pipelines import save_fair_csv

from . import mask_repair as repair
from .sources import GENERATORS, P, SyntheticSource
from .task_runner import CAMPAIGN, atomic_json, digest, read_json


LABEL = 'EXPLORATORY_NOT_CONFIRMATORY'
TRAIN_PATHS, DEV_PATHS, DAYS = 16, 16, 256
STEPS = 800
FAMILIES = ('DIFFUSE', 'TAIL')


def _cohorts(generator, panel):
    source = SyntheticSource(generator, panel)
    raw_train = source.draw('TRAIN', TRAIN_PATHS, DAYS).reshape(-1, P)
    raw_dev = source.draw('P2_DEV', DEV_PATHS, DAYS).reshape(-1, P)
    x, scale, loading, target, target_hash = repair.common_target(raw_train)
    dev = torch.as_tensor(raw_dev / scale, dtype=torch.float32)
    directions = {family: source.delta(1., family) / scale for family in FAMILIES}
    return x, dev, loading, target, target_hash, directions, repair.mask_banks(generator, panel)


def _cell(cohorts, generator, panel, model, seed, variant, steps, checkpoints):
    x, dev, loading, target, signature, directions, (original, fixed, held) = cohorts
    spec = FitSpec(generator, panel, model, P, len(x), seed=seed, steps=steps)
    axes = dict(campaign=CAMPAIGN, scientific_label=LABEL, generator=generator, panel=panel, model=model,
                seed=seed, variant=variant, updates=steps, target_sha256=signature)
    started = time.perf_counter()
    try:
        fitted, anchors, logs = repair.fit(spec, x, loading, original if variant == 'ORIGINAL' else fixed, variant)
        fit_seconds = time.perf_counter() - started
        full, masks = repair.diagnose(fitted, anchors, x, dev, loading, target, held, DAYS)
        sensitivity = repair.local_sensitivity(fitted, dev, loading, directions)
        if not all(np.isfinite(value) for value in (sensitivity.values())):
            raise FloatingPointError('nonfinite local sensitivity')
        if checkpoints is not None:
            path = checkpoints / f'{variant}_{spec.key}.pt'
            temporary = path.with_suffix('.tmp')
            torch.save(dict(model=fitted.state_dict(), anchors=anchors, exact_config=axes), temporary)
            temporary.replace(path)
        metrics = {k: float(np.mean([row[k] for row in masks])) for k in ('mse_model', 'mse_centroid', 'mse_mask_only',
                                                                          'mse_shuffled', 'mse_analytic', 'own_teacher_mse')}
        row = dict(axes, status='COMPLETE', **metrics, sensitivity_DIFFUSE=sensitivity['DIFFUSE'],
                   sensitivity_TAIL=sensitivity['TAIL'], fit_seconds=fit_seconds, wall_seconds=time.perf_counter() - started,
                   full_context=json.dumps(full['context']), full_target=json.dumps(full['common_target']))
        mask_rows = [dict(axes, **{k: json.dumps(v) if isinstance(v, (dict, list)) else v for k, v in values.items()})
                     for values in masks]
        gradients = [dict(axes, **entry) for entry in logs]
        return row, mask_rows, gradients
    except (ValueError, FloatingPointError, RuntimeError, np.linalg.LinAlgError) as exc:
        return dict(axes, status='FAILED', reason=f'{type(exc).__name__}: {exc}',
                    wall_seconds=time.perf_counter() - started), [], []


def _screen(rows):
    index = {(r['generator'], r['model'], r['seed'], r['variant'], r['panel']): r for r in rows}
    comparisons = []
    for generator in GENERATORS:
        for model in repair.MODELS:
            for seed in repair.SEEDS:
                for variant in repair.VARIANTS[1:]:
                    axes = (generator, model, seed)
                    original = [index[(*axes, 'ORIGINAL', panel)] for panel in (0, 1)]
                    candidate = [index[(*axes, variant, panel)] for panel in (0, 1)]
                    entry = dict(generator=generator, model=model, seed=seed, variant=variant)
                    if any(row['status'] != 'COMPLETE' for row in original + candidate):
                        comparisons.append(dict(entry, gate='FIT_FAILED'))
                        continue
                    base_loss = np.asarray([r['mse_model'] for r in original])
                    repair_loss = np.asarray([r['mse_model'] for r in candidate])
                    improvement = float(1 - repair_loss.mean() / base_loss.mean()) if base_loss.mean() else 0.
                    losses = [1 - after[f'sensitivity_{family}'] / before[f'sensitivity_{family}']
                              if before[f'sensitivity_{family}'] > 0 else 0.
                              for before, after in zip(original, candidate, strict=True) for family in FAMILIES]
                    passed = improvement >= .02 and np.all(repair_loss <= base_loss) and max(losses) <= .05
                    comparisons.append(dict(entry, gate='PASS' if passed else 'FAIL', relative_mse_improvement=improvement,
                                            delta_mse_panel0=float(repair_loss[0] - base_loss[0]),
                                            delta_mse_panel1=float(repair_loss[1] - base_loss[1]),
                                            maximum_relative_sensitivity_loss=max(losses)))
    eligible = []
    for variant in repair.VARIANTS[1:]:
        cells = [r for r in comparisons if r['variant'] == variant and r['seed'] == 101]
        if all(r['gate'] == 'PASS' for r in cells):
            eligible.append((min(r['relative_mse_improvement'] for r in cells), variant))
    return comparisons, max(eligible)[1] if eligible else None


def _report(output, results, promoted, hashes):
    path = output / 'P2_MASK_REPAIR.md'
    complete = sum(r['status'] == 'COMPLETE' for r in results)
    lines = ['# P2 mask repair', '', f'`{CAMPAIGN}` · `{LABEL}` · `FINAL_GO_ABSENT`', '',
             f'The bounded grid reports {len(results)} fits, including {complete} complete fits.',
             'The common eight-dimensional target and all readouts were fit on TRAIN. The shared held-out masks and DEV trajectories were identical within each generator and panel.',
             f'Global DEV disposition is `{promoted or "NO_GLOBAL_REPAIR"}`. The table keeps seed 102 as a separate replication.', '',
             '[Complete fit grid](p2_fits.csv) · [Held-out mask diagnostics](p2_masks.csv) · [Gradient and cardinality logs](p2_updates.json) · [DEV gate per stratum](p2_gate.csv)', '',
             '## Output hashes', '']
    lines += [f'- `{name}` `{value}`' for name, value in hashes.items()]
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description='Bounded CPU-only P2 dense mask grid')
    parser.add_argument('--design', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--checkpoints', type=Path, required=True)
    parser.add_argument('--profile', type=Path)
    args = parser.parse_args()
    root = Path.cwd().resolve()
    output = args.output.resolve()
    checkpoints = args.checkpoints.resolve()
    if output != root / 'results/jepa_cond' / CAMPAIGN or not checkpoints.is_relative_to(root / 'logs/jepa_cond'):
        parser.error('P2 paths must remain inside the designated worktree directories')
    design = read_json(args.design)
    if design['campaign'] != CAMPAIGN or digest(output / 'design.json') != design['parent_design_sha256']:
        parser.error('P2 requires the frozen parent design and matching annex')
    torch.set_num_threads(1)
    if args.profile:
        if not args.profile.resolve().is_relative_to(root / 'logs/jepa_cond'):
            parser.error('P2 technical profile must stay in local logs')
        profiles = []
        fixture = _cohorts(GENERATORS[0], 0)
        for model in repair.MODELS:
            row, _, _ = _cell(fixture, GENERATORS[0], 0, model, 101, 'MASK10', 32, None)
            if row['status'] != 'COMPLETE':
                raise RuntimeError(row['reason'])
            profiles.append({k: row[k] for k in ('model', 'updates', 'fit_seconds', 'wall_seconds')})
        result = dict(campaign=CAMPAIGN, label='DETERMINISTIC_RESOURCE_PROFILE_ONLY', profiles=profiles)
        atomic_json(args.profile, result)
        print(json.dumps(result), flush=True)
        return
    checkpoints.mkdir(parents=True, exist_ok=False)
    fits, masks, updates = [], [], []
    for generator in GENERATORS:
        for panel in (0, 1):
            cohorts = _cohorts(generator, panel)
            for model in repair.MODELS:
                for seed in repair.SEEDS:
                    for variant in repair.VARIANTS:
                        row, diag, gradient = _cell(cohorts, generator, panel, model, seed, variant, STEPS, checkpoints)
                        fits.append(row)
                        masks.extend(diag)
                        updates.extend(gradient)
            save_fair_csv(pd.DataFrame(fits), output / 'p2_fits.csv')
            save_fair_csv(pd.DataFrame(masks), output / 'p2_masks.csv')
            atomic_json(output / 'p2_updates.json', updates)
    comparisons, promoted = _screen(fits)
    save_fair_csv(pd.DataFrame(comparisons), output / 'p2_gate.csv')
    hashes = {name: digest(output / name) for name in ('p2_fits.csv', 'p2_masks.csv', 'p2_updates.json', 'p2_gate.csv')}
    _report(output, fits, promoted, hashes)
    atomic_json(output / 'p2_summary.json', {'campaign': CAMPAIGN, 'scientific_label': LABEL, 'fits': len(fits),
                                             'completed_fits': sum(r['status'] == 'COMPLETE' for r in fits),
                                             'promoted': promoted, 'design_sha256': digest(args.design), 'outputs_sha256': hashes})
    print(json.dumps({'type': 'result', 'result': promoted or 'NO_GLOBAL_REPAIR'}), flush=True)


if __name__ == '__main__':
    main()
