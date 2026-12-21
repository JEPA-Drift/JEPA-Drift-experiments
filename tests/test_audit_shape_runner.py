import json
import math

import numpy as np
import pandas as pd
import pytest

from experiments import audit_shape_runner as runner
from experiments import audit_shape_transport as ia1
from experiments.pca_ia_continuous import strict_cutoff
from experiments.pca_ia_extension_f12 import SCAN_S2
from experiments.pca_ia_matched_transfer import LENGTH, ONSET
from experiments.pca_info_online import masked_scan


def _seal(tmp_path, **overrides):
    path = tmp_path / "SEAL.json"
    path.write_text(json.dumps(dict(status="PASS", design_hash=runner.design_hash(), seed=1, namespace=10, fit_id=1)
                               | overrides))
    return path


def _manifest(tmp_path, **overrides):
    path = tmp_path / "auth.json"
    path.write_text(json.dumps(dict(source="D1", scopes=["INVENTORY", "NATIVE_DESCRIPTIVE"], last_date="2019-12-31",
                                    date_bounds=list(runner.DATE_CONTRACT), pair=[0, 1], calibration_rho0=.4)
                               | overrides))
    return path


# D1_SCHEMA convention: first_day, sessions and complete_observations are recorded after the role embargo;
# embargo_sessions documents the embargo already applied and is not subtracted again.
INVENTORY_ROWS = (("FIT", "2008-01-02", "2012-12-31", "0", "1259", "1255", "3", "824"),
                  ("CAL", "2013-04-08", "2015-12-31", "65", "691", "691", "1", "317"),
                  ("HOLD", "2016-04-07", "2017-12-29", "65", "438", "438", "1", "64"),
                  ("ALT", "2018-04-06", "2019-12-31", "65", "438", "438", "1", "64"))


def _inventory_csv(tmp_path, rows=INVENTORY_ROWS):
    path = tmp_path / "inventory.csv"
    path.write_text("\n".join(",".join(row) for row in (runner.D1_SCHEMA, *rows)) + "\n")
    return path


def _calibration(tmp_path, threshold=5.):
    path = tmp_path / "calibration"
    path.mkdir()
    (path / "DESIGN.json").write_text(json.dumps(dict(mode="evaluate", design_hash=runner.design_hash())))
    pd.DataFrame([dict(rho0=.4, role="CAL", stratum="COMPOSITE", arm=arm, threshold=threshold)
                  for arm in runner.ALL_ARMS]).to_csv(path / "RISK.csv", index=False)
    return path


def _panel(tmp_path, nat=False):
    panel = tmp_path / "synthetic_panel"
    panel.mkdir()
    dates = pd.bdate_range("2008-01-01", "2019-12-31").values.astype("datetime64[D]")
    if nat:
        dates[-1] = np.datetime64("NaT")
    np.save(panel / "dates.npy", dates)
    np.save(panel / "ret_wide.npy", .01 * np.random.default_rng(0).standard_normal((len(dates), 4)))
    return panel


def _forbid(*_, **__):
    raise AssertionError("source opened")


def test_world_keys_are_stable_and_separate_roles_and_bases():
    key = runner.world_key(1, 2, .4, 3)
    assert key == runner.world_key(1, 2, .4, 3)
    others = {runner.world_key(9, 2, .4, 3), runner.world_key(1, 9, .4, 3), runner.world_key(1, 2, 0., 3),
              runner.world_key(1, 2, .4, 9)}
    assert len(others | {key}) == 5
    with pytest.raises(ValueError):
        runner.world_key(1, 2, .3, 3)
    batch = ia1.innovations("ALT", range(4), namespace=key)
    np.testing.assert_array_equal(ia1.innovations("ALT", (2,), namespace=key)[0], batch[2])
    assert not np.allclose(ia1.innovations("HOLD", (2,), namespace=key)[0], batch[2])


