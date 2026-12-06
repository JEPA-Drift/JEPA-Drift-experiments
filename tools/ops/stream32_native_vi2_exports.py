import math
from collections import defaultdict

import numpy as np

from experiments import native_reference_qp as qp
from experiments import pca_info_online_native as native


BACKEND_ID = "0b751243441afe8a1704f23aff49441c38b05f2e2d71d60169f64d7c0a44f169"
AS_OF = "2019-12-31"
VARIANTS = ("POINT_QUIET", "FIXED_DATE_RADIUS20", "MODEL_DATE_INTERVAL")


def _number(value):
    value = float.fromhex(value) if isinstance(value, str) and value.startswith(("0x", "-0x")) else qp._qp_number(value)
    return value if math.isfinite(value) else None


def _path_row(row):
    return {**vars(row), "as_of": str(row.as_of),
            "alarm_date": None if row.alarm_date is None else str(row.alarm_date)}


def _tests(raw, catalog, identity):
    reached = {item["l"] for item in raw["br_selected"]["sequential"]}
    groups = (("SUPF", item["k"], item, True) for item in raw["supf"])
    rows = list(groups)
    rows.append(("WDMAX", 0, raw["wdmax"], True))
    rows.extend(("SEQ", item["l"], item, item["l"] in reached) for item in raw["seq_tests"])
    return [{**identity, "test": test, "step": step, "statistic": (stat := _number(item["stat"])),
             "critical_value": (critical := _number(item["cv"])),
             "decision": ("UNAVAILABLE" if stat is None or critical is None else
                          "REJECTED" if stat > critical else "NOT_REJECTED"),
             "reached": used, "warning": catalog.seq_status.get(step) if test == "SEQ" else None}
            for test, step, item, used in rows]


def _reference_rows(tables, identity, catalog, raw, projected, dates, stability_status):
    boundaries = (qp._QP_SPAN[0], *catalog.onsets, qp._QP_SPAN[1])
    for event_id, onset in enumerate(catalog.onsets, 1):
        tables["reference_changepoints.csv"].append({
            **identity, "event_id": event_id, "end_old_date": dates[onset - 1], "onset_date": dates[onset],
            "index_abs": onset, "backend_break_index": onset - qp._QP_SPAN[0],
            "ci_lower": None, "ci_upper": None, "as_of": AS_OF,
        })
    if catalog.trim_id == "L1":
        return
    tables["reference_tests.csv"].extend(_tests(raw, catalog, identity))
    trim, h = qp._QP_TRIMS[catalog.trim_id]
    support_start, support_end = qp._onset_support(catalog.trim_id)
    for label in qp.label_quality(catalog, projected):
        diagnostic = {**identity, **{key: getattr(label, key) for key in (
            "event_id", "onset", "before_length", "after_length", "before_norm_sq", "after_norm_sq",
            "contrast_norm_sq", "covariance_change_norm")}, "as_of": AS_OF}
        tables["reference_event_diagnostics.csv"].append(diagnostic)
        tables["reference_label_quality.csv"].append({
            **diagnostic, "exposure_a": label.opportunities["A_LONG"],
            "exposure_b": label.opportunities["EVAL_PRE2020"], "n_selected": catalog.k,
            "m_max": qp._QP_SPEC["m"], "trim": trim, "h": h, "support_start": support_start,
            "support_end": support_end, "ci_status": catalog.ci_status, "stability_status": stability_status,
        })
    for segment_id, (start, stop) in enumerate(zip(boundaries, boundaries[1:]), 1):
        diagnostic = qp._segment_diagnostics(projected[start - qp._QP_SPAN[0]:stop - qp._QP_SPAN[0]])[2]
        tables["reference_segments.csv"].append({
            **identity, "segment_id": segment_id, "start": start, "stop": stop, "length": stop - start,
            "covariance_trace": diagnostic.covariance_trace,
            "off_diagonal_correlation_rms": diagnostic.off_diagonal_correlation_rms,
            **dict(zip(("energy_p10", "energy_p50", "energy_p90"), diagnostic.energy_quantiles)),
            "score_lag1": diagnostic.score_lag1, "energy_lag1": diagnostic.energy_lag1,
        })


