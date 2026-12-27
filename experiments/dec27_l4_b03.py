"""B03 pilot: frozen representation by accumulator, on one calibration and first-hit layer.

CLI: python -m experiments.dec27_l4_b03 STAGE --cache-root DIR --output PATH [...]
    smoke  DEV check of finite, causal scores: a CSV without outcomes
    seal   NORM transforms and CAL cutoffs: a JSON file
    hold   --seal JSON: the HOLD table
    alt    --seal JSON --hold-table CSV --base-output CSV: the ALT table and its first hits
Exit status is 0 for a complete stage. Any mismatch raises and publishes nothing. Nothing is
trained, selected, resealed or overwritten, and no stage uses a GPU.

Inputs: the READY B01 directories named in COHORTS, under --cache-root. Manifests, lineage and
pairing are checked before an array is opened, and its digests before it is scored. The code
commit of a cache is recorded, not compared, as HOLD and ALT may come from a later checkout.

Detectors: MEAN_BANK is the historical two-window bank at 16, 32 and 64 ticks. RAW_LR_JS and
DIAGONAL_LR_JS are the B03-K Page scores at 16, 32, 64 and 128 ticks, Gaussian working scores on
neural codes. All read the same B02 DIAGONAL codes, fitted on NORM only. None receives a label,
target, stratum or onset, and none resets at the onset.

Cutoffs: the maximum over windows, ticks and then both signs is one value per CAL base. The strict
rank recipe gives one cutoff per stratum, and the composite is the larger one. Only the composite
is evaluated. rank_level is the nominal bound on the probability that either sign of a base
alarms within 375 ticks, for bases exchangeable with CAL.

Tables: ARM rows hold one view, detector, condition and alpha. CONTRAST rows are JEPA minus
RECONSTRUCTION on shared bases, so a negative LOSS delta favors JEPA. The signs are paired layout
axes, so every mean, SEM and interval uses one value per base. hold_risk_sign_mean averages the
signs, and hold_risk_base_any counts a base if either sign alarms. A path that fails before an
alarm is invalid, and a reading that needs it is empty. mean_delay averages the useful hits
within a base, then the n_delay_base bases that have one. Rows share bases and are dependent.

Reading: one world, conditional on the fits and CAL. Equal alpha does not make two risks equal,
and no cutoff is anytime valid. --base-output has one row per ALT path and cutoff and stays local.
"""
import argparse
import io
import json
import os
import tempfile
import time
from dataclasses import asdict
from functools import partial
from itertools import product
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03_scores as kernels
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.jepa_cond import audit_metrics
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, HOLD, LINEAR_SHARED, MEAN, NORM, ONSET, PRIVATE_SCALE_X2, TICKS)
from experiments.masked_night_monitor import INVALID, MEAN_BANK, NO_ALARM, STRATA, Threshold
from experiments.masked_night_reconstruction import JEPA, RECONSTRUCTION, array_sha256
from experiments.masked_night_train import COMPLETE

SEAL_SCHEMA, DESIGN = "B03_SEAL_V1", "REPRESENTATION_BY_ACCUMULATOR"
COHORTS = {
    "norm": b01.Cohort(NORM, CLEAN, b01.NO_TARGET),
    "dev-null": b01.Cohort(b01.DEV, CLEAN, b01.NO_TARGET),
    "dev-mean": b01.Cohort(b01.DEV, CLEAN, MEAN),
    "cal-clean": b01.Cohort(CAL, CLEAN, b01.NO_TARGET),
    "cal-x2": b01.Cohort(CAL, PRIVATE_SCALE_X2, b01.NO_TARGET),
    "hold-clean": b01.Cohort(HOLD, CLEAN, b01.NO_TARGET),
    "hold-x2": b01.Cohort(HOLD, PRIVATE_SCALE_X2, b01.NO_TARGET),
    "alt-mean-clean": b01.Cohort(ALT, CLEAN, MEAN),
    "alt-mean-x2": b01.Cohort(ALT, PRIVATE_SCALE_X2, MEAN)}
# Directories of each role in the order of STRATA.
PAIRS = {CAL: ("cal-clean", "cal-x2"), HOLD: ("hold-clean", "hold-x2"),
         ALT: ("alt-mean-clean", "alt-mean-x2")}
