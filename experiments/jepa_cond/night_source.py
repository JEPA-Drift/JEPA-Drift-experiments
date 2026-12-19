import math
from dataclasses import dataclass
from functools import cache

import numpy as np

from experiments.jepa_fast import financial_core as legacy

from .sources import BURN, F1, F2, MEAN_BLOCK, P, REF_PANEL, signed_alternatives


def _frozen(array):
    array = np.asarray(array, dtype=float)
    array.setflags(write=False)
    return array


NAMESPACE = 2026121901
F3 = 'F3_SWITCH_COV'
GENERATORS = (F1, F2, F3)
ROLE_IDS = {'TRAIN': 1, 'VALID': 2, 'REF': 3, 'CAL': 4, 'HOLD': 5, 'ALT': 6, 'VOL': 7}
ROLES = tuple(ROLE_IDS)
BANK_IDS = {'TRAIN': 1, 'VALID': 2, 'REF': 3, 'EVAL': 4}
DONOR_SIZES = {'TRAIN': 65536, 'VALID': 65536, 'REF': 65536, 'EVAL': 65536}
REF_PATHS, REF_DAYS, REF_ROWS = 16, 256, 65536
MAX_BYTES = 256 * 2**20
F3_DESIGN_SEED = 2026121902
STAY = .97
F3_PROFILES = {'standard': (STAY, 1.), 'fast': (.80, 1.), 'weak': (STAY, .40)}
INITIAL = _frozen([.5, .5])
TRANSITION = _frozen([[STAY, 1 - STAY], [1 - STAY, STAY]])
LAMBDA = _frozen(np.geomspace(4., .25, P))
M0 = _frozen(np.r_[np.full(10, .25), np.full(P - 10, 1.75)])
M1 = _frozen(2 - M0)
F3_SUPPORTS = ('HEAD', 'TAIL', 'DIFFUSE')
__all__ = ['NAMESPACE', 'F1', 'F2', 'F3', 'GENERATORS', 'ROLES', 'ROLE_IDS', 'DONOR_SIZES', 'F3_SUPPORTS',
           'NightSource', 'bank_for', 'fit_common', 'signed_alternatives']


def _is_index(value):
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def _advance_filter(current, loglik, transition=TRANSITION):
    log_posterior = np.log(current) + loglik
    log_posterior -= log_posterior.max(axis=-1, keepdims=True)
    posterior = np.exp(log_posterior)
    return (posterior / posterior.sum(axis=-1, keepdims=True)) @ transition


def bank_for(role):
    """Map a NIGHT role to its F2 donor bank (CAL/HOLD/ALT/VOL share EVAL)."""
    if role not in ROLE_IDS:
        raise ValueError(f'role outside NIGHT campaign: {role}')
    return role if role in ('TRAIN', 'VALID', 'REF') else 'EVAL'


@cache
def _model():
    return legacy.synthetic_model(P)


@cache
def _donor(panel, bank, namespace):
    generator = np.random.default_rng(np.random.SeedSequence([namespace, 1, panel, BANK_IDS[bank]]))
    data = legacy.synthetic_donor(_model(), DONOR_SIZES[bank], generator)
    data.setflags(write=False)
    return data


