"""Focused B07 checks on one synthetic B03 study; run `python -m pytest` from the root.

The first hits are drawn, not scored. The seal, both tables and the first-hit file come from the
B03 writers at the declared base IDs, so no cache, encoder or score is needed.
"""
import json
from dataclasses import asdict
from itertools import product

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b07 as b07
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import ALT, CLEAN, HOLD, TICKS
from experiments.masked_night_monitor import MEAN_BANK, STRATA, Threshold
from experiments.masked_night_reconstruction import JEPA

N_CAL, Z95 = 512, 1.959963984540054
CONSTANT = (risk.PCA, b07.ACCUMULATED[1], CLEAN, 0.025)
READ = {
    r0.LOSS: lambda hits: np.where((hits >= 126) & (hits <= 250), hits - 125.0, 125.0),
    r0.USEFUL: lambda hits: (hits >= 126) & (hits <= 250),
    r0.PREALARM: lambda hits: (hits > 0) & (hits < 126)}
# First hits of three bases and two signs, in the order of b07.ARMS.
FOUR = (
    np.array([[130, 140], [65, 132], [251, -1]]), np.array([[135, 135], [185, 185], [-1, 238]]),
    np.array([[126, 126], [129, 129], [134, 134]]), np.array([[128, 128], [127, 127], [134, 134]]))


def put(name, row, **values):
    """Change that sets columns of one row of one input table."""
    def change(tables):
        for column, value in values.items():
            tables[name].loc[row, column] = value
    return change


def take(name, select):
    """Change that keeps the rows of one input table at select(all positions)."""
    def change(tables):
        table = tables[name]
        tables[name] = table.iloc[select(list(range(len(table))))]
    return change


REFUSED = [
    ("HOLD table onset_tick is", put("hold", 0, onset_tick=127)),
    ("ALT table onset_tick is", put("alt", 0, onset_tick=127)),
    ("ALT table seal_sha256 is", put("alt", 0, seal_sha256="f" * 64)),
    ("ALT table role is", put("alt", 0, role=HOLD)),
    ("ALT table rank_level is", put("alt", 0, rank_level=0.05)),
    ("ALT table boundary is", put("alt", 0, boundary=123.0)),
    ("ALT table transform_sha256 is", put("alt", 0, transform_sha256="other")),
    ("ALT table hold_risk_base_any is", put("alt", 0, hold_risk_base_any=0.9)),
    ("HOLD table hold_risk_sign_mean is", put("hold", 0, hold_risk_sign_mean=0.9)),
    ("ALT table mean_loss is", put("alt", 0, mean_loss=1.0)),
    ("ALT table rows is", take("alt", lambda rows: rows[1:])),
    ("ALT table ARM keys is", put("alt", 0, view="other")),
    ("1 repeated, 0 missing, 0 foreign", take("hits", lambda rows: [0, *rows])),
    ("0 repeated, 1 missing, 0 foreign", take("hits", lambda rows: rows[1:])),
    ("0 repeated, 1 missing, 1 foreign", put("hits", 0, base_id=10 ** 9)),
    ("1 repeated, 1 missing, 0 foreign", put("hits", 1, sign=b01.SIGNS[0])),
    ("base and sign order", take("hits", lambda rows: [1, 0, *rows[2:]])),
    ("base and sign order", take("hits", lambda rows: [2, 3, 0, 1, *rows[4:]])),
    ("invalid trace", put("hits", 0, status=risk.PATH_INVALID)),
    ("whole ticks from 65", put("hits", 0, status=risk.ALARM, first_hit=64, loss=125.0)),
    ("original clock", put("hits", 0, status=risk.ALARM, first_hit=130, loss=6.0)),
    ("original clock", put("hits", 0, loss=np.inf))]


def make_seal():
    """Seal of the current design with arbitrary lineage and cutoffs."""
    cuts = []
    for index, (view, detector, alpha) in enumerate(product(b03.VIEWS, b03.DETECTORS, b03.ALPHAS)):
        boundary, level = 2.0 + index / 7, int(alpha * (N_CAL + 1)) / (N_CAL + 1)
        cut = Threshold(
            boundary, alpha, level, (CLEAN,), dict(zip(STRATA, (boundary, boundary - 0.5))),
            N_CAL, TICKS)
        cuts.append({"view": view, "detector": detector, "cut": asdict(cut)})
    body = b03._plain({
        "design": b03.design(), "cuts": cuts,
        "lineage": {"source": {name: f"toy {name}" for name in b02.SOURCE},
                    "views": {view: {"state_sha256": f"{view} state"} for view in b03.VIEWS}},
        "transforms": {view: {"transform_sha256": f"{view} transform", "n_active": 8}
                       for view in b03.VIEWS}})
    return {**body, "seal_sha256": risk._json_sha256(body)}


