"""F14 third-source replication of the F9 product ordering on one declared, heavier GARCH-t4 source.

The source is DECLARED, not published: it is not added to SOURCES and has no public parameter record. Paths are
drawn in FIT-whitened coordinates by jepadrift.sim.garch_panel, reused as published: a common-volatility GARCH(1,1)
of unit marginal variance with multivariate Student-t innovations of NU_DECLARED degrees of freedom, on the FIT
channel count and LENGTH days per path. They are embedded into return space by the inverse FIT whitening
    physical = (z * sqrt(variance)) @ basis.T,
so that (physical @ basis) / sqrt(variance) recovers z up to rounding; this is the embedding of the published
GARCH-t source in portable_draw. The literal (z @ basis.T) * sqrt(variance) rescales return channels, not FIT axes,
and is not inverted by FIT whitening unless the FIT variances are equal, so it is not used.

Arms are the four published F9 products of the FIT tail pair, standardized on the centred FIT rows. Clock: support
days 1..64 are never scored and every arm is scanned from day 65, as in F11b and F12. The published F9
correlation_scorer scans from day BURN + 1 = 33, so F14 reuses the F9 products, tail pair, strata and targets but
not that scorer. One strict composite CAL cutoff per arm over the three F9 CAL strata; HOLD reads the same strata
on a separate draw and ALT reads the two declared F9 mixing targets of correlation_target on a third draw.
paired_paths is not used: it builds location and volatility scenarios, not correlation targets.

Known limitations:
- One declared source, one cohort per role, no pooling with F9 and no intervals. A replicated ordering on a
  declared source is a reading, not transfer to a published one; F9 itself was scanned from day 33.
- With t4 innovations and alpha + beta = 0.98 the fourth moment does not exist; sample moments converge slowly.
- m is a declared mixing coefficient, not an attained correlation (F9 MIXING_ASSUMPTIONS).
- Each arm is read at its own attained HOLD risk; no arm is selected.
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.pca_ia_angular_financial import stratified_cutoff
from experiments.pca_ia_extension_f9 import (
    ARMS as F9_ARMS, BURN as F9_BURN, CAL_STRATA, MIXING_ASSUMPTIONS, MIXING_DEFINITION, PRODUCTS, TARGETS,
    products, stratum_reading, tail_pair,
)
from experiments.pca_ia_extension_f11 import FIRST_SCORED, INIT_DAYS
from experiments.pca_ia_matched_transfer import ALPHA, LENGTH, ONSET, _checked_adapter, _first, _public_d1_inputs
from experiments.pca_ia_risk_transport import fit_geometry
from experiments.pca_ia_robust_financial import CAP
from experiments.pca_info_online import masked_scan
from jepadrift.pipelines import save_fair_csv
from jepadrift.sim import garch_panel

SOURCE = "DECLARED_GARCH_T4_STRONG"
ALPHA_GARCH, BETA_GARCH, NU_DECLARED = 0.12, 0.86, 4.0
NAMESPACE, COHORTS, GARCH_BURN = 2026122018, (256, 512, 96), 1000
ROLES = ("CAL", "HOLD", "ALT")
ARMS = ("ANGULAR_PRODUCT", "SIGN_PRODUCT", "CLIPPED_PRODUCT", "ANGULAR_PRODUCT_MARGINAL")
REFERENCE = "ANGULAR_PRODUCT"
SCAN_S2 = 2 * np.log(LENGTH / ALPHA) / LENGTH
if set(ARMS) != set(F9_ARMS):
    raise ImportError("F14 arms must be exactly the published F9 arms")


def role_rng(role, replicate, namespace=NAMESPACE):
    """Generator keyed on (namespace, role, replicate) via SeedSequence; no global numpy state."""
    return np.random.default_rng(np.random.SeedSequence(namespace, spawn_key=(ROLES.index(role), replicate)))


def whitened_draw(channels, *, namespace=NAMESPACE, length=LENGTH, burn=GARCH_BURN):
    """draw(role, n) -> (n, length, channels) declared GARCH-t4 paths in FIT-whitened coordinates."""

    def draw(role, n):
        return np.stack([garch_panel(length, channels, ALPHA_GARCH, BETA_GARCH, NU_DECLARED,
                                     role_rng(role, rep, namespace), burn=burn) for rep in range(n)])

    return draw


def embed(z, basis, variance):
    """Return-space paths whose FIT whitening is z: (z * sqrt(variance)) @ basis.T."""
    return (np.asarray(z, dtype=float) * np.sqrt(variance)) @ basis.T


def whiten(physical, basis, variance):
    """FIT whitening (physical @ basis) / sqrt(variance), the inverse of ``embed``."""
    return (np.asarray(physical, dtype=float) @ basis) / np.sqrt(variance)


def product_scorer(centred_fit, basis, variance):
    """F9 product streams standardized on the centred FIT rows, scanned from day 65; days 1..64 are -inf."""
    fitted = products(tail_pair(np.asarray(centred_fit, dtype=float)[None], basis, variance))
    moments = {}
    for arm in ARMS:
        mean, sd = fitted[arm].mean(), fitted[arm].std()
        if not sd > 0:
            raise ValueError(f"{arm}: the FIT stream is constant and cannot be standardized")
        moments[arm] = mean, sd

    def score(paths):
        paths = np.asarray(paths, dtype=float)
        if paths.ndim != 3 or paths.shape[1] <= INIT_DAYS:
            raise ValueError("product scores need (base, time > support days, channel) paths")
        streams = products(tail_pair(paths, basis, variance))
        out = {}
        for arm, (mean, sd) in moments.items():
            scored = ((streams[arm] - mean) / sd)[:, INIT_DAYS:, None]
            full = masked_scan(scored, np.ones_like(scored, dtype=bool), SCAN_S2)[0]
            out[arm] = np.pad(full, ((0, 0), (INIT_DAYS, 0)), constant_values=-np.inf)
        return out

    return score


def pilot(fit, counts=COHORTS, *, namespace=NAMESPACE, burn=GARCH_BURN):
    """One strict composite CAL cutoff per arm, then HOLD strata and ALT mixing targets on separate draws."""
    center, basis, variance = fit_geometry(fit)
    draw = whitened_draw(len(variance), namespace=namespace, burn=burn)
    score = product_scorer(fit - center, basis, variance)
    n_cal, n_hold, n_alt = counts

    def read(role, n, names):
        base = embed(draw(role, n), basis, variance)
        if role == "CAL":
            _checked_adapter(score, base[:2])
        return {name: score(stratum_reading(base, basis, variance, name)) for name in names}

    by_cal = read("CAL", n_cal, CAL_STRATA)
    cohorts = (("CAL", by_cal), ("HOLD", read("HOLD", n_hold, CAL_STRATA)), ("ALT", read("ALT", n_alt, TARGETS)))
    specs, thresholds = {}, []
    for arm in ARMS:
        specs[arm] = stratified_cutoff({name: s[arm].max(axis=1) for name, s in by_cal.items()}, CAL_STRATA, ALPHA)
        thresholds.append(dict(source=SOURCE, arm=arm, alpha=ALPHA, n_cal=n_cal, **specs[arm]))
    records = []
    for role, by_reading in cohorts:
        for reading, scores in by_reading.items():
            days = {arm: _first(scores[arm], specs[arm]["threshold"], strict=True) for arm in ARMS}
            found = {arm: (day >= ONSET) & (day < ONSET + CAP) for arm, day in days.items()}
            losses = {arm: np.where(found[arm], day - ONSET + 1, CAP) for arm, day in days.items()}
            for arm, day in days.items():
                early = (day > 0) & (day < ONSET)
                row = dict(source=SOURCE, arm=arm, role=role, reading=reading, alpha=ALPHA,
                           threshold=specs[arm]["threshold"], binding_stratum=specs[arm]["binding_stratum"],
                           n_base=len(day), n_paths=len(day), n_alarms=int((day > 0).sum()),
                           alarm_rate=(day > 0).mean(), n_prealarms=int(early.sum()), prealarm_rate=early.mean())
                if role == "ALT":
                    row.update(mixing_m=TARGETS[reading], n_found=int(found[arm].sum()), recall=found[arm].mean(),
                               capped_loss_days=losses[arm].mean(),
                               loss_diff_vs_angular=(losses[arm] - losses[REFERENCE]).mean(),
                               recall_diff_vs_angular=(found[arm].astype(float) - found[REFERENCE]).mean())
                else:
                    row.update(attained_risk=(day > 0).mean())
                records.append(row)
    return pd.DataFrame(records), pd.DataFrame(thresholds)


def contract():
    """Public aggregate F14 contract: declared source, generator, seeds, embedding, clock, cohorts and arms."""
    n_cal, n_hold, n_alt = COHORTS
    return dict(source=SOURCE, source_kind="DECLARED_NOT_PUBLISHED", in_published_sources="NO",
                generator="jepadrift.sim.garch_panel", generator_reuse="AS_PUBLISHED_UNMODIFIED",
                alpha_garch=ALPHA_GARCH, beta_garch=BETA_GARCH, nu_declared=NU_DECLARED, garch_burn=GARCH_BURN,
                innovations="MULTIVARIATE_STUDENT_T_UNIT_VARIANCE", marginal_variance=1.0,
                coordinates="FIT_WHITENED_THEN_EMBEDDED", embedding="PHYSICAL=(Z*SQRT(VARIANCE))@BASIS.T",
                namespace=NAMESPACE, seed_rule="SEEDSEQUENCE(NAMESPACE,SPAWN_KEY=(ROLE,REPLICATE))",
                roles="+".join(ROLES), global_numpy_seed="NONE", arms="+".join(ARMS), reference_arm=REFERENCE,
                products="+".join(f"{arm}={PRODUCTS[arm]}" for arm in ARMS), product_pair="LAST_TWO_FIT_WHITENED",
                stream_standardization="CENTRED_FIT_MEAN_SD", support_days=f"1..{INIT_DAYS}",
                first_scored_day=FIRST_SCORED, f9_published_first_scored_day=F9_BURN + 1, length=LENGTH,
                onset=ONSET, loss_cap_days=CAP, n_cal=n_cal, n_hold=n_hold, n_alt=n_alt, alpha=ALPHA,
                cal_strata="+".join(CAL_STRATA), cutoff_rule="STRICT_MAX_OVER_CAL_STRATA",
                mixing_m_weak=TARGETS["CORRELATION_WEAK"], mixing_m_strong=TARGETS["CORRELATION_STRONG"],
                mixing_definition=MIXING_DEFINITION, mixing_assumptions=MIXING_ASSUMPTIONS,
                targets="+".join(TARGETS), alt_construction="F9_CORRELATION_TARGET",
                paired_reference="CAPPED_LOSS_DIFF_VS_ANGULAR_PRODUCT", arm_selection="NONE",
                guarantee="NONE_DESCRIPTIVE", independence="SEPARATE_SEEDS_PER_ROLE")


def main(argv=None):
    """Write the F14 readings, thresholds and contract for the declared source."""
    parser = argparse.ArgumentParser(description="F14 declared third-source replication of the F9 product arms.")
    parser.add_argument("out", type=Path)
    parser.add_argument("--d1", type=Path, default=Path("data/derived/d1_etf4"))
    args = parser.parse_args(argv)
    _, _, fit = _public_d1_inputs(args.d1)
    args.out.mkdir(parents=True, exist_ok=True)
    rows, thresholds = pilot(fit)
    save_fair_csv(rows, args.out / f"f14_correlation_{SOURCE.lower()}.csv")
    save_fair_csv(thresholds, args.out / f"f14_thresholds_{SOURCE.lower()}.csv")
    save_fair_csv(pd.DataFrame([contract()]), args.out / "f14_contract.csv")


if __name__ == "__main__":
    main()
