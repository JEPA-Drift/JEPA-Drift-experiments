"""F28-L02-R: staged HOLD and ALT outcomes of the sealed input-center arms on two FIT panels.

CLI: python -m experiments.dec28_l4_center_outcomes STAGE --lineage-root DIR --cache-root DIR
     --lock JSON --seal JSON --seal-sha256 HEX --decision MD --decision-sha256 HEX
     --code-commit SHA [...]
    hold         --output-dir DIR --private-dir DIR: HOLD.csv and HOLD_RECEIPT.json
    cache-alt    HELD --cohort NAME --source-csv CSV --checkpoint-dir DIR --device cuda:0:
                 one new ALT cohort, encoded on the GPU
    alt          HELD --output-dir DIR --private-dir DIR: ALT.csv, ALT_DECISION.csv and
                 ALT_RECEIPT.json
    replay-hold  HELD --output JSON: the published HOLD table, measured again
    replay-alt   HELD --alt-table CSV --alt-sha256 HEX --alt-receipt JSON
                 --alt-receipt-sha256 HEX --output JSON: the ALT tables, measured again
HELD is --hold-table CSV --hold-sha256 HEX --hold-receipt JSON --hold-receipt-sha256 HEX, the
published files at the digests that their independent audit approved. Only cache-alt uses a GPU.
Exit status is 0 for a complete stage. Any mismatch raises. Nothing is fitted, calibrated,
resealed or overwritten.

Order: every stage checks the decision rule, the lock and the CAL seal at their published digests,
then the NORM and CAL manifests and the NORM transforms that the seal names. hold reads the six
HOLD cohorts after that, and is refused once an ALT cohort exists. An ALT stage also needs the
exact HOLD table and receipt, whose cohorts, grid, cutoffs, risks and intervals must follow from
the seal, the HOLD manifests and the counts. Only then is an ALT row drawn or an ALT file opened.
The accepted module dec28_l4_center_risk keeps ALT closed, and this one alone opens it.

Tables: ARM rows hold one cohort, view, arm, endpoint and cutoff policy. CONTRAST rows are arm
minus reference_arm on the same bases, for the locked pairs of one panel. SKEWED rows read sign +1
at three cutoffs, and their contrasts are the locked MATCHED minus transported policies of one
arm. Both panels read the same skewed bases, so those rows are dependent. No row pools panels,
regimes, endpoints or ticks. ORIENTATION_PLUS is primary. BASE_ANY counts a HOLD base if either
sign alarms and averages both signs in ALT. hold_risk is the attained HOLD risk at the same
cutoff, beside every ALT reading.

First hits: one-based first strict crossings, -1 for none and 0 for a path whose score fails
before an alarm. A failed path keeps its count, and a reading that needs it is empty. The hits
stay in --private-dir. A receipt has their digest, so that a replay does not need them.

Decision: each estimated-center arm minus RAW at ORIENTATION_PLUS and COMPOSITE. The upper bound
of the paired 95% interval of the HOLD risk must be at most +0.01 in both regimes and panels, and
the lower bound of that of the useful recall above 0 under PRIVATE_SCALE_X2 in both panels. An
interval that resolves neither side, or is missing, is INCONCLUSIVE. observed keeps an adverse
point estimate visible in every case, and other rows are REPORTED_ONLY.

Replay: CAL is scored again for the whole seal. Crossings, readings and intervals come from direct
arithmetic that the tables do not use, beside a complete rebuild of every published column. A whole
number may be written as 2 or 2.0. Counts agree exactly and readings up to their rounding.

Reading: one world, conditional on the FIT of a panel, NORM and CAL. Intervals are pointwise. Equal
nominal levels do not make two attained risks equal, and no cutoff is anytime valid.
"""
import argparse
import io
import json
import math
import time
from itertools import groupby, product
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b03_scores as kernels
from experiments import dec27_l4_b06 as b06
from experiments import dec27_l4_input_center as ic
from experiments import dec27_l4_parity_control as pc
from experiments import dec27_l4_parity_outcomes as pr
from experiments import dec27_l4_parity_transfer as pt
from experiments import dec28_l4_center_risk as cr
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import ALT, HOLD, MEAN, PRIVATE_SCALE_X2, TICKS
from experiments.masked_night_reconstruction import array_sha256
from experiments.masked_night_train import COMPLETE

SCHEMA, DECISION_SCHEMA = "F28_L02_OUTCOMES_V1", "F28_L02_DECISION_V1"
RECEIPT_SCHEMA, REPLAY_SCHEMA = "F28_L02_RECEIPT_V1", "F28_L02_REPLAY_V1"
SYMMETRIC, DECISION_CSV = "SYMMETRIC", "ALT_DECISION.csv"
PATHS = {False: "BASES_OF_ONE_PANEL", True: "SAME_SKEWED_BASES_IN_BOTH_PANELS"}
USE = {pc.PLUS: "PRIMARY", pc.BASE_ANY: "HISTORICAL_SECONDARY"}
INTERVALS = "POINTWISE_PAIRED_95_CONDITIONAL_ON_ONE_WORLD_PANEL_FIT_NORM_AND_CAL"
# The rule of DECISION.md: an absolute risk allowance, and the arms that it judges against RAW.
ALLOWANCE, Z95 = 0.01, 1.959963984540054
VARIANTS = tuple(name for name in cr.DEPLOYED if name != cr.RAW)
MET, NOT_MET, INCONCLUSIVE, REPORTED = "MET", "NOT_MET", "INCONCLUSIVE", "REPORTED_ONLY"
ADVANCES, REJECTED = "ADVANCES", "CRITERION_NOT_MET"
REQUIRED = {r0.ALARM: "HI95_AT_MOST_ALLOWANCE", r0.USEFUL: "LO95_ABOVE_ZERO"}
RATES = {r0.ALARM: "hold_risk", r0.LOSS: "mean_loss", r0.USEFUL: "useful_recall",
         r0.PREALARM: "prealarm_rate"}
