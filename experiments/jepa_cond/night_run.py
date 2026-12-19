import argparse
import fcntl
import json
import math
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd
import torch

from experiments.jepa_fast.financial_core import inject

from . import night_train as nt
from . import p3
from .audit_metrics import event_outcomes, first_hits, paired_contrast, rank_boundary, risk_eligible
from .fast_v2_eval import _per_path_qml
from .forecasts import FactorGarch
from .night_forecasts import (FAMILIES, FULL, GROUPED, SCALAR, correction_summary, f1_observed_parameter_forecast,
                              select_baselines, select_shrinkage)
from .night_geometry import (BANK3, BANK_MEMBERS, BOTTOM8, FULL_INPUT, HEAD8, PC1, RANDOM_BANK4,
                             RANDOM_BANK_MEMBERS, RANDOM_WHITE, SPREAD8, fallback_residual_map, path_maxima,
                             projection_sensitivity, random_bank_bases, random_residual_deltas, score_arms, train_bases)
from .night_source import F1, F2, F3, GENERATORS, NAMESPACE, NightSource, fit_common, signed_alternatives
from .night_targets import moment_builder


CAMPAIGN = 'JEPA_COND_NIGHT_20261219'
FINAL = 'FINAL_GO_ABSENT'
ROOT = Path('logs/jepa_cond/night')
OUTPUT = Path('results/jepa_cond') / CAMPAIGN
T, ONSET, H = 375, 126, 125
PATH_BLOCK = 64
TRAIN_FULL, TRAIN_PREFIX, VALID = (64, 512), (16, 256), (32, 512)
OFFICIAL = {'CAL': 2048, 'HOLD': 2048, 'ALT': 512, 'VOL': 512}
PILOT = {'CAL': 1024, 'HOLD': 1024, 'ALT': 256, 'VOL': 256}
ALPHAS, MAIN_ALPHA, TOLERANCE = (.03, .05, .07), .05, .02
VOL_RATIO = 1.5
VAR_UP, VAR_DOWN = 'VAR_UP_150', 'VAR_DOWN_067'
VAR_TARGETS = {VAR_UP: 1.5, VAR_DOWN: 1 / 1.5}
CORR_REFLECT = 'CORR_REFLECT'
SEED_FREE = 0
CELLS = {'TAIL_125': 1, 'DIFFUSE_125': 2, 'TAIL_050': 3, 'VOL': 4, 'HEAD_125': 5, 'RANDOM_RESIDUAL_125': 6,
         'HEAD_050': 7, 'DIFFUSE_050': 8, 'FACTOR_125': 9, VAR_UP: 10, VAR_DOWN: 11, CORR_REFLECT: 12}
SCENARIOS = {'TAIL_125': ('TAIL', .125), 'DIFFUSE_125': ('DIFFUSE', .125), 'TAIL_050': ('TAIL', .05),
             'VOL': ('VOL', None), 'HEAD_125': ('HEAD', .125), 'RANDOM_RESIDUAL_125': ('RANDOM_RESIDUAL', .125),
             'HEAD_050': ('HEAD', .05), 'DIFFUSE_050': ('DIFFUSE', .05), 'FACTOR_125': ('FACTOR', .125),
             CORR_REFLECT: ('CROSS_COVARIANCE', None),
             **{name: ('GLOBAL_COVARIANCE', ratio) for name, ratio in VAR_TARGETS.items()}}
RANDOM_RESIDUAL = 'RANDOM_RESIDUAL_125'
STATIC, EWMA, FACTOR_GARCH = 'STATIC', 'EWMA', 'FACTOR_GARCH'
ORACLE_FILTER, ORACLE_STATE = 'ORACLE_FILTER', 'ORACLE_STATE'
F1_FILTER = 'F1_OBSERVED_PARAM_FILTER'
FIXED, SELECTED, NONE = 'FIXED', 'VALID_SELECTED', 'NONE'
DEPLOYABLE = 'DEPLOYABLE'
SHRINK_VALID, SHRINK_025, SHRINK_FIXED = '__SHRINK_VALID', '__SHRINK_025', .25
N1_SCENARIOS = ('TAIL_125', 'DIFFUSE_125', 'TAIL_050', 'VOL')
N2_SCENARIOS = ('TAIL_125', 'HEAD_125', 'DIFFUSE_125', 'TAIL_050', RANDOM_RESIDUAL, 'VOL')
N4_SCENARIOS = ('TAIL_125', 'HEAD_125', 'DIFFUSE_125', 'TAIL_050', 'HEAD_050', 'DIFFUSE_050', 'VOL')
GEOMETRY_SCENARIOS = ('TAIL_125', 'HEAD_125', 'DIFFUSE_125', 'TAIL_050', 'HEAD_050', 'DIFFUSE_050', RANDOM_RESIDUAL)
N1_BASES = (SPREAD8, RANDOM_WHITE, FULL_INPUT)
N2_BASES = (HEAD8, SPREAD8, BOTTOM8, BANK3, FULL_INPUT, RANDOM_WHITE)
N2_CONTROL_BASES = (*N2_BASES, PC1, *RANDOM_BANK_MEMBERS[1:], RANDOM_BANK4)
BANK_BASES = (*BANK_MEMBERS, BANK3)
JOINT_BANKS = {BANK3: BANK_MEMBERS, RANDOM_BANK4: RANDOM_BANK_MEMBERS}
METRIC_KEY = ('block', 'cohort', 'namespace', 'generator', 'panel', 'seed', 'arm', 'basis', 'snapshot', 'scenario', 'alpha')
PAIRED_KEY = (*METRIC_KEY, 'reference_block', 'reference_arm', 'reference_basis', 'reference_snapshot', 'metric')
TRAINING_KEY = ('block', 'namespace', 'generator', 'panel', 'seed', 'arm', 'n_train_paths', 'n_train_days', 'phase', 'qml_step',
                'updates')
GEOMETRY_KEY = ('block', 'namespace', 'generator', 'panel', 'basis', 'scenario')
GENERATOR_NAMES = {'F1': F1, 'F2': F2, 'F3': F3, F1: F1, F2: F2, F3: F3}


@dataclass(frozen=True)
class Block:
    """Registered generators, panels, seeds, neural fits, bases and scenarios of one NIGHT block."""

    name: str
    generators: tuple
    panels: tuple
    seeds: tuple
    arms: tuple = ()
    fits: str | None = None
    train: tuple = TRAIN_FULL
    neural_bases: tuple = (SPREAD8,)
    static_bases: tuple = N1_BASES
    scenarios: tuple = N1_SCENARIOS
    snapshots: tuple = (FIXED, SELECTED)


BLOCKS = {
    'N1B': Block('N1B', (F1, F2), (0, 1), (101, 102), nt.ARMS, 'N1B'),
    'N1C': Block('N1C', (F1, F2), (0,), (101,), (nt.ALIGNED, nt.TEMP_800, nt.TEMP_1600), 'N1C', TRAIN_PREFIX),
    'N2_STATIC': Block('N2_STATIC', (F1, F2), (0, 1), (SEED_FREE,), static_bases=N2_BASES, scenarios=N2_SCENARIOS),
    'N2_NEURAL': Block('N2_NEURAL', (F1, F2), (0, 1), (101,), (nt.ALIGNED, nt.TEMP_800), 'N1B',
                       neural_bases=BANK_BASES, static_bases=BANK_BASES, scenarios=N2_SCENARIOS, snapshots=(FIXED,)),
    'N2_CONTROLS': Block('N2_CONTROLS', (F1, F2), (0, 1), (SEED_FREE,), static_bases=N2_CONTROL_BASES,
                         scenarios=(*N2_SCENARIOS, 'FACTOR_125')),
    'N3': Block('N3', (F1, F2), (0, 1), (101, 102), nt.ARMS, 'N1B', static_bases=(SPREAD8,), snapshots=(FIXED,)),
    'N3_F1_FILTER': Block('N3_F1_FILTER', (F1,), (0, 1), (101,), (nt.ALIGNED, nt.MOMENT), 'N1B',
                         static_bases=(SPREAD8,), snapshots=(FIXED,)),
    'N4B': Block('N4B', (F3,), (0, 1), (101,), nt.ARMS, 'N4B',
                 static_bases=(SPREAD8,), scenarios=N4_SCENARIOS),
}


