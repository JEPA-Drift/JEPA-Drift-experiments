"""MI04 replay audit: published cuts and ALT bases rescored for the within-base law cost, no CAL or HOLD draw."""
import argparse
import itertools
import json
import math
import tempfile
from fractions import Fraction
from pathlib import Path
from typing import Callable, NamedTuple

import numpy as np
import pandas as pd

from experiments import mechanism30_ia_mi02 as mi02
from experiments import mechanism30_ia_mi04 as mi04
from experiments import mechanism30_ia_mi04_replication as replication

MIXTURES, LAWS = replication.MIXTURES, tuple(mi04.LAWS)
SPHERE, FIRST8 = (LAWS.index(law) for law in mi04.LAW_CONTRAST)
CHALLENGE, TOLERANCE = mi02.BATCH, 1e-9
EQUIVALENT = "EQUIVALENT_WITHIN_MARGIN"
FAILED_EQUIVALENCE = ("mi04_replication", "CAL_A")
NOTES = dict(
    standing="Post hoc replay of published ALT bases at published cuts: not a fresh sample and not matched risk",
    estimand="Sign-averaged L64 under UNIFORM_SPHERE26 minus UNIFORM_FIRST8, one value per innovation base",
    roles="GMIX26_WEIGHTED is the primary diagnostic, GMIX26_ISO its companion; intervals are pointwise paired t",
    calibration="CAL_A and CAL_B cuts are applied to the same MI04-R ALT bases: two readings, not two samples",
    studies="MI04 and MI04-R are reported separately and never pooled",
    isotropic="The ISO expectation is zero at any fixed cut; its finite paired estimate need not be zero",
    risk="Published HOLD contrasts are carried over unchanged; the failed CAL_A equivalence stands",
    rotation="Rotating whole paths preserves ISO scores; sharing unrotated noise across laws does not")


class Replay(NamedTuple):
    """(calibrations, laws, arms, signs, bases) alarms, (laws, bases, 26) shifts and the original aggregate tables."""
    alarms: np.ndarray
    shifts: np.ndarray
    partition: list
    law: list


class Study(NamedTuple):
    """One published run: directory, frozen counts, arm order, table names and keys, and its original code paths."""
    name: str
    counts: dict
    arms: tuple
    calibrations: tuple
    tables: dict
    keys: dict
    freeze: Callable
    innovations: Callable
    replay: Callable


class Published(NamedTuple):
    """Digest-checked inputs of one study."""
    design: dict
    digests: dict
    cutoffs: np.ndarray
    tables: dict


def require(condition, message):
    """Stop the audit with a named reason."""
    if not condition:
        raise RuntimeError(message)


def freeze_mi04(folder, counts, design):
    """Write the MI04 design implied by the current source."""
    mi04.write_design(folder, counts)


def freeze_replication(folder, counts, design):
    """Write the MI04-R design implied by the current source for the published choice of blocks."""
    replication.write_design(folder, "PREFERRED", counts, design.get("primary_only"))


def innovations_mi04(bases):
    """First published MI04 ALT innovation bases."""
    return mi04.draw("ALT", 0, bases)


def innovations_replication(bases):
    """First published MI04-R ALT innovation bases."""
    return replication.draw("FINAL", replication.PRIMARY.alt, 0, bases)


def replay_mi04(cutoffs, bases):
    """Original MI04 ALT generation, scoring and tables at the published cutoffs."""
    alarms, shifts = mi04.alternative("ALT", 0, bases, cutoffs[0])
    partition, _, law = mi04.alternative_tables(alarms)
    return Replay(alarms[None], shifts, partition, law)


def replay_replication(cutoffs, bases):
    """Original MI04-R primary ALT generation, scoring and tables, one scoring read at both published cutoffs."""
    block = replication.PRIMARY
    shifts = block.shifts("FINAL", block.geometry, bases)
    alarms, fixed = replication.alternative("FINAL", block.alt, shifts, block.arms, cutoffs)
    groups = replication.strata(block, shifts)
    partition, _ = replication.signed_tables(block, alarms, fixed, cutoffs, groups)
    _, _, law = replication.paired_tables(block, alarms, fixed, shifts, groups)
    return Replay(alarms, shifts, partition, law)