RTOL, ATOL = 1e-9, 1e-12
# Columns of digests and commits are text, as a number loses its leading zeros.
TEXT = ("_sha256", "_commit")
# Columns of counts must agree exactly, whether a CSV writes 2 or 2.0.
COUNTS = ("n_", "discordant_")
LINKS = (
    "lock_sha256", "lock_file_sha256", "seal_sha256", "seal_file_sha256", "decision_sha256",
    "hold_csv_sha256", "hold_receipt_sha256")
SIDE = (
    "arm", "access", "input_center", "center_sha256", "latent_center", "encoder_passes",
    "transform_sha256", "policy", "cutoff_access", "boundary", "binding_strata")
INTERVAL = ("delta", "se", "lo95", "hi95")
# Columns that the seal and the manifests decide, then those that the paths decide.
FIXED = (
    "schema", "scope", "design", "profile", "stage", *LINKS, "seed", "world_id", *l12.HORIZON,
    "detector", "windows", "crossing", "alpha", "rank_level", "n_cal", "panel_use",
    "independent_unit", "interval_scope", "risk_equivalence", "anytime_validity", "record",
    "metric", "delta_favoring_arm", "cohort", "panel", "null_law", "path_sharing", "condition",
    "target", "kl_alt_null", "first_replicate", "n_base", "code_commit", "input_sha256",
    "prefix_sha256", "view", "codes_sha256", "endpoint", "endpoint_use", "calibrated_event",
    "reading", *SIDE, *(f"reference_{name}" for name in SIDE))
MEASURED = (
    "status", "hold_risk", "reference_hold_risk",
    *(f"n_{part}_{side}" for part, side in product(b03.PARTS, b03.SIDES)), "n_alarm_base",
    "n_invalid_base", "useful_recall", "prealarm_rate", "mean_loss", "n_delay_base", "mean_delay",
    "n_pairs", *INTERVAL, "discordant_up", "discordant_down", "interval")
COLUMNS = (*FIXED, *MEASURED)
CARRIED = (
    "view", "arm", "reference_arm", "endpoint", "policy", "metric", "panel", "condition",
    "n_base", "hold_risk", "reference_hold_risk", "status", "n_pairs", *INTERVAL, "interval")
DECISION_COLUMNS = (
    "schema", *LINKS, *CARRIED, "requirement", "allowance", "state", "observed", "verdict")


class Approved(NamedTuple):
    """Published lock and CAL seal of one profile, by content digest and by file digest."""
    profile: str
    lock_sha256: str
    lock_file_sha256: str
    seal_sha256: str
    seal_file_sha256: str


APPROVED = Approved(
    cr.PRIMARY, "4999106a49882dd0e6c28e8bb1792dc86a9b3f0f0549840f589b1686ee0be116",
    "0aab91df2f84b0c70dd87a4e8431d5781aadaa8bab93dfead46b5ac1a82e94eb",
    "e5ebe064db6480522a943cb21542244c976e84d5c75c13f72e26280a5a93699b",
    "020c6d120944263e0c115327faf7039c418caff3cddab55afb8cf39650fc2a44")


class Cell(NamedTuple):
    """One aggregate reading: a cohort directory, a view, an arm, an endpoint and a policy."""
    cohort: str
    view: str
    arm: str
    endpoint: str
    policy: str


class Opened(NamedTuple):
    """Verified study, seal, NORM fits by panel and the digests that every output names."""
    study: cr.Study
    sealed: cr.Sealed
    fits: dict
    links: dict


class Held(NamedTuple):
    """Verified HOLD result: {cell: attained risk}, its table and its receipt."""
    risks: dict
    table: pd.DataFrame
    receipt: dict


def read_exact(name, path, digest):
    """Bytes of one published file, if they have its approved digest."""
    data = Path(path).read_bytes()
    l12._match(f"{name} file sha256", e0._sha256(data), digest)
    return data


def read_table(data):
    """Table of CSV bytes with exact floats, and every digest and commit as the text written."""
    names = pd.read_csv(io.BytesIO(data), nrows=0).columns
    text = {name: str for name in names if name.endswith(TEXT)}
    return pd.read_csv(io.BytesIO(data), dtype=text, float_precision="round_trip")


def round_trip(table):
    """The table as its own CSV gives it back."""
    return read_table(table.to_csv(index=False).encode())


def agree(found, expected):
    """Whether two readings are both empty or equal up to their rounding."""
    if pd.isna(found) or pd.isna(expected):
        return bool(pd.isna(found) and pd.isna(expected))
    return math.isclose(found, expected, rel_tol=RTOL, abs_tol=ATOL)


