"""Audit of two published IA HOLD estimands: the MI05 marginal risk contrast and the MI02 radial interaction."""
import argparse
import functools
import json
import math
import tempfile
from fractions import Fraction
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import t as student

from experiments import mechanism30_ia_mi02 as mi02
from experiments import mechanism30_ia_mi02_radial64 as radial
from experiments import mechanism30_ia_mi05_nuisance_controls as nuisance

HOLD_BASES, TOLERANCE = 16384, 1e-12
QUANTILES = {90: 0.95, 95: 0.975}
ORDINARY, PAIR = tuple(nuisance.ARMS)[:2], nuisance.PAIRS[0]
MI05_LEVELS = (-1.0, -0.5, 0.0, 0.5, 1.0)
STUDIES = dict(
    MI05=dict(
        folder="mi05_nuisance_controls", module=nuisance, estimand="MARGINAL_PAST_RMS_MINUS_NO_NORMALIZATION",
        definition="(I_RMS_clean + I_RMS_nuisance - I_original_clean - I_original_nuisance) / 2 per HOLD base",
        tables=("POLICY_BOUNDS", "CALIBRATION", "HOLD_RISK", "HOLD_MARGINAL_CONTRASTS")),
    MI02=dict(
        folder="mi02_radial64", module=radial, estimand="INTERACTION_RADIAL_MINUS_JS_OF_WIDTH_20_MINUS_8",
        definition="(I_RADIAL20 - I_RADIAL8) - (I_JS20 - I_JS8) per HOLD base",
        tables=("HOLD_INTERACTION", "HOLD_CONTRASTS", "HOLD_RISK")))
NOTES = dict(
    scope="Audit of two existing null-risk estimands; no new draw, fit, cutoff or estimand",
    mi05="The published HOLD bases are regenerated and rescored at the composite cutoffs read from POLICY_BOUNDS",
    mi02="Only the published HOLD_INTERACTION histogram at alpha 0.05 is used; no path is simulated",
    unit="The HOLD base is the independent unit; the MI05 value pools two strata, so it is not a binary pair",
    interval95="Pointwise paired t interval, compared with the published one",
    interval90="Post hoc pointwise paired t interval for estimation only; not an equivalence criterion",
    conditioning="Every interval is conditional on one CAL draw",
    risk="Attained HOLD risks are observed; calibration rank bounds are not attained risks and are not used",
    namespaces="MI05 and MI02 use independent HOLD streams; no statistic combines them")


def read_json(path):
    """One JSON record."""
    return json.loads(Path(path).read_text())


def read_table(path):
    """One published CSV table with round-trip float parsing."""
    return pd.read_csv(path, float_precision="round_trip")


def expected_design(study, tier):
    """Design record that the current producer code would freeze for one tier, code digests included."""
    with tempfile.TemporaryDirectory() as folder:
        if study == "MI02":
            radial.write_design(Path(folder), tier, dict(zip(("CAL", "HOLD", "ALT"), radial.TIERS[tier])))
        else:
            nuisance.write_design(Path(folder), tier)
        return read_json(Path(folder) / "DESIGN.json")


def load_run(results, study):
    """(run directory, design, digests, tables) of the single final run, after manifest and design checks."""
    spec = STUDIES[study]
    designs = sorted((results / spec["folder"]).rglob("DESIGN.json"))
    runs = [path.parent for path in designs if read_json(path).get("tier") != "PILOT"]
    if len(runs) != 1:
        raise RuntimeError(f"{study}_FINAL_RUN_NOT_UNIQUE: found {len(runs)}")
    run, names = runs[0], ["DESIGN.json", *(f"{name}.csv" for name in spec["tables"])]
    manifest = read_json(run / "MANIFEST.json")
    digests = manifest.get("files", manifest)
    broken = [name for name in names if name not in digests]
    broken += [
        name for name, value in digests.items()
        if not (run / name).is_file() or radial.digest(run / name) != value]
    if broken:
        raise RuntimeError(f"{study}_MANIFEST_MISMATCH: {sorted(broken)}")
    design = read_json(run / "DESIGN.json")
    if design.get("tier") not in spec["module"].TIERS:
        raise RuntimeError(f"{study}_UNKNOWN_TIER: {design.get('tier')}")
    frozen = expected_design(study, design["tier"])
    keys = (frozen.keys() | design.keys()) - {"numpy"}
    changed = sorted(key for key in keys if frozen.get(key) != design.get(key))
    if changed:
        raise RuntimeError(f"{study}_FROZEN_DESIGN_MISMATCH: {changed}")
    tables = {name: read_table(run / f"{name}.csv") for name in spec["tables"]}
    return run, design, {name: digests[name] for name in names}, tables


def only(table, **keys):
    """The single row of a table that matches every key."""
    for key, value in keys.items():
        table = table[table[key] == value]
    if len(table) != 1:
        raise RuntimeError(f"ROW_NOT_UNIQUE: {keys} matched {len(table)}")
    return table.iloc[0]