VIEWS, CONTRASTED = tuple(arm for _, arm, _ in risk.VIEWS), (JEPA, RECONSTRUCTION)
DETECTORS = (MEAN_BANK, kernels.IDENTITY, kernels.DIAGONAL)
WINDOWS = {MEAN_BANK: monitor.WIDTHS, **dict.fromkeys(DETECTORS[1:], kernels.WINDOWS)}
ALPHAS, CHUNK = (0.05, 0.025), 32
KEYS = tuple(product(VIEWS, DETECTORS, STRATA, ALPHAS))
ALARM_ANY, SIGN_AXIS, SIDES = "ALARM_BASE_ANY", "PAIRED_LAYOUT_AXIS", ("pos", "neg")
COHORT = ("role", "stratum", "target", "kl_alt_null", "target_sha256", "base_range",
          "code_commit", "input_sha256", "prefix_sha256")
RISK = ("hold_risk_sign_mean", "hold_risk_base_any")
SIDE = ("view", "state_sha256", "transform_sha256", "n_active", "codes_sha256", "boundary",
        "stratum_boundary", "binding_strata", *RISK)
PARTS = ("alarm", "no_alarm", "invalid", "prealarm", "useful", "late")
COLUMNS = (
    "schema", "scope", "design", "stage", "seal_sha256", "hold_csv_sha256", "base_csv_sha256",
    "ia_commit", "score_source_sha256", *b02.SOURCE, *l12.HORIZON, "sign_axis",
    "risk_equivalence", "anytime_validity", "record", "metric", "status", "detector", "windows",
    "alpha", "rank_level", "n_cal", "role", "condition", "target", "kl_alt_null",
    "first_replicate", "n_base", "code_commit", "input_sha256", "prefix_sha256", *SIDE,
    *(f"reference_{name}" for name in SIDE),
    *(f"n_{part}_{side}" for part, side in product(PARTS, SIDES)), "n_alarm_any",
    "n_invalid_any", "useful_recall", "prealarm_rate", "mean_loss", "n_delay_base", "mean_delay",
    "n_pairs", "delta", "se", "lo95", "hi95", "discordant_up", "discordant_down", "interval")


class Sealed(NamedTuple):
    """Verified seal: its digest, its content and {(view, detector, alpha): Threshold}."""
    sha256: str
    body: dict
    cuts: dict


def _plain(value):
    """The value as strict JSON gives it back."""
    return json.loads(json.dumps(value, allow_nan=False))


def design():
    """Every fixed choice behind the cutoffs and hits, with the digests of their source files."""
    modules = kernels, monitor, audit_metrics, b02, r0
    files = [Path(__file__), *(Path(module.__file__) for module in modules)]
    return _plain({
        "schema": SEAL_SCHEMA, "cache_schema": b01.SCHEMA, "design": DESIGN,
        "ia_commit": kernels.IA_COMMIT, "radial_cap": kernels.RADIAL_CAP,
        "metrics": dict(kernels.METRICS), "windows": WINDOWS, "views": VIEWS,
        "sources": {file.name: e0._sha256(file.read_bytes()) for file in files},
        "geometry": b02.DIAGONAL, "alphas": ALPHAS, "clock": dict(l12.HORIZON), "strata": STRATA,
        "signs": b01.SIGNS, "cal_unit": "BASE_MAXIMUM_OVER_WINDOWS_TICKS_AND_SIGNS",
        "roles": {name: [*asdict(cohort).values(), *cohort.key]
                  for name, cohort in COHORTS.items()},
        "risk_equivalence": risk.NOT_ESTABLISHED, "anytime_validity": risk.NOT_ESTABLISHED})