def open_seal(args, rescore=False):
    """Opened study of the approved lock and seal; NORM and CAL are the only cohorts read.

    rescore also scores the CAL caches again and requires the whole seal from them.
    """
    root, approved = args.cache_root, APPROVED
    l12._match("approved seal sha256", args.seal_sha256, approved.seal_sha256)
    for name, path, digest in (("DECISION", args.decision, args.decision_sha256),
                               ("LOCK", args.lock, approved.lock_file_sha256),
                               ("SEAL", args.seal, approved.seal_file_sha256)):
        read_exact(name, path, digest)
    lineage = pt.read_lineage(args.lineage_root)
    study = cr.open_study(args.lock, approved.lock_sha256, approved.profile, lineage)
    cr.check_parent(study, lineage)
    sealed = cr.read_seal(args.seal, approved.seal_sha256, study)
    l12._match("sealed cohorts", sealed.body["cohorts"], cr.identities(root, study))
    if rescore:
        cr.verify_seal(args.seal, approved.seal_sha256, root, study)
    links = {**approved._asdict(), "decision_sha256": args.decision_sha256}
    del links["profile"]
    return Opened(study, sealed, cr.sealed_fits(root, study, sealed), links)


def names(role, study):
    """Locked cohort directories of one role, in the order of the lock."""
    return [name for name, cohort in cr.COHORTS[study.profile].items() if cohort.role == role]


def cuts_of(cohort):
    """(endpoint, policy) of every cutoff that reads the scores of one cohort."""
    if cohort.skewed:
        return tuple((pc.PLUS, policy) for policy in cr.SKEW_POLICIES)
    return pr.CUTS


def cells(role, study):
    """Every Cell of one role, in the order of the ARM rows."""
    return [Cell(name, view, arm, *cut) for name in names(role, study)
            for cohort in [cr.COHORTS[study.profile][name]]
            for view, arm, cut in product(b03.VIEWS, cohort.arms, cuts_of(cohort))]


def pairs(role, study):
    """(cell, reference cell) of every locked contrast; a skewed one compares two policies."""
    found = []
    for name in names(role, study):
        cohort = cr.COHORTS[study.profile][name]
        if cohort.skewed:
            found += [(Cell(name, view, arm, pc.PLUS, left), Cell(name, view, arm, pc.PLUS, right))
                      for view, arm, (left, right) in product(
                          b03.VIEWS, cohort.arms, study.body["skew"]["pairs"])]
        else:
            found += [(Cell(name, view, left, *cut), Cell(name, view, right, *cut))
                      for view, (left, right), cut in product(b03.VIEWS, cr.PAIRS, pr.CUTS)]
    return found


def cut_of(opened, cell):
    """Sealed Threshold of one cell; only KNOWN_REGIME reads the condition."""
    cohort = cr.COHORTS[opened.study.profile][cell.cohort]
    place = cohort.panel, cell.view, cell.arm
    if cohort.skewed:
        return opened.sealed.skew[(*place, cell.policy)]
    regime = cohort.stratum if cell.policy == b06.KNOWN else None
    return opened.sealed.cuts[(*place, cell.endpoint, cell.policy, regime)]


def read_cohorts(root, role, study):
    """{directory: manifest} of every locked cohort of one role; no array is opened."""
    found = {name: cr.read_manifest(root, name, study) for name in names(role, study)}
    for panel in cr.PANELS:
        clean, scaled = (found[cr.directory(panel, role, tag)] for tag in cr.TAGS.values())
        l12._match(f"{panel} {role} pair prefix_sha256",
                   scaled["prefix_sha256"], clean["prefix_sha256"])
    if role == HOLD:
        first, second = (found[cr.directory(panel, "skew", role)] for panel in cr.PANELS)
        l12._match("skewed HOLD input_sha256 of both panels",
                   second["input_sha256"], first["input_sha256"])
    return found


def identify(root, manifests):
    """{directory: file digest of its manifest and the digests that it records}."""
    return {name: {
        "manifest_sha256": e0._sha256((Path(root) / name / b01.READY_FILE).read_bytes()),
        **{field: manifest[field] for field in (*cr.IDENTITY, "prefix_sha256")}}
        for name, manifest in manifests.items()}


def direct_alarms(scores, cut):
    """First hits of (path, tick) scores for the replay, without the accepted monitor."""
    stopped = ~(scores <= cut.boundary)
    first = stopped.argmax(axis=1)
    failed = np.isnan(scores[np.arange(len(scores)), first])
    hits = np.where(failed, monitor.INVALID, first + 1)
    return np.where(stopped.any(axis=1), hits, monitor.NO_ALARM)


def scan(name, fit, codes, endpoints, cuts, read=monitor.first_alarms):
    """(base, sign, cut) first hits of one arm, each sign from its own encoded inputs.

    The scores are those of cr.path_scores, which stops at a failed path where this counts it.
    """
    parts = []
    for start in range(0, len(codes), b03.CHUNK):
        own = cr.arm_codes(name, np.asarray(codes[start:start + b03.CHUNK]), endpoints)
        scores = b03.score(kernels.DIAGONAL, fit, b03.map_paths(fit, own))
        l12._match(f"{name} scored ticks", scores.shape[1], TICKS)
        hits = np.stack([read(scores, cut) for cut in cuts], axis=1)
        parts.append(hits.reshape(*own.shape[:2], len(cuts)))
    return np.concatenate(parts)


