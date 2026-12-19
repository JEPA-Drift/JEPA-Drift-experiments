import argparse
import json
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import torch

from . import fast_v2
from . import night_run as nr
from . import night_train as nt
from .night_geometry import SPREAD8
from .p3 import JEPA, TEMP
from .sources import F1, F2, GENERATORS


BLOCK, COHORT, ARCHIVE = 'N1A_DETECTION', 'RETROSPECTIVE_NEW_PATHS', 'N1A'
SEED = 101
ROLES = {'CAL': 'P3_CAL', 'HOLD': 'P3_HOLD', 'ALT': 'P3_ALT'}
CELL_OFFSET = 100
PATH_ORIGIN = f'FAST_V2_P3_ROLES_CELL_OFFSET_{CELL_OFFSET}'
SCENARIOS = ('TAIL_125',)
COUNTS = {'CAL': 2048, 'HOLD': 2048, 'ALT': 512}
ALPHAS = (nr.MAIN_ALPHA,)
V2_ARMS = (TEMP, JEPA, fast_v2.TEMP_MATCHED)
N1A_ARMS = (nt.TEMP_800, nt.TEMP_RESTART, nt.SHUFFLED)
GENERATOR_NAMES = {'F1': F1, 'F2': F2, F1: F1, F2: F2}


@dataclass(frozen=True)
class LegacyRoles:
    """V2 SyntheticSource seen by night_run, mapping NIGHT roles to P3 roles and offsetting every cell by 100."""

    inner: object

    @property
    def generator(self):
        """Return the V2 generator name."""
        return self.inner.generator

    @property
    def panel(self):
        """Return the V2 panel."""
        return self.inner.panel

    @property
    def namespace(self):
        """Return the exact V2 namespace."""
        return self.inner.namespace

    def draw(self, role, n, days, block=0, cell=0):
        """Draw raw null paths from the legacy P3 role of a NIGHT role at cell CELL_OFFSET + cell."""
        if role not in ROLES:
            raise ValueError(f'no legacy V2 role registered for NIGHT role {role}')
        return self.inner.draw(ROLES[role], n, days, block, CELL_OFFSET + int(cell))

    def delta(self, intensity, support):
        """Return the V2 raw translation on the legacy REF axes."""
        return self.inner.delta(intensity, support)


class RetroPanel(nr.Panel):
    """NIGHT Panel over the exact V2 TRAIN fit, STATIC anchor and common SPREAD8 basis, drawing legacy P3 roles."""

    def __init__(self, data, device):
        self.source = LegacyRoles(data.source)
        self.data = replace(data, device=torch.device(device))
        self.valid = None
        self.bases = {SPREAD8: np.array(data.common.basis, dtype=np.float64)}
        self.static = torch.as_tensor(data.common.covariance, dtype=torch.float64, device=self.data.device)


def build_panel(generator, panel, device):
    """Return the RetroPanel of fast_v2.fit_data for one V2 generator and panel."""
    return RetroPanel(fast_v2.fit_data(generator, panel), device)


def n1a_snapshot(directory, data, arm, seed=SEED):
    """Return the fixed N1A checkpoint path and manifest row, raising if the archive is missing or inconsistent."""
    manifest = nt.manifest_path(directory, data, arm, seed, data.raw)
    if not manifest.is_file():
        raise FileNotFoundError(f'missing N1A manifest {manifest}')
    rows = json.loads(manifest.read_text())
    expected = dict(arm=arm, seed=int(seed), generator=str(data.source.generator), panel=int(data.source.panel),
                    n_train_paths=len(data.raw), n_train_days=data.raw.shape[1])
    final = 800 * sum(objective == 'QML' for _, _, objective, _ in nt.PLANS[arm])
    fixed = [row for row in rows if row.get('fixed')]
    if (not rows or any(row.get(k) != v for row in rows for k, v in expected.items()) or len(fixed) != 1
            or not fixed[0].get('selectable') or fixed[0].get('qml_step') != final):
        raise ValueError(f'invalid N1A manifest {manifest.name}; archived fits are never rerun')
    path = nt.checkpoint_path(directory, data, arm, seed, data.raw, final)
    if not path.is_file():
        raise FileNotFoundError(f'missing N1A fixed checkpoint {path}')
    return path, fixed[0]


def _v2_info(payload, path, generator, panel, seed, arm, shape):
    metrics = payload.get('metrics', {})
    identity = dict(generator=generator, panel=int(panel), seed=int(seed), arm=arm, status='COMPLETE')
    if any(metrics.get(k) != v for k, v in identity.items()):
        raise ValueError(f'V2 checkpoint {path.name} does not match {identity}')
    phases = metrics.get('phases', ())
    qml = sum(phase['updates'] for phase in phases if phase['phase'] == 'qml')
    updates = sum(phase['updates'] for phase in phases)
    return dict(fit_origin='FAST_V2', archive=fast_v2.CAMPAIGN, qml_step=qml,
                updates=updates, pretext_updates=updates - qml, train_shape=shape)


def _n1a_info(row, shape):
    return dict(fit_origin='NIGHT', archive=ARCHIVE, qml_step=row['qml_step'],
                updates=row['updates'], pretext_updates=row.get('pretext_updates'), valid_qml=row['valid_qml'],
                validation_role='P3_HOLD_CELL_91', train_shape=shape)