def manifests(role):
    """{stratum: manifest fields that the B03 tables read} of one declared pair."""
    found = {}
    for stratum, name in zip(STRATA, b03.PAIRS[role]):
        cohort = b03.COHORTS[name]
        found[stratum] = {
            "role": role, "target": cohort.target, "kl_alt_null": b01.KL if role == ALT else None,
            "code_commit": "c" * 40, "input_sha256": f"{name} input",
            "prefix_sha256": f"{role} prefix",
            "base_range": [cohort.key.first, cohort.key.first + cohort.key.n_base],
            "views": {view: {"codes_sha256": f"{name} {view} codes"} for view in b03.VIEWS}}
    return found


def draw(rng, role, share):
    """{key: (base, sign) first hits} of every arm, where a path alarms with probability share."""
    shape = b03.COHORTS[b03.PAIRS[role][0]].key.n_base, len(b01.SIGNS)
    return {key: np.where(rng.random(shape) < share, rng.integers(65, TICKS + 1, shape), -1)
            for key in b03.KEYS}


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    """Seal path, the three B03 tables and the ALT first hits, with one constant interaction."""
    out, rng = tmp_path_factory.mktemp("b03"), np.random.default_rng(20261227)
    b03.write_seal(make_seal(), out / "seal.json")
    sealed, found = b03.read_seal(out / "seal.json"), draw(rng, ALT, 0.8)
    comparator, detector, *place = CONSTANT
    for view, score, tick in ((JEPA, detector, 130), (comparator, detector, 133),
                              (JEPA, MEAN_BANK, 140), (comparator, MEAN_BANK, 140)):
        found[(view, score, *place)][:] = tick
    hold = b03.build_table(HOLD, sealed, manifests(HOLD), draw(rng, HOLD, 0.03))
    e0.publish(hold.copy(), out / "hold.csv")
    risks, _ = b03.read_hold(out / "hold.csv", sealed)
    alt = b03.build_table(ALT, sealed, manifests(ALT), found, risks=risks)
    return {"seal": out / "seal.json", "hold": hold, "alt": alt, "found": found,
            "hits": b03.base_table(sealed, manifests(ALT), found)}


def argv(out, seal):
    """Command line over the files in out."""
    files = {"hold-table": "hold", "alt-table": "alt", "base-hits": "hits", "output": "b07"}
    return ["--seal", str(seal), *(part for option, name in files.items()
                                   for part in (f"--{option}", str(out / f"{name}.csv")))]


def run(out, study, change=None, **links):
    """Write the linked B03 files after one change, then run B07 on them."""
    tables = {name: study[name].copy() for name in ("hold", "alt", "hits")}
    if change is not None:
        change(tables)
    digests = {"hold_csv_sha256": e0.publish(tables["hold"], out / "hold.csv"),
               "base_csv_sha256": e0.publish(tables["hits"], out / "hits.csv"), **links}
    e0.publish(tables["alt"].assign(**digests), out / "alt.csv")
    return b07.main(argv(out, study["seal"]))


def test_four_arm_difference_by_hand():
    """Signs are averaged first, so D is 2, 4 and 6 loss ticks on the three bases."""
    def measure(arms, metric):
        return b07.interaction(*(b03.base_values(ALT, hits)[metric] for hits in arms))

    loss = measure(FOUR, r0.LOSS)
    assert (loss["delta"], loss["n_pairs"], loss["n_positive"]) == (4.0, 3, 3)
    assert (loss["accumulated_delta"], loss["two_window_delta"]) == (4.0, 0.0)
    assert loss["se"] == pytest.approx(2 / 3 ** 0.5)
    assert loss["hi95"] - 4.0 == pytest.approx(Z95 * loss["se"])
    useful, prealarm = (measure(FOUR, metric) for metric in (r0.USEFUL, r0.PREALARM))
    assert (useful["delta"], useful["n_negative"]) == (pytest.approx(-1 / 3), 2)
    assert (prealarm["delta"], prealarm["n_zero"]) == (pytest.approx(1 / 6), 2)
    first, *rest = FOUR
    assert measure((first[:, ::-1], *rest), r0.LOSS) == loss
    moved = measure((first[::-1], *rest), r0.LOSS)
    assert moved["delta"] == pytest.approx(4.0) and moved["se"] > 10 * loss["se"]