def audit(root, role, opened, read=monitor.first_alarms):
    """({directory: manifest}, {(directory, view, arm): (base, sign, cut) first hits}).

    Every manifest of the role is checked before an array is opened, and each path is scored once.
    """
    study, hits = opened.study, {}
    manifests = read_cohorts(root, role, study)
    for name, manifest in manifests.items():
        cohort, cache = cr.COHORTS[study.profile][name], cr.load(root, name, study)
        l12._match(f"{name} opened manifest agreement", cache.manifest == manifest, True)
        for view, arm in product(b03.VIEWS, cohort.arms):
            cuts = [cut_of(opened, Cell(name, view, arm, *cut)) for cut in cuts_of(cohort)]
            hits[name, view, arm] = scan(arm, opened.fits[cohort.panel][view, arm],
                                         cache.arrays[view], cohort.endpoints, cuts, read)
    return manifests, hits


def hits_sha256(hits):
    """Digest of all first hits of one role."""
    return risk._json_sha256({"/".join(key): array_sha256(part) for key, part in hits.items()})


def read_cells(role, study, hits):
    """{cell: (base, sign) first hits} at the one cutoff of each cell."""
    found = {}
    for cell in cells(role, study):
        column = cuts_of(cr.COHORTS[study.profile][cell.cohort]).index(cell[3:])
        found[cell] = hits[cell[:3]][:, :, column]
    return found


def outline(role, opened, manifests):
    """FIXED fields of every ARM row in the order of cells, then of every CONTRAST row."""
    study, body = opened.study, opened.study.body
    transforms = {(row["panel"], row["view"], row["arm"]): row["transform_sha256"]
                  for row in opened.sealed.body["transforms"]}
    shared = {
        "schema": SCHEMA, "scope": l24.INTERFACE["scope"], "design": body["design"],
        "profile": study.profile, "stage": role, **opened.links, "seed": body["world"]["seed"],
        "world_id": body["world"]["world_id"], **l12.HORIZON, "detector": body["detector"],
        "windows": " ".join(map(str, body["windows"])), "crossing": body["crossing"],
        "alpha": body["alpha"], "panel_use": body["panels"],
        "independent_unit": body["independent_unit"], "interval_scope": INTERVALS,
        "risk_equivalence": risk.NOT_ESTABLISHED, "anytime_validity": risk.NOT_ESTABLISHED,
        "target": MEAN if role == ALT else risk.NO_TARGET,
        "kl_alt_null": b01.KL if role == ALT else None}

    def where(cell):
        """Cohort, view and endpoint of one row."""
        cohort, manifest = cr.COHORTS[study.profile][cell.cohort], manifests[cell.cohort]
        cut = cut_of(opened, cell)
        return {
            **shared, "rank_level": cut.rank_level, "n_cal": cut.n_base, "cohort": cell.cohort,
            "panel": cohort.panel, "null_law": cr.SKEWED if cohort.skewed else SYMMETRIC,
            "path_sharing": PATHS[cohort.skewed], "condition": cohort.stratum,
            "first_replicate": cohort.key.first, "n_base": cohort.key.n_base,
            **{name: manifest[name] for name in ("code_commit", "input_sha256", "prefix_sha256")},
            "view": cell.view, "codes_sha256": manifest["codes_sha256"][cell.view],
            "endpoint": cell.endpoint, "endpoint_use": USE[cell.endpoint],
            "calibrated_event": pc.ENDPOINTS[cell.endpoint],
            "reading": pr.READINGS[role, cell.endpoint]}

    def side(cell):
        """SIDE fields of one cell."""
        cohort, arm = cr.COHORTS[study.profile][cell.cohort], ic.ARMS[cell.arm]
        cut, access = cut_of(opened, cell), {**b06.POLICIES, **cr.SKEW_POLICIES}
        return {
            "arm": cell.arm, "access": ic.access(cell.arm),
            "input_center": arm.center or risk.NO_TARGET, "latent_center": arm.latent,
            "center_sha256": manifests[cell.cohort]["center_sha256"].get(arm.center),
            "encoder_passes": 1 if arm.center is None else 2,
            "transform_sha256": transforms[cohort.panel, cell.view, cell.arm],
            "policy": cell.policy, "cutoff_access": access[cell.policy],
            "boundary": cut.boundary, "binding_strata": " ".join(cut.binding)}

    rows = [{"record": r0.ARM, **where(cell), **side(cell)} for cell in cells(role, study)]
    for (left, right), metric in product(pairs(role, study), r0.METRICS[role]):
        reference = {f"reference_{name}": value for name, value in side(right).items()}
        rows.append({"record": r0.CONTRAST, "metric": metric, **where(left), **side(left),
                     "delta_favoring_arm": pr.FAVORING[metric], **reference})
    return rows


