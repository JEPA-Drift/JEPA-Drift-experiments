import math
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch

from . import benchmark as bm, financial_core as fc, financial_run as fr
from .causal_features import EWMAScale
from .evaluate import Arm, FrozenArm, FullScan, additivity, as_tensor, baseline_arms, prediction_diagnostics
from .train import cohort_rows, load_model

LABEL = "EXPLORATORY_NOT_CONFIRMATORY"
ALPHA = bm.ALPHA
F_T, F_ONSET = 375, 126
F_HORIZONS = (60, 125, 250)
SCENARIOS = [(support, J) for support in ("DIFFUSE", "TAIL") for J in (.002, .008, .125)] + [("VOL", None)]
SECONDARY = [("HEAD", .008), ("HEAD", .125), ("FACTOR", .125)]
F_BLOCK = 64
BATCH = 32


def risk_summary(first):
    n = len(first)
    k = int((first > 0).sum())
    fpr = k / n
    z = 1.959963984540054
    denom = 1 + z**2 / n
    mid = (fpr + .5 * z**2 / n) / denom
    margin = z * math.sqrt(fpr * (1 - fpr) / n + .25 * z**2 / n**2) / denom
    return dict(fpr_hits=k, fpr=fpr, lo95=max(0., mid - margin), hi95=min(1., mid + margin))


def paired(x, ref, is_risk=False):
    difference = np.asarray(x, dtype=float) - np.asarray(ref, dtype=float)
    n = len(difference)
    if difference.ndim != 1 or n < 2 or not np.isfinite(difference).all():
        raise ValueError(f"invalid paired base differences: {difference.shape}")
    mean = float(difference.mean())
    variance = float(difference.var(ddof=1))
    se = math.sqrt(variance / n)
    if se > 0:
        low, high = mean - 1.96 * se, mean + 1.96 * se
    elif is_risk and mean == 0:
        bound = 1 - .025**(1 / n)
        low, high = -bound, bound
    else:
        low, high = None, None
    return dict(n_pairs=n, delta=mean, se=se if se else None, paired_lo95=low, paired_hi95=high,
                discordant_up=int((difference > 0).sum()), discordant_down=int((difference < 0).sum()))


def risk_status(fpr, ref, interval, stage):
    allowed = .02 if stage == "DEV" else .01
    if max(abs(fpr - ALPHA), abs(ref - ALPHA), abs(fpr - ref)) > allowed + 1e-14:
        return "FPR_ALERT"
    lo, hi = interval["paired_lo95"], interval["paired_hi95"]
    if stage == "FINAL" and (lo is None or lo < -allowed or hi > allowed):
        return "RISK_INCONCLUSIVE"
    return "COMMON_NOMINAL_ALPHA_ONLY"


def metadata(arm, frozen, spec, stage, policy="FULL", sensor="CONT"):
    generator = spec.generator
    provenance = {"G": "PINNED_GAUSSIAN_POPULATION", fr.F1: "ALL_SYNTHETIC_GJR_T_PARAMETERS",
                  fr.F2: "ALL_SYNTHETIC_GJR_T_AR_DONOR"}[generator]
    return dict(config_id=arm.key, recipe=arm.recipe, panel=spec.panel, seed=arm.seed, draw=arm.draw,
                generator_id=generator, provenance=provenance, p=spec.p, d=spec.d, d_eff=frozen.geometry["d_eff"],
                n_train=spec.n_train, stage=stage, role=stage, sensor=sensor, policy=policy, extension=spec.geometry,
                cohort_id=f"{generator}_p{spec.p}_{spec.geometry}_panel{spec.panel}_{stage}",
                alpha=ALPHA, scientific_status=LABEL)