def summarize(levels, counts):
    """Exact moments of a finite-support base value with its paired t error and pointwise intervals."""
    n = sum(counts)
    if n < 2 or min(counts) < 0:
        raise RuntimeError("INVALID_SUPPORT_COUNTS")
    pairs = [(Fraction(level), count) for level, count in zip(levels, counts)]
    total = sum(level * count for level, count in pairs)
    square = sum(level * level * count for level, count in pairs)
    variance = (square - total * total / n) / (n - 1)
    mean, error = float(total / n), math.sqrt(mi02.DEFF * float(variance) / n)
    row = dict(
        bases=n, sum=float(total), sum_of_squares=float(square), deff=mi02.DEFF, mean_difference=mean,
        standard_error=error, status="OK" if error > 0.0 else "ZERO_VARIANCE")
    for level, quantile in QUANTILES.items():
        half = float(student.ppf(quantile, n - 1)) * error
        row.update({f"low{level}": mean - half, f"high{level}": mean + half})
    return row


def check(quantity, published, recomputed):
    """One reconciliation row; a missing value never matches."""
    published, recomputed = float(published), float(recomputed)
    gap = abs(published - recomputed)
    return dict(
        quantity=quantity, published=published, recomputed=recomputed, absolute_gap=gap, tolerance=TOLERANCE,
        status="MATCH" if gap <= TOLERANCE else "MISMATCH")


def check_estimate(row, summary):
    """Reconciliation of the published count, mean, standard error and 95% interval."""
    names = "bases", "deff", "mean_difference", "standard_error", "low95", "high95"
    return [check(f"estimate:{name}", row[name], summary[name]) for name in names]


def composite_cutoffs(bounds, components):
    """(ordinary arms, CLEAN and NUISANCE) cutoffs from POLICY_BOUNDS, one common value per arm."""
    cutoffs = []
    for arm in ORDINARY:
        rows = [only(bounds, arm=arm, scope=stratum, access="ORDINARY") for stratum in nuisance.STRATA[:2]]
        score = nuisance.SCORES[nuisance.ARMS[arm][0]]
        parts = [only(components, score=score, stratum=stratum)["cutoff"] for stratum in nuisance.STRATA[:2]]
        values = [float(row["cutoff"]) for row in rows]
        if not math.isfinite(values[0]) or values != [float(max(parts))] * 2:
            raise RuntimeError(f"COMPOSITE_CUTOFF_MISMATCH: {arm}")
        cutoffs.append(values)
    return np.array(cutoffs)


def score_hold(cutoffs, count):
    """(ordinary arms, CLEAN and NUISANCE, bases) alarm indicators of the published HOLD bases."""
    cells = nuisance.HOLD_CELLS[:2]
    reduce = functools.partial(nuisance.arm_alarms, cutoffs=cutoffs, cells=cells)
    alarms, _ = nuisance.evaluate("HOLD", 0, count, cells, reduce)
    if np.isnan(alarms).any():
        raise RuntimeError("MI05_INVALID_HOLD_PATHS")
    return np.isfinite(alarms)


def marginal_counts(indicators):
    """Bases at each support level of the PAST_RMS minus NO_NORMALIZATION mean over both strata."""
    alarms = dict(zip(ORDINARY, indicators.astype(int).sum(axis=1)))
    doubled = alarms[PAIR[0]] - alarms[PAIR[1]]
    return [int((doubled == 2 * level).sum()) for level in MI05_LEVELS]


def audit_mi05(tables, design):
    """(levels, counts, summary, checks) of the clustered marginal contrast on the published HOLD bases."""
    count = design["counts"]["HOLD"]
    if count != HOLD_BASES:
        raise RuntimeError(f"MI05_HOLD_COUNT_MISMATCH: {count}")
    indicators = score_hold(composite_cutoffs(tables["POLICY_BOUNDS"], tables["CALIBRATION"]), count)
    counts, checks, signed = marginal_counts(indicators), [], 0.0
    summary = summarize(MI05_LEVELS, counts)
    for arm, block in zip(ORDINARY, indicators):
        for stratum, column in zip(nuisance.STRATA, block):
            row, label = only(tables["HOLD_RISK"], arm=arm, stratum=stratum), f"{arm}:{stratum}"
            signed += (0.5 if arm == PAIR[0] else -0.5) * float(row["attained_risk"])
            checks += [
                check(f"risk:{label}", row["attained_risk"], int(column.sum()) / count),
                check(f"bases:{label}", row["bases"], count), check(f"invalid:{label}", row["invalid"], 0)]
    checks.append(check("identity:four_published_risks", signed, summary["mean_difference"]))
    row = only(tables["HOLD_MARGINAL_CONTRASTS"], arm_a=PAIR[0], arm_b=PAIR[1])
    return MI05_LEVELS, counts, summary, checks + check_estimate(row, summary)