@cache
def _f3_law(panel, rotated=False, contrast=1.):
    generator = np.random.default_rng(np.random.SeedSequence([F3_DESIGN_SEED, panel]))
    axes, r = np.linalg.qr(generator.standard_normal((P, P)))
    axes = axes * np.sign(np.diag(r))
    axes = axes * np.where(axes.sum(axis=0) < 0, -1., 1.)
    multipliers = np.stack((M0, M1))
    if contrast != 1.:
        multipliers = 1 + contrast * (multipliers - 1)
    spectra = LAMBDA * multipliers
    if rotated:
        identity = np.eye(P // 2)
        cosine, sine = np.cos(np.pi / 6) * identity, np.sin(np.pi / 6) * identity
        axes = np.stack((axes, axes @ np.block([[cosine, -sine], [sine, cosine]])))
        covariances = np.einsum('sij,sj,skj->sik', axes, spectra, axes)
    else:
        covariances = np.einsum('ij,sj,kj->sik', axes, spectra, axes)
    covariances = (covariances + covariances.swapaxes(1, 2)) / 2
    return _frozen(axes), _frozen(spectra), _frozen(covariances), _frozen((covariances[0] + covariances[1]) / 2)


@cache
def _reference(generator, namespace, panel, rotated=False, profile='standard'):
    source = NightSource(generator, panel, namespace, rotated, profile)
    rows = np.concatenate([source.draw('REF', REF_PATHS, REF_DAYS, block).reshape(-1, P)
                           for block in range(REF_ROWS // (REF_PATHS * REF_DAYS))])
    axes, eigenvalues = legacy.reference(rows)
    return _frozen(eigenvalues), _frozen(axes)


def _vector(value):
    vector = np.asarray(value, dtype=float)
    if vector.shape != (P,) or not np.isfinite(vector).all():
        raise ValueError('expected one finite raw p20 vector')
    return vector


def _standardize(covariance, scale):
    if scale is None:
        return covariance
    scale = np.asarray(scale, dtype=float)
    if scale.shape != (P,) or not np.isfinite(scale).all() or np.any(scale <= 0):
        raise ValueError('common scale must be finite, positive and p20')
    return covariance / np.outer(scale, scale)


def fit_common(raw_train, generator):
    """Fit the shared TRAIN CommonFit; F3 uses the exact F1 zero-mean algebra, F2 the historical VAR."""
    from .forecasts import CommonFit

    if generator not in GENERATORS:
        raise ValueError(f'unregistered generator: {generator}')
    return CommonFit.fit(np.asarray(raw_train, dtype=float), F1 if generator == F3 else generator)


@dataclass(frozen=True)
class NightSource:
    generator: str
    panel: int
    namespace: int = NAMESPACE
    rotate_f3: bool = False
    f3_profile: str = 'standard'

    def __post_init__(self):
        if (self.generator not in GENERATORS or not _is_index(self.panel) or not 0 <= self.panel < REF_PANEL
                or not _is_index(self.namespace) or self.namespace < 0):
            raise ValueError('only registered NIGHT generators, panels in [0, 2**32-1) and nonnegative namespaces')
        if not isinstance(self.rotate_f3, bool) or (self.rotate_f3 and self.generator != F3):
            raise ValueError('rotation is a Boolean option for F3 only')
        if self.f3_profile not in F3_PROFILES or (self.f3_profile != 'standard' and self.generator != F3):
            raise ValueError('nonstandard dynamics are supported only for registered F3 profiles')

    def _law(self):
        return _f3_law(int(self.panel), self.rotate_f3, F3_PROFILES[self.f3_profile][1])

    def donor(self, role):
        """Return the immutable F2 donor of the role's bank, conditional on panel (REF is panel-free)."""
        if self.generator != F2:
            raise ValueError('only F2 has a donor')
        bank = bank_for(role)
        return _donor(REF_PANEL if bank == 'REF' else int(self.panel), bank, int(self.namespace))

    def _rng(self, role, n, days, block, cell):
        bank_for(role)
        if not all(_is_index(v) for v in (n, days, block, cell)) or n < 1 or days < 1 or block < 0 or cell < 0:
            raise ValueError('invalid synthetic path block')
        generated_days = days + BURN if self.generator == F1 else days
        if n * generated_days * P * 8 > MAX_BYTES:
            raise ValueError('invalid synthetic path block')
        panel = REF_PANEL if role == 'REF' and self.generator != F3 else self.panel
        key = (self.namespace, 2, GENERATORS.index(self.generator), panel, ROLE_IDS[role], cell, block, n, days)
        return np.random.default_rng(np.random.SeedSequence([int(v) for v in key]))

    def _switching(self, rng, n, days):
        axes, spectra, _, _ = self._law()
        stay, _ = F3_PROFILES[self.f3_profile]
        uniform = rng.random((n, days))
        jumps = np.concatenate((uniform[:, :1] >= INITIAL[0], uniform[:, 1:] >= stay), axis=1)
        states = np.cumsum(jumps, axis=1) % 2
        noise = rng.standard_normal((n, days, P)) * np.sqrt(spectra)[states]
        if self.rotate_f3:
            return np.where(states[..., None] == 0, noise @ axes[0].T, noise @ axes[1].T), states
        return noise @ axes.T, states

    def draw(self, role, n, days, block=0, cell=0):
        """Return observed raw H0 paths only, keyed by namespace, generator, panel, role, cell, block, n, days."""
        rng = self._rng(role, n, days, block, cell)
        if self.generator == F1:
            return legacy.sim_f1(_model(), n, days, rng, burn=BURN)
        if self.generator == F2:
            return legacy.sim_f2(self.donor(role), n, days, rng, mean_block=MEAN_BLOCK)
        return self._switching(rng, n, days)[0]

    def draw_with_states(self, role, n, days, block=0, cell=0):
        """Evaluator-only: return the identical F3 draw and its hidden states (n, days) in {0, 1}."""
        if self.generator != F3:
            raise ValueError('hidden states are exposed only for F3')
        return self._switching(self._rng(role, n, days, block, cell), n, days)

    def state_covariances(self):
        """Evaluator-only: return the read-only F3 raw state covariances C_0, C_1 as a (2, p, p) array."""
        if self.generator != F3:
            raise ValueError('state covariances exist only for F3')
        return self._law()[2]

    def mean_covariance(self):
        """Evaluator-only: return the read-only F3 raw Cbar = (C_0 + C_1) / 2."""
        if self.generator != F3:
            raise ValueError('Cbar exists only for F3')
        return self._law()[3]

    def oracle_state(self, states, scale=None):
        """Evaluator-only ORACLE_STATE: C_true[state], divided by outer(scale, scale) when a CommonFit scale is given."""
        states = np.asarray(states)
        if self.generator != F3 or not np.isin(states, (0, 1)).all():
            raise ValueError('ORACLE_STATE needs F3 and states in {0, 1}')
        return _standardize(self.state_covariances()[states.astype(np.int64)], scale)

    def oracle_filter(self, raw, scale=None, *, history=None):
        """Return the privileged day-t forecast using all past days or a stationary restart at the window's left edge."""
        if self.generator != F3:
            raise ValueError('ORACLE_FILTER exists only for F3')
        if history is not None and (not _is_index(history) or history < 1):
            raise ValueError('ORACLE_FILTER history must be a positive number of days')
        history = int(history) if history is not None else None
        x = np.asarray(raw, dtype=float)
        if x.ndim != 3 or x.shape[-1] != P or min(x.shape) < 1 or not np.isfinite(x).all():
            raise ValueError('ORACLE_FILTER needs finite observed raw paths (n, days, p)')
        axes, spectra, covariances, _ = self._law()
        stay, _ = F3_PROFILES[self.f3_profile]
        transition = TRANSITION if stay == STAY else np.array([[stay, 1 - stay], [1 - stay, stay]])
        if self.rotate_f3:
            projected = np.stack((x @ axes[0], x @ axes[1]), axis=-2)
        else:
            projected = (x @ axes)[..., None, :]
        loglik = -.5 * (P * math.log(2 * math.pi) + np.log(spectra).sum(axis=-1)
                        + (projected**2 / spectra).sum(axis=-1))
        if not np.isfinite(loglik).all():
            raise FloatingPointError('nonfinite F3 log density')
        predicted = np.empty((*x.shape[:2], 2))
        current = np.tile(INITIAL, (len(x), 1))
        days = x.shape[1]
        uninterrupted = days if history is None else min(days, history + 1)
        for t in range(uninterrupted):
            predicted[:, t] = current
            current = _advance_filter(current, loglik[:, t], transition)
        if uninterrupted < days:
            windows = days - uninterrupted
            current = np.broadcast_to(INITIAL, (len(x), windows, 2))
            for offset in range(1, history + 1):
                current = _advance_filter(current, loglik[:, offset:offset + windows], transition)
            predicted[:, uninterrupted:] = current
        return predicted, _standardize(np.einsum('nts,sij->ntij', predicted, covariances), scale)

    def reference(self):
        """Return descending raw eigenvalues and eigenvectors fitted on independent REF draws."""
        panel = int(self.panel) if self.generator == F3 else 0
        return _reference(self.generator, int(self.namespace), panel, self.rotate_f3, self.f3_profile)

    def delta(self, intensity, support):
        """Return the historical raw translation on reference axes; F3 admits HEAD, TAIL and DIFFUSE."""
        if self.generator == F3 and support not in F3_SUPPORTS:
            raise ValueError(f'F3 support must be one of {F3_SUPPORTS}')
        eigenvalues, axes = self.reference()
        delta = legacy.shift(axes, eigenvalues, intensity, support)
        return self.scale_direction(delta, intensity) if self.generator == F3 and intensity > 0 else delta

    def j_proxy(self, delta):
        """Return 0.5 * delta' S^-1 delta with S = Cbar for F3 and the REF covariance for F1/F2."""
        delta = _vector(delta)
        if self.generator == F3:
            return .5 * float(delta @ np.linalg.solve(self.mean_covariance(), delta))
        eigenvalues, axes = self.reference()
        return .5 * float(np.sum((delta @ axes) ** 2 / eigenvalues))

    def scale_direction(self, direction, intensity):
        """Rescale a raw direction, e.g. C2 RANDOM_RESIDUAL, so that j_proxy equals intensity exactly."""
        vector = _vector(direction)
        if not math.isfinite(intensity) or intensity < 0 or not np.any(vector):
            raise ValueError('need a nonzero direction and a finite nonnegative intensity')
        return vector * math.sqrt(intensity / self.j_proxy(vector))