def test_counterfactual_pairing_across_directions_strata_and_arms():
    key = runner.world_key(0, 1, .4, 0)
    reference = runner.fit_world(key, .4)
    grid = ia1.target_grid()
    rho1s = (None,) + tuple(grid[(.4, "WEAK", side)] for side in ia1.SIDES)
    out = runner.cohort(key, "ALT", 2, .4, reference, lambda arm, w: w, rho1s, ("CLEAN", "SCALE_AXIS_X2"))
    pre = slice(0, ONSET - 1)
    for arm in runner.ALL_ARMS:
        null = out[(0, "CLEAN", arm)][:, pre]
        np.testing.assert_array_equal(out[(0, "SCALE_AXIS_X2", arm)][:, pre], null)
        for i in (1, 2):
            np.testing.assert_array_equal(out[(i, "CLEAN", arm)][:, pre], null)
        assert not np.array_equal(out[(1, "CLEAN", arm)], out[(2, "CLEAN", arm)])


def test_scan_starts_on_day65_without_support_leakage():
    stream = np.full((2, LENGTH), np.nan)
    stream[:, 64:] = np.random.default_rng(0).standard_normal((2, LENGTH - 64))
    w = runner.scan(stream)
    assert np.isnan(w[:, :64]).all()
    expected = masked_scan(stream[:, 64:, None], np.ones((2, LENGTH - 64, 1), dtype=bool), SCAN_S2)[0]
    np.testing.assert_array_equal(w[:, 64:], expected)
    leaked = stream.copy()
    leaked[:, 63] = 50.
    np.testing.assert_array_equal(runner.scan(leaked), w)
    assert runner.first_hit(w, -np.inf).tolist() == [65, 65]


def test_first_hit_endpoints_and_strict_equality():
    for day in (64, 376):
        with pytest.raises(ValueError):
            runner.endpoint(np.array([day]))
    category, loss = runner.endpoint(np.array([65, 125, 126, 250, 251, -1]))
    assert category.tolist() == ["PRE_ONSET", "PRE_ONSET", "USEFUL", "USEFUL", "LATE", "NONE"]
    assert loss.tolist() == [125, 125, 1, 125, 125, 125]
    w = np.full((3, LENGTH), np.nan)
    w[:, 64:] = 0.
    w[0, 129], w[1, 129], w[2, 63] = 1., np.nextafter(1., 2.), 5.
    assert runner.first_hit(w, 1.).tolist() == [-1, 130, -1]


def test_calibration_uses_row_maxima_and_composite_cutoff():
    w = np.full((3, LENGTH), np.nan)
    w[:, 64:] = 0.
    w[:, 200] = [1., 2., 3.]
    w[:, 63] = 99.
    np.testing.assert_array_equal(runner.row_maxima(w), [1., 2., 3.])
    maxima = {s: np.arange(40.) + 10 * i for i, s in enumerate(ia1.NUISANCES)}
    threshold, k, per = runner.composite_cutoff(maxima)
    assert per == {s: strict_cutoff(m, .05)[0] for s, m in maxima.items()}
    assert k == 39 and threshold == 68. == max(per.values())


def test_deterministic_positive_null_and_endpoint_controls():
    first, second = runner.controls(), runner.controls()
    assert first == second and all(first.values())


def test_epochs_separate_disjoint_from_dependent_windows():
    complete = np.ones(900, dtype=bool)
    complete[400] = False
    candidates, disjoint = runner.epochs(complete, 0, 900)
    assert len(candidates) == 151 and disjoint == [0, 401]
    assert runner.epochs(complete, 0, 374)[1] == []


def test_seal_guards(tmp_path):
    for path in (None, tmp_path / "none.json"):
        with pytest.raises(runner.SealError, match="MISSING_SEAL"):
            runner.require_seal(path, 11, 2)
    with pytest.raises(runner.SealError, match="FAILED_SEAL"):
        runner.require_seal(_seal(tmp_path, status="FAIL"), 11, 2)
    with pytest.raises(runner.SealError, match="STALE_SEAL"):
        runner.require_seal(_seal(tmp_path, design_hash="0" * 64), 11, 2)
    for namespace, fit_id, used in ((10, 2, ()), (11, 1, ()), (11, 2, [(12, 2)])):
        with pytest.raises(runner.SealError, match="REUSED"):
            runner.require_seal(_seal(tmp_path), namespace, fit_id, used)
    assert runner.require_seal(_seal(tmp_path), 11, 2)["namespace"] == 10


