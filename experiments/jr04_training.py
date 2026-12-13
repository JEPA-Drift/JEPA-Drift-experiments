import copy
import hashlib
import math
import struct
import time

import numpy as np
import torch

from experiments import jepa_gaussian_data as history
from experiments import jr_gaussian_data as data
from experiments import jr_gaussian_diagnostics as moments
from experiments import jr_gaussian_state as state
from experiments import pca_info_online as pio
from experiments.jr_gaussian_runtime import NpyJsonCheckpoint, _profile_config
from jepadrift.jepa import ca_tjepa, gaussian_adapter as legacy, jr_gaussian as model


ROOT = 2026121003
RECIPES = ('L0', 'T1', 'G1', 'G2')
FAMILIES = tuple(history.FAMILIES)
ROLES = {
    'SCREEN': {'REP_TRAIN': 1000, 'REP_VALID': 500, 'PROBE_FIT': 1000, 'DEV_MODEL': 1000},
    'REPLICATION': {'REP_TRAIN': 1000, 'REP_VALID': 500, 'REP_TEST': 1000, 'PROBE_FIT': 1000,
                    'PROBE_TEST': 1000, 'READOUT_FIT': 1000, 'READOUT_CHECK': 1000},
    'DEV_READOUT': {'DEV_CAL': 399, 'DEV_NULL': 200, 'DEV_ALT': 50},
}
FITS = {'SCREEN': (100,), 'REPLICATION': (200, 201, 202), 'DEV_READOUT': (200,)}
NETWORKS = {'SCREEN': (11, 12, 13, 14, 15), 'REPLICATION': (21, 22, 23), 'DEV_READOUT': (21,)}
PURPOSES = frozenset(('rows', 'shift', 'mask_train', 'mask_eval', 'mask_bank', 'batches', 'init',
                      'random_axes', 'shuffle', 'probe_bootstrap', 'health_bootstrap'))
INIT_FAMILY = {'L0': 'L0_T1', 'T1': 'L0_T1', 'G1': 'G1', 'G2': 'G2'}


def seed_words(stage, role, fit, network, family, ordinal, purpose):
    base, _, suffix = stage.partition(':')
    ints = (fit, network, ordinal)
    if (role not in ROLES.get(base, {}) or any(type(i) is not int or not 0 <= i < 2**32 for i in ints)
            or fit not in FITS[base] or network not in (0, *NETWORKS[base]) or purpose not in PURPOSES
            or family not in ('NONE', *FAMILIES) or (purpose == 'init') != bool(suffix)
            or (suffix and suffix not in INIT_FAMILY.values())):
        raise state.AuthorityRefused('unregistered JR04 seed address')
    if purpose == 'rows' and (network != 0 or ordinal >= (ROLES[base][role] if base == 'DEV_READOUT' else 1)
                              or (role == 'DEV_ALT') != (family != 'NONE')):
        raise state.AuthorityRefused('row seed is outside its registered cohort')
    raw = state.dumps([data.TAG, ROOT, stage, role, fit, network, family, ordinal, purpose]).rstrip(b'\n')
    return [data.NAMESPACE, ROOT, *struct.unpack('<8I', hashlib.sha256(raw).digest())]


def rng(words):
    return np.random.default_rng(np.random.SeedSequence(words))


def fixture_spec(recipe, index, *, epochs):
    if recipe not in RECIPES or not 0 <= index < 32 or epochs not in (1, 2):
        raise state.AuthorityRefused('unregistered JR04 technical fixture')

    def words(purpose):
        stage = 'QUAL:' + INIT_FAMILY[recipe] if purpose == 'init' else 'QUAL'
        return data.seed_words([data.TAG, data.QUAL_ROOT, stage, 'QUAL_PROFILE', data.QUAL_FIT, 901 + index, 'NONE',
                                0, purpose])

    return {'recipe': recipe, 'scope': 'QUAL', 'epochs': epochs,
            'seeds': {key: words(purpose) for key, purpose in (('init', 'init'), ('batches', 'batches'),
                      ('train_masks', 'mask_train'), ('eval_masks', 'mask_eval'))},
            'bank': words('mask_bank'), 'slots': words('shuffle')}


def fixture_rows(n, train_days, valid_days, index):
    if (n, train_days, valid_days) not in ((32, 32, 16), (239, 128, 64)) or not 0 <= index < 32:
        raise state.AuthorityRefused('fixture dimensions exceed JR04_PREP')
    frame, spectrum = history.population(n)

    def draw(days, ordinal):
        generator = rng([data.NAMESPACE, data.QUAL_ROOT, data.QUAL_FIT, index, ordinal])
        return (generator.standard_normal((days, n)) * np.sqrt(spectrum)) @ frame.T

    return draw(train_days, 0), draw(valid_days, 1)