def read_manifest(root, name):
    """Manifest of one directory of COHORTS, if it holds exactly that declared B01 cohort."""
    cohort = COHORTS[name]
    manifest = json.loads((Path(root) / name / b01.READY_FILE).read_text())
    if not isinstance(manifest, dict):
        raise ValueError(f"{name} manifest must be a JSON object")
    key, changed = cohort.key, cohort.target != b01.NO_TARGET
    world = {"seed": e0.SEED, "world_id": b01.UNIT.world_id}
    expected = {
        "schema": b01.SCHEMA, "status": b01.READY, "interface": dict(l24.INTERFACE),
        **asdict(cohort), "kl_alt_null": b01.KL if changed else None,
        "generator": {**world, **key._asdict()},
        "base_range": [key.first, key.first + key.n_base], "signs": list(b01.SIGNS),
        "negative": "REFLECTED_OBSERVED_PATH_AFTER_STRATUM",
        "private_scale": 1.0 if cohort.stratum == CLEAN else r0.PRIVATE_SCALE,
        "clock": dict(l12.HORIZON), "axes": ["base", "sign", "tick", "dim"],
        "dtype": np.dtype(np.float64).str, "encode_rows": b01.ENCODE_ROWS,
        "shape": [key.n_base, len(b01.SIGNS), TICKS, b01.WIDTH]}
    for field, value in expected.items():
        l12._match(f"{name} {field}", manifest.get(field), value)
    b01._commit(manifest.get("code_commit"))
    digests = ("input_sha256", "prefix_sha256", "target_sha256")
    found = [bool(manifest.get(field)) for field in digests]
    l12._match(f"{name} input, prefix and target digests", found, [True, True, changed])
    source, views = manifest.get("source") or {}, manifest.get("views") or {}
    world.update(init_id=b01.UNIT.init_id, cell=LINEAR_SHARED)
    l12._match(f"{name} source world", {field: source.get(field) for field in world}, world)
    missing = [field for field in b01.SOURCE if source.get(field) in (None, "")]
    l12._match(f"{name} missing source lineage", missing, [])
    l12._match(f"{name} view order", list(views), list(VIEWS))
    for readout, arm, width in risk.VIEWS:
        found = tuple(views[arm].get(field) for field in ("array", "readout", "width"))
        l12._match(f"{name} {arm} view", found, (f"{arm}.npy", readout, width))
        missing = [field for field in l24.DIGESTS[readout] if not views[arm].get(field)]
        l12._match(f"{name} {arm} missing digests", missing, [])
    return manifest


def lineage(manifest):
    """Source and view identities, which every cohort of one study shares."""
    return {"source": manifest["source"], "views": b02._identities(b02.Cache(manifest, {}))}


def read_cohort(root, name, expected):
    """Manifest of one directory whose lineage is the expected one; no array is opened."""
    manifest = read_manifest(root, name)
    for part, value in lineage(manifest).items():
        l12._match(f"{name} {part}", value, expected[part])
    return manifest


def open_arrays(root, name, manifest):
    """Checked Cache of read-only code arrays that match both digests of their manifest."""
    arrays = b01.load_arrays(Path(root) / name)
    for arm, codes in arrays.items():
        parts = {"codes_sha256": codes, "prefix_codes_sha256": codes[:, :, :ONSET]}
        for field, part in parts.items():
            digest = array_sha256(np.ascontiguousarray(part))
            l12._match(f"{name} {arm} {field}", digest, manifest["views"][arm].get(field))
    return b02.Cache(manifest, arrays)


def load_pair(root, role, expected):
    """{stratum: Cache} of one role, on the same ordered bases, signs and prefix."""
    manifests = {name: read_cohort(root, name, expected) for name in PAIRS[role]}
    clean, scaled = manifests.values()
    for field in ("base_range", "signs", "target_sha256", "prefix_sha256"):
        l12._match(f"{role} pair {field}", scaled[field], clean[field])
    for arm in VIEWS:
        found = [side["views"][arm].get("prefix_codes_sha256") for side in (scaled, clean)]
        l12._match(f"{role} pair {arm} prefix_codes_sha256", *found)
    return {stratum: open_arrays(root, name, manifest)
            for stratum, (name, manifest) in zip(STRATA, manifests.items())}


def cohort_identity(manifest):
    """What a seal records of one cohort."""
    codes = {arm: view["codes_sha256"] for arm, view in manifest["views"].items()}
    return {**{name: manifest[name] for name in COHORT}, "codes_sha256": codes}


def load_norm(root):
    """({view: DIAGONAL Fit}, sealed fields) from the NORM cohort alone."""
    cache = open_arrays(root, "norm", read_manifest(root, "norm"))
    fits = b02.fit_views(cache)
    transforms = {view: {
        "geometry": b02.DIAGONAL, "transform_sha256": b02.transform_sha256(fit, b02.DIAGONAL),
        "n_active": int(fit.reference.active.sum()), "n_rows": fit.n_rows,
        "norm_rows_sha256": fit.rows_sha256} for view, fit in fits.items()}
    return fits, _plain({"lineage": lineage(cache.manifest),
                         "norm": cohort_identity(cache.manifest), "transforms": transforms})