def test_calendar_and_authorization_guards(tmp_path):
    assert runner.load_authorization(None, "INVENTORY") == (None, "BLOCKED_NO_AUTHORIZATION")
    assert runner.load_authorization(_manifest(tmp_path, scopes=[]), "INVENTORY")[1] == "BLOCKED_SCOPE_NOT_AUTHORIZED"
    assert runner.load_authorization(_manifest(tmp_path, last_date="2020-01-02"), "INVENTORY")[1] == (
        "BLOCKED_POST_2019_DATE")
    assert runner.load_authorization(_manifest(tmp_path, date_bounds=["2008-01-01"]), "INVENTORY")[1] == (
        "BLOCKED_DATE_CONTRACT_MISMATCH")
    panel = tmp_path / "panel"
    panel.mkdir()
    with pytest.raises(ValueError, match="BLOCKED_NO_AUTHORIZATION"):
        runner.main(["--mode", "inventory", "--output", str(tmp_path / "inv"), "--source-dir", str(panel)])
    with pytest.raises(ValueError, match="BLOCKED_POST_2019_DATE"):
        runner.main(["--mode", "inventory", "--output", str(tmp_path / "inv"), "--source-dir", str(panel),
                     "--authorization", str(_manifest(tmp_path, last_date="2021-06-30"))])
    assert not (tmp_path / "inv").exists()
    native = tmp_path / "native"
    assert runner.main(["--mode", "native-descriptive", "--output", str(native), "--source-dir", str(panel),
                        "--authorization", str(_manifest(tmp_path))]) == 0
    assert "BLOCKED_NO_INDEPENDENT_CALIBRATION" in (native / "STATUS.md").read_text()
    assert "No source data accessed" in (native / "SOURCE_ACCESS.md").read_text()


def test_dev_seal_then_pilot_and_evaluate_guards(tmp_path):
    keys = ["--seed", "1", "--fit-id"]
    assert runner.main(["--mode", "dev", "--output", str(tmp_path / "dev"), "--namespace", "10", *keys, "1",
                        "--n-dev", "3"]) == 0
    seal = str(tmp_path / "dev" / "SEAL.json")
    with pytest.raises(runner.SealError, match="MISSING_SEAL"):
        runner.main(["--mode", "pilot", "--output", str(tmp_path / "p0"), "--namespace", "11", *keys, "2"])
    with pytest.raises(runner.SealError, match="REUSED"):
        runner.main(["--mode", "pilot", "--output", str(tmp_path / "p0"), "--namespace", "10", *keys, "2",
                     "--seal", seal])
    pilot = tmp_path / "pilot"
    assert runner.main(["--mode", "pilot", "--output", str(pilot), "--namespace", "11", *keys, "2", "--seal", seal,
                        "--n-cal", "8", "--n-hold", "8", "--n-alt", "3"]) == 0
    for name in ("RISK.csv", "OUTCOMES.csv", "PAIRED.csv", "COST.csv", "NEXT.csv", "DESIGN.json",
                 "SOURCE_ACCESS.md", "STATUS.md", "REPORT.md"):
        assert (pilot / name).is_file()
    paired = pd.read_csv(pilot / "PAIRED.csv", float_precision="round_trip")
    assert paired["primary"].sum() == 1 and not (paired["arm"] == runner.ORACLE).any()
    assert {"SIGN_FIT", "KENDALL64"} <= set(paired["arm"])
    assert "COMMON_NOMINAL_ONLY" in (pilot / "STATUS.md").read_text()
    outcomes = pd.read_csv(pilot / "OUTCOMES.csv", float_precision="round_trip")
    counts = outcomes[["count_useful", "count_pre_onset", "count_late", "count_none"]].sum(axis=1)
    assert (counts == outcomes["n_first_hits"]).all() and (outcomes["n_first_hits"] == 3 * 2).all()
    cal = pd.read_csv(pilot / "RISK.csv", float_precision="round_trip").query("role == 'CAL'")
    assert set(cal["binding_stratum"]) <= set(runner.NULL_STRATA)
    assert (cal["binding_tie_rule"] == runner.TIE_RULE).all()
    assert "Reevaluation is gated" in (pilot / "REPORT.md").read_text()
    with pytest.raises(runner.SealError, match="MISSING_PILOT_DESIGN"):
        runner.main(["--mode", "evaluate", "--output", str(tmp_path / "e"), "--namespace", "12", *keys, "3",
                     "--seal", seal])
    with pytest.raises(runner.SealError, match="REUSED"):
        runner.main(["--mode", "evaluate", "--output", str(tmp_path / "e"), "--namespace", "11", *keys, "3",
                     "--seal", seal, "--pilot-design", str(pilot / "DESIGN.json")])