@dataclass
class Batch:
    """One scored sub-batch: raw paths, CommonFit innovations, standardized tensor and evaluator-only states."""

    raw: np.ndarray
    innovation: np.ndarray
    x: torch.Tensor
    states: np.ndarray | None = None
    cache: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Arm:
    """One covariance forecast scored on its drift bases; an alias reuses another arm's scores exactly."""

    name: str
    snapshot: str
    bases: tuple
    forecast: Callable | None = None
    alias: tuple | None = None
    access: str = DEPLOYABLE
    publish: bool = True
    info: dict = field(default_factory=dict)
    scan: Callable | None = None

    @property
    def tag(self):
        """Return the identity used by resume signatures."""
        identity = [self.name, self.snapshot, list(self.bases), self.alias, self.access, self.info]
        if self.scan is not None:
            identity.append('CUSTOM_SCAN')
        return json.dumps(identity, sort_keys=True, default=str)


@dataclass(frozen=True)
class Store:
    """Public CSV directory and private artifact root holding checkpoints, receipts and locks."""

    output: Path
    root: Path

    def checkpoints(self, block):
        """Return the checkpoint directory of a fit block."""
        return Path(self.root) / 'checkpoints' / block

    def cell_dir(self, cell):
        """Return the private receipt directory of one evaluation cell."""
        name = f"{cell['namespace']}_{cell['generator']}_panel{cell['panel']}_seed{cell['seed']}"
        return Path(self.root) / 'receipts' / cell['cohort'] / cell['block'] / name

    def upsert(self, name, rows, key):
        """Replace rows with matching keys and keep every other row, under an exclusive lock."""
        if not rows:
            return
        path = Path(self.output) / name
        with _file_lock(Path(self.root) / 'locks' / f'{name}.lock'):
            incoming = pd.DataFrame(rows)
            fresh = _row_keys(incoming, key)
            if len(set(fresh)) != len(fresh):
                raise ValueError(f'duplicate {name} keys in one publication')
            if path.exists():
                current = pd.read_csv(path, float_precision='round_trip')
                replaced = set(fresh)
                current = current.loc[[k not in replaced for k in _row_keys(current, key)]]
                incoming = pd.concat((current, incoming), ignore_index=True)
            nt._atomic(path, lambda target: _save_csv(incoming, target))


def _save_csv(frame, path):
    from jepadrift.pipelines import save_fair_csv

    save_fair_csv(frame, path)


@contextmanager
def _file_lock(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'a') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def _canonical(value):
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        return int(value) if float(value).is_integer() else float(value)
    return str(value)


def _row_keys(frame, key):
    columns = [frame[k].tolist() if k in frame else [None] * len(frame) for k in key]
    return [json.dumps([_canonical(v) for v in values]) for values in zip(*columns)]


def intensity_measure(generator):
    """Name the location intensity: a Gaussian J proxy, never a true KL."""
    return 'J_PROXY_STATIONARY_CBAR_NOT_KL' if generator == F3 else 'J_PROXY_REF_COVARIANCE_NOT_KL'


class Panel:
    """Shared CommonFit, VALID sample, TRAIN bases and fixed evaluation draws of one generator panel."""

    def __init__(self, source, raw_train, raw_valid, device, *, historical=True, fallback_geometry=False, common=None):
        raw = np.asarray(raw_train, dtype=np.float64)
        common = fit_common(raw, source.generator) if common is None else common
        factor = None
        if historical:
            try:
                factor = FactorGarch.fit(common.residual(raw))
            except (ValueError, np.linalg.LinAlgError):
                factor = None
        self.source = source
        self.data = p3.TrainingData(source, common, factor, 'STATIC', torch.device(device), raw)
        self.valid = np.asarray(raw_valid, dtype=np.float64)
        residual_map = fallback_residual_map(common, raw) if fallback_geometry else None
        self.bases = train_bases(common, raw, source.namespace, source.panel, residual_map=residual_map)
        self.static = torch.as_tensor(common.covariance, dtype=torch.float64, device=self.data.device)

    @classmethod
    def build(cls, generator, panel, device, *, namespace=NAMESPACE, historical=True):
        """Draw the common 64x512 TRAIN and independent 32x512 VALID of a registered NIGHT panel."""
        source = NightSource(generator, panel, namespace)
        return cls(source, source.draw('TRAIN', *TRAIN_FULL), source.draw('VALID', *VALID), device,
                   historical=historical)

    def draw(self, role, block, cell):
        """Return one fixed PATH_BLOCK of raw null paths and, for F3 only, the evaluator-only states."""
        if self.source.generator == F3:
            return self.source.draw_with_states(role, PATH_BLOCK, T, block, cell)
        return self.source.draw(role, PATH_BLOCK, T, block, cell), None

    def deltas(self, scenario, bases):
        """Return one raw location delta per absolute ALT base index."""
        support, intensity = SCENARIOS[scenario]
        bases = np.asarray(bases, dtype=np.int64)
        if support != 'RANDOM_RESIDUAL':
            return np.tile(self.source.delta(intensity, support), (len(bases), 1))
        eigenvalues, axes = self.source.reference()
        key = (self.source.namespace, GENERATORS.index(self.source.generator), self.source.panel, CELLS[scenario])
        deltas = random_residual_deltas(axes, eigenvalues, intensity, bases, key)
        if self.source.generator == F3:
            deltas = np.stack([self.source.scale_direction(row, intensity) for row in deltas])
        return deltas

    def alternative(self, raw, states, scenario, first_base):
        """Apply a scenario to a null block; location scenarios return (base, sign) rows in minus/plus order."""
        if scenario is None:
            return raw, states, 1
        if scenario == 'VOL':
            return inject(raw, ONSET, variance_ratio=VOL_RATIO), states, 1
        if scenario in VAR_TARGETS:
            return inject(raw, ONSET, variance_ratio=VAR_TARGETS[scenario]), states, 1
        if scenario == CORR_REFLECT:
            reflected = raw.copy()
            reflected[:, ONSET - 1:, ::2] *= -1
            return reflected, states, 1
        support, intensity = SCENARIOS[scenario]
        if support == 'RANDOM_RESIDUAL':
            deltas = self.deltas(scenario, first_base + np.arange(len(raw)))
            signed = np.concatenate([signed_alternatives(raw[i:i + 1], ONSET, delta) for i, delta in enumerate(deltas)])
        else:
            signed = signed_alternatives(raw, ONSET, self.source.delta(intensity, support))
        return signed.reshape(-1, *raw.shape[1:]), None if states is None else np.repeat(states, 2, axis=0), 2

    def batch(self, raw, states=None):
        """Wrap raw paths with the frozen TRAIN innovations and standardized inputs."""
        common = self.data.common
        x = torch.as_tensor(raw / common.scale, dtype=torch.float64, device=self.data.device)
        return Batch(raw, common.residual(raw), x, states)


def _cached(name, compute):
    def forecast(batch):
        if name not in batch.cache:
            batch.cache[name] = compute(batch)
        return batch.cache[name]

    return forecast