def _association_rows(tables, identity, catalog, epochs, reading):
    associations = qp.associate(catalog, epochs, reading)
    tables["reference_detection_lags.csv"].extend(
        {**identity, **vars(item), "ci_lag_lower": None, "ci_lag_upper": None} for item in associations.events)
    tables["reference_contrasts.csv"].extend(
        {**identity, "reading": reading, **vars(item)} for item in associations.contrasts)
    alarms = {(row.policy, row.alarm_index): row.alarm_date for row in epochs if row.alarm_index is not None}
    tables["reference_unmatched_alarms.csv"].extend(
        {**identity, "reading": reading, "policy": policy, "alarm_index": alarm,
         "alarm_date": str(alarms[policy, alarm]), "status": "UNMATCHED_ALARM"}
        for policy, alarm in associations.unmatched_alarms)
    sensitivity_status = {}
    if catalog.trim_id != "L1":
        for variant in VARIANTS[1:]:
            sensitivity = qp.date_sensitivity(catalog, epochs, reading, variant)
            sensitivity_status[variant] = {"status": sensitivity.status, "reason": sensitivity.reason,
                                           "common_h60": list(sensitivity.common_h60),
                                           "common_h60_losses": dict(sensitivity.common_h60_losses or {})}
            for scenario_id, scenario in enumerate(sensitivity.scenarios):
                tables["reference_date_sensitivity.csv"].extend(
                    {**identity, "variant": variant, "scenario_id": scenario_id,
                     "moved_event": scenario.moved_event, "candidate_onset": scenario.onset,
                     "common_h60": row.event_id in sensitivity.common_h60, **vars(row)}
                    for row in scenario.associations.events)
            tables["reference_match_stability.csv"].extend(
                {**identity, "variant": variant, "reading": reading, **vars(item)}
                for item in sensitivity.event_summaries)
    return {"summaries": {policy: vars(item) for policy, item in associations.summaries.items()},
            "sensitivity": sensitivity_status}


def _quiet_rows(tables, identity, catalog, windows):
    statuses = {}
    for variant in VARIANTS:
        quiet = qp.quiet(catalog, windows, variant)
        statuses[variant] = {"status": quiet.status, "reason": quiet.reason}
        if variant == "POINT_QUIET":
            tables["reference_quiet_windows.csv"].extend({**identity, **vars(row)} for row in quiet.windows)
        else:
            tables["reference_quiet_uncertainty.csv"].extend(
                {**identity, "variant": variant, **vars(row)} for row in quiet.windows)
        tables["reference_alarm_fractions.csv"].extend(
            {**identity, "role": role, "reading": reading, "policy": policy, "variant": variant,
             **vars(counts), "fraction": quiet.fractions[role, reading, policy]}
            for (role, reading, policy), counts in quiet.counts.items())
    return statuses


def _l0_details(tables, epochs, paths, dates):
    selection = {}
    for row in epochs:
        path = paths[row.score_id]
        if (len(path.scores) != row.stop - row.start or path.masks.shape != (len(path.scores), 20)
                or tuple(str(day) for day in path.dates) != tuple(dates[row.start:row.stop])):
            raise ValueError("persisted L0 path geometry or dates differ from its epoch")
        tables["daily_monitor.csv"].extend(
            {"reading": row.reading, "epoch_start": row.start, "policy": row.policy,
             "index_abs": row.start + day, "as_of": dates[row.start + day], "score_id": row.score_id,
             "score": float(score), "threshold": row.threshold, "dimension": int(np.count_nonzero(mask)),
             "first_alarm": row.first_hit == day + 1, "shadow": row.first_hit != -1 and day + 1 > row.first_hit}
            for day, (score, mask) in enumerate(zip(path.scores, path.masks, strict=True)))
        for axis in range(20):
            key = row.reading, row.role, row.policy, axis + 2
            counts = selection.setdefault(key, [0, 0, 0])
            selected = path.masks[:, axis]
            counts[0] += int(np.count_nonzero(selected))
            counts[1] += len(selected)
            counts[2] += int(np.count_nonzero(selected[1:] != selected[:-1]))
    tables["selection_summary.csv"].extend(
        {"reading": reading, "role": role, "policy": policy, "axis": axis, "selected_days": selected,
         "eligible_days": eligible, "switches": switches, "selected_fraction": selected / eligible}
        for (reading, role, policy, axis), (selected, eligible, switches) in selection.items())