def test_inventory_is_metadata_only(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "_public_d1_inputs", _forbid)
    monkeypatch.setattr(np, "load", _forbid)
    args = ["--mode", "inventory", "--authorization", str(_manifest(tmp_path)), "--inventory-csv",
            str(_inventory_csv(tmp_path))]
    out = tmp_path / "inv"
    assert runner.main(["--output", str(out), *args]) == 0
    table = pd.read_csv(out / "INVENTORY.csv", float_precision="round_trip")
    assert table.columns.tolist() == list(runner.D1_SCHEMA) and table["role"].tolist() == list(runner.D1_ROLES)
    assert table["disjoint_epoch_375"].tolist() == [3, 1, 1, 1]
    assert table["candidate_epoch_375"].tolist() == [824, 317, 64, 64]
    assert table["sessions"].tolist() == [1259, 691, 438, 438]
    assert table["complete_observations"].tolist() == [1255, 691, 438, 438]
    assert "panel was not opened" in (out / "SOURCE_ACCESS.md").read_text()
    assert "dependent overlapping candidate starts" in (out / "REPORT.md").read_text()
    with pytest.raises(ValueError, match="BLOCKED_INVENTORY_IS_METADATA_ONLY"):
        runner.main(["--output", str(tmp_path / "inv2"), *args, "--source-dir", str(tmp_path)])
    with pytest.raises(ValueError, match="BLOCKED_NO_INVENTORY_CSV"):
        runner.main(["--output", str(tmp_path / "inv3"), *args[:4]])
    assert not (tmp_path / "inv2").exists() and not (tmp_path / "inv3").exists()
    with pytest.raises(ValueError, match="BLOCKED_INVENTORY_ABOVE_DATE_CEILING"):
        runner.validate_inventory(_inventory_csv(tmp_path), "2019-06-30")
    with pytest.raises(ValueError, match="BLOCKED_MALFORMED_DATE_CEILING"):
        runner.validate_inventory(_inventory_csv(tmp_path), "NaT")