def build_table(role, opened, manifests, hits, risks=None):
    """Table of one role; risks is {cell: HOLD risk at the same cutoff}, its own for HOLD."""
    read = read_cells(role, opened.study, hits)
    arms = {cell: pr.arm_fields(role, cell.endpoint, part) for cell, part in read.items()}
    risks = risks or {cell: fields["hold_risk"] for cell, fields in arms.items()}
    values = {cell: b03.base_values(role, pr.read_signs(cell.endpoint, part))
              for cell, part in read.items()}
    measured = [{**fields, "hold_risk": risks[cell]} for cell, fields in arms.items()]
    for (left, right), metric in product(pairs(role, opened.study), r0.METRICS[role]):
        source = b03.ALARM_ANY if metric == r0.ALARM else metric
        measured.append({
            "hold_risk": risks[left], "reference_hold_risk": risks[right],
            **b03.contrast(source, values[left][source], values[right][source])})
    rows = zip(outline(role, opened, manifests), measured)
    return pd.DataFrame([{**fixed, **found} for fixed, found in rows], columns=list(COLUMNS))


def wald(up, down, n_base):
    """INTERVAL values that discordant counts of n_base pairs imply, None without a variance."""
    delta = (up - down) / n_base
    if up + down == 0 or abs(up - down) == n_base:
        return delta, None, None, None
    se = math.sqrt((up + down - n_base * delta ** 2) / (n_base - 1) / n_base)
    return delta, se, delta - Z95 * se, delta + Z95 * se


def check_counts(table, opened):
    """{cell: HOLD risk}, if every risk, interval and policy order follows from the counts."""
    order, rows, found = cells(HOLD, opened.study), table.to_dict("records"), {}
    for cell, row in zip(order, rows):
        sides = b03.SIDES if cell.endpoint == pc.BASE_ANY else b03.SIDES[:1]
        n_base, either, lost = (row[name] for name in ("n_base", "n_alarm_base", "n_invalid_base"))
        alarm, silent, failed = ([row[f"n_{part}_{side}"] for side in sides]
                                 for part in b03.PARTS[:3])
        unread = all(pd.isna(row[f"n_{part}_neg"]) for part in b03.PARTS[:3])
        possible = (
            list(map(sum, zip(alarm, silent, failed))) == [n_base] * len(sides)
            and max(alarm) <= either <= min(n_base, sum(alarm))
            and (sum(failed) - either) / len(sides) <= lost <= min(n_base - either, sum(failed))
            and (not unread if len(sides) == 2 else unread and lost == failed[0]))
        label = f"HOLD {' '.join(cell)}"
        status = risk.WITHHELD if sum(failed) else COMPLETE
        own = None if lost else either / n_base
        l12._match(f"{label} counts", (possible, row["status"]), (True, status))
        l12._match(f"{label} risk agreement", agree(row["hold_risk"], own), True)
        found[cell] = either, lost, row["hold_risk"]
    for _, group in groupby(order, key=lambda cell: cell[:4]):
        levels = sorted((cut_of(opened, cell).boundary, -found[cell][0]) for cell in group)
        nested = all(low[1] <= high[1] if low[0] < high[0] else low[1] == high[1]
                     for low, high in zip(levels, levels[1:]))
        l12._match("HOLD alarm counts fall with the cutoff", nested, True)
    for (left, right), row in zip(pairs(HOLD, opened.study), rows[len(order):]):
        (first, lost, own), (second, missing, other) = found[left], found[right]
        up, down, n_base = row["discordant_up"], row["discordant_down"], row["n_base"]
        if lost or missing:
            valid = (row["status"] == r0.PAIR_INVALID and row["n_pairs"] < n_base
                     and all(pd.isna(row[name]) for name in INTERVAL))
        else:
            valid = (row["status"] == COMPLETE and row["n_pairs"] == n_base
                     and up - down == first - second and 0 <= min(up, down)
                     and up <= first and down + first <= n_base
                     and all(map(agree, [row[name] for name in INTERVAL],
                                 wald(up, down, n_base))))
        carried = agree(row["hold_risk"], own) and agree(row["reference_hold_risk"], other)
        label = f"HOLD {' '.join(left)} minus {right.arm} {right.policy}"
        l12._match(f"{label} contrast", (valid, carried), (True, True))
    return {cell: own for cell, (_, _, own) in found.items()}


def check_fixed(table, role, opened, manifests):
    """Raise unless the whole grid and every FIXED column follow from the seal and manifests."""
    rows = pd.DataFrame(outline(role, opened, manifests), columns=list(FIXED))
    expected = round_trip(rows)
    l12._match(f"{role} columns", list(table), list(COLUMNS))
    l12._match(f"{role} rows", len(table), len(expected))
    for name in FIXED:
        l12._match(f"{role} {name} agreement", table[name].equals(expected[name]), True)


def read_receipt(path, digest, role, links, data):
    """Receipt of one role at its approved digest, if it names these links and table bytes."""
    receipt = json.loads(read_exact(f"{role} receipt", path, digest))
    if not isinstance(receipt, dict):
        raise ValueError(f"{role} receipt must be a JSON object")
    expected = {"schema": RECEIPT_SCHEMA, "stage": role, "status": COMPLETE,
                "profile": APPROVED.profile, **links, "csv_sha256": e0._sha256(data)}
    for name, value in expected.items():
        l12._match(f"{role} receipt {name}", receipt.get(name), value)
    return receipt


