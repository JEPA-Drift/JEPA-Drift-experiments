import argparse
import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import torch

from . import night_run as nr
from . import p3
from .night_geometry import SPREAD8, projection_sensitivity
from .night_source import F2, NAMESPACE


BLOCK = 'N3_F2_ZERO_MEAN'
REFERENCE_BLOCK = 'N1B'
CANDIDATE = 'STATIC_ZERO_MEAN'
CONTRAST = 'ZERO_MEAN_VS_TRAIN_VAR_STATIC'
SEED = 101
PANELS = nr.BLOCKS[REFERENCE_BLOCK].panels
LOCATION = ('TAIL_125', 'DIFFUSE_125')
OPTIONAL = ('VOL',)
ALPHAS = (float(nr.MAIN_ALPHA),)
REFERENCE = (nr.STATIC, nr.NONE, SPREAD8)
SHIFT_CSV = 'GEOMETRY.csv'
ABLATION = nr.Block(BLOCK, (F2,), PANELS, (SEED,), static_bases=(SPREAD8,), scenarios=(*LOCATION, *OPTIONAL),
                    snapshots=(nr.FIXED,))


class MissingReference(ValueError):
    """Raised when the archived N1B STATIC SPREAD8 reference stages are absent or incomplete."""


def zero_mean_common(common):
    """Return a CommonFit copy with zero coefficients and intercept sharing the TRAIN scale, covariance and basis."""
    coefficient, intercept = np.zeros_like(common.coefficient), np.zeros_like(common.intercept)
    coefficient.setflags(write=False)
    intercept.setflags(write=False)
    return replace(common, coefficient=coefficient, intercept=intercept)


class ZeroMeanPanel:
    """F2 Panel view whose batches carry zero-mean innovations while draws, scenarios, bases and fits stay shared."""

    def __init__(self, panel):
        if panel.source.generator != F2:
            raise ValueError('the mean ablation is registered for F2 only')
        self.panel = panel
        self.source = panel.source
        self.data = panel.data
        self.bases = panel.bases
        self.static = panel.static
        self.common = zero_mean_common(panel.data.common)

    def draw(self, role, block, cell):
        """Return the identical fixed PATH_BLOCK draw of the wrapped panel."""
        return self.panel.draw(role, block, cell)

    def alternative(self, raw, states, scenario, first_base):
        """Apply the identical scenario of the wrapped panel."""
        return self.panel.alternative(raw, states, scenario, first_base)

    def batch(self, raw, states=None):
        """Wrap raw paths with zero-mean innovations and the unchanged standardized inputs."""
        x = torch.as_tensor(raw / self.common.scale, dtype=torch.float64, device=self.data.device)
        return nr.Batch(raw, self.common.residual(raw), x, states)


def zero_mean_arm(panel):
    """Return STATIC_ZERO_MEAN: the unchanged TRAIN STATIC covariance on SPREAD8, scored on zero-mean innovations."""
    info = dict(mean_model='ZERO_MEAN', covariance_source='TRAIN_VAR_COMMONFIT', contrast=CONTRAST,
                train_var_ridge=panel.data.common.ridge)
    return nr.Arm(CANDIDATE, nr.NONE, (SPREAD8,), nr.static_forecast(panel), info=info)


def _role(stage):
    return stage if stage in ('CAL', 'HOLD', 'VOL') else 'ALT'


def reference_stages(store, cell, scenarios, counts, alphas=ALPHAS):
    """Return archived N1B STATIC SPREAD8 CAL maxima, HOLD hits and QML and scenario hits without rescoring."""
    folder = store.cell_dir(dict(cell, block=REFERENCE_BLOCK))
    arm = nr.Arm(nr.STATIC, nr.NONE, (SPREAD8,))
    stages = {}
    for stage in ('CAL', 'HOLD', *scenarios):
        role = _role(stage)
        keys = nr._reduction_keys(arm, role, tuple(float(a) for a in alphas))
        arrays = nr._read_stage(folder, stage)
        if arrays is None or any(key not in arrays or len(arrays[key]) != counts[role]
                                 or (key[0] == 'FIRST' and arrays[key].ndim != (2 if role == 'ALT' else 1))
                                 for key in keys):
            raise MissingReference(f"{REFERENCE_BLOCK} {cell['cohort']} {cell['generator']} panel {cell['panel']} "
                                   f"seed {cell['seed']} lacks a complete {nr.STATIC}/{SPREAD8} {stage} stage")
        stages[stage] = {key: arrays[key] for key in keys}
    return stages