def static_forecast(panel):
    """Return the TRAIN STATIC covariance forecast."""
    return lambda batch: panel.data.common.covariance


def neural_forecast(panel, model, name):
    """Return a cached past-only neural forecast with the STATIC baseline during startup."""
    def compute(batch):
        baseline = panel.static.expand(len(batch.raw), batch.raw.shape[1], *panel.static.shape)
        return p3.predict_windows(model, batch.x, baseline, batch=2048)

    return _cached(name, compute)


def historical_forecast(panel, arm):
    """Return the cached historical EWMA or FACTOR_GARCH forecast on observed innovations."""
    return _cached(arm, lambda batch: panel.data.covariance(arm, batch.innovation))


def shrunk_forecast(panel, forecast, weight):
    """Return STATIC + weight * (forecast - STATIC) from the shared raw forecast."""
    def compute(batch):
        candidate = torch.as_tensor(forecast(batch), dtype=torch.float64, device=panel.data.device)
        return panel.static + weight * (candidate - panel.static)

    return compute


def tuned_arms(panel, families=FAMILIES, *, diagnostics=False):
    """Return VALID-tuned EWMA baselines from night_forecasts."""
    common = panel.data.common
    fitted = select_baselines(common.residual(panel.valid), common.covariance, families)
    arms = []
    for family, model in fitted.items():
        variants = [(family, model.weight, 'VALID_SELECTED')]
        if diagnostics:
            variants += [(f'{family}__UNSHRUNK', 1., 'UNSHRUNK'), (f'{family}{SHRINK_025}', .25, 'FIXED')]
        weights = tuple({v[1] for v in variants if v[1] > 0})
        forecasts = _cached(family, lambda batch, m=model, w=weights: m.forecasts(batch.innovation, w))
        existing = {0.: (STATIC, NONE)}
        for name, weight, rule in variants:
            info = dict(decay=model.decay, shrinkage=weight, shrinkage_rule=rule,
                        valid_qml=model.table[model.decay, weight],
                        valid_decay_shrinkage_table=json.dumps({f'{d}/{w}': q for (d, w), q in model.table.items()}))
            if weight in existing:
                arms.append(Arm(name, NONE, (SPREAD8,), alias=existing[weight], info=info))
            else:
                arms.append(Arm(name, NONE, (SPREAD8,), lambda batch, f=forecasts, w=weight: f(batch)[w], info=info))
                existing[weight] = (name, NONE)
    return arms


def oracle_arms(panel):
    """Return the F3 ORACLE_FILTER (observed past) and ORACLE_STATE (hidden state) diagnostics."""
    scale = panel.data.common.scale
    return [Arm(ORACLE_FILTER, NONE, (SPREAD8,), lambda batch: panel.source.oracle_filter(batch.raw, scale)[1],
                access='DIAGNOSTIC_ORACLE_FILTER'),
            Arm(ORACLE_STATE, NONE, (SPREAD8,), lambda batch: panel.source.oracle_state(batch.states, scale),
                access='DIAGNOSTIC_ORACLE_STATE')]


def load_model(panel, path, seed):
    """Load one NIGHT snapshot into the matched architecture."""
    model = panel.data.model(seed)
    payload = torch.load(path, map_location=panel.data.device, weights_only=True)
    model.load_state_dict(payload['state'], strict=True)
    return model.eval()


def completed_fit(directory, panel, arm, seed, raw_train):
    """Return validated manifest rows of a finished fit, None when absent; raise on inconsistent manifests."""
    data = panel.data
    path = nt.manifest_path(directory, data, arm, seed, raw_train)
    if not path.is_file():
        return None
    rows = json.loads(path.read_text())
    expected = dict(arm=arm, seed=int(seed), generator=str(data.source.generator), panel=int(data.source.panel),
                    n_train_paths=len(raw_train), n_train_days=raw_train.shape[1], n_valid_paths=len(panel.valid),
                    n_valid_days=panel.valid.shape[1])
    final = 800 * sum(objective == 'QML' for _, _, objective, _ in nt.PLANS[arm])
    selectable = [row for row in rows if row.get('selectable')]
    if (not rows or any(row.get(k) != v for row in rows for k, v in expected.items())
            or sum(bool(row.get('fixed')) for row in rows) != 1
            or sum(bool(row.get('valid_selected')) for row in rows) != 1
            or max((row['qml_step'] for row in selectable), default=0) != final
            or not all(nt.checkpoint_path(directory, data, arm, seed, raw_train, row['qml_step']).is_file()
                       for row in selectable)):
        raise ValueError(f'invalid or incomplete NIGHT manifest {path.name}; historic fits are never rerun')
    return rows


def publish_training(store, block, panel, rows):
    """Upsert every diagnostic row of one fit into TRAINING.csv without private checkpoint paths."""
    extra = dict(campaign=CAMPAIGN, scientific_label=p3.LABEL, final_status=FINAL, block=block, namespace=panel.source.namespace,
                 fit_origin='NIGHT', validation_role='VALID',
                 train_role='TRAIN_FULL' if rows[0]['n_train_paths'] == TRAIN_FULL[0] else 'TRAIN_PREFIX')
    store.upsert('TRAINING.csv', [dict({k: v for k, v in row.items() if k != 'checkpoint'}, **extra) for row in rows],
                 TRAINING_KEY)


def ensure_fit(store, block, panel, arm, seed, raw_train, *, train=False):
    """Return a completed fit, training it only when absent, unclaimed and allowed; publish its rows."""
    directory = store.checkpoints(block)
    rows = completed_fit(directory, panel, arm, seed, raw_train)
    if rows is None and train:
        prefix = nt.checkpoint_path(directory, panel.data, arm, seed, raw_train, 0).name[:-len('0000.pt')]
        status = dict(block=block, generator=panel.source.generator, panel=panel.source.panel, seed=seed, arm=arm)
        if any(directory.glob(f'{prefix}*.pt')):
            print(json.dumps(dict(status, status='FIT_IN_PROGRESS_OR_INCOMPLETE')), flush=True)
            return None
        with _file_lock(directory / f'{prefix}.lock'):
            rows = completed_fit(directory, panel, arm, seed, raw_train)
            if rows is None:
                moment = moment_builder(panel.data, raw_train) if arm == nt.MOMENT else None
                rows = nt.train_arm(panel.data, raw_train, panel.valid, arm, seed, directory, moment=moment)[1]
        print(json.dumps(dict(status, status='FIT_COMPLETE')), flush=True)
    if rows is not None:
        publish_training(store, block, panel, rows)
    return rows


def neural_arms(panel, fits, directory, raw_train, seed, bases, snapshots):
    """Return fixed and VALID-selected neural arms; equal snapshots become unpublished aliases."""
    arms = []
    shape = f'{len(raw_train)}x{raw_train.shape[1]}'
    for name, rows in fits.items():
        steps = {FIXED: next(r['qml_step'] for r in rows if r['fixed']),
                 SELECTED: next(r['qml_step'] for r in rows if r['valid_selected'])}
        quality = {r['qml_step']: r['valid_qml'] for r in rows if r['selectable']}
        for snapshot in snapshots:
            step = steps[snapshot]
            info = dict(qml_step=step, valid_qml=quality[step], train_shape=shape)
            if snapshot == SELECTED and step == steps[FIXED]:
                arms.append(Arm(name, snapshot, bases, alias=(name, FIXED), publish=False, info=info))
                continue
            model = load_model(panel, nt.checkpoint_path(directory, panel.data, name, seed, raw_train, step), seed)
            arms.append(Arm(name, snapshot, bases, neural_forecast(panel, model, (name, snapshot)), info=info))
    return arms