STUDIES = (
    Study(
        "mi04", dict(mi04.FINAL_TIER), mi04.NAMES, ("CAL",),
        dict(calibration="CALIBRATION", partition="ALT_PARTITION", law="ALT_LAW_COST", hold="HOLD_CONTRASTS"),
        dict(partition=["law", "arm", "sign"], law=["arm", "endpoint"]),
        freeze_mi04, innovations_mi04, replay_mi04),
    Study(
        "mi04_replication", dict(zip(replication.KINDS, replication.TIERS["PREFERRED"])), replication.PRIMARY.arms,
        replication.PRIMARY.calibrations,
        dict(
            calibration="PRIMARY_CALIBRATION", partition="PRIMARY_ALT_PARTITION", law="PRIMARY_ALT_INTERACTION",
            hold="PRIMARY_HOLD_CONTRASTS"),
        dict(partition=["calibration", "law", "arm", "sign"], law=["calibration", "endpoint"]),
        freeze_replication, innovations_replication, replay_replication))


def verify_digests(folder, needed):
    """{name: SHA256} of the needed files after checking every entry of the existing digest listings."""
    manifest, sums, listings = folder / "MANIFEST.json", folder / "SHA256SUMS", {}
    if manifest.is_file():
        listings[manifest.name] = json.loads(manifest.read_text())
    if sums.is_file():
        pairs = [line.split(maxsplit=1) for line in sums.read_text().splitlines() if line.strip()]
        listings[sums.name] = {
            name.strip().removeprefix("*").removeprefix("./"): value.lower() for value, name in pairs}
    require(listings, f"DIGEST_LISTING_MISSING {folder}")
    covered = {}
    for source, listing in listings.items():
        for name, expected in listing.items():
            path = folder / name
            require(
                path.is_file() and replication.digest(path) == expected,
                f"DIGEST_MISMATCH {folder.name}/{name} in {source}")
            covered[name] = expected
    missing = sorted(set(needed) - set(covered))
    require(not missing, f"DIGEST_NOT_LISTED {folder.name} {missing}")
    return {name: covered[name] for name in needed}


def check_design(study, published):
    """Require the published design to equal the one the current source freezes; only the NumPy version may differ."""
    with tempfile.TemporaryDirectory() as scratch:
        study.freeze(Path(scratch), dict(study.counts), published)
        frozen = json.loads((Path(scratch) / "DESIGN.json").read_text())
    differing = sorted(frozen.keys() ^ published.keys())
    differing += sorted(
        key for key in frozen.keys() & published.keys() if key != "numpy" and frozen[key] != published[key])
    require(not differing, f"DESIGN_MISMATCH {study.name} {differing}")


def published_cutoffs(study, table):
    """(calibrations, arms) published cutoffs after checking names, alpha, counts and ranks; none is recomputed."""
    bases = study.counts["CAL"]
    k = math.floor(Fraction(str(mi04.ALPHA)) * (bases + 1))
    frozen = dict(alpha=mi04.ALPHA, n_cal=bases, k=k, rank=bases + 1 - k, status="ATTAINABLE")
    expected = list(itertools.product(study.calibrations, study.arms))
    table = table.assign(calibration=table.get("calibration", study.calibrations[0]))
    keyed = table.set_index(["calibration", "arm"])
    require(sorted(keyed.index) == sorted(expected), f"CALIBRATION_MISMATCH {study.name} arms")
    for name, value in frozen.items():
        require((keyed[name] == value).all(), f"CALIBRATION_MISMATCH {study.name} {name}")
    cutoffs = np.array([keyed["cutoff"].loc[key] for key in expected], dtype=float)
    require(np.isfinite(cutoffs).all(), f"CALIBRATION_MISMATCH {study.name} cutoff")
    return cutoffs.reshape(len(study.calibrations), len(study.arms))


def published_hold(study, table):
    """Published prior-allocation HOLD contrasts, unchanged, with their readings checked against their intervals."""
    table = table.assign(calibration=table.get("calibration", study.calibrations[0]))
    rows = table[table["comparison"] == "PRIOR_ALLOCATION"].to_dict("records")
    require(
        sorted(row["calibration"] for row in rows) == sorted(study.calibrations), f"HOLD_ROWS_MISMATCH {study.name}")
    for row in rows:
        inside = -mi02.MARGIN < row["low90"] and row["high90"] < mi02.MARGIN
        label = f"{study.name} {row['calibration']}"
        require(inside == (row["reading"] == EQUIVALENT), f"HOLD_READING_MISMATCH {label}")
        if (study.name, row["calibration"]) == FAILED_EQUIVALENCE:
            require(not inside, f"FAILED_EQUIVALENCE_NOT_PRESERVED {label}")
    return [dict(study=study.name, **row) for row in rows]