def map_paths(fit, codes):
    """(paths, tick, active) DIAGONAL codes of (base, sign, tick, dim) rows, in row order."""
    mapped = b02.diagonal(fit, codes)
    return np.ascontiguousarray(mapped.reshape(-1, *mapped.shape[2:]))


def score(detector, fit, paths):
    """(paths, ticks) joint window scores of mapped codes, NaN from the first failed tick on."""
    if detector == MEAN_BANK:
        return monitor.score_paths(b02.unit_reference(fit), paths)[0][MEAN_BANK]
    failed = np.logical_or.accumulate(~np.isfinite(paths).all(axis=2), axis=1)
    # The kernel takes finite codes only. It is causal, so later zeros move no earlier score.
    scores = kernels.score_arm(detector, np.where(failed[..., None], 0.0, paths)).path
    scores[failed] = np.nan
    return scores


def scan(fit, codes, read):
    """{detector: (base, sign, ...)} values that read(detector, scores) keeps of every path."""
    parts = {detector: [] for detector in DETECTORS}
    for start in range(0, len(codes), CHUNK):
        paths = map_paths(fit, codes[start:start + CHUNK])
        for detector, kept in parts.items():
            values = read(detector, score(detector, fit, paths))
            kept.append(values.reshape(-1, len(b01.SIGNS), *values.shape[1:]))
    return {detector: np.concatenate(kept) for detector, kept in parts.items()}


def _maxima(_, scores):
    return scores.max(axis=1)


def _hits(cuts, view, detector, scores):
    """(paths, alpha) first hits at the composite cutoffs of one view."""
    return np.stack([monitor.first_alarms(scores, cuts[view, detector, alpha])
                     for alpha in ALPHAS], axis=1)


def cutoffs(maxima, bases):
    """{alpha: Threshold} from {stratum: (base, sign) CAL path maxima}, one maximum per base."""
    reduced = {stratum: values.max(axis=1) for stratum, values in maxima.items()}
    return {alpha: monitor.calibrate(reduced, bases, role=CAL, alpha=alpha) for alpha in ALPHAS}


def make_seal(root):
    """Content and digest of a seal, from NORM and both CAL conditions only."""
    fits, fields = load_norm(root)
    pair, cuts = load_pair(root, CAL, fields["lineage"]), []
    bases = np.arange(*pair[CLEAN].manifest["base_range"])
    for view, fit in fits.items():
        found = {stratum: scan(fit, cache.arrays[view], _maxima)
                 for stratum, cache in pair.items()}
        for detector in DETECTORS:
            maxima = {stratum: values[detector] for stratum, values in found.items()}
            for cut in cutoffs(maxima, bases).values():
                cuts.append({"view": view, "detector": detector, "cut": asdict(cut)})
    cal = {stratum: cohort_identity(cache.manifest) for stratum, cache in pair.items()}
    body = _plain({"design": design(), **fields, "cal": cal, "cuts": cuts})
    return {**body, "seal_sha256": risk._json_sha256(body)}


def write_seal(seal, output):
    """Write the seal to disk once, exclusively."""
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".b03-") as staging:
        staged = Path(staging) / output.name
        with open(staged, "x", encoding="utf-8") as file:
            file.write(json.dumps(seal, indent=2, allow_nan=False) + "\n")
            file.flush()
            os.fsync(file.fileno())
        os.link(staged, output)


def read_seal(path):
    """Sealed, if the content matches its digest and every choice is the one of this code."""
    body = json.loads(Path(path).read_text())
    if not isinstance(body, dict):
        raise ValueError("seal must be a JSON object")
    digest, expected, found = body.pop("seal_sha256", None), design(), body.get("design") or {}
    l12._match("seal sha256", risk._json_sha256(body), digest)
    for name in dict.fromkeys((*expected, *found)):
        l12._match(f"seal {name}", found.get(name), expected.get(name))
    cuts = {}
    for row in body["cuts"]:
        cut = Threshold(**{**row["cut"], "binding": tuple(row["cut"]["binding"])})
        cuts[row["view"], row["detector"], cut.alpha] = cut
    l12._match("seal cutoffs", list(cuts), list(product(VIEWS, DETECTORS, ALPHAS)))
    return Sealed(digest, body, cuts)