@pytest.mark.parametrize("row, column, value, code", [
    (2, 2, "NaT", "BLOCKED_INVENTORY_DATE_NAT_OR_MALFORMED"),
    (2, 1, "", "BLOCKED_INVENTORY_DATE_NAT_OR_MALFORMED"),
    (3, 2, "2020-01-02", "BLOCKED_INVENTORY_ABOVE_DATE_CEILING"),
    (1, 1, "2012-12-31", "BLOCKED_INVENTORY_DATE_OUTSIDE_CONTRACT"),
    (0, 0, "CAL", "BLOCKED_INVENTORY_ROLES"),
    (2, 3, "0", "BLOCKED_INVENTORY_SESSION_COUNTS"),
    (2, 5, "600", "BLOCKED_INVENTORY_SESSION_COUNTS"),
    (2, 4, "1.5", "BLOCKED_INVENTORY_COUNTS_NOT_INTEGER"),
    (2, 6, "2", "BLOCKED_INVENTORY_EPOCH_COUNTS"),
    (2, 7, "0", "BLOCKED_INVENTORY_EPOCH_COUNTS"),
    (2, 7, "65", "BLOCKED_INVENTORY_EPOCH_COUNTS"),
    (3, 7, "65", "BLOCKED_INVENTORY_EPOCH_COUNTS"),
    (1, 7, "318", "BLOCKED_INVENTORY_EPOCH_COUNTS"),
    (0, 6, "4", "BLOCKED_INVENTORY_EPOCH_COUNTS"),
    (0, 3, "65", "BLOCKED_INVENTORY_SESSION_COUNTS"),
    (2, 4, "437", "BLOCKED_INVENTORY_SESSION_COUNTS"),
])
def test_inventory_metadata_guards(tmp_path, row, column, value, code):
    rows = [list(r) for r in INVENTORY_ROWS]
    rows[row][column] = value
    with pytest.raises(ValueError, match=code):
        runner.validate_inventory(_inventory_csv(tmp_path, rows), "2019-12-31")


def test_inventory_counts_are_post_embargo(tmp_path):
    table = runner.validate_inventory(_inventory_csv(tmp_path), "2019-12-31").set_index("role")
    assert table["embargo_sessions"].tolist() == [0, 65, 65, 65]
    hold = table.loc["HOLD"]
    assert (hold["first_day"], hold["last_day"]) == ("2016-04-07", "2017-12-29")
    assert (int(hold["sessions"]), int(hold["complete_observations"])) == (438, 438)
    assert table["candidate_epoch_375"].tolist() == [824, 317, 64, 64]
    assert table["disjoint_epoch_375"].tolist() == [3, 1, 1, 1]
    # 438 post-embargo sessions admit at most 438 - LENGTH + 1 = 64 candidate starts; 65 must be rejected.
    assert 438 - LENGTH + 1 == 64
    for role in ("HOLD", "ALT"):
        rows = [list(r) for r in INVENTORY_ROWS]
        rows[runner.D1_ROLES.index(role)][7] = "65"
        with pytest.raises(ValueError, match="BLOCKED_INVENTORY_EPOCH_COUNTS"):
            runner.validate_inventory(_inventory_csv(tmp_path, rows), "2019-12-31")


def test_malformed_authorization_is_blocked(tmp_path):
    bad = tmp_path / "bad.json"
    for text in ("{not json", "[]", json.dumps(dict(source="D1", scopes="INVENTORY"))):
        bad.write_text(text)
        assert runner.load_authorization(bad, "INVENTORY")[1] == "BLOCKED_MALFORMED_AUTHORIZATION"
    for last_date in ("NaT", "2019-1-31", 20191231, None):
        assert runner.load_authorization(_manifest(tmp_path, last_date=last_date), "INVENTORY")[1] == (
            "BLOCKED_MALFORMED_DATE_CEILING")
    assert runner.calibration_support(tmp_path, [.4]) is None


def test_native_guards_run_before_returns(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "_public_d1_inputs", _forbid)
    panel = _panel(tmp_path)
    cases = ((dict(last_date="2018-12-31"), 5., "BLOCKED_CALENDAR_ABOVE_DATE_CEILING", "Calendar only"),
             (dict(), math.nan, "BLOCKED_NONFINITE_CUTOFF", "No source data accessed"),
             (dict(), math.inf, "BLOCKED_NONFINITE_CUTOFF", "No source data accessed"))
    for i, (overrides, threshold, code, access) in enumerate(cases):
        case = tmp_path / f"case{i}"
        case.mkdir()
        out = case / "native"
        assert runner.main(["--mode", "native-descriptive", "--output", str(out), "--source-dir", str(panel),
                            "--authorization", str(_manifest(case, **overrides)),
                            "--calibration", str(_calibration(case, threshold))]) == 0
        assert code in (out / "STATUS.md").read_text()
        assert access in (out / "SOURCE_ACCESS.md").read_text()
    nat = tmp_path / "nat"
    nat.mkdir()
    assert runner.calendar_guard(_panel(nat, nat=True), "2019-12-31") == "BLOCKED_CALENDAR_NAT"
    assert runner.calendar_guard(panel, "2019-12-31") is None
    assert runner.calendar_guard(panel, "NaT") == "BLOCKED_MALFORMED_DATE_CEILING"