def compare_reference(store, cell, arm, scenarios, counts, alphas=ALPHAS):
    """Pair STATIC_ZERO_MEAN base by base with archived N1B STATIC SPREAD8 hits and HOLD QML; publish PAIRED rows."""
    alphas = tuple(float(a) for a in alphas)
    reference = reference_stages(store, cell, scenarios, counts, alphas)
    folder, signature = store.cell_dir(cell), nr._signature(cell, [arm], counts, alphas)
    own = {stage: nr._read_stage(folder, stage, signature) for stage in ('HOLD', *scenarios)}
    missing = [stage for stage, arrays in own.items() if arrays is None]
    if missing:
        raise ValueError(f'incomplete {BLOCK} stages {missing}')
    left, right = (arm.name, arm.snapshot, SPREAD8), REFERENCE
    identity = dict(campaign=nr.CAMPAIGN, scientific_label=p3.LABEL, final_status=nr.FINAL, **cell, contrast=CONTRAST)
    rows = []
    for alpha in alphas:
        key, ref = ('FIRST', *left, alpha), ('FIRST', *right, alpha)
        f, g = float((own['HOLD'][key] > 0).mean()), float((reference['HOLD'][ref] > 0).mean())
        for scenario in ('HOLD', *scenarios):
            x_events, x_recall, x_loss = nr.base_outcomes(own[scenario][key])
            y_events, y_recall, y_loss = nr.base_outcomes(reference[scenario][ref])
            if scenario == 'HOLD':
                measures = [('HOLD_FPR', x_events['alarm'], y_events['alarm'], True),
                            ('HOLD_INTERVAL', x_events['hit'], y_events['hit'], True)]
                if alpha == nr.MAIN_ALPHA:
                    measures.append(('QML_HOLD', own['HOLD'][('QML', *left[:2])],
                                     reference['HOLD'][('QML', *right[:2])], False))
            elif scenario == 'VOL':
                measures = [('VOL_ALERT', x_recall, y_recall, True)]
            else:
                measures = [('RECALL', x_recall, y_recall, False), ('LOSS', x_loss, y_loss, False)]
            rows += [nr._contrast_row(identity, left, right, scenario, alpha, metric, nr.DEPLOYABLE, f, g, x, y,
                                      binary, REFERENCE_BLOCK) for metric, x, y, binary in measures]
    store.upsert('PAIRED.csv', rows, nr.PAIRED_KEY)
    return rows


def shift_rows(panel, zero, scenarios=LOCATION):
    """Contrast onset delta and steady delta - delta @ A standardized innovation shifts under the VAR and zero mean."""
    common = panel.data.common
    basis = panel.bases[SPREAD8]
    identity = dict(campaign=nr.CAMPAIGN, scientific_label=p3.LABEL, final_status=nr.FINAL, block=BLOCK,
                    generator=panel.source.generator, panel=int(panel.source.panel),
                    namespace=int(panel.source.namespace), basis=SPREAD8, contrast=CONTRAST,
                    intensity_measure=nr.intensity_measure(panel.source.generator))
    rows = []
    for scenario in scenarios:
        support, intensity = nr.SCENARIOS[scenario]
        delta = panel.deltas(scenario, np.arange(1))[0]
        var, flat = projection_sensitivity(common, basis, delta), projection_sensitivity(zero, basis, delta)
        onset = var['onset_innovation']
        carry = onset - var['steady_innovation']
        row = dict(identity, scenario=scenario, support=support, intensity=intensity,
                   onset_norm=float(np.linalg.norm(onset)), carryover_norm=float(np.linalg.norm(carry)),
                   carryover_norm_ratio=float(np.linalg.norm(carry) / np.linalg.norm(onset)),
                   carryover_total=float(carry @ np.linalg.solve(common.covariance, carry)),
                   var_steady_to_onset_total=float(var['steady_total'] / var['onset_total']))
        for name, result in (('var', var), ('zero_mean', flat)):
            for phase in ('onset', 'steady'):
                for stat in ('total', 'captured', 'fraction'):
                    row[f'{name}_{phase}_{stat}'] = float(result[f'{phase}_{stat}'])
        rows.append(row)
    return rows