def scientific_options(stage, fit_id, network, recipe):
    role = 'REP_TRAIN'
    return {'recipe': recipe, 'scope': 'SCIENTIFIC', 'epochs': 200,
            'seeds': {'init': seed_words(stage + ':' + INIT_FAMILY[recipe], role, fit_id, network, 'NONE', 0, 'init'),
                      'batches': seed_words(stage, role, fit_id, network, 'NONE', 0, 'batches'),
                      'train_masks': seed_words(stage, role, fit_id, network, 'NONE', 0, 'mask_train'),
                      'eval_masks': seed_words(stage, 'REP_VALID', fit_id, network, 'NONE', 0, 'mask_eval')},
            'bank': seed_words(stage, role, fit_id, 0, 'NONE', 0, 'mask_bank'),
            'slots': seed_words(stage, role, fit_id, 0, 'NONE', 0, 'mask_eval')}


def panel(stage, role, fit):
    if stage not in ('SCREEN', 'REPLICATION'):
        raise state.AuthorityRefused('day panels require the scientific fit namespace')
    key = seed_words(stage, role, fit, 0, 'NONE', 0, 'rows')
    frame, spectrum = history.population(239)
    return (rng(key).standard_normal((ROLES[stage][role], 239)) * np.sqrt(spectrum)) @ frame.T


def direction(stage, role, fit, network, family, ordinal):
    generator = rng(seed_words(stage, role, fit, network, family, ordinal, 'shift'))
    frame, spectrum = history.population(239)
    support = pio.DRIFT_FAMILIES[family][1]
    samples = (generator.standard_normal((1, len(history.ELIGIBLE))) if support is None else
               generator.choice((-1., 1.), size=(1, len(support))))
    return pio.population_drift(frame, spectrum, history.APPLICATION, list(history.ELIGIBLE), family,
                                history.I_STAR, samples)['delta'][0]


def path_rows(role, family, ordinal):
    key = seed_words('DEV_READOUT', role, 200, 0, family, ordinal, 'rows')
    frame, spectrum = history.population(239)
    rows = (rng(key).standard_normal((250, 239)) * np.sqrt(spectrum)) @ frame.T
    return rows if family == 'NONE' else history.inject(rows, direction('DEV_READOUT', role, 200, 0, family, ordinal), 1)


class EpochStore(NpyJsonCheckpoint):
    def __init__(self, fd, binding):
        super().__init__(fd)
        self.binding = binding

    def save(self, payload):
        super().save({**payload, 'run_binding': self.binding})

    def load(self):
        payload = super().load()
        if payload is not None and payload.get('run_binding') != self.binding:
            raise state.StageCorrupt('epoch belongs to a different source, environment or seed binding')
        return payload