@torch.inference_mode()
def shrinkage_arms(panel, candidates, static):
    """Return unshrunk, VALID-selected and fixed .25 shrinkage arms; weights 0 and 1 alias exact forecasts."""
    common = panel.data.common
    valid = panel.batch(panel.valid)
    arms = []
    for arm in candidates:
        forecast = arm.forecast(valid)
        forecast = forecast.cpu().numpy() if isinstance(forecast, torch.Tensor) else forecast
        table, chosen = select_shrinkage(valid.innovation, common.covariance, forecast)
        spectrum = correction_summary(valid.innovation, common.covariance, forecast)
        valid.cache.clear()
        info = dict(arm.info, valid_shrinkage=chosen, valid_shrinkage_table=json.dumps({str(k): v for k, v in table.items()}))
        arms.append(replace(arm, info=dict(info, **spectrum, valid_qml=table[1.],
                                           shrinkage=1., shrinkage_rule='UNSHRUNK')))
        selected = dict(info, **_shrunk_spectrum(spectrum, chosen), valid_qml=table[chosen],
                        shrinkage=chosen, shrinkage_rule='VALID_SELECTED')
        name = f'{arm.name}{SHRINK_VALID}'
        if chosen == 0:
            arms.append(Arm(name, arm.snapshot, arm.bases, alias=(static.name, static.snapshot), info=selected))
        elif chosen == 1:
            arms.append(Arm(name, arm.snapshot, arm.bases, alias=(arm.name, arm.snapshot), info=selected))
        else:
            arms.append(Arm(name, arm.snapshot, arm.bases, shrunk_forecast(panel, arm.forecast, chosen), info=selected))
        arms.append(Arm(f'{arm.name}{SHRINK_025}', arm.snapshot, arm.bases,
                        shrunk_forecast(panel, arm.forecast, SHRINK_FIXED),
                        info=dict(info, **_shrunk_spectrum(spectrum, SHRINK_FIXED), valid_qml=table[SHRINK_FIXED],
                                  shrinkage=SHRINK_FIXED, shrinkage_rule='FIXED')))
    return arms


def _shrunk_spectrum(spectrum, weight):
    return dict(relative_eigenvalue_p05=1 + weight * (spectrum['relative_eigenvalue_p05'] - 1),
                relative_eigenvalue_p95=1 + weight * (spectrum['relative_eigenvalue_p95'] - 1),
                relative_eigenvalue_rms_change=weight * spectrum['relative_eigenvalue_rms_change'])


def block_arms(spec, panel, seed, store, names=None, *, train=False, historical=False):
    """Return (arms, missing fits) of one block, panel and seed."""
    names = tuple(spec.arms if names is None else names)
    raw_train = panel.data.raw[:spec.train[0], :spec.train[1]]
    fits, missing = {}, []
    for name in names:
        rows = ensure_fit(store, spec.fits, panel, name, seed, raw_train, train=train)
        if rows is None:
            missing.append(name)
        else:
            fits[name] = rows
    neural = neural_arms(panel, fits, store.checkpoints(spec.fits), raw_train, seed, spec.neural_bases,
                         spec.snapshots) if fits else []
    static = Arm(STATIC, NONE, spec.static_bases, static_forecast(panel))
    if spec.name == 'N3':
        ewma = Arm(EWMA, NONE, (SPREAD8,), historical_forecast(panel, EWMA))
        arms = [static, *tuned_arms(panel, diagnostics=True), *shrinkage_arms(panel, [*neural, ewma], static)]
        if panel.data.factor is not None:
            arms.append(Arm(FACTOR_GARCH, NONE, (SPREAD8,), historical_forecast(panel, FACTOR_GARCH)))
    elif spec.name == 'N4B':
        arms = [*neural, static, *tuned_arms(panel, (SCALAR, GROUPED)), *oracle_arms(panel)]
    elif spec.name == 'N3_F1_FILTER':
        scale = panel.data.common.scale
        parameter_filter = Arm(F1_FILTER, NONE, (SPREAD8,), lambda batch: f1_observed_parameter_forecast(batch.raw, scale),
                               access='DIAGNOSTIC_F1_KNOWN_PARAMETERS')
        arms = [static, *neural, *tuned_arms(panel, (SCALAR, GROUPED)), parameter_filter]
    else:
        arms = [*neural, static]
        if historical:
            arms.append(Arm(EWMA, NONE, (SPREAD8,), historical_forecast(panel, EWMA)))
            if panel.data.factor is not None:
                arms.append(Arm(FACTOR_GARCH, NONE, (SPREAD8,), historical_forecast(panel, FACTOR_GARCH)))
    return arms, missing


def pair_specs(block, arms):
    """Return (arm, basis, reference, reference basis) comparisons registered for a block."""
    names = sorted({arm.name for arm in arms} - {STATIC})
    if block == 'N2_CONTROLS':
        return ([(STATIC, RANDOM_BANK4, STATIC, b) for b in (*RANDOM_BANK_MEMBERS, BANK3, FULL_INPUT)]
                + [(STATIC, PC1, STATIC, b) for b in (SPREAD8, BANK3, FULL_INPUT)])
    if block in ('N2_STATIC', 'N2_NEURAL'):
        heads = (STATIC, nt.ALIGNED, nt.TEMP_800)
        specs = [(a, BANK3, a, b) for a in heads for b in (*BANK_MEMBERS, FULL_INPUT, RANDOM_WHITE)]
        specs += [(a, b, a, SPREAD8) for a in heads for b in (HEAD8, BOTTOM8)]
        specs += [(nt.ALIGNED, b, nt.TEMP_800, b) for b in BANK_BASES]
        return specs + [(a, b, STATIC, b) for a in (nt.ALIGNED, nt.TEMP_800) for b in BANK_BASES]
    references = (*nt.ARMS, STATIC, SCALAR, FULL, GROUPED, EWMA, f'{EWMA}{SHRINK_VALID}', FACTOR_GARCH, ORACLE_FILTER)
    specs = [(nt.ALIGNED, SPREAD8, other, SPREAD8) for other in references]
    specs += [(nt.ALIGNED, SPREAD8, STATIC, b) for b in (RANDOM_WHITE, FULL_INPUT)]
    specs += [(nt.TEMP_1600, SPREAD8, nt.TEMP_RESTART, SPREAD8)]
    specs += [(a, SPREAD8, STATIC, SPREAD8) for a in names]
    specs += [(STATIC, SPREAD8, STATIC, b) for b in (RANDOM_WHITE, FULL_INPUT)]
    specs += [(ORACLE_FILTER, SPREAD8, ORACLE_STATE, SPREAD8)]
    if block == 'N3':
        specs += [(f'{nt.ALIGNED}{SHRINK_VALID}', SPREAD8, other, SPREAD8) for other in references[len(nt.ARMS) + 1:]]
        specs += [(f'{base}{suffix}', SPREAD8, base, SPREAD8) for base in (*nt.ARMS, EWMA)
                  for suffix in (SHRINK_VALID, SHRINK_025)]
        specs += [(f'{family}{suffix}', SPREAD8, f'{family}__UNSHRUNK', SPREAD8)
                  for family in FAMILIES for suffix in ('', SHRINK_025)]
    if block == 'N3_F1_FILTER':
        specs += [(F1_FILTER, SPREAD8, reference, SPREAD8) for reference in (SCALAR, GROUPED, nt.ALIGNED, nt.MOMENT)]
    return specs