def build_arms(specs, train, fit_rows, root, device, stage, tables, diagnose, orientation=False):
    spec = specs[0]
    base = bm.residual_map(*bm.preprocessor(train))
    arms = list(baseline_arms(train, spec.p, spec.d, spec.panel, spec.generator))
    learned = {}
    for candidate in specs:
        row = fit_rows.get(candidate.key, {"status": "FAILED"})
        if row["status"] != "COMPLETE":
            continue
        model, state = load_model(root, candidate, device)
        arm = Arm(candidate.recipe, candidate.key, candidate.seed, 0, base, model, row["precision"])
        learned[arm.key] = (candidate, state["anchors"])
        arms.append(arm)
    frozen = []
    valid = cohort_rows(spec, "VALID", 1024) if diagnose else None
    reference = cohort_rows(spec, "PROBE_FIT", 1024) if diagnose else None
    for arm in arms:
        try:
            entry = FrozenArm(arm, train, device, orientation=orientation)
        except (ValueError, FloatingPointError) as exc:
            tables["diagnostics"].append(dict(config_id=arm.key, recipe=arm.recipe, generator_id=spec.generator,
                                              stage=stage, panel=spec.panel, status="INVALID", reason=str(exc)))
            continue
        frozen.append(entry)
        if diagnose:
            stats = entry.geometry | additivity(entry, valid)
            meta = metadata(arm, entry, spec, stage)
            tables["diagnostics"].extend(dict(meta, metric=metric, value=value, status="COMPLETE",
                                              step=learned[arm.key][0].steps if arm.key in learned else 0,
                                              cohort="TRAIN" if metric in entry.geometry else "VALID", view="FULL_ODD")
                                          for metric, value in stats.items())
            if arm.key in learned:
                candidate, anchor = learned[arm.key]
                pred = prediction_diagnostics(candidate, arm.model, train, reference, valid, anchor)
                tables["prediction"].extend(dict(meta, **row) for row in pred)
    return frozen


def evaluate_blocks(batches, frozen, full_scan, variants, thresholds=None, causal=None, tie_key=()):
    channels = {(entry.arm.key, policy, sensor): [] for (entry, policy, sensor) in variants}
    for first, values in batches:
        raw = as_tensor(values, frozen[0].device)
        adjusted = as_tensor(causal(values), frozen[0].device) if causal else None
        ties = None
        encodings = {}
        for entry, policy, sensor in variants:
            key = (entry.arm.key, policy, sensor)
            feature_id = (entry.arm.key, sensor)
            if feature_id not in encodings:
                if entry.sign and ties is None:
                    bits = fr.rng("SIGN_TIES", *tie_key, first).integers(0, 2, size=(*values.shape[:-1], len(entry.center)))
                    ties = as_tensor(2 * bits - 1, entry.device)
                encodings[feature_id] = entry.features(raw if sensor == "CONT" else adjusted, ties if entry.sign else None)
            feature = encodings[feature_id]
            scores = full_scan(feature) if policy == "FULL" else fr.scores(feature.cpu().numpy(), policy)
            if not np.isfinite(scores).all():
                raise FloatingPointError(f"nonfinite scores in {key}")
            channels[key].append(scores.max(1) if thresholds is None else bm.hits(scores, thresholds[key][0]))
    return {key: np.concatenate(parts) for key, parts in channels.items()}