def refit(root, sealed):
    """{view: Fit} from NORM, if cohort, lineage and transforms are the sealed ones."""
    fits, fields = load_norm(root)
    for name, value in fields.items():
        l12._match(f"sealed {name}", sealed.body.get(name), value)
    return fits


def audit(root, role, sealed, fits):
    """({stratum: manifest}, {key of KEYS: (base, sign) first hits}) at the sealed composites."""
    pair, hits = load_pair(root, role, sealed.body["lineage"]), {}
    for view, (stratum, cache) in product(VIEWS, pair.items()):
        read = partial(_hits, sealed.cuts, view)
        for detector, found in scan(fits[view], cache.arrays[view], read).items():
            for column, alpha in enumerate(ALPHAS):
                hits[view, detector, stratum, alpha] = found[:, :, column]
    return {stratum: cache.manifest for stratum, cache in pair.items()}, hits


def base_values(role, hits):
    """{metric: (base,) values} with the signs averaged, NaN where a failed path is needed."""
    paths = r0._base_values(role, hits.reshape(-1))
    values = {metric: found.reshape(hits.shape).mean(axis=1) for metric, found in paths.items()}
    if role == HOLD:
        alarm, invalid = (hits > 0).any(axis=1), (hits == INVALID).any(axis=1)
        values[ALARM_ANY] = np.where(invalid & ~alarm, np.nan, alarm)
    return values


def arm_fields(role, hits):
    """Counts by sign and base-level readings of (base, sign) first hits."""
    values, invalid = base_values(role, hits), hits == INVALID
    parts = {"alarm": hits > 0, "no_alarm": hits == NO_ALARM, "invalid": invalid}
    readings = {"status": risk.WITHHELD if invalid.any() else COMPLETE}
    if role == HOLD:
        readings.update(
            n_alarm_any=int(parts["alarm"].any(axis=1).sum()),
            n_invalid_any=int(np.isnan(values[ALARM_ANY]).sum()),
            hold_risk_sign_mean=values[r0.ALARM].mean(),
            hold_risk_base_any=values[ALARM_ANY].mean())
    else:
        outcome = {name: found.reshape(hits.shape)
                   for name, found in monitor.alarm_outcomes(hits.reshape(-1)).items()}
        parts.update({name: outcome[name] for name in PARTS[3:]})
        useful = outcome["useful"].sum(axis=1)
        timed = useful > 0
        readings.update(
            useful_recall=values[r0.USEFUL].mean(), prealarm_rate=values[r0.PREALARM].mean(),
            mean_loss=values[r0.LOSS].mean(), n_delay_base=int(timed.sum()))
        if timed.any() and not invalid.any():
            delay = np.nansum(outcome["delay"], axis=1)[timed] / useful[timed]
            readings["mean_delay"] = delay.mean()
    counts = {f"n_{name}_{side}": int(part[:, column].sum())
              for name, part in parts.items() for column, side in enumerate(SIDES)}
    return {**counts, **readings}


def contrast(metric, left, right):
    """Paired JEPA minus RECONSTRUCTION fields, one difference per independent base."""
    valid = np.isfinite(left) & np.isfinite(right)
    if not valid.all():
        return {"status": r0.PAIR_INVALID, "n_pairs": int(valid.sum())}
    return {"status": COMPLETE,
            **audit_metrics.paired_contrast(left, right, binary=metric == ALARM_ANY)}