def run_cell(store, panel, cohort, counts, scenarios=LOCATION, *, seed=SEED, sub_batch=32):
    """Evaluate STATIC_ZERO_MEAN on one F2 panel, pair it with archived N1B STATIC and publish the shift diagnostic."""
    scenarios = tuple(scenarios)
    if scenarios not in (LOCATION, (*LOCATION, *OPTIONAL)):
        raise ValueError(f'registered scenarios are {LOCATION} with optional {OPTIONAL}')
    if panel.source.generator != F2:
        raise ValueError('the mean ablation is registered for F2 only')
    cell = nr._cell(ABLATION, cohort, panel, seed)
    reference_stages(store, cell, scenarios, counts)
    zero = ZeroMeanPanel(panel)
    arm = zero_mean_arm(panel)
    nr.evaluate(zero, cell, [arm], scenarios, [], counts, store, sub_batch=sub_batch, alphas=ALPHAS)
    rows = compare_reference(store, cell, arm, scenarios, counts)
    store.upsert(SHIFT_CSV, shift_rows(panel, zero.common), nr.GEOMETRY_KEY)
    return rows


def main(argv=None):
    """Command line entry point of the separate N3 F2 zero-mean ablation on the two registered panels."""
    parser = argparse.ArgumentParser(description='NIGHT N3 F2 zero-mean STATIC ablation against archived N1B STATIC')
    parser.add_argument('--panel', type=int, choices=PANELS)
    parser.add_argument('--vol', action='store_true', help='add the optional VOL nuisance stage')
    parser.add_argument('--pilot', action='store_true', help='pair with the PILOT_SMALL N1B cohort')
    parser.add_argument('--namespace', type=int, default=NAMESPACE)
    parser.add_argument('--sub-batch', type=int, default=32)
    parser.add_argument('--device', default='cuda' if torch.cuda.is_available() else 'cpu')
    parser.add_argument('--root', type=Path, default=nr.ROOT)
    parser.add_argument('--output', type=Path, default=nr.OUTPUT)
    args = parser.parse_args(argv)
    if args.sub_batch < 1 or nr.PATH_BLOCK % args.sub_batch:
        parser.error(f'--sub-batch must divide PATH_BLOCK={nr.PATH_BLOCK}')
    counts, cohort = (nr.PILOT, 'PILOT_SMALL') if args.pilot else (nr.OFFICIAL, 'OFFICIAL')
    scenarios = (*LOCATION, *OPTIONAL) if args.vol else LOCATION
    store = nr.Store(args.output, args.root)
    nr._configure(args.device)
    missing_references = []
    for panel_id in PANELS if args.panel is None else (args.panel,):
        panel = nr.Panel.build(F2, panel_id, args.device, namespace=args.namespace, historical=False)
        try:
            run_cell(store, panel, cohort, counts, scenarios, sub_batch=args.sub_batch)
        except MissingReference as error:
            print(json.dumps(dict(block=BLOCK, cohort=cohort, generator=F2, panel=panel_id, seed=SEED,
                                  status='SKIPPED_MISSING_N1B_REFERENCE', reason=str(error))), flush=True)
            missing_references.append(panel_id)
    if missing_references:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
