from dataclasses import dataclass
from functools import cache

import numpy as np

from experiments.jepa_fast import financial_core as legacy


NAMESPACE = 2026121818
F1, F2 = 'F1_SYNTH_PARAM', 'F2_SBOOT_SYNTH'
GENERATORS = (F1, F2)
P, BURN, DONOR_N, MEAN_BLOCK = 20, 2000, 16384, 21
REF_PANEL = 2**32 - 1
ROLE_IDS = {'TRAIN': 1, 'VALID': 2, 'REF': 3, 'P1_CAL': 4, 'P1_HOLD': 5, 'P1_ALT': 6, 'P1_VOL': 7,
            'P2_DEV': 8, 'P3_CAL': 9, 'P3_HOLD': 10, 'P3_ALT': 11, 'P3_VOL': 12, 'PROFILE': 13}
BANK_IDS = {'TRAIN': 1, 'DEV': 2, 'REF': 3}


def bank_for(role):
    """Assign a normal trajectory role to its registered synthetic donor bank."""
    if role not in ROLE_IDS:
        raise ValueError(f'role outside DEV campaign: {role}')
    return 'TRAIN' if role in ('TRAIN', 'VALID') else 'REF' if role == 'REF' else 'DEV'


@cache
def _model():
    return legacy.synthetic_model(P)


@cache
def _donor(panel, bank, namespace):
    generator = np.random.default_rng(np.random.SeedSequence([namespace, 1, panel, BANK_IDS[bank]]))
    data = legacy.synthetic_donor(_model(), DONOR_N, generator)
    data.setflags(write=False)
    return data


def _factor_state_moments(raw):
    model = _model()
    u, lam = model['U'], model['lam']
    factors, residue = model['factors'], model['resid']
    k = len(factors)
    om, al, ga, be = (np.array([value[key] for value in factors]) for key in ('omega', 'alpha', 'gamma', 'beta'))
    n, count, _ = raw.shape
    projected = raw @ u
    xf = projected[..., :k]
    residual_power = (projected[..., k:] ** 2 / lam[k:]).mean(axis=-1)
    hf = np.broadcast_to(om / (1 - al - ga / 2 - be), (n, k))
    he = np.ones(n)
    prev = np.zeros((n, k))
    prev_e = np.ones(n)
    factor_sd = np.empty((n, count - BURN, k))
    resid_var = np.empty((n, count - BURN))
    for t in range(count):
        hf = om + (al + ga * (prev < 0)) * prev**2 + be * hf
        he = (1 - residue['alpha'] - residue['beta']) + residue['alpha'] * prev_e + residue['beta'] * he
        if t >= BURN:
            factor_sd[:, t - BURN] = np.sqrt(hf)
            resid_var[:, t - BURN] = he
        prev, prev_e = xf[:, t], residual_power[:, t]
    correlation = model['factor_innov_corr'] + 1e-10 * np.eye(k)
    loading = u[:, :k] * factor_sd[..., None, :]
    residual = (u[:, k:] * lam[k:]) @ u[:, k:].T
    covariance = (loading @ correlation) @ loading.swapaxes(-1, -2) + resid_var[..., None, None] * residual
    return np.zeros_like(raw[:, BURN:]), covariance


def _donor_state_moments(donor, indices):
    n, t = indices.shape
    q = 1 / MEAN_BLOCK
    donor_mean = donor.mean(axis=0)
    donor_cov = np.cov(donor, rowvar=False, bias=True)
    successor = donor[(indices[:, :-1] + 1) % len(donor)]
    centered = successor - donor_mean
    mean = np.empty((n, t, P))
    variance = np.empty((n, t, P, P))
    mean[:, 0], variance[:, 0] = donor_mean, donor_cov
    mean[:, 1:] = donor_mean + (1 - q) * centered
    variance[:, 1:] = q * donor_cov + q * (1 - q) * centered[..., :, None] * centered[..., None, :]
    return mean, variance


@dataclass(frozen=True)
class SyntheticSource:
    generator: str
    panel: int
    namespace: int = NAMESPACE

    def __post_init__(self):
        if self.generator not in GENERATORS or self.panel not in (0, 1):
            raise ValueError('only the two registered p20 synthetic generators and panels are admitted')

    def donor(self, role):
        """Return the immutable authorized synthetic donor conditional on role and panel."""
        if self.generator != F2:
            raise ValueError('the parametric generator has no donor')
        bank = bank_for(role)
        return _donor(REF_PANEL if bank == 'REF' else self.panel, bank, self.namespace)

    def _rng(self, role, n, days, block, cell):
        bank = bank_for(role)
        if n < 1 or days < 1 or block < 0 or cell < 0 or n * (days + BURN) * P * 8 > 256 * 2**20:
            raise ValueError('invalid synthetic path block')
        panel = REF_PANEL if bank == 'REF' else self.panel
        sequence = np.random.SeedSequence([self.namespace, 2, GENERATORS.index(self.generator), panel,
                                           ROLE_IDS[role], cell, block, n, days])
        return np.random.default_rng(sequence)

    def draw(self, role, n, days, block=0, cell=0):
        """Return raw paths with fresh deterministic keys and the pinned generator law."""
        rng = self._rng(role, n, days, block, cell)
        if self.generator == F1:
            return legacy.sim_f1(_model(), n, days, rng, burn=BURN)
        return legacy.sim_f2(self.donor(role), n, days, rng, mean_block=MEAN_BLOCK)

    def oracle_batch(self, role, n, days, block=0, cell=0):
        """Evaluator access to raw null draws and moments given unobserved generator state."""
        rng = self._rng(role, n, days, block, cell)
        if self.generator == F1:
            raw = legacy.sim_f1(_model(), n, days + BURN, rng, burn=0)
            return raw[:, BURN:], *_factor_state_moments(raw)
        donor = self.donor(role)
        indices = legacy.sim_f2(np.arange(len(donor))[:, None], n, days, rng, mean_block=MEAN_BLOCK)
        indices = indices[..., 0].astype(np.int64)
        return donor[indices], *_donor_state_moments(donor, indices)

    def delta(self, intensity, support):
        """Return the predeclared raw translation on independent REF axes."""
        return legacy.shift(*_reference(self.generator, self.namespace), intensity, support)


@cache
def _reference(generator, namespace):
    source = SyntheticSource(generator, 0, namespace)
    return legacy.reference(np.concatenate([source.draw('REF', 16, 256, block).reshape(-1, P)
                                            for block in range(DONOR_N // (16 * 256))]))


def signed_alternatives(null, onset, delta):
    """Apply both raw-return translations to each unchanged null base, in minus/plus order."""
    return np.stack((legacy.inject(null, onset, delta=-delta), legacy.inject(null, onset, delta=delta)), axis=1)