def bank(n, days, options):
    order = rng(options['bank']).permutation(n)
    indices = ((np.arange(8) * n // 8)[:, None] + np.arange(2 * n // 5)) % n
    masks = np.zeros((8, n), dtype=bool)
    np.put_along_axis(masks, order[indices], True, axis=1)
    slots = np.empty(days, dtype=np.int64)
    slots[rng(options['slots']).permutation(days)] = np.arange(days) % 8
    return model.Bank(masks, slots)


def _validate_fit(train, valid, options):
    recipe, epochs, scope = (options[key] for key in ('recipe', 'epochs', 'scope'))
    if train.ndim != 2 or valid.ndim != 2 or train.shape[1] != valid.shape[1] or recipe not in RECIPES:
        raise state.AuthorityRefused('incompatible JR04 fit panels')
    size = (train.shape[1], len(train), len(valid))
    if scope == 'QUAL':
        if (size not in ((32, 32, 16), (239, 128, 64)) or epochs not in (1, 2)
                or (size[0] == 239 and epochs != 1)):
            raise state.AuthorityRefused('technical fit exceeds the authorized fixture')
    elif scope != 'SCIENTIFIC' or size != (239, 1000, 500) or epochs != 200:
        raise state.AuthorityRefused('scientific fit differs from the frozen JR04 envelope')
    if any(not np.isfinite(rows).all() for rows in (train, valid)):
        raise state.StageCorrupt('nonfinite training panel')


def moment_record(rows):
    blocks = [(i, moments.central_block(block)) for i, block in enumerate(np.array_split(rows, math.ceil(len(rows) / 64)))]
    record = moments.merge_canonical(blocks)
    skew, excess, invalid = moments.shape_stats(record)
    return {'n': record.n, 'mean': record.mu.tolist(), 'M2': record.M2.tolist(), 'M3': record.M3.tolist(),
            'M4': record.M4.tolist(), 'amax': record.amax.tolist(), 'skewness': [None if bad else x for x, bad in zip(skew, invalid)],
            'excess_kurtosis': [None if bad else x for x, bad in zip(excess, invalid)]}


class NonfiniteSeed(ValueError):
    pass


def fit(train, valid, options, checkpoint):
    try:
        return _fit(train, valid, options, checkpoint)
    except model.BlockedIntegrity as error:
        if str(error) != 'nonfinite model output':
            raise
        reason = str(error)
    except NonfiniteSeed as error:
        reason = str(error)
    previous = checkpoint.load() or {}
    return None, {'recipe': options['recipe'], 'scope': options['scope'], 'status': 'NONFINITE',
                  'reason': reason, 'steps': previous.get('step', 0), 'history': previous.get('history', []),
                  'frozen': previous.get('frozen')}


def _fit(train, valid, options, checkpoint):
    _validate_fit(train, valid, options)
    recipe, maximum, scope = (options[key] for key in ('recipe', 'epochs', 'scope'))
    words = legacy._seeds(options['seeds'])
    count, n = train.shape
    groups = math.ceil(count / 64)
    prep = legacy.fit_preprocessor(train)
    frozen = {'s': prep[0].tolist(), 'b': prep[1].tolist()}
    network = model.build(recipe, n, words['init'], device='cpu')
    streams = {key: rng(words[key]) for key in legacy.SEED_LABELS[1:]}
    legacy_mode = recipe == 'L0'
    cfg = _profile_config()
    cfg['train']['max_epochs'] = maximum
    if legacy_mode:
        optimizer = torch.optim.AdamW([p for p in network.parameters() if p.requires_grad], lr=.001, weight_decay=.01)
        t, v = [legacy.as_tensors(legacy.standardize(rows, *prep), prep[1]) for rows in (train, valid)]
        valid_mask = legacy.draw_masks(n, len(valid), streams['eval_masks'])
        anchors = None
    else:
        reference = bank(n, count, options)
        anchors = model.fit_anchors(network, train, reference, prep)._replace(bank=reference)
        t, v = (model._inputs(network, rows, prep) for rows in (train, valid))
        valid_slots = np.empty(len(valid), dtype=np.int64)
        valid_slots[streams['eval_masks'].permutation(len(valid))] = np.arange(len(valid)) % 8
        train_mask = model._masks(reference.masks[reference.train_slots], t[0].shape)
        valid_mask = model._masks(reference.masks[valid_slots], v[0].shape)
        optimizer = model._optimizer(network)
    anchor_sha = None if anchors is None else anchors.digest
    identity = model._digest('jr04-fit/1', options, train, valid, anchor_sha)
    history_rows, best, best_raw, selection, first, step, stopped = [], None, None, model.Selection(), 1, 0, False
    previous = checkpoint.load()
    if previous is not None:
        epoch = previous['epoch']
        if (previous['identity'] != identity or previous['frozen'] != frozen
                or not 1 <= epoch <= maximum or previous['step'] != epoch * groups
                or len(previous['history']) != epoch or tuple(previous['rng']) != tuple(streams)):
            raise state.StageCorrupt('saved epoch does not match the authorized training geometry')
        model._checkpoint_model(network, previous['model'])
        optimizer.load_state_dict(previous['optimizer'])
        for key, stream in streams.items():
            stream.bit_generator.state = previous['rng'][key]
        history_rows, best, best_raw, selection, first, step, stopped = (
            previous['history'], previous['best'], previous['best_raw'], previous['selection'], epoch + 1,
            previous['step'], previous['stopped'])
    horizon = (maximum if legacy_mode else 200) * groups
    for epoch in range(first, maximum + 1) if not stopped else ():
        start = time.process_time_ns()
        network.train()
        objective_sum = 0.
        for ids in np.array_split(streams['batches'].permutation(count), groups):
            mask = legacy.draw_masks(n, len(ids), streams['train_masks'])
            if legacy_mode:
                u, C, b, present = t
                idx = torch.from_numpy(ids)
                prediction = ca_tjepa.jepa_errors(network, u[idx], C[idx], b, present[idx], mask, .001).mean()
                odd, even, _ = ca_tjepa.heads(network, u[idx], C[idx], b, present[idx], .001)
                (v_o, c_o), (v_e, c_e) = (ca_tjepa.var_cov(z, .0001) for z in (odd, even))
                loss = prediction + (v_o + v_e) / 2 + .04 * ((c_o + c_e) / 2)
            else:
                terms = model._losses(network, model._slice(t, ids), mask, anchors, step)
                loss = terms['pretext'].mean() + terms['variance'] + .04 * terms['covariance']
            if not torch.isfinite(loss):
                raise NonfiniteSeed('nonfinite JR04 training objective')
            optimizer.zero_grad()
            loss.backward()
            if not all(p.grad is None or torch.isfinite(p.grad).all() for p in network.parameters()):
                raise NonfiniteSeed('nonfinite JR04 training gradient')
            optimizer.step()
            if legacy_mode:
                ca_tjepa.ema_step(network, ca_tjepa.momentum(step, horizon, .996, .9995))
            else:
                model._ema(network, ca_tjepa.momentum(step, horizon, .996, .9995))
            step += 1
            objective_sum += float(loss.detach()) * len(ids)
        network.eval()
        optimizer.zero_grad()
        if legacy_mode:
            u, C, b, present = v
            raw = float(ca_tjepa.evaluate(network, u, C, b, present, np.arange(len(valid)), valid_mask, .001))
            score = -raw
            epoch_result = {'raw_mse': raw, 'gates': {'G0': 'PASS'}, 'precision': None,
                            'valid_tokens': int(valid_mask.sum()), 'valid_days': len(valid)}
            eligible = math.isfinite(raw)
            if not eligible:
                raise NonfiniteSeed('nonfinite L0 validation loss')
            if best_raw is None or raw < best_raw['mse']:
                selection = model.Selection(epoch, score, 1, 0)
                best = copy.deepcopy(network.state_dict())
            else:
                selection = selection._replace(stale=selection.stale + 1)
            stopped = selection.stale >= 10
        else:
            sample = slice(0, min(64, count))
            grads = model._gradient_report(network, model._losses(network, model._slice(t, sample), train_mask[sample], anchors, 0))
            metrics, controls = model._risk_controls(network, t, v, anchors, train_mask, valid_mask, valid_slots)
            metrics['geometry'] = model._epoch_geometry(network, v, reference.masks)
            precision = model.precision_check(network, prep, train, valid, batches=(1, 64))
            metrics['integrity'] = all(not p.requires_grad and p.grad is None for p in network.target.parameters())
            gates = model.epoch_gates(metrics, cfg)
            if gates['G0'] != 'PASS':
                raise state.StageCorrupt('G0 failed')
            selection, stopped = model.select_step(selection, epoch, gates['admissible'], gates['score'])
            if selection.best_epoch == epoch:
                best = copy.deepcopy(network.state_dict())
            raw = controls['raw_mse']
            group_sd = metrics['target_group_sd']
            counts = np.asarray(controls.pop('group_counts')).reshape(8, -1)
            controls.update(group_counts={'min': counts.min(axis=1).tolist(), 'max': counts.max(axis=1).tolist(),
                                          'sum': counts.sum(axis=1).tolist()},
                            group_sd_quantiles=(np.quantile(group_sd, [.05, .25, .50, .75, .95]).tolist()
                                                if group_sd.size else None),
                            init_variance_median=float(np.median(metrics['target_var_init'])),
                            variance_median=None if metrics['target_var'] is None else float(np.median(metrics['target_var'])))
            epoch_result = {'gates': gates, 'target_controls': controls, 'geometry': metrics['geometry'],
                            'raw_mse': raw, 'precision': precision, 'gradients': grads, 'valid_days': len(valid),
                            'valid_tokens': int(valid_mask.sum()) if recipe == 'T1' else None}
        if not math.isfinite(raw) or not math.isfinite(objective_sum):
            raise NonfiniteSeed('nonfinite JR04 epoch diagnostic')
        weights = copy.deepcopy(network.state_dict())
        if best_raw is None or raw < best_raw['mse']:
            best_raw = {'epoch': epoch, 'mse': raw, 'model': weights}
        history_rows.append({'epoch': epoch, 'step': step, 'objective': objective_sum / count, 'train_days': count,
                             'cpu_ns': time.process_time_ns() - start, **epoch_result})
        checkpoint.save({'identity': identity, 'phase': 'EPOCH_SEALED', 'epoch': epoch, 'step': step,
                         'model': weights, 'optimizer': optimizer.state_dict(), 'best_raw': best_raw,
                         'rng': {key: stream.bit_generator.state for key, stream in streams.items()},
                         'history': history_rows, 'selection': selection, 'best': best, 'stopped': stopped,
                         'frozen': frozen})
        if stopped:
            break
    model._checkpoint_model(network, best if best is not None else best_raw['model'])
    network.eval().requires_grad_(False)
    odd = model.extract(network, valid, prep, mode='full')['odd']
    geometry = model.geometry(odd, model._raw_floor(np.abs(odd)))
    record = {'recipe': recipe, 'status': 'PASS' if best is not None else 'NO_ELIGIBLE_CHECKPOINT',
              'best_epoch': selection.best_epoch, 'best_raw_epoch': best_raw['epoch'], 'steps': step,
              'anchor_sha256': anchor_sha, 'history': history_rows, 'moments': moment_record(odd), 'representation': geometry,
              'frozen': frozen, 'scope': scope}
    return (network if best is not None else None), record