def resolve_pairs(arms, specs):
    """Expand comparison specs to scored key pairs per snapshot, skipping VALID_SELECTED duplicates of FIXED."""
    table = {(arm.name, arm.snapshot): arm for arm in arms}

    def find(name, snapshot):
        return table.get((name, snapshot)) or table.get((name, NONE))

    pairs = []
    for name, basis, ref, ref_basis in specs:
        for snapshot in (FIXED, SELECTED):
            left, right = find(name, snapshot), find(ref, snapshot)
            if left is None or right is None or basis not in left.bases or ref_basis not in right.bases:
                continue
            if snapshot == SELECTED and not any(a.snapshot == SELECTED and a.alias is None for a in (left, right)):
                continue
            pair = ((left.name, left.snapshot, basis), (right.name, right.snapshot, ref_basis))
            if pair[0] != pair[1] and pair not in pairs:
                pairs.append(pair)
    return pairs


def path_qml(innovation, covariance, device):
    """Return per-path Gaussian QML through the shared V2 scorer."""
    e = torch.as_tensor(innovation, dtype=torch.float64, device=device)
    c = torch.as_tensor(covariance, dtype=torch.float64, device=device)
    return _per_path_qml(e, c)


@torch.inference_mode()
def score_batch(panel, arms, batch, qml=False):
    """Score every computed arm on one sub-batch, resolve aliases and optionally add per-path QML."""
    scores, quality = {}, {}
    for arm in arms:
        if arm.alias is not None:
            continue
        covariance = arm.forecast(batch)
        if arm.scan is None:
            wanted = tuple(dict.fromkeys(member for basis in arm.bases for member in JOINT_BANKS.get(basis, (basis,))))
            result = score_arms(batch.innovation, {arm.name: covariance}, {b: panel.bases[b] for b in wanted},
                                device=panel.data.device)[arm.name]
        else:
            result = arm.scan(batch, covariance)
        scores.update({(arm.name, arm.snapshot, basis): result[basis] for basis in arm.bases})
        if qml:
            quality[arm.name, arm.snapshot] = path_qml(batch.innovation, covariance, panel.data.device)
    for arm in arms:
        if arm.alias is not None:
            scores.update({(arm.name, arm.snapshot, basis): scores[(*arm.alias, basis)] for basis in arm.bases})
            if qml:
                quality[arm.name, arm.snapshot] = quality[arm.alias]
    return scores, quality