def test_native_aggregate_has_no_individual_first_hit_day(tmp_path):
    out = tmp_path / "native"
    assert runner.main(["--mode", "native-descriptive", "--output", str(out), "--source-dir", str(_panel(tmp_path)),
                        "--authorization", str(_manifest(tmp_path)),
                        "--calibration", str(_calibration(tmp_path))]) == 0
    assert "NATIVE_ALARM_BURDEN" in (out / "STATUS.md").read_text()
    assert "Public D1 panel" in (out / "SOURCE_ACCESS.md").read_text()
    table = pd.read_csv(out / "OUTCOMES.csv", float_precision="round_trip")
    assert "first_hit_day" not in table.columns and table["arm"].tolist() == list(runner.ARMS)
    assert (table["alarm_days"] <= table["scored_days"]).all()


def test_alt_outcome_counts_delay_and_cal_binding_stratum():
    alt = {}
    for arm in runner.ALL_ARMS:
        alt[(0, "CLEAN", arm)] = np.array([130, 70, -1])
        alt[(1, "CLEAN", arm)] = np.array([126, 300, 250])
    outcomes, paired = runner.alt_rows(.4, "WEAK", "CLEAN", alt, 3)
    row = outcomes[0]
    assert (row["count_useful"], row["count_pre_onset"], row["count_late"], row["count_none"]) == (3, 1, 1, 1)
    assert row["n_first_hits"] == 6 and row["recall"] == .5
    assert row["mean_useful_delay_given_useful"] == pytest.approx(131 / 3)
    assert row["capped_mean_loss"] == pytest.approx((3 + 125 + 125) / 3)
    assert {p["outcome"] for p in paired} == {"CAPPED_LOSS", "RECALL"}
    none = {k: np.full(3, -1) for k in alt}
    assert math.isnan(runner.alt_rows(.4, "WEAK", "CLEAN", none, 3)[0][0]["mean_useful_delay_given_useful"])
    maxima = {s: np.arange(40.) + 10 * i for i, s in enumerate(ia1.NUISANCES)}
    assert runner.binding_stratum(runner.composite_cutoff(maxima)[2]) == ("OFFSET_MINUS_0_12", ["OFFSET_MINUS_0_12"])
    tied = {s: np.arange(40.) for s in ia1.NUISANCES}
    assert runner.binding_stratum(runner.composite_cutoff(tied)[2]) == ("CLEAN", list(ia1.NUISANCES))


def test_alpha_label_and_gated_pilot_report():
    primary = dict(outcome="CAPPED_LOSS", primary=True, estimate=1., lower=0., upper=2., within_0_01=False)
    risk = [dict(arm="KENDALL64", rho0=.4, stratum="CLEAN", risk_over_0_07=True)]
    for within, label in ((True, "AT_ATTAINED_COMPARABLE_RISK"), (False, "COMMON_NOMINAL_ONLY")):
        hold = dict(outcome="HOLD_RISK", primary=False, within_0_01=within)
        alpha, rows, report = runner.summarize("pilot", risk, [hold, primary])
        assert alpha == label and f"Alpha status: {label}." in report and "KENDALL64@0.4/CLEAN" in report
        assert "Reevaluation is gated" in report
        assert dict((r["item"], r["value"]) for r in rows)["NEXT"].startswith("EVALUATE_GATED")
    assert "gated" not in runner.summarize("evaluate", risk, [hold, primary])[2]