def read_hold(args, opened):
    """Held of the exact published HOLD table and receipt; no ALT file or row is touched."""
    data = read_exact("HOLD table", args.hold_table, args.hold_sha256)
    receipt = read_receipt(
        args.hold_receipt, args.hold_receipt_sha256, HOLD, opened.links, data)
    manifests = read_cohorts(args.cache_root, HOLD, opened.study)
    l12._match("HOLD receipt cohorts", receipt.get("cohorts"), identify(args.cache_root, manifests))
    table = read_table(data)
    check_fixed(table, HOLD, opened, manifests)
    return Held(check_counts(table, opened), table, receipt)


def link_hold(args, opened):
    """Opened whose outputs also name the verified HOLD table and receipt."""
    return opened._replace(links={**opened.links, "hold_csv_sha256": args.hold_sha256,
                                  "hold_receipt_sha256": args.hold_receipt_sha256})


def admit(args):
    """(Opened with the HOLD links, Held): the only way to a new ALT cohort or table."""
    opened = open_seal(args)
    held = read_hold(args, opened)
    return link_hold(args, opened), held


def criterion(metric, stratum, row):
    """State of one paired contrast under the rule of DECISION.md."""
    if metric == r0.ALARM:
        met, failed = row["hi95"] <= ALLOWANCE, row["lo95"] > ALLOWANCE
    elif metric == r0.USEFUL and stratum == PRIVATE_SCALE_X2:
        met, failed = row["lo95"] > 0.0, row["hi95"] <= 0.0
    else:
        return REPORTED
    return MET if met else NOT_MET if failed else INCONCLUSIVE


def observe(metric, delta):
    """Direction of the point estimate, whatever its interval resolves."""
    if pd.isna(delta):
        return "NOT_AVAILABLE"
    worse = delta < 0.0 if metric == r0.USEFUL else delta > 0.0
    return "ADVERSE" if worse else "NOT_ADVERSE"


def verdict(states):
    """Result of one arm: every criterion must be met, and one that is resolved against it fails."""
    judged = [state for state in states if state != REPORTED]
    if all(state == MET for state in judged):
        return ADVANCES
    return REJECTED if NOT_MET in judged else INCONCLUSIVE


def decide(held, table, links):
    """Rule of DECISION.md for every view and estimated-center arm, from both read tables."""
    rows, found = {}, []
    for frame in (held, table):
        own = frame[(frame["record"] == r0.CONTRAST) & (frame["null_law"] == SYMMETRIC)
                    & (frame["endpoint"] == pc.PLUS) & (frame["policy"] == b06.COMPOSITE)
                    & (frame["reference_arm"] == cr.RAW)]
        for row in own.to_dict("records"):
            rows[tuple(row[name] for name in ("view", "arm", "metric", "panel", "condition"))] = row
    for view, arm in product(b03.VIEWS, VARIANTS):
        part = []
        for metric, panel, stratum in product((*REQUIRED, r0.LOSS), cr.PANELS, b01.STRATA):
            row = rows[view, arm, metric, panel, stratum]
            state = criterion(metric, stratum, row)
            part.append({
                **{name: row[name] for name in CARRIED}, "state": state,
                "requirement": risk.NO_TARGET if state == REPORTED else REQUIRED[metric],
                "allowance": ALLOWANCE if metric == r0.ALARM else None,
                "observed": observe(metric, row["delta"])})
        overall = verdict([row["state"] for row in part])
        found += [{"schema": DECISION_SCHEMA, **links, **row, "verdict": overall} for row in part]
    return pd.DataFrame(found, columns=list(DECISION_COLUMNS))


def provenance(args):
    """Source digests, declared checkout and library versions of one output."""
    files = Path(__file__), Path(pr.__file__)
    return {"sources": {file.name: e0._sha256(file.read_bytes()) for file in files},
            "declared_code_commit": args.code_commit,
            "versions": {"torch": str(torch.__version__), "numpy": np.__version__}}


def save_hits(hits, path):
    """Write the private first hits of one role once, readable by their owner alone."""
    path.touch(mode=0o600, exist_ok=False)
    with open(path, "wb") as file:
        np.savez(file, **{"/".join(key): part for key, part in hits.items()})
    path.chmod(0o400)


def publish(args, role, opened, manifests, hits, tables):
    """Write the private hits, then {file name: table} and, last, their receipt."""
    save_hits(hits, args.private_dir / f"{role}_HITS.npz")
    files = {name: {"rows": len(table), "sha256": e0.publish(table, args.output_dir / name)}
             for name, table in tables.items()}
    output = args.output_dir / f"{role}_RECEIPT.json"
    b03.write_seal(b03._plain({
        "schema": RECEIPT_SCHEMA, "stage": role, "status": COMPLETE,
        "profile": opened.study.profile, **opened.links,
        "csv_sha256": files[f"{role}.csv"]["sha256"], "files": files,
        "panels": opened.study.body["panels"], "cohorts": identify(args.cache_root, manifests),
        "first_hits_sha256": hits_sha256(hits), **provenance(args)}), output)
    for name, part in files.items():
        print(f"{name} rows={part['rows']} sha256={part['sha256']}")
    print(f"{output.name} sha256={e0._sha256(output.read_bytes())}")


