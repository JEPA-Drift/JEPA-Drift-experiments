import io

import pandas as pd

from experiments import jr_gaussian_state as state
from jepadrift.pipelines import save_fair_csv


COMMON = ('design_id', 'phase_id', 'fit_id', 'network_seed', 'recipe', 'role', 'checkpoint_id',
          'readout_id', 'calibration_id')
EPOCH = ('epoch', 'metric', 'view', 'component', 'coord', 'unit', 'value', 'status', 'n_days', 'n_tokens')
GEOMETRY = ('representation', 'view', 'variant', 'metric', 'coord', 'value', 'status', 'n_days', 'effective_dim')
TABLES = {
    'training_metrics': EPOCH,
    'target_diagnostics': EPOCH,
    'gradient_diagnostics': EPOCH + ('step', 'block', 'term'),
    'representation_diagnostics': GEOMETRY,
    'readout_comparisons': GEOMETRY + ('family', 'left_cell', 'right_cell', 'right_readout_id', 'right_calibration_id', 'n_paths'),
    'probe_metrics': ('probe', 'target', 'baseline', 'metric', 'coord', 'n_days', 'value', 'lo', 'hi', 'status'),
    'shift_sensitivity': ('family', 'direction_id', 'scale', 'kind', 'metric', 'coord', 'value', 'status', 'rank'),
    'health_gates': ('gate', 'epoch', 'metric', 'threshold', 'value', 'status', 'reason'),
    'candidate_selection': ('selection_stage', 'candidate', 'metric', 'score', 'order', 'chosen', 'status', 'reason'),
    'issues': ('stage', 'unit', 'code', 'severity', 'detail'),
}
MEASURES = {'value', 'lo', 'hi', 'threshold', 'score', 'status', 'reason', 'detail', 'n_days', 'n_tokens',
            'effective_dim', 'n_paths', 'rank', 'chosen', 'severity', 'code', 'unit'}


def metrics(value, name=''):
    if isinstance(value, dict):
        for field, component in value.items():
            yield from metrics(component, f'{name}.{field}' if name else field)
    elif isinstance(value, list):
        for index, component in enumerate(value):
            if isinstance(component, (dict, list)):
                yield from metrics(component, f'{name}.{index}')
            else:
                yield name, index, component
    elif value is None or isinstance(value, (int, float)):
        yield name, None, int(value) if isinstance(value, bool) else value