def load_study(results, study):
    """Published inputs of one study after the digest, design and cutoff checks."""
    folder = results / study.name
    files = {role: f"{name}.csv" for role, name in study.tables.items()}
    digests = verify_digests(folder, ("DESIGN.json", *files.values()))
    design = json.loads((folder / "DESIGN.json").read_text())
    check_design(study, design)
    tables = {role: pd.read_csv(folder / name, float_precision="round_trip") for role, name in files.items()}
    return Published(design, digests, published_cutoffs(study, tables["calibration"]), tables)


def reconcile(label, replayed, published, keys):
    """(rows, largest float gap) after matching every replayed row and column; counts and labels must be exact."""
    left, right = (pd.DataFrame(table).set_index(keys).sort_index() for table in (replayed, published))
    require(list(left.index) == list(right.index), f"TABLE_MISMATCH {label} rows")
    require(set(left.columns) <= set(right.columns), f"TABLE_MISMATCH {label} columns")
    worst = 0.0
    for name in left.columns:
        one, two = left[name].to_numpy(), right[name].to_numpy()
        if one.dtype.kind == "f":
            same = np.allclose(one, two, rtol=TOLERANCE, atol=TOLERANCE, equal_nan=True)
            worst = max(worst, float(np.nan_to_num(np.abs(one - two)).max()))
        else:
            same = np.array_equal(one, two)
        require(same, f"TABLE_MISMATCH {label} {name}")
    return len(left), worst


def law_costs(study, alarms):
    """Sphere minus first-eight L64 per mixture arm and their difference, signs averaged within base first."""
    averaged = mi02.endpoints(alarms)["L64"].mean(axis=3)
    cost = averaged[:, SPHERE] - averaged[:, FIRST8]
    weighted, isotropic = (cost[:, study.arms.index(arm)] for arm in MIXTURES)
    estimates = (
        (MIXTURES[0], "PRIMARY_DIAGNOSTIC", weighted), (MIXTURES[1], "ISOTROPIC_COMPANION", isotropic),
        ("WEIGHTED_MINUS_ISO", "DIFFERENCE", weighted - isotropic))
    return [
        dict(
            study=study.name, calibration=calibration, arm=arm, role=role, endpoint="L64",
            estimand="SPHERE26_MINUS_FIRST8", standing="POST_HOC_REPLAY", **replication.summary(change[index]))
        for index, calibration in enumerate(study.calibrations) for arm, role, change in estimates]


def rotation(one, two):
    """Proper rotation taking the direction of one onto that of two and fixing their orthogonal complement."""
    one, two = replication.unit(one), replication.unit(two)
    total = one + two
    return np.eye(len(one)) - np.outer(total, total) / (1.0 + one @ two) + 2.0 * np.outer(two, one)


def rotation_scores(rows, first8, sphere):
    """({version: (mixtures, signed paths, ticks) scores}, defects) of first-eight paths and two counterparts.

    The rotated version turns noise and shift together; same_noise adds the sphere shift to the unrotated noise.
    """
    turns = np.stack([rotation(one, two) for one, two in zip(first8, sphere)]).transpose(0, 2, 1)
    source = mi04.changed_paths(rows, first8)
    paths = dict(source=source, rotated=source @ turns, same_noise=mi04.changed_paths(rows, sphere))
    defects = dict(
        orthogonality_defect=float(np.abs(turns @ turns.transpose(0, 2, 1) - np.eye(mi04.DIMENSION)).max()),
        path_defect=float(np.abs(paths["rotated"] - mi04.changed_paths(rows @ turns, sphere)).max()))
    scores = {
        name: replication.scan(block.reshape(-1, mi04.HORIZON, mi04.DIMENSION), MIXTURES)[0]
        for name, block in paths.items()}
    return scores, defects


def score_gap(scores, version, arm):
    """Largest absolute eligible-tick score difference between one version and the source paths."""
    first = mi04.kernel.SCORE_START - 1
    return float(np.abs(scores[version][arm, :, first:] - scores["source"][arm, :, first:]).max())