def build_table(role, sealed, manifests, hits, *, risks=None, **shared):
    """ARM and CONTRAST rows of one evaluated role; risks is {key: RISK fields}, own for HOLD."""
    arms, body = {key: arm_fields(role, hits[key]) for key in KEYS}, sealed.body
    risks = risks or {key: {name: arms[key][name] for name in RISK} for key in KEYS}

    def where(detector, stratum, alpha):
        """Detector, cutoff level and cohort of one row."""
        manifest, cut = manifests[stratum], sealed.cuts[JEPA, detector, alpha]
        first, stop = manifest["base_range"]
        names = "role", "target", "kl_alt_null", "code_commit", "input_sha256", "prefix_sha256"
        return {"detector": detector, "windows": " ".join(map(str, WINDOWS[detector])),
                "alpha": alpha, "rank_level": cut.rank_level, "n_cal": cut.n_base,
                "condition": stratum, "first_replicate": first, "n_base": stop - first,
                **{name: manifest[name] for name in names}}

    def side(key):
        """SIDE fields of one view at its composite cutoff."""
        view, detector, stratum, alpha = key
        cut, transform = sealed.cuts[view, detector, alpha], body["transforms"][view]
        return {"view": view, "state_sha256": body["lineage"]["views"][view]["state_sha256"],
                "transform_sha256": transform["transform_sha256"],
                "n_active": transform["n_active"],
                "codes_sha256": manifests[stratum]["views"][view]["codes_sha256"],
                "boundary": cut.boundary, "stratum_boundary": cut.stratum_boundaries[stratum],
                "binding_strata": " ".join(cut.binding), **risks[key]}

    rows = [{"record": r0.ARM, **where(*key[1:]), **side(key), **arms[key]} for key in KEYS]
    for place in product(DETECTORS, STRATA, ALPHAS):
        left, right = ((view, *place) for view in CONTRASTED)
        reference = {f"reference_{name}": value for name, value in side(right).items()}
        row = {"record": r0.CONTRAST, **where(*place), **side(left), **reference}
        pair = [base_values(role, hits[key]) for key in (left, right)]
        rows.extend({**row, "metric": metric, **contrast(metric, values, pair[1][metric])}
                    for metric, values in pair[0].items())
    shared = {
        **shared, "schema": b01.SCHEMA, "scope": l24.INTERFACE["scope"], "design": DESIGN,
        "stage": role, "seal_sha256": sealed.sha256, "ia_commit": kernels.IA_COMMIT,
        "score_source_sha256": risk._json_sha256(body["design"]["sources"]),
        **{name: body["lineage"]["source"][name] for name in b02.SOURCE}, **l12.HORIZON,
        "sign_axis": SIGN_AXIS, "risk_equivalence": risk.NOT_ESTABLISHED,
        "anytime_validity": risk.NOT_ESTABLISHED}
    return pd.DataFrame([{**shared, **row} for row in rows], columns=list(COLUMNS))


def base_table(sealed, manifests, hits):
    """First hit, status and capped loss of every ALT path at every composite cutoff."""
    parts = []
    for key in KEYS:
        (view, detector, stratum, alpha), found = key, hits[key].reshape(-1)
        manifest = manifests[stratum]
        bases = np.arange(*manifest["base_range"])
        status = np.where(found > 0, risk.ALARM, np.where(
            found == INVALID, risk.PATH_INVALID, risk.NO_ALARM))
        parts.append(pd.DataFrame({
            "seal_sha256": sealed.sha256, "role": manifest["role"], "target": manifest["target"],
            "condition": stratum, "view": view, "detector": detector, "alpha": alpha,
            "base_id": np.repeat(bases, len(b01.SIGNS)), "sign": np.tile(b01.SIGNS, len(bases)),
            "first_hit": pd.Series(found, dtype="Int64").where(found > 0), "status": status,
            "loss": monitor.alarm_outcomes(found)["loss"]}))
    return pd.concat(parts, ignore_index=True)


def read_hold(path, sealed):
    """({key: RISK fields}, file digest) of the complete HOLD table of this seal."""
    data = Path(path).read_bytes()
    table = pd.read_csv(io.BytesIO(data), float_precision="round_trip")
    l12._match("HOLD table columns", list(table), list(COLUMNS))
    found = set(zip(table["stage"], table["seal_sha256"]))
    l12._match("HOLD table seal", found, {(HOLD, sealed.sha256)})
    arms = table[table["record"] == r0.ARM]
    keys = list(zip(*(arms[name] for name in ("view", "detector", "condition", "alpha"))))
    l12._match("HOLD table arms", keys, list(KEYS))
    return dict(zip(keys, arms[list(RISK)].to_dict("records"))), e0._sha256(data)