def audit_mi02(tables, design):
    """(levels, counts, summary, checks) of the radial minus JS interaction from its published histogram."""
    alpha, levels = mi02.PRIMARY_ALPHA, tuple(radial.LEVELS.values())
    row = only(tables["HOLD_INTERACTION"], contrast="INTERACTION", alpha=alpha)
    counts = [int(row[f"count_{label}"]) for label in radial.LEVELS]
    summary, differences, net, alarmed = summarize(levels, counts), 0.0, 0, 0
    checks = [check("bases:design", design["counts"]["HOLD"], summary["bases"]), check("invalid", row["invalid"], 0)]
    for sign, name in zip((1, -1), radial.INTERACTION):
        one, two = radial.PAIRS[name]
        width = only(tables["HOLD_CONTRASTS"], contrast=name, arm_a=one, arm_b=two, alpha=alpha)
        checks.append(check(f"bases:{name}", width["n"], summary["bases"]))
        differences += sign * float(width["difference"])
        net += sign * (int(width["a_only"]) - int(width["b_only"]))
        risks = [only(tables["HOLD_RISK"], arm=arm, alpha=alpha) for arm in (one, two)]
        alarmed += sign * (int(risks[0]["alarmed"]) - int(risks[1]["alarmed"]))
    checks += [
        check("identity:published_width_differences", differences, summary["mean_difference"]),
        check("identity:published_discordant_counts", net, summary["sum"]),
        check("identity:published_alarm_counts", alarmed, summary["sum"])]
    return levels, counts, summary, checks + check_estimate(row, summary)


def write_record(output, loaded):
    """Freeze scope, estimands, HOLD namespaces and versions before any rescoring."""
    record = dict(
        schema="IA_PAIRED_RISK_AUDIT_V1", notes=NOTES, tolerance=TOLERANCE, numpy=np.__version__,
        adapter_sha256=radial.digest(__file__), studies={
            study: dict(
                estimand=STUDIES[study]["estimand"], definition=STUDIES[study]["definition"],
                tier=design["tier"], hold_bases=design["counts"]["HOLD"], published_numpy=design["numpy"],
                hold_namespace=namespace(study))
            for study, (_, design, _, _) in loaded.items()})
    with open(output / "AUDIT.json", "x") as stream:
        json.dump(record, stream, indent=2, sort_keys=True, allow_nan=False)


def namespace(study):
    """Seed namespace of the HOLD role of one study."""
    module = STUDIES[study]["module"]
    return f"root={module.SEED_ROOT};world={module.WORLD};role={module.ROLE_CODES['HOLD']};draw={module.DRAW}"


def run_audit(results, output):
    """Verify both runs, save separate aggregate tables per study and return whether everything reconciled."""
    loaded, matched = {study: load_run(results, study) for study in STUDIES}, True
    write_record(output, loaded)
    mi02.save(output, "INPUTS", [
        dict(study=study, run=str(run.relative_to(results)), file=name, sha256=value)
        for study, (run, _, digests, _) in loaded.items() for name, value in digests.items()])
    for study, audit in dict(MI02=audit_mi02, MI05=audit_mi05).items():
        _, design, _, tables = loaded[study]
        levels, counts, summary, checks = audit(tables, design)
        agreed = all(row["status"] == "MATCH" for row in checks)
        labels = dict(estimand=STUDIES[study]["estimand"], hold_namespace=namespace(study))
        mi02.save(output, f"{study}_SUPPORT", [
            dict(labels, level=float(level), bases=count) for level, count in zip(levels, counts)])
        mi02.save(output, f"{study}_ESTIMATE", [dict(
            labels, **summary, interval="PAIRED_T_POINTWISE", role95="PUBLISHED_ESTIMATION",
            role90="POST_HOC_ESTIMATION_ONLY", equivalence="NOT_ASSESSED",
            reconciliation="MATCH" if agreed else "MISMATCH")])
        mi02.save(output, f"{study}_RECONCILIATION", [dict(labels, **row) for row in checks])
        matched &= agreed
    nuisance.write_manifest(output)
    return matched


def main(argv=None):
    """Command-line entry point; a reconciliation mismatch is saved and then ends with a nonzero status."""
    parser = argparse.ArgumentParser(description="Audit two published IA HOLD risk contrasts.")
    parser.add_argument(
        "--results", type=Path, required=True,
        help="directory that contains the published mi05_nuisance_controls and mi02_radial64 folders")
    parser.add_argument("--output", type=Path, required=True, help="new or empty output directory")
    options = parser.parse_args(argv)
    results, output = options.results.resolve(), options.output.resolve()
    if any(results / spec["folder"] in (output, *output.parents) for spec in STUDIES.values()):
        parser.error("--output must be outside the published run folders")
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        parser.error("--output must be a new or empty directory")
    if not run_audit(results, output):
        raise SystemExit("RECONCILIATION_MISMATCH: see the RECONCILIATION tables")


if __name__ == "__main__":
    main()