def f_batches(source, role, n):
    """Use fixed null blocks so every arm has the same base IDs."""
    for start in range(0, n, F_BLOCK):
        base = source.draw(role, F_BLOCK, F_T, start // F_BLOCK)[:min(F_BLOCK, n - start)]
        for offset in range(0, len(base), BATCH):
            yield start + offset, base[offset:offset + BATCH]


def f_signed_blocks(source, role, n, delta, volatility):
    for start in range(0, n, F_BLOCK):
        base = source.draw(role, F_BLOCK, F_T, start // F_BLOCK)[:min(F_BLOCK, n - start)]
        for offset in range(0, len(base), BATCH):
            block = base[offset:offset + BATCH]
            signs = (-1, 1) if delta is not None else (1,)
            paths = [fc.inject(block, F_ONSET, delta=sign * delta if delta is not None else None,
                               variance_ratio=1.5 if volatility else None) for sign in signs]
            values = np.stack(paths, axis=1).reshape(-1, F_T, source.p)
            yield start + offset, values


def reference_groups(frozen, policy="FULL", sensor="CONT"):
    result = defaultdict(list)
    for entry in frozen:
        result[entry.arm.recipe].append((entry.arm.key, policy, sensor))
    return result


def paired_risks(hold, meta, groups, tables, stage, family=None, horizon=None):
    risk_map = {}
    for key, first in hold.items():
        flag = first > 0
        risk = {"FPR_ALERT"} if abs(flag.mean() - ALPHA) > (.02 if stage == "DEV" else .01) + 1e-14 else set()
        for ref, ids in groups.items():
            if key in ids:
                continue
            reference = np.mean([hold[name] > 0 for name in ids], axis=0)
            interval = paired(flag, reference, is_risk=True)
            status = risk_status(flag.mean(), reference.mean(), interval, stage)
            risk.add(status)
            risk_map[(key, ref)] = (reference.mean(), status)
            tables["paired"].append(dict(meta[key], **interval, contrast="HOLD_FPR", reference=ref,
                                         fpr=flag.mean(), fpr_ref=reference.mean(), risk_status=status,
                                         support=family, H=horizon, J_ref=None))
        risk_map[key] = ("FPR_ALERT" if "FPR_ALERT" in risk else
                         "RISK_INCONCLUSIVE" if "RISK_INCONCLUSIVE" in risk else "COMMON_NOMINAL_ALPHA_ONLY")
    return risk_map


def add_hit_pairs(key, metrics, comparisons, meta, paired_rows, stat, support, J, H, risk):
    for ref, ids in comparisons.items():
        if key in ids:
            continue
        y = metrics[key]
        reference = np.mean([metrics[name] for name in ids], axis=0)
        fpr_ref, status = risk[(key, ref)]
        paired_rows.append(dict(meta[key], **paired(y, reference), mean=float(y.mean()), mean_ref=float(reference.mean()),
                                reference=ref, contrast=stat, support=support, J_ref=J, H=H,
                                fpr_ref=fpr_ref, risk_status=status))


def choose_references(groups):
    return {name: keys for name, keys in groups.items() if name.startswith(("PCA_", "RANDOM_")) or name == "L_ADD"}


def store_hits(path, maxima, hold, alt):
    """Keep only path-order first hits and maxima in the local, ignored run tree."""
    if path is None:
        return
    data = {"__".join((*key, "CAL_MAX")): values for key, values in maxima.items()}
    data.update({"__".join((*key, "HOLD_FIRST")): values.astype(np.int16) for key, values in hold.items()})
    data.update({"__".join((*key, "ALT_FIRST", scenario)): values.astype(np.int16)
                 for scenario, arms in alt.items() for key, values in arms.items()})
    path = Path(path)
    temp = path.with_suffix(".tmp.npz")
    np.savez_compressed(temp, **data)
    temp.replace(path)


def g_information(frozen, panel, stage, n_alt, finite=False):
    rows = bm.rows(panel, stage + "_MOMENT", 16384)
    raw = as_tensor(rows, frozen[0].device)
    info = {}
    for entry in frozen:
        norm = entry.latent(raw).cpu().numpy()
        local = bm.local_mean_matrix(rows, norm)
        cov = np.cov(norm[:8192], rowvar=False)
        for family in bm.FAMILIES:
            directions = bm.unit_directions(panel, stage + "_ALT", family, n_alt)
            local_proxy = .25 * (directions * (directions @ local)).sum(1).mean()
            linear_map = entry.arm.effective_map
            exact = None if linear_map is None else .25 * bm.linear_retention(linear_map, directions).mean()
            mean_proxy = None
            if finite:
                units = bm.unit_directions(panel, stage + "_MOMENT", family, 16)
                shifts = math.sqrt(.5) * (units @ bm.root_matrix().T)
                if linear_map is None:
                    shifts_gpu = as_tensor(shifts, entry.device)
                    effects = np.stack([entry.latent(raw[:8192] + delta).cpu().numpy().mean(0) - norm[:8192].mean(0)
                                        for delta in shifts_gpu])
                else:
                    effects = shifts @ linear_map.T
                mean_proxy = .5 * (effects * np.linalg.solve(cov, effects.T).T).sum(1).mean()
            info[(entry.arm.key, family)] = dict(I_Z_exact=exact, mean_proxy=mean_proxy, local_proxy=local_proxy)
    return info


def g_trials(frozen, spec, stage, counts, tables, local_hits, finite_proxy=False):
    n_cal, n_hold, n_alt = counts
    panel = spec.panel
    variants = [(entry, "FULL", "CONT") for entry in frozen]
    scan = FullScan(bm.H, spec.d, frozen[0].device)
    maxima = evaluate_blocks(bm.path_batches(panel, stage + "_CAL", n_cal), frozen, scan, variants)
    thresholds = {key: bm.rank_threshold(values) for key, values in maxima.items()}
    hold = evaluate_blocks(bm.path_batches(panel, stage + "_HOLD", n_hold), frozen, scan, variants, thresholds)
    meta = {(entry.arm.key, policy, sensor): dict(metadata(entry.arm, entry, spec, stage), n_cal=n_cal, n_hold=n_hold)
            for entry, policy, sensor in variants}
    for key, first in hold.items():
        meta[key].update(risk_summary(first), threshold=thresholds[key][0], rank_bound=thresholds[key][1])
    groups = choose_references(reference_groups(frozen))
    risk = paired_risks(hold, meta, groups, tables, stage, horizon=bm.H)
    info = g_information(frozen, panel, stage, n_alt, finite_proxy)
    first_hits = {}
    for family in bm.FAMILIES:
        alt = evaluate_blocks(bm.path_batches(panel, stage + "_ALT", n_alt, family), frozen, scan, variants, thresholds)
        first_hits[family] = alt
        delays = {key: np.where(values > 0, values, bm.H) for key, values in alt.items()}
        for key, first in alt.items():
            values = bm.summarize_hits(first)
            tables["detection"].append(dict(meta[key], **info[(key[0], family)], family=family, intensity=.25,
                                            onset=1, horizon=bm.H, n_alt=n_alt, rmst=values["rmst"], power=values["power"],
                                            censor_fraction=1 - values["power"], early_fraction=values["early_fraction"],
                                            fpr_status=risk[key]))
            context = dict(meta[key], n_alt=n_alt)
            add_hit_pairs(key, delays, groups, {key: context}, tables["paired"], "RMST", family, .25, bm.H, risk)
    store_hits(local_hits, maxima, hold, first_hits)


def f_means(frozen, source, stage, scenarios=SCENARIOS):
    raw = as_tensor(source.rows(stage + "_MOMENT", 8192), frozen[0].device)
    results = {}
    for entry in frozen:
        z0 = entry.latent(raw).cpu().numpy()
        cov0 = np.cov(z0, rowvar=False)
        for support, J in scenarios:
            if J is None:
                continue
            delta = source.delta(J, support)
            if entry.arm.linear:
                z1 = z0 + delta @ entry.arm.effective_map.T
                strength = bm.mean_proxy(z0, z1, cov0)
            else:
                translation = as_tensor(delta, entry.device)
                strength = np.mean([bm.mean_proxy(z0, entry.latent(raw + sign * translation).cpu().numpy(), cov0)
                                    for sign in (-1, 1)])
            results[(entry.arm.key, support, J)] = dict(mean_proxy_Z=float(strength), proxy_ratio=float(strength / J),
                                                      proxy_rows=len(z0), proxy_cohort=stage + "_MOMENT")
    return results


def f_trials(frozen, spec, stage, counts, tables, local_hits, source, policies=("FULL",),
             scenarios=SCENARIOS, variant="PRIMARY", train=None):
    start = time.perf_counter()
    n_cal, n_hold, n_base = counts
    variants = [(entry, policy, "CONT") for entry in frozen for policy in policies]
    causal = None
    if variant == "CAUSAL":
        causal = EWMAScale.fit(train, fr.ROW_T)
        adjusted_train = causal(train.reshape(-1, fr.ROW_T, spec.p)).reshape(train.shape)
        for entry in frozen:
            cont = FrozenArm(entry.arm, adjusted_train, entry.device, orientation=True)
            sign = FrozenArm(entry.arm, adjusted_train, entry.device, orientation=True, sign=True)
            variants.extend([(cont, "FULL", "EWMA_CONT"), (sign, "FULL", "EWMA_SIGN")])
    scan = FullScan(F_T, spec.d, frozen[0].device)
    prefix = (source.generator, source.p, source.panel, stage)
    maxima = evaluate_blocks(f_batches(source, stage + "_CAL", n_cal), frozen, scan, variants,
                             causal=causal, tie_key=(*prefix, "CAL"))
    thresholds = {key: bm.rank_threshold(values) for key, values in maxima.items()}
    hold = evaluate_blocks(f_batches(source, stage + "_HOLD", n_hold), frozen, scan, variants, thresholds,
                           causal, (*prefix, "HOLD"))
    meta = {(entry.arm.key, policy, sensor): dict(metadata(entry.arm, entry, spec, stage, policy, sensor), n_cal=n_cal,
                                                n_hold=n_hold, n_base=n_base, T=F_T, onset=F_ONSET, variant=variant)
            for entry, policy, sensor in variants}
    for key, first in hold.items():
        meta[key].update(risk_summary(first), threshold=thresholds[key][0], rank_bound=thresholds[key][1])
    if len(policies) == 1:
        comparisons = choose_references(reference_groups(frozen))
    else:
        comparisons = {f"{entry.arm.recipe}_FULL": [(entry.arm.key, "FULL", "CONT")] for entry in frozen}
    if causal:
        comparisons = {f"{entry.arm.recipe}_{sensor}": [(entry.arm.key, policy, sensor)]
                       for entry, policy, sensor in variants if entry.arm.recipe.startswith("PCA_") or sensor != "EWMA_SIGN"}
    risk = paired_risks(hold, meta, comparisons, tables, stage, horizon=F_T)
    for key in hold:
        tables["risk"].append(dict(meta[key], risk_status=risk[key], role=stage + "_HOLD"))
    proxies = f_means(frozen, source, stage, scenarios) if variant in ("PRIMARY", "NESTED") else {}
    first_hits = {}
    for support, J in scenarios:
        code = "VOL" if J is None else f"{support}_{round(J * 1000):03d}"
        role = f"{stage}_ALT_{code}"
        delta = source.delta(J, support) if J is not None else None
        alt = evaluate_blocks(f_signed_blocks(source, role, n_base, delta, J is None), frozen, scan, variants, thresholds,
                              causal, (*prefix, code))
        first_hits[code] = {key: first.reshape(n_base, -1) for key, first in alt.items()}
        for H in F_HORIZONS:
            event = {key: fc.event_metrics(first, F_ONSET, H) for key, first in first_hits[code].items()}
            losses = {key: record["loss"].mean(1) for key, record in event.items()}
            recalls = {key: record["hit"].mean(1) for key, record in event.items()}
            for key, record in event.items():
                moment = proxies.get((key[0], support, J), {})
                valid_lag = record["lag"][record["hit"]]
                recall = record["hit"].mean()
                tables["events_metrics"].append(dict(meta[key], **moment, support=support, J_ref=J, H=H, role=role,
                                                     n_signs=1 if J is None else 2, prealarm=record["pre"].mean(),
                                                     recall=recall if J is not None else None, loss_H0=record["loss"].mean() if J is not None else None,
                                                     conditional_lag=valid_lag.mean() if len(valid_lag) else None,
                                                     censor_fraction=(~record["hit"]).mean(), nuisance_alert=recall if J is None else None,
                                                     variance_ratio=1.5 if J is None else None, risk_status=risk[key]))
                if causal:
                    selected = {name: ids for name, ids in comparisons.items()
                                if ids[0][0] == key[0] or ids[0][2] == key[2]}
                elif len(policies) > 1:
                    selected = {name: ids for name, ids in comparisons.items() if ids[0][0] == key[0]}
                else:
                    selected = comparisons
                if J is not None:
                    add_hit_pairs(key, losses, selected, meta, tables["paired"], "LOSS_H0", support, J, H, risk)
                add_hit_pairs(key, recalls, selected, meta, tables["paired"], "NUISANCE" if J is None else "RECALL", support, J, H, risk)
    store_hits(local_hits, maxima, hold, first_hits)
    tables["resources"].append(dict(generator_id=spec.generator, panel=spec.panel, p=spec.p, d=spec.d,
                                    stage=stage, role="SCAN", variant=variant, device=str(frozen[0].device),
                                    wall_s=time.perf_counter() - start, n_arms=len(variants)))


def generator_diagnostics(source):
    """Summarize synthetic null moments without retaining or exposing any rows."""
    paths = source.draw("REF_DIAGNOSTIC", 32, 256)
    rows = paths.reshape(-1, source.p)
    mean = rows.mean(0)
    cov = np.cov(rows, rowvar=False)
    spectrum = np.linalg.eigvalsh(cov)
    standardized = (rows - mean) / np.sqrt(cov.diagonal())
    values = {"mean_abs": np.abs(mean).mean(), "avg_variance": cov.diagonal().mean(), "pc1_fraction": spectrum[-1] / spectrum.sum(),
              "q01_std": np.quantile(standardized, .01), "q99_std": np.quantile(standardized, .99),
              "ref_condition": source.anchors()[1][0] / source.anchors()[1][-1]}
    for power in (1, 2):
        x = paths**power
        a = x[:, :-1].reshape(-1, source.p)
        b = x[:, 1:].reshape(-1, source.p)
        a, b = a - a.mean(0), b - b.mean(0)
        values[f"acf_lag1_x{power}"] = np.mean((a * b).sum(0) / np.sqrt((a**2).sum(0) * (b**2).sum(0)))
    return [dict(generator_id=source.generator, p=source.p, panel=source.panel, extension=source.geometry,
                 status="COMPLETE", stage="REF", cohort="REF_DIAGNOSTIC", view="RAW_NULL", metric=key,
                 value=value, scientific_status=LABEL) for key, value in values.items()]