def export(directory, design_id, report, catalogues, epochs, windows, projected):
    """Reduce sealed synthetic L0 outputs into R7/Q8 FAIR tables without monitor rescanning."""
    dates = report["calendar_dates"]
    if len(dates) != 5031 or dates[-1] != AS_OF or not {"L1", "T15", "T10"} <= set(catalogues):
        raise ValueError("export requires the authenticated calendar and three named catalogues")
    tables = defaultdict(list)
    tables["reference_thresholds.csv"] = [{**rank, "rule": "GE_NEXTAFTER"} for rank in report["rank_records"]]
    tables["epoch_results.csv"] = [_path_row(row) for row in epochs]
    tables["window_metrics.csv"] = [_path_row(row) for row in windows]
    spans = {role: span for roles in native._SPAN_ROLES.values() for role, span in roles.items()}
    spans["EMBARGO_2016"] = (4025, 4090)
    tables["calendar.csv"] = [{"role": role, "index_abs": index, "date": dates[index]}
                              for role, (start, stop) in spans.items() for index in range(start, stop)]
    _l0_details(tables, epochs, report["l0_paths"], dates)
    stability = qp.resolution_stability(catalogues["T15"], catalogues["T10"])
    readings = tuple(dict.fromkeys(row.reading for row in epochs))
    grouped = {reading: tuple(row for row in epochs if row.reading == reading) for reading in readings}
    long_windows = tuple(row for row in windows if row.role in qp._REPLAY_SPANS)
    diagnostics = {}
    for key, catalog in catalogues.items():
        identity = {"catalogue_id": key, "backend_id": BACKEND_ID if catalog.trim_id != "L1" else None,
                    "qualification": "FIXTURE_ONLY"}
        first, last = qp._onset_support(catalog.trim_id)
        tables["reference_catalog_status.csv"].append({
            **identity, "reference_status": catalog.reference_status, "trim_id": catalog.trim_id,
            "inference_mode": catalog.inference_mode, "n_selected": catalog.k, "support_start": first,
            "support_end": last, "reason": ",".join(catalog.reasons) or None,
            "seal": report["reference_catalog_id"], "as_of": AS_OF,
        })
        if catalog.reference_status not in qp._AVAILABLE_CATALOGUES:
            diagnostics[key] = {"reference_status": catalog.reference_status, "reason": list(catalog.reasons)}
            continue
        if key in {"L1", "T15", "T10"}:
            raw = {} if key == "L1" else report["qp_raw"][key]
            _reference_rows(tables, identity, catalog, raw, projected, dates, stability.status)
        diagnostics[key] = {"reference_status": catalog.reference_status,
                            "readings": {reading: _association_rows(tables, identity, catalog, rows, reading)
                                         for reading, rows in grouped.items()},
                            "quiet": _quiet_rows(tables, identity, catalog, long_windows)}
    identity = {"catalogue_id": "T15", "backend_id": BACKEND_ID, "qualification": "FIXTURE_ONLY"}
    pairings = [(a, b) for a, b in stability.pairs]
    pairings.extend((a, None) for a in stability.unmatched_t15 or ())
    pairings.extend((None, b) for b in stability.unmatched_t10 or ())
    tables["reference_resolution_stability.csv"] = [
        {**identity, "sensitivity_catalogue_id": "T10", "pair_id": index, "onset_t15": a, "onset_t10": b,
         "distance": abs(a - b) if a is not None and b is not None else None,
         "status": "MATCHED" if a is not None and b is not None else "UNMATCHED",
         "n_t15": catalogues["T15"].k, "n_t10": catalogues["T10"].k}
        for index, (a, b) in enumerate(pairings, 1)]
    primary = catalogues["T15"]
    primary_summaries = diagnostics["T15"].get("readings", {}).get("NATIVE_FROZEN_REFERENCE", {}).get("summaries", {})
    summaries = tuple(primary_summaries.values())
    if primary.reference_status not in qp._AVAILABLE_CATALOGUES:
        benchmark_status = "PARTIAL_REFERENCE_UNAVAILABLE"
    elif primary.k == 0:
        benchmark_status = "REFERENCE_ZERO_BREAKS"
    elif not summaries or not any(row["n_in_scope"] for row in summaries):
        benchmark_status = "NO_IN_SCOPE_REFERENCE_EVENT"
    elif not all(row["n_h60"] for row in summaries):
        benchmark_status = "INSUFFICIENT_COMMON_OPPORTUNITY"
    else:
        benchmark_status = "REFERENCE_BENCHMARK_AVAILABLE"
    return qp.export_native_tables(
        directory, design_id, tables,
        backend_provenance={"backend_id": BACKEND_ID, "backend_status": "AVAILABLE_FIXTURE",
                            "mechanical_status": "QUALIFIED_SYNTHETIC", "screen_status": "NOT_RUN_R3_OFF",
                            "critical_domain_status": "ATTESTED_MC_CRITICALS", "inference_mode": "DESCRIPTIVE_ONLY",
                            "native_assumptions_status": "NOT_ESTABLISHED", "bridge_status": report["bridge_status"]},
        benchmark={"benchmark_status": benchmark_status, "reference_status": primary.reference_status,
                   "execution_status": "COMPLETE", "qualification": "SYNTHETIC_ONLY",
                   "primary": ["QP_B_T15", "NATIVE_FROZEN_REFERENCE"], "resolution_status": stability.status,
                   "catalogue_diagnostics": diagnostics,
                   "point_metrics_available": any(row["n_in_scope"] for row in summaries),
                   "loss60_available": bool(summaries) and all(row["n_h60"] for row in summaries)},
    )
