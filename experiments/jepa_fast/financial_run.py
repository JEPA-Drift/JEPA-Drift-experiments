import math
import re
from functools import lru_cache

import numpy as np

from . import benchmark, financial_core as fc

ROOT = 2026121802
F1, F2 = "F1_SYNTH_PARAM", "F2_SBOOT_SYNTH"
GENERATORS = (F1, F2)
BANKS = {"TRAIN": "TRAIN_VALID", "VALID": "TRAIN_VALID", "REF": "REF", "DEV": "DEV",
         "FINAL": "FINAL", "PROBE": "PROBE", "EXTRA": "EXTRA"}
ROLE = re.compile(r"(TRAIN|VALID|REF|DEV|FINAL|PROBE|EXTRA)(_[A-Z0-9]+)*")
REF_N = DONOR_N = 16384
MEAN_BLOCK, BURN = 21, 2000
ROW_PATHS, ROW_T = 16, 256
BASE_P = 20
REFERENCE_PANEL = 2**32 - 1


def rng(*keys):
    """Build an unambiguous SeedSequence from ordered integer and role keys."""
    words = [ROOT]
    for key in keys:
        if isinstance(key, str):
            word = key.encode("ascii")
            words.extend((1, len(word), *word))
        else:
            words.extend((0, int(key)))
    return np.random.default_rng(np.random.SeedSequence(words))


@lru_cache(maxsize=8)
def model(p):
    return fc.synthetic_model(p)


@lru_cache(maxsize=24)
def donor(p, panel, bank, part):
    values = fc.synthetic_donor(model(p), DONOR_N, rng("DONOR", p, panel, bank, part))
    values.setflags(write=False)
    return values


class Source:
    def __init__(self, generator, p, panel, geometry="native"):
        if (generator not in GENERATORS or p < 6 or not 0 <= panel < REFERENCE_PANEL
                or geometry not in ("native", "nested") or (geometry == "nested" and p < BASE_P + 6)):
            raise ValueError(f"invalid financial source: {(generator, p, panel, geometry)}")
        self.generator, self.p, self.panel, self.geometry = generator, p, panel, geometry
        self.base_p = BASE_P if geometry == "nested" else p
        self._reference = None

    def _paths(self, role, n, t, block, kind):
        if n < 1 or t < 1 or block < 0 or n * t * self.p * 8 > 256 * 2**20 or not ROLE.fullmatch(role):
            raise ValueError(f"invalid financial path block: {(role, n, t, block)}")
        bank = BANKS[role.split("_", 1)[0]]
        panel = REFERENCE_PANEL if bank == "REF" else self.panel

        def part_draw(p, part):
            stream = rng(self.generator, p, panel, role, kind, block, n, t, part)
            if self.generator == F2:
                return fc.sim_f2(donor(p, panel, bank, part), n, t, stream, mean_block=MEAN_BLOCK)
            return fc.sim_f1(model(p), n, t, stream, burn=BURN)

        x = part_draw(self.base_p, 0)
        if self.geometry == "nested":
            x = np.concatenate((x, part_draw(self.p - self.base_p, 1)), axis=-1)
        return x

    def draw(self, role, n, t, block_id=0):
        """Generate one seeded block of independent H0 paths conditional on the donor bank."""
        return self._paths(role, n, t, block_id, "PATHS")

    def rows(self, role, n):
        """Return a nested prefix of normal rows from fixed synthetic trajectory chunks."""
        if n < 2 or n * self.p * 8 > 256 * 2**20:
            raise ValueError(f"invalid financial row cohort: {n}")
        chunk = ROW_PATHS * ROW_T
        return np.concatenate([self._paths(role, ROW_PATHS, ROW_T, j, "ROWS").reshape(-1, self.p)
                               for j in range((n + chunk - 1) // chunk)])[:n]

    def anchors(self):
        """Fit common generator-level REF axes on the native signal block only."""
        if self._reference is None:
            self._reference = fc.reference(self.rows("REF", REF_N)[:, :self.base_p])
        return self._reference

    def delta(self, J, support):
        """Form the raw translation and zero-pad independent nuisance coordinates."""
        return np.pad(fc.shift(*self.anchors(), J, support), (0, self.p - self.base_p))

    def manifest(self):
        """Report synthetic provenance and public parameters without donor rows."""
        fixture = model(self.base_p)
        return dict(generator_id=self.generator, provenance="ALL_SYNTHETIC_GJR_T_PARAMETERS" if self.generator == F1
                    else "ALL_SYNTHETIC_GJR_T_AR_DONOR", p=self.p, panel=self.panel, geometry=self.geometry,
                    p_ref=self.base_p, ref_n=REF_N, model_seed=2026121801, rng_root=ROOT, f1_burn=BURN,
                    factors=fixture["factors"], residual=fixture["resid"], nu_common=fixture["nu_common"],
                    factor_innov_corr=fixture["factor_innov_corr"].tolist(), source_spectrum=fixture["lam"].tolist(),
                    rng_keys="generator,p_block,panel,role,kind,block,n,t,part", shared_ref_panel=REFERENCE_PANEL,
                    donor_n=DONOR_N if self.generator == F2 else None,
                    donor_ar=.15 if self.generator == F2 else None, donor_warmup=256 if self.generator == F2 else None,
                    donor_mean_block=MEAN_BLOCK if self.generator == F2 else None,
                    donor_bank_roles=BANKS if self.generator == F2 else None,
                    row_chunk=[ROW_PATHS, ROW_T], nested_nuisance="independent paths and donor indices")


@lru_cache(maxsize=8)
def mix_cost(d):
    from experiments.pca_info_online import cost_vectors

    return cost_vectors(504, d)["MIX"]


def scores(y, policy):
    """Use common full-dimensional s2 and the inherited predictable masks."""
    if policy == "FULL":
        return benchmark.scan(y)
    from experiments.pca_info_online import masked_scan, online_masks

    _, t, d = y.shape
    if policy == "FIXED":
        mask = np.zeros(y.shape, dtype=bool)
        mask[..., 0] = True
    else:
        mask = online_masks(y, 128, mix_cost(d), policy)
    s2 = 2 * math.log(t / benchmark.ALPHA) / (t * d)
    return masked_scan(y, mask, s2)[0]