def hold(args):
    """Publish the HOLD table, while no ALT cohort exists."""
    opened = open_seal(args)
    early = [name for name in names(ALT, opened.study) if (args.cache_root / name).exists()]
    l12._match("list of ALT cohorts before the HOLD table", early, [])
    manifests, hits = audit(args.cache_root, HOLD, opened)
    table = build_table(HOLD, opened, manifests, hits)
    check_counts(round_trip(table), opened)
    publish(args, HOLD, opened, manifests, hits, {f"{HOLD}.csv": table})


def cache_alt(args):
    """Encode one ALT cohort after the HOLD gate; no view is loaded before it."""
    opened, _ = admit(args)
    views = l24.load_views(args.source_csv, args.checkpoint_dir, device=args.device)
    pt.check_views(views, opened.study.body["encoders"])
    manifest = cr.write_cohort(
        views, args.cohort, args.cache_root, opened.study, code_commit=args.code_commit)
    print(f"{args.cohort} shape={manifest['shape']} input_sha256={manifest['input_sha256']}")


def measure_alt(opened, held, manifests, hits):
    """{file name: table} of ALT, beside the HOLD risk of every cell at the same cutoff."""
    study, risks = opened.study, {}
    for cell in cells(ALT, study):
        cohort = cr.COHORTS[study.profile][cell.cohort]
        name = cr.directory(cohort.panel, HOLD, cr.TAGS[cohort.stratum])
        risks[cell] = held.risks[cell._replace(cohort=name)]
    table = build_table(ALT, opened, manifests, hits, risks)
    return {f"{ALT}.csv": table,
            DECISION_CSV: decide(held.table, round_trip(table), opened.links)}


def alt(args):
    """Publish the ALT table and the decision after the HOLD gate."""
    opened, held = admit(args)
    manifests, hits = audit(args.cache_root, ALT, opened)
    publish(args, ALT, opened, manifests, hits, measure_alt(opened, held, manifests, hits))


def direct_values(role, endpoint, hits, clock):
    """{metric: value of every base} of (base, sign) first hits, by a loop over the signs."""
    onset, last, cap = (clock[name] for name in ("onset_tick", "useful_last_tick", "loss_cap"))
    found = []
    for signs in hits.tolist():
        read = signs if endpoint == pc.BASE_ANY else signs[:1]
        if role == HOLD:
            alarm = any(hit > 0 for hit in read)
            found.append([math.nan if 0 in read and not alarm else float(alarm)])
            continue
        parts = [[math.nan] * 3 if hit == 0 else [
            hit - onset + 1.0 if onset <= hit <= last else float(cap),
            float(onset <= hit <= last), float(0 < hit < onset)] for hit in read]
        found.append([sum(part) / len(read) for part in zip(*parts)])
    return dict(zip(r0.METRICS[role], zip(*found)))


def check_direct(role, study, hits, table):
    """Raise unless every rate and paired interval follows from the direct readings."""
    rows = iter(table.to_dict("records"))
    values = {cell: direct_values(role, cell.endpoint, part, study.body["clock"])
              for cell, part in read_cells(role, study, hits).items()}
    for cell, found in values.items():
        row = next(rows)
        for metric, part in found.items():
            mean = math.fsum(part) / len(part)
            l12._match(f"direct {' '.join(cell)} {metric} agreement",
                       agree(row[RATES[metric]], mean), True)
    for (left, right), metric in product(pairs(role, study), r0.METRICS[role]):
        row, expected = next(rows), [None] * len(INTERVAL)
        gaps = [one - two for one, two in zip(values[left][metric], values[right][metric])]
        n_base, n_pairs = len(gaps), sum(not math.isnan(gap) for gap in gaps)
        if n_pairs == n_base:
            delta = math.fsum(gaps) / n_base
            spread = math.fsum((gap - delta) ** 2 for gap in gaps)
            se = math.sqrt(spread / (n_base - 1) / n_base)
            expected = [delta, se, delta - Z95 * se, delta + Z95 * se]
            if se == 0.0:
                expected[1:] = [None] * 3
        agrees = all(map(agree, [row[name] for name in INTERVAL], expected))
        l12._match(f"direct {' '.join(left)} minus {right.arm} {right.policy} {metric}",
                   (row["n_pairs"], agrees), (n_pairs, True))


def same_column(name, found, expected):
    """Whether two columns hold the same values, whichever number type a CSV gave them.

    Whole numbers are read as int from 2 and as float from 2.0. A count must then be equal, and a
    reading equal up to its rounding. Missing values must coincide. Anything else is strict.
    """
    kinds = {part.dtype.kind for part in (found, expected)}
    if "f" not in kinds or not kinds <= set("iuf"):
        return bool(found.equals(expected))
    rtol, atol = (0.0, 0.0) if name.startswith(COUNTS) else (RTOL, ATOL)
    return bool(np.allclose(found, expected, rtol=rtol, atol=atol, equal_nan=True))


def same_table(name, found, expected):
    """Raise unless a published table has every column and row of the rebuilt one."""
    expected = round_trip(expected)
    l12._match(f"{name} grid", (list(found), len(found)), (list(expected), len(expected)))
    for column in found:
        agrees = same_column(column, found[column], expected[column])
        l12._match(f"replayed {name} {column} agreement", agrees, True)