def rotation_table(study, replayed, cutoffs):
    """Whole-path rotation challenge on the leading paired bases; ISO must be invariant, WEIGHTED is descriptive."""
    bases = min(CHALLENGE, study.counts["ALT"])
    first8, sphere = (replayed.shifts[law, :bases] for law in (FIRST8, SPHERE))
    scores, defects = rotation_scores(study.innovations(bases), first8, sphere)
    require(all(value <= TOLERANCE for value in defects.values()), f"ROTATION_DEFECT {study.name} {defects}")
    table = []
    for (index, calibration), (arm, name) in itertools.product(enumerate(study.calibrations), enumerate(MIXTURES)):
        column = study.arms.index(name)
        ticks = {key: mi02.first_alarms(value[arm], cutoffs[index, column]) for key, value in scores.items()}
        for key, law in (("source", FIRST8), ("same_noise", SPHERE)):
            original = replayed.alarms[index, law, column, :, :bases].ravel()
            require(np.array_equal(ticks[key], original, equal_nan=True), f"PAIRING_MISMATCH {study.name} {name}")
        row = dict(study=study.name, calibration=calibration, arm=name, bases=bases, signed_paths=len(ticks["source"]))
        for key in ("rotated", "same_noise"):
            row[f"{key}_score_gap"] = score_gap(scores, key, arm)
            row[f"{key}_alarm_changes"] = int((ticks[key] != ticks["source"]).sum())
        if name == "GMIX26_ISO":
            invariant = row["rotated_score_gap"] <= TOLERANCE and row["rotated_alarm_changes"] == 0
            require(invariant, f"ISO_ROTATION_FAILED {study.name} {calibration} {row}")
        table.append(dict(row, **defects, reading="INVARIANT" if name == "GMIX26_ISO" else "DESCRIPTIVE"))
    return table


def audit(results, output):
    """Check every input before scoring, replay both studies, then write aggregates only if all checks pass."""
    records = [load_study(results, study) for study in STUDIES]
    holds = [row for study, record in zip(STUDIES, records) for row in published_hold(study, record.tables["hold"])]
    costs, turns, checks = [], [], []
    for study, record in zip(STUDIES, records):
        replayed = study.replay(record.cutoffs, study.counts["ALT"])
        for role, keys in study.keys.items():
            label = f"{study.name}/{study.tables[role]}"
            rows, gap = reconcile(label, getattr(replayed, role), record.tables[role], keys)
            checks.append(dict(table=label, rows=rows, largest_float_gap=gap, status="RECONCILED"))
        costs += law_costs(study, replayed.alarms)
        turns += rotation_table(study, replayed, record.cutoffs)
    output.mkdir(parents=True, exist_ok=True)
    replication.write_json(output, "AUDIT", dict(
        schema="MI04_REPLAY_AUDIT_V1", standing="POST_HOC_REPLAY", notes=NOTES, alpha=mi04.ALPHA,
        tolerance=TOLERANCE, challenge_bases=CHALLENGE, numpy=np.__version__,
        audit_sha256=replication.digest(__file__),
        studies={study.name: dict(
            alt_bases=study.counts["ALT"], seeds=record.design["seeds"], published_numpy=record.design["numpy"],
            inputs=record.digests, cutoffs={
                calibration: dict(zip(study.arms, row.tolist()))
                for calibration, row in zip(study.calibrations, record.cutoffs)})
            for study, record in zip(STUDIES, records)}))
    for name, table in dict(
            LAW_COST=costs, ROTATION=turns, RECONCILIATION=checks, PUBLISHED_HOLD_CONTRASTS=holds).items():
        mi02.save(output, name, table)
    replication.write_manifest(output, "MANIFEST")


def main(argv=None):
    """Command-line entry point; cuts, counts and seeds are read or frozen and cannot be passed."""
    parser = argparse.ArgumentParser(
        description="Post hoc MI04 and MI04-R replay audit at the published cuts.", allow_abbrev=False)
    parser.add_argument("--results", type=Path, required=True, help="root holding mi04 and mi04_replication")
    parser.add_argument("--output", type=Path, required=True, help="new or empty output directory")
    options = parser.parse_args(argv)
    results, output = options.results.resolve(), options.output.resolve()
    if any(output.is_relative_to((results / study.name).resolve()) for study in STUDIES):
        parser.error("--output must lie outside the published directories")
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        parser.error("--output must be a new or empty directory")
    audit(results, output)


if __name__ == "__main__":
    main()
