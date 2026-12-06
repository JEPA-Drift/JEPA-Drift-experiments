import hashlib
import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest


D6_PUBLICATION = (Path(__file__).resolve().parents[1] / "results/pca_info_online"
                  / "d6-D6_REDUCED_DESCRIPTIVE-04e606a47c780a00")
D6_BITS = {
    "ONLINE_INFO_MIX_W128": "0x1.47f6522ab5145p-5",
    "ONLINE_PREFIX_MIX_W128": "0x1.d9e08197e9212p-6",
    "FULL_K": "0x1.14402d44a62dfp-5",
}


@pytest.mark.parametrize(("n", "expected_r"), ((19, 0), (151, 6), (189, 8)))
def test_native_rank_uses_exact_integer_budget(n, expected_r):
    from experiments import native_reference_qp as native

    maxima = np.arange(n - 1, -1, -1, dtype=np.float64)
    ranked = native.rank_threshold(maxima)
    assert (ranked.n, ranked.r, ranked.b) == (n, expected_r, n - expected_r - 1)
    assert ranked.h == np.nextafter(ranked.b, np.inf)
    assert (ranked.exceedances, ranked.ties, ranked.distinct) == (expected_r, 1, n)
    assert np.count_nonzero(maxima >= ranked.h) == expected_r


def test_native_rank_does_not_jitter_tied_maxima():
    from experiments import native_reference_qp as native

    ranked = native.rank_threshold(np.full(151, -0.5))
    assert (ranked.n, ranked.r, ranked.b, ranked.exceedances, ranked.ties, ranked.distinct) == (151, 6, -0.5, 0, 151, 1)
    assert ranked.h == np.nextafter(-0.5, np.inf)


@pytest.mark.parametrize("maxima", (
    np.arange(18, dtype=np.float64),
    np.full(19, np.finfo(np.float64).max),
    np.full(19, np.nan),
    np.zeros((19, 1)),
))
def test_native_rank_rejects_insufficient_nonfinite_or_nonscalar_maxima(maxima):
    from experiments import native_reference_qp as native

    with pytest.raises(ValueError):
        native.rank_threshold(maxima)


def test_bridge_reads_common_calibration_at_the_signed_float_bits():
    from experiments import native_reference_qp as native

    manifest = D6_PUBLICATION / "manifest.json"
    calibration = D6_PUBLICATION / "calibration.csv"
    result = native.load_bridge_thresholds(manifest, calibration)
    assert {policy: threshold.hex() for policy, threshold in result.thresholds.items()} == D6_BITS
    assert result.manifest_sha256 == "84525d9435f5b4ca6b437d6179937af78022cd3d873455b5b3e2497aa90cd221"
    assert result.calibration_sha256 == "1edfab8952dc5e57b7e6ea110d44653f694000c0fb7d5630c235e2807b57fe6f"


def test_bridge_refuses_csv_tamper_and_untrusted_manifest(tmp_path):
    from experiments import native_reference_qp as native

    manifest = tmp_path / "manifest.json"
    calibration = tmp_path / "calibration.csv"
    original_manifest = (D6_PUBLICATION / manifest.name).read_bytes()
    original_calibration = (D6_PUBLICATION / calibration.name).read_bytes()
    manifest.write_bytes(original_manifest)
    assert native.load_bridge_thresholds(manifest, D6_PUBLICATION / calibration.name).thresholds

    changed = original_calibration.replace(b"0.04003444717605701,", b"0.04003444717605702,", 1)
    assert changed != original_calibration
    calibration.write_bytes(changed)
    with pytest.raises(ValueError):
        native.load_bridge_thresholds(manifest, calibration)

    resealed = json.loads(original_manifest)
    table = next(entry for entry in resealed["tables"] if entry["name"] == calibration.name)
    table["sha256"] = hashlib.sha256(changed).hexdigest()
    manifest.write_text(json.dumps(resealed, sort_keys=True, separators=(",", ":")), encoding="utf-8")
    with pytest.raises(ValueError):
        native.load_bridge_thresholds(manifest, calibration)


NO_ROOM = "No segment has enough observations to insert an additional break."
CI_LIMIT = "`cvg()` reached the iteration limit; CI may be inaccurate."
MAX_OUTER = "`est()` reached `max_outer` before break dates converged."


def qp_condition(ordinal, call, stage, message, l=None):
    return {"ordinal": ordinal, "class": "simpleWarning", "call": call,
            "stage": stage, "l": l, "message": message}