def smoke(root):
    """Check table of every view and detector on DEV; a failed check raises ValueError."""
    fits, fields = load_norm(root)
    rows, first = [], l12.HORIZON["first_score_tick"]
    for name in ("dev-null", "dev-mean"):
        cache = open_arrays(root, name, read_cohort(root, name, fields["lineage"]))
        for (view, codes), detector in product(cache.arrays.items(), DETECTORS):
            fit, changed = fits[view], np.array(codes)
            changed[:, :, ONSET:] = 1.0 - 2.0 * changed[:, :, ONSET:]
            scores, *again = (score(detector, fit, map_paths(fit, block))
                              for block in (codes, changed, codes[:, :, :ONSET]))
            place = f"{name} {view} {detector}"
            l12._match(f"{place} shape", scores.shape, (codes.shape[0] * codes.shape[1], TICKS))
            checks = {
                "finite": bool(np.isfinite(scores[:, first - 1:]).all()),
                "silent_before_first_score": not (scores[:, :first - 1] > 0.0).any(),
                "causal_prefix": all(np.array_equal(
                    other[:, :ONSET], scores[:, :ONSET], equal_nan=True) for other in again)}
            l12._match(f"{place} checks", checks, dict.fromkeys(checks, True))
            rows.append({
                "schema": b01.SCHEMA, "stage": "SMOKE", "cohort": name, "view": view,
                "detector": detector, "n_base": codes.shape[0], "n_path": len(scores),
                "ticks": TICKS, "first_score_tick": first, "prefix_ticks": ONSET, **checks,
                "transform_sha256": fields["transforms"][view]["transform_sha256"],
                "codes_sha256": cache.manifest["views"][view]["codes_sha256"],
                "status": l24.PASS})
    return pd.DataFrame(rows)


def hold(root, seal):
    """HOLD table at the sealed composites."""
    sealed = read_seal(seal)
    fits = refit(root, sealed)
    return build_table(HOLD, sealed, *audit(root, HOLD, sealed, fits))


def alt(root, seal, hold_table):
    """(ALT table, first hits); the HOLD table of this seal must exist before ALT is opened."""
    sealed = read_seal(seal)
    risks, digest = read_hold(hold_table, sealed)
    found = audit(root, ALT, sealed, refit(root, sealed))
    table = build_table(ALT, sealed, *found, risks=risks, hold_csv_sha256=digest)
    return table, base_table(sealed, *found)


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="B03 representation by accumulator pilot")
    stages = parser.add_subparsers(dest="stage", required=True)
    for stage in ("smoke", "seal", "hold", "alt"):
        options = stages.add_parser(stage)
        options.add_argument("--cache-root", type=Path, required=True,
                             help="local directory of the B01 cohort directories")
        options.add_argument("--output", type=Path, required=True, help="new file of this stage")
        if stage in ("hold", "alt"):
            options.add_argument("--seal", type=Path, required=True, help="file of stage seal")
        if stage == "alt":
            options.add_argument("--hold-table", type=Path, required=True,
                                 help="published HOLD table of the same seal")
            options.add_argument("--base-output", type=Path, required=True,
                                 help="new local first-hit CSV path")
    args, started = parser.parse_args(argv), time.perf_counter()
    outputs = [args.output, *([args.base_output] if args.stage == "alt" else [])]
    if len({path.resolve() for path in outputs}) < len(outputs):
        parser.error("--output and --base-output must differ")
    for path in outputs:
        e0._check_new(path)
    if args.stage == "seal":
        seal = make_seal(args.cache_root)
        write_seal(seal, args.output)
        for row in seal["cuts"]:
            cut = row["cut"]
            print(f"{row['view']} {row['detector']} alpha={cut['alpha']} "
                  f"rank_level={cut['rank_level']:.5f} boundary={cut['boundary']:.6g} "
                  f"binding={'+'.join(cut['binding'])}")
        print(f"{args.output.name} seal_sha256={seal['seal_sha256']}")
    else:
        if args.stage == "smoke":
            table = smoke(args.cache_root)
        elif args.stage == "hold":
            table = hold(args.cache_root, args.seal)
        else:
            table, hits = alt(args.cache_root, args.seal, args.hold_table)
            table["base_csv_sha256"] = e0.publish(hits, args.base_output)
        digest = e0.publish(table, args.output)
        print(f"{args.output.name} rows={len(table)} csv_sha256={digest}")
    print(f"numpy={np.__version__} seconds={time.perf_counter() - started:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