def archived_arms(panel, store, seed=SEED):
    """Return the fixed V2 and N1A neural arms plus STATIC, raising before any load if an archive is missing."""
    data = panel.data
    generator, panel_id = data.source.generator, data.source.panel
    found, missing = {}, []
    for arm in V2_ARMS:
        path = Path(fast_v2.checkpoint(generator, panel_id, seed, arm))
        if path.is_file():
            found[arm] = path, None
        else:
            missing.append(f'missing V2 checkpoint {path}')
    for arm in N1A_ARMS:
        try:
            found[arm] = n1a_snapshot(store.checkpoints(ARCHIVE), data, arm, seed)
        except FileNotFoundError as error:
            missing.append(str(error))
    if missing:
        raise FileNotFoundError(f'{BLOCK} {generator} panel {panel_id} seed {seed} needs archived fits and never '
                                'trains: ' + '; '.join(missing))
    shape = f'{len(data.raw)}x{data.raw.shape[1]}'
    arms = []
    for arm in (*V2_ARMS, *N1A_ARMS):
        path, row = found[arm]
        payload = torch.load(path, map_location=data.device, weights_only=True)
        model = data.model(seed)
        model.load_state_dict(payload['state'], strict=True)
        model.eval()
        info = (_v2_info(payload, path, generator, panel_id, seed, arm, shape) if row is None
                else _n1a_info(row, shape))
        arms.append(nr.Arm(arm, nr.FIXED, (SPREAD8,), nr.neural_forecast(panel, model, (arm, nr.FIXED)), info=info))
    static = nr.Arm(nr.STATIC, nr.NONE, (SPREAD8,), nr.static_forecast(panel),
                    info=dict(fit_origin='FAST_V2', archive=fast_v2.CAMPAIGN, train_shape=shape))
    return [*arms, static]


def pair_specs():
    """Pair JEPA_PRETRAIN_QML with every named schedule and STATIC, plus direct TEMP_QML against the restart."""
    references = (TEMP, fast_v2.TEMP_MATCHED, *N1A_ARMS, nr.STATIC)
    return [*((JEPA, SPREAD8, ref, SPREAD8) for ref in references), (TEMP, SPREAD8, nt.TEMP_RESTART, SPREAD8)]


def detection_cell(panel, seed=SEED):
    """Return the N1A_DETECTION evaluation cell of one V2 panel."""
    source = panel.source
    return dict(block=BLOCK, cohort=COHORT, generator=source.generator, panel=int(source.panel), seed=int(seed),
                namespace=int(source.namespace), intensity_measure=nr.intensity_measure(source.generator),
                path_origin=PATH_ORIGIN)


def _check_design():
    observed = (nr.T, nr.ONSET, nr.H, nr.PATH_BLOCK, nr.CELLS['TAIL_125'], nr.SCENARIOS['TAIL_125'])
    if observed != (375, 126, 125, 64, 1, ('TAIL', .125)):
        raise ValueError(f'night_run no longer matches the registered {BLOCK} design: {observed}')


def _select(registered, chosen, label, names=None):
    if chosen is None:
        return tuple(registered)
    values = chosen if isinstance(chosen, (list, tuple)) else (chosen,)
    values = tuple(dict.fromkeys((names or {}).get(v, v) for v in values))
    if not set(values) <= set(registered):
        raise ValueError(f'{label} {values} outside the registered {tuple(registered)}')
    return values


def run(generators=None, panels=None, device=None, *, root=nr.ROOT, output=nr.OUTPUT, sub_batch=32):
    """Score the selected V2 panels on new TAIL paths and upsert N1A_DETECTION rows; return the evaluated cells."""
    _check_design()
    if sub_batch < 1 or nr.PATH_BLOCK % sub_batch:
        raise ValueError(f'sub_batch must divide PATH_BLOCK={nr.PATH_BLOCK}')
    device = device or ('cuda' if torch.cuda.is_available() else 'cpu')
    generators = _select(GENERATORS, generators, 'generator', GENERATOR_NAMES)
    panels = _select((0, 1), panels, 'panel')
    store = nr.Store(Path(output), Path(root))
    nr._configure(device)
    prepared = []
    for generator in generators:
        for panel_id in panels:
            panel = build_panel(generator, panel_id, device)
            prepared.append((panel, archived_arms(panel, store)))
    cells = []
    for panel, arms in prepared:
        cell = detection_cell(panel)
        nr.evaluate(panel, cell, arms, SCENARIOS, nr.resolve_pairs(arms, pair_specs()), COUNTS, store,
                    sub_batch=sub_batch, alphas=ALPHAS)
        cells.append(cell)
    return cells


def main(argv=None):
    """Command line entry point for the N1A_DETECTION TAIL comparison."""
    parser = argparse.ArgumentParser(description='N1A TAIL detection on new legacy P3 paths with archived fixed fits')
    parser.add_argument('--generator', action='append', choices=tuple(GENERATOR_NAMES))
    parser.add_argument('--panel', action='append', type=int, choices=(0, 1))
    parser.add_argument('--device')
    parser.add_argument('--sub-batch', type=int, default=32)
    parser.add_argument('--root', type=Path, default=nr.ROOT)
    parser.add_argument('--output', type=Path, default=nr.OUTPUT)
    args = parser.parse_args(argv)
    if args.sub_batch < 1 or nr.PATH_BLOCK % args.sub_batch:
        parser.error(f'--sub-batch must divide PATH_BLOCK={nr.PATH_BLOCK}')
    run(args.generator, args.panel, args.device, root=args.root, output=args.output, sub_batch=args.sub_batch)


if __name__ == '__main__':
    main()