def qp_fixture(trim_id="T15", selected=0, partitions=None):
    trim, h = {"T15": (0.15, 141), "T10": (0.10, 94)}[trim_id]
    length = 941
    partitions = partitions or {}
    breaks_by_m = [list(partitions.get(k, [length * j // (k + 1) for j in range(1, k + 1)]))
                   for k in range(1, 6)]
    testing, warnings = [], []
    for l, breaks in enumerate(breaks_by_m[:4], start=1):
        boundaries = (0, *breaks, length)
        room = any(b - a >= 2 * h for a, b in zip(boundaries, boundaries[1:]))
        if not room:
            warnings.append(qp_condition(len(warnings) + 1, "seqf", "SEQ", NO_ROOM, l))
        testing.append({"l": l, "stat": (2.0 if l < selected else 0.5) if room else 0.0, "cv": 1.0})
    wd_stat = 2.0 if selected else 1.0
    raw = {
        "backend": "P1", "version": "1.1.0.9001", "critical_set": "OFFICIAL", "error": None,
        "spec": {"n": 20, "q": 20, "bigt": length, "m": 5, "trim": trim, "h": h, "robust": "hac",
                 "coef_breaks": "all", "restart": "none", "brv": False, "prewhit": False, "hetq": False,
                 "verbose": False, "test_level": 0.05, "ci_level": 0.95,
                 "cv_columns": 4, "cv_active_column": 2, "y_names": [f"z{j:02d}" for j in range(1, 21)],
                 "y_rows": list(range(1, length + 1))},
        "breaks_by_m": breaks_by_m,
        "supf": [{"k": k, "stat": wd_stat if k == 1 else 0.0, "cv": 1.0} for k in range(1, 6)],
        "wdmax": {"stat": wd_stat, "cv": 1.0},
        "seq_tests": testing,
        "br_selected": {"breaks": selected, "wdmax": wd_stat, "wdmax_cv": 1.0, "wdmax_sig": bool(selected),
                        "level": 0.05, "m": 5,
                        "sequential": [{**record, "sig": l < selected}
                                       for l, record in enumerate(testing[:selected], start=1)]},
        "estimation": None if not selected else {"breaks": breaks_by_m[selected - 1].copy(), "ci": None},
        "conditions": warnings, "conditions_complete": True,
    }
    config = {"trim_id": trim_id, "backend": "P1", "critical_domain_status": "FIXTURE_ATTESTED"}
    return raw, config, {"REFERENCE_SPAN": (4090, 5031)}


def test_combined_qp_request_enforces_domain_and_c_order():
    from experiments import native_reference_qp as native

    frame = np.arange(941 * 20, dtype="<f8").reshape(941, 20)
    payload = native.encode_qp_input(np.asfortranarray(frame), trim_id="T15", test_level=.05)
    header, data = payload.split(b"\n", 1)
    assert header == b'{"dtype":"<f8","order":"C","shape":[941,20]}'
    assert data == frame.tobytes(order="C")
    for bad_frame, trim, level in ((frame[:940], "T15", .05), (frame[:, :19], "T15", .05),
                                   (frame.astype("f4"), "T10", .05), (frame, "T20", .05),
                                   (frame, "T10", .10), (frame, "T15", np.nextafter(.05, 1.0))):
        with pytest.raises(native.QPIntegrityError, match="UNSUPPORTED_TUPLE"):
            native.encode_qp_input(bad_frame, trim_id=trim, test_level=level)
    frame[0, 0] = np.nan
    with pytest.raises(native.QPIntegrityError, match="finite"):
        native.encode_qp_input(frame, trim_id="T10", test_level=.05)


def test_combined_qp_wire_envelope_rejects_duplicate_and_nonfinite_json_tokens():
    from experiments import native_reference_qp as native

    for malformed in (b'{"version":"1.1.0.9003","version":null}', b'{"stat":NaN}', b'{"stat":1e500}', b'[]'):
        with pytest.raises(native.QPIntegrityError, match="wire"):
            native.decode_qp_result(malformed)
    record = native.decode_qp_result(b'{"stat":"0x1.0000000000001p+0","cv":"NA","count":0}')
    assert record == {"stat": np.nextafter(1., 2.), "cv": "NA", "count": 0}


def test_combined_qp_requires_exact_sealed_criticals_and_rederives_wdmax(monkeypatch):
    from experiments import native_reference_qp as native

    raw, config, calendar = qp_fixture()
    config.update(backend="P1P2", critical_domain_status="ATTESTED_MC_CRITICALS", criticals_csv=b"unsealed")
    raw.update(backend="P1P2", version="1.1.0.9003", critical_set="MC")
    with pytest.raises(native.QPIntegrityError, match="sealed MC criticals"):
        native.validate_qp(raw, config, calendar)
    rows = (f"T15,{test},{index},1.0\n" for test, count in (("cvlr", 5), ("cvwd", 1), ("supseq", 4), ("weights", 5))
            for index in range(1, count + 1))
    table = ("trim,test,index,critical\n" + "".join(rows)).encode("ascii")
    monkeypatch.setattr(native, "_QP_MC_CRITICALS_SHA256", hashlib.sha256(table).hexdigest())
    config["criticals_csv"] = table
    assert native.validate_qp(raw, config, calendar).reference_status == "AVAILABLE_ZERO"
    raw["wdmax"]["stat"] = 0.0
    with pytest.raises(native.QPIntegrityError, match="weighted maximum"):
        native.validate_qp(raw, config, calendar)
    raw["supf"][0]["cv"] = np.nextafter(1., 2.).item()
    with pytest.raises(native.QPIntegrityError, match="active column"):
        native.validate_qp(raw, config, calendar)
    wrong_weights = table.replace(b"T15,weights,5,1.0", b"T15,weights,5,1.0000000000000002")
    monkeypatch.setattr(native, "_QP_MC_CRITICALS_SHA256", hashlib.sha256(wrong_weights).hexdigest())
    with pytest.raises(native.QPIntegrityError, match="sealed MC weights"):
        native.validate_qp(raw, {**config, "criticals_csv": wrong_weights}, calendar)


@pytest.mark.parametrize("trim_id", ("T15", "T10"))
def test_qp_guard_preserves_selected_partition_and_descriptive_status(trim_id):
    from experiments import native_reference_qp as native

    raw, config, calendar = qp_fixture(trim_id, 2)
    result = native.validate_qp(raw, config, calendar)
    assert (result.reference_status, result.k, result.inference_mode) == ("AVAILABLE_NONEMPTY", 2, "DESCRIPTIVE_ONLY")
    assert result.fixture_only and result.ci_status == "MISSING"
    assert result.breaks == (313, 627) and result.onsets == (4403, 4717) and result.as_of == 5030


def test_qp_guard_requires_explicit_zero_and_verified_wdmax_nonrejection():
    from experiments import native_reference_qp as native

    raw, config, calendar = qp_fixture()
    result = native.validate_qp(raw, config, calendar)
    assert (result.reference_status, result.k, result.breaks) == ("AVAILABLE_ZERO", 0, ())
    assert result.selection_stop == "WDMAX_NOT_REJECTED"
    raw["wdmax"]["stat"] = raw["br_selected"]["wdmax"] = float(np.nextafter(1.0, np.inf))
    with pytest.raises(native.QPIntegrityError):
        native.validate_qp(raw, config, calendar)


@pytest.mark.parametrize(("stat", "cv", "selected"), ((1.0, "NA", 0), (float("nan"), 1.0, "NA"), (1.0, 1.0, "NA")))
def test_qp_guard_does_not_promote_invalid_wdmax_or_na_selection_to_zero(stat, cv, selected):
    from experiments import native_reference_qp as native

    raw, config, calendar = qp_fixture()
    raw["wdmax"].update(stat=stat, cv=cv)
    raw["br_selected"].update(breaks=selected, wdmax=stat, wdmax_cv=cv,
                               wdmax_sig="NA" if selected == "NA" else False)
    if stat == 1.0 and cv == 1.0:
        with pytest.raises(native.QPIntegrityError):
            native.validate_qp(raw, config, calendar)
    else:
        result = native.validate_qp(raw, config, calendar)
        assert result.reference_status == "NUMERICAL_FAILURE" and result.k is None and not result.breaks


@pytest.mark.parametrize("broken_field", ("stat", "cv", "missing"))
def test_qp_guard_requires_all_reached_sequential_tests(broken_field):
    from experiments import native_reference_qp as native

    raw, config, calendar = qp_fixture(selected=1)
    if broken_field == "missing":
        raw["seq_tests"].pop(0)
        raw["br_selected"]["sequential"].clear()
    else:
        raw["seq_tests"][0][broken_field] = "NA"
        raw["br_selected"]["sequential"][0][broken_field] = "NA"
    result = native.validate_qp(raw, config, calendar)
    assert result.reference_status == "NUMERICAL_FAILURE" and result.k is None
    assert any(reason.startswith("REACHED_SEQ_") for reason in result.reasons)


@pytest.mark.parametrize("defect", ("row_map", "trim", "partition_edge", "selection_type", "partition_selected", "trail_order"))
def test_qp_guard_rejects_integrity_failures(defect):
    from experiments import native_reference_qp as native

    raw, config, calendar = qp_fixture(selected=2)
    if defect == "row_map":
        raw["spec"]["y_rows"][7] = 9
    elif defect == "trim":
        raw["spec"]["trim"] = 0.10
    elif defect == "partition_edge":
        raw["breaks_by_m"][0][0] = 140
    elif defect == "selection_type":
        raw["br_selected"]["breaks"] = 2.0
    elif defect == "partition_selected":
        raw["estimation"]["breaks"] = raw["breaks_by_m"][4][:2]
    else:
        raw["br_selected"]["sequential"].reverse()
    with pytest.raises(native.QPIntegrityError):
        native.validate_qp(raw, config, calendar)


@pytest.mark.parametrize("length", (281, 282, 283))
def test_qp_guard_distinguishes_structural_zero_from_eligible_seq(length):
    from experiments import native_reference_qp as native

    partition = [length, length + 141, length + 421]
    raw, config, calendar = qp_fixture(selected=3, partitions={3: partition})
    if length >= 282:
        raw["seq_tests"][2]["stat"] = raw["br_selected"]["sequential"][2]["stat"] = 0.0
    result = native.validate_qp(raw, config, calendar)
    expected = "NO_ADMISSIBLE_INSERTION" if length == 281 else "SEQ_NOT_REJECTED"
    assert result.k == 3 and result.selection_stop == expected


def test_qp_guard_rejects_warning_incompatible_with_seq_geometry():
    from experiments import native_reference_qp as native

    raw, config, calendar = qp_fixture("T10", selected=3)
    raw["conditions"] = [qp_condition(1, "seqf", "SEQ", NO_ROOM, 3)]
    with pytest.raises(native.QPIntegrityError):
        native.validate_qp(raw, config, calendar)


@pytest.mark.parametrize(("call", "stage", "message", "status"), (
    ("est", "DATING", MAX_OUTER, "NUMERICAL_FAILURE"),
    ("cvg", "CI", CI_LIMIT, "AVAILABLE_NONEMPTY"),
    ("est", "DATING", CI_LIMIT, "NUMERICAL_FAILURE"),
    ("unknown", "DATING", "unregistered warning", "NUMERICAL_FAILURE"),
))
def test_qp_guard_classifies_warnings_by_call_and_stage(call, stage, message, status):
    from experiments import native_reference_qp as native

    raw, config, calendar = qp_fixture(selected=2)
    raw["conditions"].append(qp_condition(len(raw["conditions"]) + 1, call, stage, message))
    result = native.validate_qp(raw, config, calendar)
    assert result.reference_status == status
    if status == "AVAILABLE_NONEMPTY":
        assert result.ci_status == "UNAVAILABLE_NONCONVERGED"
    else:
        assert result.k is None and not result.breaks


def test_qp_guard_distinguishes_unattested_domain_and_unreached_statistics():
    from experiments import native_reference_qp as native

    raw, config, calendar = qp_fixture(selected=1)
    raw["seq_tests"][1]["stat"] = "NA"
    supported = native.validate_qp(raw, config, calendar)
    assert supported.k == 1 and supported.seq_status[2] == "NOT_REACHED"
    unresolved = native.validate_qp(raw, {**config, "critical_domain_status": "NOT_ATTESTED"}, calendar)
    assert unresolved.reference_status == "UNAVAILABLE" and unresolved.k is None
    assert "DOMAIN_NOT_ATTESTED" in unresolved.reasons


@pytest.mark.parametrize("field", ("stat", "cv"))
def test_qp_guard_requires_active_supf_values_even_for_reported_zero(field):
    from experiments import native_reference_qp as native

    raw, config, calendar = qp_fixture()
    raw["supf"][4][field] = "NA"
    result = native.validate_qp(raw, config, calendar)
    assert result.reference_status == "NUMERICAL_FAILURE" and result.k is None


def reference_fixture(trim_id, onsets=(), status=None):
    from experiments import native_reference_qp as native

    onsets = tuple(onsets)
    status = status or ("AVAILABLE_NONEMPTY" if onsets else "AVAILABLE_ZERO")
    k = len(onsets) if status.startswith("AVAILABLE_") else None
    return native.Catalog(trim_id, status, k, tuple(onset - 4090 for onset in onsets), onsets, 5030,
                          None, "MISSING", (), {}, "FIXTURE_ATTESTED")


def replay_fixture(start, stop, alarm=None, role="EVAL_PRE2020", policy="FULL_K"):
    from experiments.pca_info_online_native import ReplayRow

    return ReplayRow(role, start, stop, policy, "NATIVE_FROZEN_REFERENCE", 0.1, f"fixture-{start}-{policy}",
                     0.0 if alarm is None else 0.25, -1 if alarm is None else alarm - start + 1, alarm, None,
                     np.datetime64("2019-12-31"))


def test_resolution_matching_maximizes_pairs_before_distance():
    from experiments import native_reference_qp as native

    t15 = reference_fixture("T15", (4300, 4320))
    t10 = reference_fixture("T10", (4285, 4305))
    stability = native.resolution_stability(t15, t10)
    assert stability.pairs == ((4300, 4285), (4320, 4305))
    assert stability.unmatched_t15 == stability.unmatched_t10 == ()

    tied = native.resolution_stability(reference_fixture("T15", (4300,)), reference_fixture("T10", (4290, 4310)))
    assert tied.pairs == ((4300, 4290),) and tied.unmatched_t10 == (4310,)
    crossed = native.resolution_stability(reference_fixture("T15", (4300, 4302)), reference_fixture("T10", (4310, 4312)))
    assert crossed.pairs == ((4300, 4310), (4302, 4312))
    for distance in (20, 21):
        edge = native.resolution_stability(reference_fixture("T15", (4300,)), reference_fixture("T10", (4300 + distance,)))
        assert bool(edge.pairs) == (distance == 20)


def test_resolution_reports_zero_and_unavailable_separately():
    from experiments import native_reference_qp as native

    zero = reference_fixture("T15")
    sensitivity = reference_fixture("T10", (4700,))
    result = native.resolution_stability(zero, sensitivity)
    assert result.pairs == () and result.unmatched_t10 == (4700,)
    absent = native.resolution_stability(zero, reference_fixture("T10", status="UNAVAILABLE"))
    assert absent.status == "SENSITIVITY_UNAVAILABLE" and absent.pairs == ()


def test_association_uses_one_alarm_per_epoch_and_keeps_scope_and_censoring():
    from experiments import native_reference_qp as native

    catalogue = reference_fixture("L1", (4580, 4610, 4650, 4842, 4844, 4910, 5027))
    hits = (replay_fixture(4593, 4843, 4630), replay_fixture(4843, 5031, 4850))
    result = native.associate(catalogue, hits, "NATIVE_FROZEN_REFERENCE")
    assert [row.status for row in result.events] == ["OUT_OF_SCOPE", "MATCHED", "PRETRIGGERED", "PRETRIGGERED",
                                                    "MATCHED", "PRETRIGGERED", "PRETRIGGERED"]
    first = result.events[1]
    assert (first.end, first.exposure, first.lag, first.loss_h60) == (4649, 40, 20, None)
    assert result.events[2].loss_h60 == 60 and result.events[4].loss_h60 == 6
    assert result.unmatched_alarms == ()
    assert result.summaries["FULL_K"].coverage == pytest.approx(2 / 6)
    assert result.summaries["FULL_K"].mean_loss_h60 == pytest.approx((60 + 6 + 60) / 3)
    assert result.summaries["FULL_K"].coverage_h60 == pytest.approx(1 / 3)

    moved = native.associate(reference_fixture("L1", (4610, 4660)), hits, "NATIVE_FROZEN_REFERENCE")
    assert moved.events[0].end == 4659
    assert moved.unmatched_alarms == (("FULL_K", 4850),)


def test_association_censors_at_reset_and_keeps_empty_denominators_na():
    from experiments import native_reference_qp as native

    hits = (replay_fixture(4593, 4843), replay_fixture(4843, 5031, 4843))
    result = native.associate(reference_fixture("L1", (4842,)), hits, "NATIVE_FROZEN_REFERENCE")
    assert (result.events[0].status, result.events[0].exposure) == ("NO_HIT_TRUNCATED", 1)
    assert result.summaries["FULL_K"].mean_loss_h60 is None and result.summaries["FULL_K"].coverage == 0.0
    empty = native.associate(reference_fixture("L1"), hits, "NATIVE_FROZEN_REFERENCE")
    assert empty.summaries["FULL_K"].coverage is None and empty.unmatched_alarms == (("FULL_K", 4843),)
    with pytest.raises(native.QPIntegrityError):
        native.associate(reference_fixture("L1"), hits[:1], "NATIVE_FROZEN_REFERENCE")


def test_date_sensitivity_reassociates_neighbours_when_an_event_enters_scope():
    from experiments import native_reference_qp as native

    catalogue = reference_fixture("T15", (4585, 4740, 4890))
    hits = (replay_fixture(4593, 4843, 4745), replay_fixture(4843, 5031, 4850))
    result = native.date_sensitivity(catalogue, hits, "NATIVE_FROZEN_REFERENCE", "FIXED_DATE_RADIUS20")
    changed = next(item for item in result.scenarios if (item.moved_event, item.onset) == (1, 4593))
    assert result.scenarios[0].associations.events[0].status == "OUT_OF_SCOPE"
    assert changed.associations.events[0].status == "NO_HIT_FULL_WINDOW"
    shifted_neighbour = next(item for item in result.scenarios if (item.moved_event, item.onset) == (2, 4745))
    assert shifted_neighbour.associations.events[0].next_onset == 4745
    assert len(result.scenarios) == 67 and result.common_h60 == (2, 3)
    assert result.common_h60_losses["FULL_K"] == (32.5, 30.0, 60.0)
    assert all(item.onset is None or item.onset <= 4599 for item in result.scenarios if item.moved_event == 1)


def test_date_sensitivity_preserves_pretrigger_switch_and_empty_common_cohort():
    from experiments import native_reference_qp as native

    catalogue = reference_fixture("T15", (4842,))
    hits = (replay_fixture(4593, 4843, 4841), replay_fixture(4843, 5031))
    result = native.date_sensitivity(catalogue, hits, "NATIVE_FROZEN_REFERENCE", "FIXED_DATE_RADIUS20")
    shifted = next(item for item in result.scenarios if item.onset == 4840)
    assert result.scenarios[0].associations.events[0].status == "PRETRIGGERED"
    assert (shifted.associations.events[0].status, shifted.associations.events[0].lag) == ("MATCHED", 1)
    assert result.common_h60 == () and result.common_h60_losses is None
    missing_ci = native.date_sensitivity(catalogue, hits, "NATIVE_FROZEN_REFERENCE", "MODEL_DATE_INTERVAL")
    assert missing_ci.status == "UNAVAILABLE" and missing_ci.scenarios == ()
    nominal_only = native.date_sensitivity(replace(catalogue, ci_status="UNQUALIFIED"), hits,
                                           "NATIVE_FROZEN_REFERENCE", "MODEL_DATE_INTERVAL")
    assert nominal_only.reason == "CI_NOT_QUALIFIED" and nominal_only.scenarios == ()


def test_quiet_windows_respect_support_buffer_envelope_and_absence():
    from experiments import native_reference_qp as native

    windows = (replay_fixture(4593, 4843, 4630), replay_fixture(4622, 4872))
    catalogue = reference_fixture("T15", (4865,))
    point = native.quiet(catalogue, windows, "POINT_QUIET")
    radius = native.quiet(catalogue, windows, "FIXED_DATE_RADIUS20")
    ci = native.quiet(catalogue, windows, "MODEL_DATE_INTERVAL")
    assert [row.status for row in point.windows] == ["QUIET", "OUT_OF_SUPPORT"]
    assert [row.status for row in radius.windows] == ["EVENT_NEAR_WINDOW", "OUT_OF_SUPPORT"]
    assert next(iter(point.fractions.values())) == 1.0 and next(iter(radius.fractions.values())) is None
    assert ci.status == "UNAVAILABLE" and not ci.windows

    empty = native.quiet(reference_fixture("T15"), windows, "FIXED_DATE_RADIUS20")
    absent = native.quiet(reference_fixture("T15", status="UNAVAILABLE"), windows, "POINT_QUIET")
    assert empty.windows[0].status == "QUIET"
    assert absent.status == "UNAVAILABLE" and not absent.windows
    with pytest.raises(native.QPIntegrityError):
        native.quiet(catalogue, [replace(windows[0], role="HISTORICAL_HOLD")], "POINT_QUIET")
    for onset in (4862, 4863):
        edge = native.quiet(reference_fixture("T15", (onset,)), windows[:1], "POINT_QUIET")
        assert (edge.windows[0].status == "EVENT_NEAR_WINDOW") == (onset == 4862)


def test_label_quality_records_before_after_norms_without_alarm_state():
    from experiments import native_reference_qp as native

    catalogue = reference_fixture("T15", (4403, 4717))
    projected = np.zeros((941, 20))
    projected[313:627] = 1.0
    projected[627:] = 2.0
    labels = native.label_quality(catalogue, projected)
    assert len(labels) == 2
    assert (labels[0].before_length, labels[0].after_length, labels[0].as_of) == (313, 314, 5030)
    assert (labels[0].before_norm_sq, labels[0].after_norm_sq, labels[0].contrast_norm_sq) == (0.0, 20.0, 20.0)
    assert (labels[1].before_norm_sq, labels[1].after_norm_sq, labels[1].contrast_norm_sq) == (20.0, 80.0, 20.0)


def test_q7_off_is_inert_and_on_uses_a_separate_cold_start():
    from experiments import native_reference_qp as native

    catalogue = reference_fixture("T15", (4700,))
    frame = np.zeros((438, 20))
    frame[107:, 0] = 10.0
    before = frame.tobytes()
    thresholds = {"FULL_K": 0.1}
    assert native.onset_assisted(catalogue, frame, thresholds) == ()
    rows = native.onset_assisted(catalogue, frame, thresholds, enabled=True)
    assert len(rows) == 1
    assert (rows[0].onset, rows[0].exposure, rows[0].lag, rows[0].loss_h60) == (4700, 60, 0, 0)
    assert frame.tobytes() == before and thresholds == {"FULL_K": 0.1}
    frame.fill(0.0)
    frame[257:, 0] = 10.0
    across_epoch = native.onset_assisted(reference_fixture("T15", (4800,)), frame, thresholds, enabled=True)[0]
    assert (across_epoch.exposure, across_epoch.alarm_index, across_epoch.lag, across_epoch.loss_h60) == (60, 4850, 50, 50)
    with pytest.raises(native.QPIntegrityError):
        native.onset_assisted(reference_fixture("T10", (4800,)), frame, thresholds, enabled=True)


EXPORT_DESIGN = "1" * 64
EXPORT_BACKEND = "2" * 64
EXPORT_CATALOGUE = "3" * 64
EXPORT_READING = "NATIVE_FROZEN_REFERENCE"


def export_fixture():
    status = {"catalogue_id": EXPORT_CATALOGUE, "backend_id": EXPORT_BACKEND, "qualification": "FIXTURE_ONLY",
              "reference_status": "UNAVAILABLE", "trim_id": "T15", "inference_mode": "DESCRIPTIVE_ONLY",
              "n_selected": None, "support_start": 4231, "support_end": 4890, "reason": "DOMAIN_NOT_ATTESTED",
              "seal": None, "as_of": "2019-12-31"}
    rank = {"reading": EXPORT_READING, "policy": "FULL_K", "n": 189, "r": 8, "b": 0.125,
            "h": float(np.nextafter(0.125, np.inf)), "exceedances": 8, "ties": 1, "distinct": 189,
            "rule": "GE_NEXTAFTER"}
    epoch = {"reading": EXPORT_READING, "policy": "FULL_K", "role": "EVAL_PRE2020", "start": 4843, "stop": 5031,
             "first_hit": -1, "alarm_index": None, "alarm_date": None, "as_of": "2019-12-31", "score_id": "4" * 64,
             "max_score": 0.125, "threshold": rank["h"]}
    tables = {"reference_catalog_status.csv": [status], "reference_thresholds.csv": [rank], "epoch_results.csv": [epoch]}
    backend = {"backend_id": EXPORT_BACKEND, "backend_status": "QP_UNAVAILABLE_TECHNICAL"}
    benchmark = {"benchmark_status": "PARTIAL_REFERENCE_UNAVAILABLE", "reference_status": "UNAVAILABLE"}
    return tables, backend, benchmark


def test_native_exports_use_fair_csv_and_keep_empty_reference_headers(tmp_path, monkeypatch):
    from experiments import native_reference_qp as native
    from jepadrift import pipelines

    calls = []
    save = pipelines.save_fair_csv

    def observe(frame, target):
        calls.append(tuple(frame.columns))
        return save(frame, target)

    monkeypatch.setattr(pipelines, "save_fair_csv", observe)
    tables, backend, benchmark = export_fixture()
    output = tmp_path / "exports"
    inventory = native.export_native_tables(output, EXPORT_DESIGN, tables,
                                            backend_provenance=backend, benchmark=benchmark)
    csv_names = {path.name for path in output.glob("*.csv")}
    assert len(calls) == len(csv_names)
    assert csv_names >= {"calendar.csv", "reference_tests.csv", "reference_changepoints.csv",
                         "reference_detection_lags.csv", "reference_quiet_uncertainty.csv"}
    assert "reference_onset_assisted.csv" not in inventory
    for name, metadata in inventory.items():
        raw = (output / name).read_bytes()
        assert metadata["sha256"] == hashlib.sha256(raw).hexdigest()
        assert metadata["bytes"] == len(raw)
    empty = pd.read_csv(output / "reference_changepoints.csv", float_precision="round_trip")
    assert empty.empty and {"design_id", "catalogue_id", "event_id", "index_abs", "as_of"} <= set(empty.columns)
    status = pd.read_csv(output / "reference_catalog_status.csv", float_precision="round_trip")
    assert status.loc[0, "reference_status"] == "UNAVAILABLE" and pd.isna(status.loc[0, "n_selected"])
    rank = pd.read_csv(output / "reference_thresholds.csv", float_precision="round_trip")
    assert float(rank.loc[0, "h"]).hex() == tables["reference_thresholds.csv"][0]["h"].hex()
    epochs = pd.read_csv(output / "epoch_results.csv", float_precision="round_trip")
    assert epochs.loc[0, "first_hit"] == -1 and pd.isna(epochs.loc[0, "alarm_index"])
    summary = json.loads((output / "benchmark_completeness.json").read_bytes())
    assert summary["design_id"] == EXPORT_DESIGN and summary["event_aligned_diagnostic"] == "OFF"


@pytest.mark.parametrize("problem", ("duplicate", "foreign_column", "invalid_sentinel", "nonfinite", "false_zero"))
def test_native_exports_reject_invalid_records_before_writing(tmp_path, problem):
    from experiments import native_reference_qp as native

    tables, backend, benchmark = export_fixture()
    if problem == "duplicate":
        tables["reference_thresholds.csv"] *= 2
    elif problem == "foreign_column":
        tables["epoch_results.csv"][0]["p_value"] = 0.01
    elif problem == "invalid_sentinel":
        tables["epoch_results.csv"][0]["alarm_index"] = -1
    elif problem == "nonfinite":
        tables["reference_thresholds.csv"][0]["h"] = float("inf")
    else:
        tables["reference_catalog_status.csv"][0]["n_selected"] = 0
    output = tmp_path / "exports"
    with pytest.raises(ValueError):
        native.export_native_tables(output, EXPORT_DESIGN, tables, backend_provenance=backend, benchmark=benchmark)
    assert not output.exists()


def test_native_exports_only_add_q7_table_when_enabled(tmp_path):
    from experiments import native_reference_qp as native

    tables, backend, benchmark = export_fixture()
    tables["reference_onset_assisted.csv"] = []
    with pytest.raises(ValueError):
        native.export_native_tables(tmp_path / "off", EXPORT_DESIGN, tables,
                                    backend_provenance=backend, benchmark=benchmark)
    output = tmp_path / "on"
    inventory = native.export_native_tables(output, EXPORT_DESIGN, tables, backend_provenance=backend,
                                            benchmark=benchmark, event_aligned_diagnostic="ON")
    assert inventory["reference_onset_assisted.csv"]["rows"] == 0
    assert pd.read_csv(output / "reference_onset_assisted.csv", float_precision="round_trip").empty


def test_native_exports_never_overwrite_an_existing_directory(tmp_path):
    from experiments import native_reference_qp as native

    tables, backend, benchmark = export_fixture()
    marker = tmp_path / "existing.txt"
    marker.write_text("original\n", encoding="utf-8")
    with pytest.raises(FileExistsError):
        native.export_native_tables(tmp_path, EXPORT_DESIGN, tables, backend_provenance=backend, benchmark=benchmark)
    assert marker.read_bytes() == b"original\n" and set(tmp_path.iterdir()) == {marker}