def replay(args):
    """Score CAL and one published role again and write the JSON record of the agreement."""
    role = HOLD if args.stage == "replay-hold" else ALT
    opened = open_seal(args, rescore=True)
    held = read_hold(args, opened)
    receipt, digest = held.receipt, args.hold_receipt_sha256
    published = {f"{HOLD}.csv": held.table}
    if role == ALT:
        opened, digest = link_hold(args, opened), args.alt_receipt_sha256
        data = read_exact("ALT table", args.alt_table, args.alt_sha256)
        receipt = read_receipt(args.alt_receipt, digest, ALT, opened.links, data)
        decision = read_exact("ALT decision", args.alt_table.parent / DECISION_CSV,
                              receipt["files"][DECISION_CSV]["sha256"])
        published = {f"{ALT}.csv": read_table(data), DECISION_CSV: read_table(decision)}
    manifests, hits = audit(args.cache_root, role, opened, direct_alarms)
    measured = {"cohorts": identify(args.cache_root, manifests),
                "first_hits_sha256": hits_sha256(hits)}
    for name, value in measured.items():
        l12._match(f"{role} receipt {name}", receipt.get(name), value)
    if role == ALT:
        rebuilt = measure_alt(opened, held, manifests, hits)
    else:
        rebuilt = {f"{HOLD}.csv": build_table(HOLD, opened, manifests, hits)}
    for name, table in published.items():
        same_table(name, table, rebuilt[name])
    check_direct(role, opened.study, hits, published[f"{role}.csv"])
    b03.write_seal(b03._plain({
        "schema": REPLAY_SCHEMA, "stage": role, "status": "REPLAYED",
        "profile": opened.study.profile, **opened.links, "csv_sha256": receipt["csv_sha256"],
        "receipt_sha256": digest, "first_hits_sha256": measured["first_hits_sha256"],
        "rows": {name: len(table) for name, table in published.items()},
        **provenance(args)}), args.output)
    print(f"{args.output.name} sha256={e0._sha256(args.output.read_bytes())}")


STAGES = {"hold": hold, "cache-alt": cache_alt, "alt": alt, "replay-hold": replay,
          "replay-alt": replay}
HELP = {
    "lineage-root": "B03 cache root, of which only norm/READY.json is read",
    "cache-root": "local directory of the F28-L02 cohorts", "lock": "published LOCK.json",
    "seal": "published CAL SEAL.json", "decision": "published DECISION.md",
    "hold-table": "published HOLD.csv", "hold-receipt": "published HOLD_RECEIPT.json",
    "alt-table": "published ALT.csv, beside ALT_DECISION.csv",
    "alt-receipt": "published ALT_RECEIPT.json",
    "output-dir": "existing directory of the aggregate files",
    "private-dir": "existing local directory of the first hits, outside --output-dir",
    "output": "new JSON record of the replay", "source-csv": "L05 table",
    "checkpoint-dir": "private L13 directory"}


def _parser():
    """Command line of all stages."""
    parser = argparse.ArgumentParser(description="F28-L02 outcomes of both center panels")
    stages = parser.add_subparsers(dest="stage", required=True)
    for stage in STAGES:
        options = stages.add_parser(stage)
        paths = ["lineage-root", "cache-root", "lock", "seal", "decision"]
        digests = ["seal-sha256", "decision-sha256"]
        for role in ("hold", "alt"):
            if stage == "replay-alt" or (role == "hold" and stage != "hold"):
                paths += [f"{role}-table", f"{role}-receipt"]
                digests += [f"{role}-sha256", f"{role}-receipt-sha256"]
        if stage in ("hold", "alt"):
            paths += ["output-dir", "private-dir"]
        elif stage != "cache-alt":
            paths += ["output"]
        else:
            paths += ["source-csv", "checkpoint-dir"]
            declared = cr.COHORTS[cr.PRIMARY].items()
            options.add_argument("--cohort", required=True, choices=[
                name for name, cohort in declared if cohort.role == ALT])
            options.add_argument("--device", required=True, help="cuda:0")
        for name in paths:
            options.add_argument(f"--{name}", type=Path, required=True, help=HELP[name])
        for name in digests:
            options.add_argument(f"--{name}", type=pc._digest, required=True,
                                 help="approved SHA-256")
        options.add_argument("--code-commit", type=b01._commit, required=True,
                             help="full SHA-1 of the checkout that runs this module")
    return parser


def outputs(args):
    """New files, or the new cohort directory, of one stage."""
    if args.stage == "cache-alt":
        return [args.cache_root / args.cohort]
    if args.stage.startswith("replay"):
        return [args.output]
    role = args.stage.upper()
    files = [f"{role}.csv", f"{role}_RECEIPT.json", *([DECISION_CSV] if role == ALT else [])]
    return [*(args.output_dir / name for name in files), args.private_dir / f"{role}_HITS.npz"]


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = _parser()
    args, started = parser.parse_args(argv), time.perf_counter()
    if args.cache_root.resolve() == args.lineage_root.resolve():
        parser.error("--cache-root must differ from the B03 root")
    if args.stage in ("hold", "alt"):
        private = args.private_dir.resolve()
        if args.output_dir.resolve() in (private, *private.parents):
            parser.error("--private-dir must lie outside --output-dir")
    for path in outputs(args):
        e0._check_new(path)
    STAGES[args.stage](args)
    print(f"{args.stage} numpy={np.__version__} seconds={time.perf_counter() - started:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