def export(design, reports, matrix, terminal=None):
    rows = {name: [] for name in TABLES}

    def add(table, phase, fit=None, **fields):
        keys = {key: (fit or {}).get(key) for key in COMMON}
        record = {**keys, 'design_id': design, 'phase_id': phase, **fields}
        rows[table].append(record)

    def emit(table, phase, fit, values, **fields):
        source_status = fields.pop('status', 'MEASURED')
        for metric, coord, value in metrics(values):
            add(table, phase, fit, metric=metric, coord=coord, value=value,
                status=source_status if value is not None else 'NOT_EVALUABLE', **fields)

    for phase in ('SCREEN', 'REPLICATION'):
        if phase not in reports:
            continue
        for fit in reports[phase]['runs']:
            recipe = fit['recipe']
            status = fit['status']
            if status != 'PASS':
                add('issues', phase, fit, stage=phase, unit='fit', code=status, severity='SEED_FAILURE',
                    detail=fit.get('reason') or status)
            for epoch in fit['history']:
                common = {'epoch': epoch['epoch'], 'view': 'MASKED', 'component': 'model'}
                emit('training_metrics', phase, fit, {'objective': epoch['objective'], 'cpu_ns': epoch.get('cpu_ns')},
                     role='REP_TRAIN', n_days=epoch.get('train_days'), unit='raw_token' if recipe == 'L0' else 'anchored_day',
                     **common)
                emit('training_metrics', phase, fit, {'raw_mse': epoch['raw_mse']}, role='REP_VALID',
                     n_days=epoch.get('valid_days'), n_tokens=epoch.get('valid_tokens'),
                     unit='raw_token' if recipe in ('L0', 'T1') else 'raw_global', **common)
                targets = epoch.get('target_controls', {})
                emit('target_diagnostics', phase, fit, targets.get('risk_means', {}), role='REP_VALID',
                     n_days=epoch.get('valid_days'), n_tokens=epoch.get('valid_tokens'), unit='anchored_day', **common)
                emit('target_diagnostics', phase, fit,
                     {key: value for key, value in targets.items() if key not in ('risk_means', 'raw_mse')},
                     role='REP_VALID', n_days=epoch.get('valid_days'), n_tokens=epoch.get('valid_tokens'),
                     unit='target_coordinate', **common)
                for term, blocks in epoch.get('gradients', {}).items():
                    for block, values in blocks.items():
                        emit('gradient_diagnostics', phase, fit, values if isinstance(values, dict) else {'norm': values},
                             role='REP_TRAIN', step=epoch['step'], term=term, block=block, unit='gradient',
                             n_days=min(64, epoch['train_days']) if 'train_days' in epoch else None, **common)
                for gate, code in epoch['gates'].items():
                    if gate.startswith('G'):
                        add('health_gates', phase, fit, role='REP_VALID', gate=gate, epoch=epoch['epoch'],
                            metric='verdict', status=code)
            for name in ('moments', 'representation'):
                values = fit.get(name, {})
                emit('representation_diagnostics', phase, fit, values, role='REP_VALID',
                     representation='JEPA', variant=name, view='FULL_ODD', n_days=fit.get('moments', {}).get('n'),
                     effective_dim=8)
            health = fit.get('health', {})
            for gate, code in health.items():
                if gate.startswith('G'):
                    add('health_gates', phase, fit, role='REP_TEST', gate=gate, metric='verdict', status=code,
                        value=health.get('gain') if gate == 'G2' else None, threshold=.1 if gate == 'G2' else None)
            probe = fit.get('probes', {})
            if probe:
                role = 'DEV_MODEL' if phase == 'SCREEN' else 'PROBE_TEST'
                add('health_gates', phase, fit, role=role, gate='G4', metric='verdict', status=probe['status'],
                    reason=probe.get('reason'))
                for kind, baseline in (('masked', 'id'), ('full', 'constant')):
                    value = probe.get(f'{kind}_gain_{baseline}')
                    add('probe_metrics', phase, fit, role=role, probe=kind, target='residual', baseline=baseline,
                        metric='gain', n_days=probe.get('n_days'), value=value, lo=probe.get(f'{kind}_lower95'),
                        status='MEASURED' if value is not None else probe['status'])
                for family, ratios in probe.get('information_ratios', {}).items():
                    for index, ratio in enumerate(ratios):
                        add('shift_sensitivity', phase, fit, role='PROBE_FIT', family=family, direction_id=index,
                            kind='LOCAL_GAUSSIAN_MEAN', metric='JEPA_over_PCA_COMMON8', value=ratio,
                            status='MEASURED' if ratio is not None else 'NOT_EVALUABLE')
                for measure in probe.get('shifts', []):
                    add('shift_sensitivity', phase, fit, **measure)
            add('candidate_selection', phase, fit, selection_stage='EPOCH', candidate=recipe, metric='eligible',
                score=fit.get('best_epoch'), chosen=int(fit.get('best_epoch') is not None), status=status)
    selection_phase = 'FREEZE_RECIPE' if 'FREEZE_RECIPE' in reports else 'ABLACTIONS'
    chosen = reports.get(selection_phase)
    if chosen is not None:
        ranked = {row['recipe']: row for row in chosen.get('ranked', ())}
        ranks = sorted(ranked, key=lambda recipe: (-ranked[recipe]['median_masked_gain_id'], ranked[recipe]['median_cpu_ns'],
                                                   ('G1', 'G2', 'T1').index(recipe)))
        for recipe in ('L0', 'T1', 'G1', 'G2'):
            add('candidate_selection', selection_phase, selection_stage='RECIPE', candidate=recipe, metric='masked_gain_id',
                role='DEV_MODEL', score=ranked.get(recipe, {}).get('median_masked_gain_id'),
                order=ranks.index(recipe) + 1 if recipe in ranked else None, chosen=int(recipe == chosen.get('recipe')),
                status='ELIGIBLE' if recipe in ranked else 'EXCLUDED',
                reason=None if recipe in ranked else 'LEGACY_BRIDGE' if recipe == 'L0' else 'SCREEN_GATE')
    ablations = reports.get('ABLACTIONS', {})
    for contrast in ablations.get('contrasts', ()):
        for key in ('best_epoch', 'best_raw_epoch'):
            add('candidate_selection', 'ABLACTIONS', contrast, role='REP_VALID', selection_stage='SELECTION_ONLY',
                candidate=contrast['recipe'], metric=key, score=contrast[key],
                status='MEASURED' if contrast[key] is not None else 'NOT_EVALUABLE')
    if ablations:
        for option in matrix.get('ablations', {}).get('ordered_refit_options', ()):
            add('candidate_selection', 'ABLACTIONS', selection_stage='REFIT', candidate=option['candidate'], metric='allocation',
                chosen=0, status='EXCLUDED', reason='SELECTION_ONLY')
    replication = reports.get('REPLICATION', {})
    if 'G5' in replication:
        add('health_gates', 'REPLICATION', gate='G5', metric='verdict', status=replication['G5'], threshold=9)

    dev = reports.get('DEV_READOUT', {})
    primary = next((fit for fit in replication.get('runs', ())
                    if (fit['fit_id'], fit['network_seed']) == (200, 21)), None)
    for cell, checks in dev.get('checks', {}).items():
        ids = {'readout_id': dev.get('readout_ids', {}).get(cell), 'calibration_id': dev.get('calibration_ids', {}).get(cell)}
        for variant, check in checks.items():
            if variant != 'projection':
                if 'status' in check:
                    add('readout_comparisons', 'DEV_READOUT', primary, role='READOUT_CHECK', representation=cell,
                        view='FULL', variant=variant, metric='check_status', status=check['status'], **ids)
                emit('readout_comparisons', 'DEV_READOUT', primary, check, role='READOUT_CHECK', representation=cell,
                     view='FULL', variant=variant, status=check['status'], **ids)
    for family, cells in dev.get('dev_metrics', {}).items():
        for cell, values in cells.items():
            ids = {'readout_id': dev['readout_ids'][cell], 'calibration_id': dev['calibration_ids'][cell]}
            emit('readout_comparisons', 'DEV_READOUT', primary, values, role='DEV_NULL' if family == 'NONE' else 'DEV_ALT',
                 representation=cell, left_cell=cell, view='FULL', variant=dev['readout_class'], family=family,
                 n_paths=values['n'], effective_dim=dev['cells'][cell]['k'],
                 status='DESCRIPTIVE_ONLY' if cell in dev.get('descriptive_only_cells', []) else values['status'], **ids)
    for family, cells in dev.get('comparisons', {}).items():
        for right, values in cells.items():
            emit('readout_comparisons', 'DEV_READOUT', primary,
                 {key: value for key, value in values.items() if key != 'n_paths'},
                 role='DEV_NULL' if family == 'NONE' else 'DEV_ALT', representation='JEPA_vs_comparator',
                 left_cell='primary', right_cell=right, view='FULL', variant=dev['readout_class'], family=family,
                 n_paths=values['n_paths'], readout_id=dev['readout_ids']['primary'],
                 calibration_id=dev['calibration_ids']['primary'], right_readout_id=dev['readout_ids'][right],
                 right_calibration_id=dev['calibration_ids'][right], status='DESCRIPTIVE_ONLY')
    for cell, reason in dev.get('excluded_cells', {}).items():
        add('issues', 'DEV_READOUT', primary, role='READOUT_FIT', stage='DEV_READOUT', unit=cell,
            code=reason, severity='EXCLUSION', detail='No safe fit for selected transformation')
    for cell in dev.get('descriptive_only_cells', ()):
        add('issues', 'DEV_READOUT', primary, role='READOUT_CHECK', stage='DEV_READOUT', unit=cell,
            code='CHECK_FAILED', severity='DESCRIPTIVE_ONLY', detail='Independent CHECK did not admit comparator')
    omitted, sections = {}, {}
    if terminal is not None:
        phase, status = terminal
        add('issues', phase, stage=phase, unit='campaign', code=status, severity='SCIENTIFIC_STOP',
            detail='Export limited to evidence from sealed phases')
        for name in TABLES:
            if not rows[name]:
                filename = f'{name}.csv'
                omitted[filename] = status
                add('issues', phase, stage=phase, unit=filename, code=status, severity='OMITTED_TABLE',
                    detail='No measurements in the verified prefix for this table')
        if phase == 'DEV_READOUT':
            unit = 'readout_comparisons.csv#DEV_TRAJECTORIES'
            sections[unit] = status
            add('issues', phase, primary, stage=phase, unit=unit, code=status, severity='OMITTED_SECTION',
                detail='DEV_TRAJECTORIES unavailable because no safe readout class was selected')
    return {f'{name}.csv': fair_bytes(name, items) for name, items in rows.items()
            if f'{name}.csv' not in omitted}, omitted, sections


def fair_bytes(name, rows):
    columns = COMMON + TABLES[name]
    frame = pd.DataFrame.from_records(rows, columns=columns)
    keys = [key for key in columns if key not in MEASURES or (name == 'issues' and key in ('unit', 'code'))]
    if frame.duplicated(keys).any():
        raise state.StageCorrupt(f'{name} has duplicated export keys')
    ordered = frame.sort_values(keys, kind='stable', na_position='last')
    stream = io.StringIO()
    save_fair_csv(ordered, stream)
    raw = stream.getvalue()
    restored = pd.read_csv(io.StringIO(raw), float_precision='round_trip', keep_default_na=False, na_values=['NaN'])
    check = io.StringIO()
    save_fair_csv(restored, check)
    if raw != check.getvalue():
        raise state.StageCorrupt(f'{name} differs on FAIR round trip')
    return raw.encode('utf-8')