def sweep(panel, arms, role, count, cell, scenario, sub_batch, reduce, qml=False):
    """Draw fixed PATH_BLOCK blocks of one role and cell, score in sub-batches and concatenate reductions."""
    if count < PATH_BLOCK or count % PATH_BLOCK or sub_batch < 1 or PATH_BLOCK % sub_batch:
        raise ValueError('counts must be PATH_BLOCK multiples and sub-batches must divide PATH_BLOCK')
    parts, signs = {}, 1
    for block in range(count // PATH_BLOCK):
        raw, states = panel.draw(role, block, cell)
        paths, states, signs = panel.alternative(raw, states, scenario, block * PATH_BLOCK)
        for start in range(0, PATH_BLOCK, sub_batch):
            rows = slice(start * signs, (start + sub_batch) * signs)
            batch = panel.batch(paths[rows], None if states is None else states[rows])
            for key, value in reduce(*score_batch(panel, arms, batch, qml)).items():
                parts.setdefault(key, []).append(value)
    return {key: np.concatenate(values) for key, values in parts.items()}, signs


def _maxima(scores, quality):
    return path_maxima(scores)


def _hits(bounds, alphas):
    def reduce(scores, quality):
        out = {('QML', *key): value for key, value in quality.items()}
        for key, values in scores.items():
            for alpha in alphas:
                boundary = bounds[(*key, alpha)][0]
                out[('FIRST', *key, alpha)] = first_hits(values, boundary)
        return out

    return reduce


def _savez(target, arrays):
    with open(target, 'wb') as handle:
        np.savez_compressed(handle, *arrays)


def _read_stage(folder, name, signature=None):
    receipt, archive = folder / f'{name}.json', folder / f'{name}.npz'
    if receipt.is_file() and archive.is_file():
        saved = json.loads(receipt.read_text())
        if saved.get('status') == 'COMPLETE' and (signature is None or saved.get('signature') == signature):
            with np.load(archive) as stored:
                return {tuple(key): stored[f'arr_{i}'] for i, key in enumerate(saved['keys'])}
    return None


def _reduction_keys(arm, role, alphas):
    bases = [(arm.name, arm.snapshot, basis) for basis in arm.bases]
    if role == 'CAL':
        return bases
    keys = [('FIRST', *key, alpha) for key in bases for alpha in alphas]
    if role == 'HOLD':
        keys.append(('QML', arm.name, arm.snapshot))
    return keys


def _score_stage(panel, cell, store, arms, role, count, scenario, sub_batch, alphas, bounds=None):
    arrays, pending = {}, []
    archived = None
    stage = role if scenario is None else scenario
    reference_block = {'N3': 'N1B', 'N3_F1_FILTER': 'N3'}.get(cell['block'])
    if reference_block:
        archived = _read_stage(store.cell_dir(dict(cell, block=reference_block)), stage)
    for arm in arms:
        if arm.alias is not None:
            continue
        keys = _reduction_keys(arm, role, alphas)
        same_fit = arm.name == STATIC or (arm.name in nt.ARMS and arm.snapshot == FIXED
                                         and arm.info.get('shrinkage_rule') == 'UNSHRUNK')
        if cell['block'] == 'N3_F1_FILTER':
            same_fit = arm.name in (STATIC, SCALAR, GROUPED, nt.ALIGNED, nt.MOMENT)
        if archived is not None and same_fit and all(key in archived and len(archived[key]) == count for key in keys):
            arrays.update({key: archived[key] for key in keys})
        else:
            pending.append(arm)
    if pending:
        cell_id = 0 if scenario is None else CELLS[scenario]
        reduce = _maxima if role == 'CAL' else _hits(bounds, alphas)
        scored, signs = sweep(panel, pending, role, count, cell_id, scenario, sub_batch, reduce, qml=role == 'HOLD')
        arrays.update({key: value.reshape(-1, signs) if signs == 2 else value for key, value in scored.items()})
    for arm in arms:
        if arm.alias is None:
            continue
        reference = replace(arm, name=arm.alias[0], snapshot=arm.alias[1])
        for key, ref in zip(_reduction_keys(arm, role, alphas), _reduction_keys(reference, role, alphas), strict=True):
            arrays[key] = arrays[ref]
    return arrays


def _stage(folder, name, signature, compute, publish=None):
    arrays = _read_stage(folder, name, signature)
    if arrays is None:
        arrays = compute()
        keys = list(arrays)
        nt._atomic(folder / f'{name}.npz', lambda target: _savez(target, [arrays[k] for k in keys]))
        nt._atomic(folder / f'{name}.json', lambda target: target.write_text(json.dumps(
            dict(signature=signature, status='COMPLETE', keys=[list(k) for k in keys]))))
    if publish is not None:
        publish(arrays)
    return arrays


def base_outcomes(first):
    """Return lag-zero event outcomes and per-base recall and capped loss averaged over the two signs."""
    events = event_outcomes(first, trajectory_days=T, onset=ONSET, horizon=H)
    hit, loss = events['hit'].astype(float), events['loss'].astype(float)
    if hit.ndim == 2:
        hit, loss = hit.mean(axis=1), loss.mean(axis=1)
    return events, hit, loss


def _arm_fields(arm, basis):
    return dict(arm=arm.name, basis=basis, snapshot=arm.snapshot, access=arm.access,
                alias_of=None if arm.alias is None else '|'.join(arm.alias), **arm.info)


def _contrast_row(identity, left, right, scenario, alpha, metric, access, fpr, fpr_ref, x, y, binary,
                  reference_block):
    return dict(identity, arm=left[0], snapshot=left[1], basis=left[2], reference_arm=right[0],
                reference_block=reference_block, reference_snapshot=right[1], reference_basis=right[2],
                scenario=scenario, alpha=alpha, metric=metric, access=access, fpr=fpr, fpr_ref=fpr_ref,
                risk_comparable=risk_eligible(fpr, fpr_ref, alpha=alpha, tolerance=TOLERANCE),
                **paired_contrast(x, y, binary=binary))


def _paired_rows(identity, by_key, scenario, alpha, pairs, metrics, fpr):
    rows = []
    for left, right in pairs:
        f, g = fpr[(*left, alpha)], fpr[(*right, alpha)]
        access = DEPLOYABLE if {by_key[left[:2]].access, by_key[right[:2]].access} == {DEPLOYABLE} else 'DIAGNOSTIC'
        for metric, (values, binary) in metrics.items():
            rows.append(_contrast_row(identity, left, right, scenario, alpha, metric, access, f, g,
                                      values[left], values[right], binary, identity['block']))
    return rows


def _publish(store, metrics, paired):
    store.upsert('METRICS.csv', [row for row in metrics if row['access'] == DEPLOYABLE], METRIC_KEY)
    store.upsert('ORACLES.csv', [row for row in metrics if row['access'] != DEPLOYABLE], METRIC_KEY)
    store.upsert('PAIRED.csv', paired, PAIRED_KEY)


def _signature(cell, arms, counts, alphas):
    return json.dumps([cell, PATH_BLOCK, T, ONSET, H, counts, alphas, [arm.tag for arm in arms]], sort_keys=True)


def evaluate(panel, cell, arms, scenarios, pairs, counts, store, *, sub_batch=32, alphas=ALPHAS):
    """Calibrate on CAL, score HOLD and every scenario on fixed paths; publish and receipt each finished stage."""
    if MAIN_ALPHA not in alphas:
        raise ValueError('the registered alpha .05 must be evaluated')
    alphas = tuple(float(a) for a in alphas)
    folder = store.cell_dir(cell)
    signature = _signature(cell, arms, counts, alphas)
    identity = dict(campaign=CAMPAIGN, scientific_label=p3.LABEL, final_status=FINAL, **cell)
    by_key = {(arm.name, arm.snapshot): arm for arm in arms}
    keys = [(arm.name, arm.snapshot, basis) for arm in arms for basis in arm.bases]
    maxima = _stage(folder, 'CAL', signature,
                    lambda: _score_stage(panel, cell, store, arms, 'CAL', counts['CAL'], None, sub_batch, alphas))
    bounds = {(*key, alpha): rank_boundary(maxima[key], alpha) for key in keys for alpha in alphas}

    def hold_rows(hold):
        metrics, paired = [], []
        fpr = {(*key, alpha): float((hold[('FIRST', *key, alpha)] > 0).mean()) for key in keys for alpha in alphas}
        for arm in arms:
            quality = hold[('QML', arm.name, arm.snapshot)]
            for basis in (arm.bases if arm.publish else ()):
                for alpha in alphas:
                    key = (arm.name, arm.snapshot, basis, alpha)
                    events, _, _ = base_outcomes(hold[('FIRST', *key)])
                    metrics.append(dict(identity, **_arm_fields(arm, basis), scenario='HOLD', alpha=alpha,
                                        status='COMPLETE', n_cal=counts['CAL'], n_hold=counts['HOLD'],
                                        cal_boundary=bounds[key][0], cal_rank_bound=bounds[key][1], fpr=fpr[key],
                                        null_incidence=float(events['hit'].mean()),
                                        prealarm=float(events['prealarm'].mean()), late=float(events['late'].mean()),
                                        no_alarm=float(events['no_alarm'].mean()),
                                        hold_qml=float(quality.mean()),
                                        hold_qml_se=float(quality.std(ddof=1) / math.sqrt(len(quality))),
                                        risk_band=abs(fpr[key] - alpha) <= TOLERANCE + 1e-14))
        for alpha in alphas:
            outcomes = {key: base_outcomes(hold[('FIRST', *key, alpha)])[0] for key in keys}
            measures = dict(HOLD_FPR=({k: v['alarm'] for k, v in outcomes.items()}, True),
                            HOLD_INTERVAL=({k: v['hit'] for k, v in outcomes.items()}, True))
            if alpha == MAIN_ALPHA:
                measures['QML_HOLD'] = ({key: hold[('QML', *key[:2])] for key in keys}, False)
            paired += _paired_rows(identity, by_key, 'HOLD', alpha, pairs, measures, fpr)
        _publish(store, metrics, paired)

    hold = _stage(folder, 'HOLD', signature,
                  lambda: _score_stage(panel, cell, store, arms, 'HOLD', counts['HOLD'], None, sub_batch, alphas,
                                       bounds), hold_rows)
    fpr = {(*key, alpha): float((hold[('FIRST', *key, alpha)] > 0).mean()) for key in keys for alpha in alphas}
    print(json.dumps(dict(cell, scenario='HOLD', arms=len(arms))), flush=True)
    for scenario in scenarios:
        role = 'VOL' if scenario == 'VOL' else 'ALT'
        support, intensity = SCENARIOS[scenario]

        def compute(role=role, scenario=scenario):
            return _score_stage(panel, cell, store, arms, role, counts[role], scenario, sub_batch, alphas, bounds)

        def scenario_rows(hits, scenario=scenario, support=support, intensity=intensity):
            vol = scenario == 'VOL'
            metrics, paired = [], []
            for alpha in alphas:
                summary = {key: base_outcomes(hits[('FIRST', *key, alpha)]) for key in keys}
                for arm in arms:
                    for basis in (arm.bases if arm.publish else ()):
                        key = (arm.name, arm.snapshot, basis)
                        events, recall, loss = summary[key]
                        lag = events['lag'][events['hit']]
                        metrics.append(dict(identity, **_arm_fields(arm, basis), scenario=scenario, alpha=alpha,
                                            status='COMPLETE', support=support, intensity=intensity,
                                            n_bases=len(recall), signs=1 if events['hit'].ndim == 1 else 2,
                                            recall=None if vol else float(recall.mean()),
                                            capped_loss=None if vol else float(loss.mean()),
                                            nuisance_alert=float(recall.mean()) if vol else None,
                                            alarm=float(events['alarm'].mean()),
                                            conditional_lag=float(lag.mean()) if lag.size else None,
                                            prealarm=float(events['prealarm'].mean()),
                                            late=float(events['late'].mean()), no_alarm=float(events['no_alarm'].mean()),
                                            fpr=fpr[(*key, alpha)]))
                if vol:
                    measures = dict(VOL_ALERT=({k: v[0]['hit'] for k, v in summary.items()}, True))
                else:
                    measures = dict(RECALL=({k: v[1] for k, v in summary.items()}, False),
                                    LOSS=({k: v[2] for k, v in summary.items()}, False))
                paired += _paired_rows(identity, by_key, scenario, alpha, pairs, measures, fpr)
            _publish(store, metrics, paired)

        _stage(folder, scenario, signature, compute, scenario_rows)
        print(json.dumps(dict(cell, scenario=scenario, arms=len(arms))), flush=True)


def compare_nested(store, cell, arms, scenarios):
    """Pair N1C with the same N1B paths and the same fixed or VALID-selected schedule."""
    nested_dir, full_dir = store.cell_dir(cell), store.cell_dir(dict(cell, block='N1B'))
    nested_hold, full_hold = _read_stage(nested_dir, 'HOLD'), _read_stage(full_dir, 'HOLD')
    if nested_hold is None or full_hold is None:
        return
    identity = dict(campaign=CAMPAIGN, scientific_label=p3.LABEL, final_status=FINAL, **cell)
    rows = []
    for scenario in ('HOLD', *scenarios):
        nested, full = ((nested_hold, full_hold) if scenario == 'HOLD' else
                        (_read_stage(nested_dir, scenario), _read_stage(full_dir, scenario)))
        if nested is None or full is None:
            continue
        for arm in arms:
            if arm.name not in BLOCKS['N1C'].arms or not arm.publish:
                continue
            for basis in arm.bases:
                signal = (arm.name, arm.snapshot, basis)
                for alpha in ALPHAS:
                    key = ('FIRST', *signal, alpha)
                    if key not in nested or key not in full:
                        continue
                    f, g = float((nested_hold[key] > 0).mean()), float((full_hold[key] > 0).mean())
                    nx, nr, nl = base_outcomes(nested[key])
                    fx, fr, fl = base_outcomes(full[key])
                    if scenario == 'HOLD':
                        measures = [('HOLD_FPR', nx['alarm'], fx['alarm'], True),
                                    ('HOLD_INTERVAL', nx['hit'], fx['hit'], True)]
                        if alpha == MAIN_ALPHA:
                            qml = ('QML', *signal[:2])
                            measures.append(('QML_HOLD', nested[qml], full[qml], False))
                    elif scenario == 'VOL':
                        measures = [('VOL_ALERT', nr, fr, True)]
                    else:
                        measures = [('RECALL', nr, fr, False), ('LOSS', nl, fl, False)]
                    for metric, x, y, binary in measures:
                        rows.append(_contrast_row(identity, signal, signal, scenario, alpha, metric, DEPLOYABLE,
                                                  f, g, x, y, binary, 'N1B'))
    store.upsert('PAIRED.csv', rows, PAIRED_KEY)


def geometry_rows(panel, scenarios=GEOMETRY_SCENARIOS, n_random=OFFICIAL['ALT']):
    """Summarize the registered deltas on TRAIN bases and each present bank's member maximum."""
    common = panel.data.common
    identity = dict(campaign=CAMPAIGN, scientific_label=p3.LABEL, final_status=FINAL, block='GEOMETRY',
                    generator=panel.source.generator, panel=panel.source.panel, namespace=panel.source.namespace,
                    intensity_measure=intensity_measure(panel.source.generator))
    rows = []
    banks = {name: members for name, members in JOINT_BANKS.items() if set(members) <= set(panel.bases)}
    for scenario in scenarios:
        support, intensity = SCENARIOS[scenario]
        deltas = panel.deltas(scenario, np.arange(n_random if support == 'RANDOM_RESIDUAL' else 1))
        values = {name: [projection_sensitivity(common, basis, delta) for delta in deltas]
                  for name, basis in panel.bases.items()}
        for name in (*panel.bases, *banks):
            stats = {}
            for phase in ('onset', 'steady'):
                members = banks.get(name, (name,))
                fraction = np.max([[v[f'{phase}_fraction'] for v in values[m]] for m in members], axis=0)
                total = np.array([v[f'{phase}_total'] for v in values[members[0]]])
                stats.update({f'{phase}_fraction_mean': fraction.mean(), f'{phase}_fraction_min': fraction.min(),
                              f'{phase}_fraction_p10': np.quantile(fraction, .1),
                              f'{phase}_fraction_median': np.median(fraction),
                              f'{phase}_fraction_p90': np.quantile(fraction, .9),
                              f'{phase}_fraction_max': fraction.max(), f'{phase}_total_mean': total.mean()})
            rows.append(dict(identity, basis=name, scenario=scenario, support=support, intensity=intensity,
                             n_deltas=len(deltas), **{k: float(v) for k, v in stats.items()}))
    return rows


def _cell(spec, cohort, panel, seed):
    generator = panel.source.generator
    return dict(block=spec.name, cohort=cohort, generator=generator, panel=int(panel.source.panel), seed=int(seed),
                namespace=int(panel.source.namespace), intensity_measure=intensity_measure(generator))


def _fmt(value):
    return 'none' if value is None or (isinstance(value, float) and math.isnan(value)) else f'{value:.4g}'


def write_report(store):
    """Write the generated paired-row digest to the private run directory."""
    path = Path(store.output) / 'PAIRED.csv'
    paired = pd.read_csv(path, float_precision='round_trip') if path.exists() else pd.DataFrame()
    lines = [f'# {CAMPAIGN} C5', '', f'- scientific label: {p3.LABEL}', f'- decision: {FINAL}',
             '- intervals are Wald intervals over bases conditional on fit, CAL, panel and donor; nothing is pooled '
             'across seeds or panels', '- location intensities are Gaussian J proxies (F3: stationary Cbar), not KL',
             '- cohort PILOT uses CAL=HOLD=1024 and ALT=VOL=256; OFFICIAL uses 2048/2048/512/512', '']
    if not paired.empty:
        main = paired[(paired['alpha'] == MAIN_ALPHA) & paired['metric'].isin(('LOSS', 'RECALL', 'VOL_ALERT', 'HOLD_FPR'))]
        header = ('| cohort | generator | panel | seed | arm | basis | snapshot | reference | scenario | metric '
                  '| delta | lo95 | hi95 | risk comparable |')
        for block, rows in main.groupby('block', sort=True):
            lines += [f'## {block}', '', header, '|' + '---|' * 14]
            for row in rows.to_dict('records'):
                reference = f"{row['reference_arm']}/{row['reference_basis']}/{row['reference_snapshot']}"
                lines.append(f"| {row['cohort']} | {row['generator']} | {row['panel']} | {row['seed']} | {row['arm']} "
                             f"| {row['basis']} | {row['snapshot']} | {reference} | {row['scenario']} "
                             f"| {row['metric']} | {_fmt(row['delta'])} | {_fmt(row['lo95'])} | {_fmt(row['hi95'])} "
                             f"| {row['risk_comparable']} |")
            lines.append('')
    nt._atomic(Path(store.root) / 'paired-summary.md', lambda target: target.write_text('\n'.join(lines) + '\n'))


def plot_curves(store, namespace):
    """Draw the seed-101 TAIL operating curves from the published HOLD and ALT rows."""
    import matplotlib.pyplot as plt

    frame = pd.read_csv(store.output / 'METRICS.csv', float_precision='round_trip')
    names = (STATIC, nt.TEMP_800, nt.ALIGNED, nt.SHUFFLED, nt.MOMENT)
    sample = frame.loc[frame['block'].eq('N1B') & frame['cohort'].eq('OFFICIAL') & frame['seed'].eq(101)
                       & frame['namespace'].eq(namespace) & frame['basis'].eq(SPREAD8)
                       & frame['snapshot'].isin((FIXED, NONE)) & frame['arm'].isin(names)]
    key = ['generator', 'panel', 'arm', 'alpha']
    hold = sample.loc[sample['scenario'].eq('HOLD'), [*key, 'null_incidence']]
    tail = sample.loc[sample['scenario'].eq('TAIL_125'), [*key, 'recall']]
    paired = hold.merge(tail, on=key, validate='one_to_one')
    if len(paired) != 4 * len(names) * len(ALPHAS):
        raise ValueError(f'expected complete seed-101 TAIL operating points, observed {len(paired)}')
    fig, grid = plt.subplots(2, 2, sharex=True, sharey=True, figsize=(9.4, 6.7))
    colors = ('#35445e', '#388280', '#355dc4', '#bc661e', '#98467b')
    labels = ('STATIC', 'TEMP 800', 'JEPA aligned', 'JEPA shuffled', 'MOMENT')
    for row, generator in enumerate((F1, F2)):
        for panel in (0, 1):
            ax = grid[row, panel]
            local = paired.loc[paired['generator'].eq(generator) & paired['panel'].eq(panel)]
            for name, color, label in zip(names, colors, labels, strict=True):
                points = local.loc[local['arm'].eq(name)].sort_values('alpha')
                ax.plot(100 * points['null_incidence'], 100 * points['recall'], 'o-', color=color,
                        markersize=4, linewidth=1.5, label=label)
            ax.set_title(f'F{row + 1} · Panel {panel}')
            ax.grid(True, alpha=.24)
    fig.suptitle('TAIL at J = 0.125 · Fixed checkpoints · Seed 101')
    fig.supxlabel('Normal first-alarm incidence during the window (%)', y=.075)
    fig.supylabel('Shift recall during the same window (%)')
    handles, legend = grid[0, 0].get_legend_handles_labels()
    fig.legend(handles, legend, loc='lower center', ncol=len(names), frameon=False)
    fig.subplots_adjust(left=.11, right=.97, top=.88, bottom=.16, hspace=.31, wspace=.25)
    fig.savefig(store.output / 'COURVES.png', dpi=180)
    plt.close(fig)


def _choose(registered, chosen, label, parser):
    if chosen is None:
        return tuple(registered)
    chosen = tuple(dict.fromkeys(chosen if isinstance(chosen, (list, tuple)) else (chosen,)))
    if not set(chosen) <= set(registered):
        parser.error(f'{label} {chosen} outside the registered {tuple(registered)}')
    return chosen


def _configure(device):
    p3._configure_device(torch.device(device).type)


def run_train(args, store, parser):
    """Train missing registered fits of N1B, N1C or N4B for the selected generator, panel, seed and arm."""
    spec = BLOCKS[args.block]
    if spec.fits != spec.name:
        parser.error('only N1B, N1C and N4B own fits; other blocks reuse N1B checkpoints')
    names = _choose(spec.arms, args.arm, 'arm', parser)
    for generator in _choose(spec.generators, args.generator, 'generator', parser):
        for panel_id in _choose(spec.panels, args.panel, 'panel', parser):
            panel = Panel.build(generator, panel_id, args.device, namespace=args.namespace, historical=False)
            raw_train = panel.data.raw[:spec.train[0], :spec.train[1]]
            for seed in _choose(spec.seeds, args.seed, 'seed', parser):
                for name in names:
                    ensure_fit(store, spec.fits, panel, name, seed, raw_train, train=True)


def run_eval(args, store, parser):
    """Evaluate the selected cells of one block on the registered fixed paths."""
    spec = BLOCKS[args.block]
    names = _choose(spec.arms, args.arm, 'arm', parser) if spec.arms else ()
    counts, cohort = (PILOT, 'PILOT_SMALL') if args.pilot else (OFFICIAL, 'OFFICIAL')
    scenarios = spec.scenarios
    if args.random_residual and RANDOM_RESIDUAL not in scenarios:
        scenarios = (*scenarios, RANDOM_RESIDUAL)
    scenarios = _choose(scenarios, args.scenario, 'scenario', parser)
    bases = _choose(tuple(dict.fromkeys((*spec.static_bases, *spec.neural_bases))), args.basis, 'basis', parser)
    for generator in _choose(spec.generators, args.generator, 'generator', parser):
        for panel_id in _choose(spec.panels, args.panel, 'panel', parser):
            panel = Panel.build(generator, panel_id, args.device, namespace=args.namespace,
                                historical=args.historical or spec.name == 'N3')
            if spec.name in ('N2_STATIC', 'N4B'):
                store.upsert('GEOMETRY.csv', geometry_rows(panel), GEOMETRY_KEY)
            if spec.name == 'N2_CONTROLS':
                panel.bases.update(random_bank_bases(panel.data.common, panel.data.raw, args.namespace, panel_id))
                store.upsert('GEOMETRY.csv', geometry_rows(panel, (*GEOMETRY_SCENARIOS, 'FACTOR_125')), GEOMETRY_KEY)
            for seed in _choose(spec.seeds, args.seed, 'seed', parser):
                arms, missing = block_arms(spec, panel, seed, store, names, train=args.train_missing,
                                           historical=args.historical)
                cell = _cell(spec, cohort, panel, seed)
                if missing and not args.partial:
                    print(json.dumps(dict(cell, status='SKIPPED_MISSING_FITS', missing=missing)), flush=True)
                    continue
                arms = [replace(arm, bases=tuple(b for b in arm.bases if b in bases))
                        for arm in arms if any(b in bases for b in arm.bases)]
                evaluate(panel, cell, arms, scenarios, resolve_pairs(arms, pair_specs(spec.name, arms)), counts, store,
                         sub_batch=args.sub_batch)
                if spec.name == 'N1C':
                    compare_nested(store, cell, arms, scenarios)


def run_geometry(args, store, parser):
    """Publish GEOMETRY.csv rows for the selected generators and panels."""
    for generator in _choose(GENERATORS, args.generator, 'generator', parser):
        for panel_id in _choose((0, 1), args.panel, 'panel', parser):
            panel = Panel.build(generator, panel_id, args.device, namespace=args.namespace, historical=False)
            store.upsert('GEOMETRY.csv', geometry_rows(panel), GEOMETRY_KEY)


def main(argv=None):
    """Command line entry point for fits, evaluation and summaries."""
    parser = argparse.ArgumentParser(description='NIGHT C5 matched fits, paired evaluation, geometry and report')
    parser.add_argument('command', choices=('train', 'eval', 'geometry', 'report', 'plot'))
    parser.add_argument('--block', choices=tuple(BLOCKS))
    parser.add_argument('--generator', choices=tuple(GENERATOR_NAMES))
    parser.add_argument('--panel', type=int)
    parser.add_argument('--seed', type=int)
    parser.add_argument('--arm', action='append', choices=nt.ARMS)
    parser.add_argument('--basis', action='append', choices=N2_CONTROL_BASES)
    parser.add_argument('--scenario', action='append',
                        choices=tuple(name for name in SCENARIOS if name not in VAR_TARGETS and name != CORR_REFLECT))
    parser.add_argument('--namespace', type=int, default=NAMESPACE)
    parser.add_argument('--pilot', action='store_true', help='CAL=HOLD=1024, ALT=VOL=256, labeled PILOT_SMALL')
    parser.add_argument('--sub-batch', type=int, default=32)
    parser.add_argument('--historical', action='store_true', help='add historical EWMA/FACTOR_GARCH to N1/N2 blocks')
    parser.add_argument('--random-residual', action='store_true', help='add RANDOM_RESIDUAL_125 where not registered')
    parser.add_argument('--train-missing', action='store_true')
    parser.add_argument('--partial', action='store_true', help='evaluate even when some registered fits are missing')
    parser.add_argument('--device', default='cuda' if torch.cuda.is_available() else 'cpu')
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    args = parser.parse_args(argv)
    if args.generator is not None:
        args.generator = GENERATOR_NAMES[args.generator]
    if args.sub_batch < 1 or PATH_BLOCK % args.sub_batch:
        parser.error(f'--sub-batch must divide PATH_BLOCK={PATH_BLOCK}')
    if args.command in ('train', 'eval') and args.block is None:
        parser.error('train and eval need --block')
    store = Store(args.output, args.root)
    if args.command == 'report':
        write_report(store)
        return
    if args.command == 'plot':
        plot_curves(store, args.namespace)
        return
    _configure(args.device)
    {'train': run_train, 'eval': run_eval, 'geometry': run_geometry}[args.command](args, store, parser)


if __name__ == '__main__':
    main()