def test_a_constant_interaction_keeps_its_sign_without_an_interval():
    """A degenerate contrast is reported, not dropped, and a nonfinite arm is refused."""
    found = b07.interaction(*(np.full(4, value) for value in (5.0, 8.0, 15.0, 15.0)))
    assert (found["delta"], found["n_negative"], found["n_pairs"]) == (-3.0, 4, 4)
    assert found["se"] is found["lo95"] is found["hi95"] is None
    assert found["interval"] == "DEGENERATE_NO_INTERVAL"
    with pytest.raises(ValueError, match="finite"):
        b07.interaction(np.array([np.nan, 1.0]), *np.zeros((3, 2)))


def test_complete_study(study, tmp_path):
    """Every row agrees with a direct computation from the drawn first hits."""
    assert run(tmp_path, study) == 0
    table = pd.read_csv(tmp_path / "b07.csv", float_precision="round_trip")
    names = "reference_view", "accumulated", "condition", "alpha", "metric"
    assert list(table) == list(b07.COLUMNS) and "base_id" not in table
    assert list(zip(*(table[name] for name in names))) == list(product(
        b07.COMPARATORS, b07.ACCUMULATED, STRATA, b03.ALPHAS, READ))
    held = dict(zip(b03.KEYS, study["hold"].to_dict("records")))
    cuts = b03.read_seal(study["seal"]).cuts
    for row in table.to_dict("records"):
        place, four = (row["condition"], row["alpha"]), []
        sides = product((row["accumulated"], MEAN_BANK), (JEPA, row["reference_view"]))
        for arm, (detector, view) in zip(b07.ARMS, sides):
            key = (view, detector, *place)
            four.append(READ[row["metric"]](study["found"][key]).mean(axis=1))
            expected = [four[-1].mean(), cuts[view, detector, row["alpha"]].boundary,
                        *(held[key][name] for name in b03.RISK)]
            found = [row[f"{arm}_{name}"] for name in ("mean", "boundary", *b03.RISK)]
            assert found == pytest.approx(expected)
        change = four[0] - four[1] - four[2] + four[3]
        delta, se = change.mean(), change.std(ddof=1) / 128 ** 0.5
        assert row["n_pairs"] == 128 and row["delta"] == pytest.approx(delta)
        if (row["reference_view"], row["accumulated"], *place) == CONSTANT:
            assert np.isnan(row["se"]) and row["interval"] == "DEGENERATE_NO_INTERVAL"
        else:
            assert [row["se"], row["lo95"], row["hi95"]] == pytest.approx(
                [se, delta - Z95 * se, delta + Z95 * se])
    for column, name in (("hold_csv_sha256", "hold"), ("alt_csv_sha256", "alt"),
                         ("base_csv_sha256", "hits")):
        assert set(table[column]) == {e0._sha256((tmp_path / f"{name}.csv").read_bytes())}
    with pytest.raises(FileExistsError):
        b07.main(argv(tmp_path, study["seal"]))


@pytest.mark.parametrize("message, change", REFUSED)
def test_a_changed_study_is_refused(study, tmp_path, message, change):
    """A shifted clock, rank, risk, reading or key publishes nothing, even with new digests."""
    with pytest.raises(ValueError, match=message):
        run(tmp_path, study, change)
    assert not (tmp_path / "b07.csv").exists()


@pytest.mark.parametrize("column", ["hold_csv_sha256", "base_csv_sha256"])
def test_a_broken_link_is_refused(study, tmp_path, column):
    """ALT must name the exact HOLD and first-hit files."""
    with pytest.raises(ValueError, match=f"ALT table {column} is"):
        run(tmp_path, study, **{column: "f" * 64})
    assert not (tmp_path / "b07.csv").exists()


def test_a_changed_seal_is_refused(study, tmp_path):
    """A cutoff that moved after sealing is refused before any table is read."""
    seal = json.loads(study["seal"].read_text())
    seal["cuts"][0]["cut"]["boundary"] += 1.0
    (tmp_path / "seal.json").write_text(json.dumps(seal))
    with pytest.raises(ValueError, match="seal sha256 is"):
        b07.main(argv(tmp_path, tmp_path / "seal.json"))
