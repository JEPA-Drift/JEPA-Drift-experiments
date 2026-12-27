"""F28-I06: stable unit-stake factors, exact witness, accepted mixture, causality, roles, strict CAL and DEV gate."""
import ast
import json
import shutil
from decimal import Decimal, localcontext
from itertools import groupby, product
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from experiments import dec28_ia_f28_i06 as run
from jepadrift.monitors import odd_feature_bet as bet
from jepadrift.monitors.cusum import cusum_max_bilateral
from jepadrift.monitors.eprocess import log_betting_eprocess

SMALL = dict(ROOT=11, REPEATS=1, SIZES=dict(DEV_NULL=4, DEV_ALT=2, CAL=20, HOLD=6, ALT=3))


@pytest.fixture(scope="module")
def noise():
    """Innovations of three DEV bases at the declared root; no test opens a final role there."""
    return run.innovations("DEV_NULL", range(3))


def exact_log_factor(stake, projection):
    """log(1 + stake * tanh(projection)) in 60-digit decimal arithmetic."""
    with localcontext() as context:
        context.prec = 60
        stake, decay = Decimal(stake), (Decimal(-2) * Decimal(projection)).exp()
        return float(((1 + stake + (1 - stake) * decay) / (1 + decay)).ln())


def factor(stake, projections):
    """(n,) module log factors of scalar features under a unit direction."""
    return bet.log_odd_bet_factors(np.reshape(projections, (1, -1, 1)), (1.0,), stake)[0]


def recorded(arguments, code=0):
    """Draws and saved files in order of one command-line run at the test root and sizes."""
    events, draw, export, write = [], run.generator, run.save_fair_csv, run.write_json
    with pytest.MonkeyPatch.context() as patch:
        for name, value in SMALL.items():
            patch.setattr(run, name, value)
        patch.setattr(run, "generator", lambda *key: events.append(f"draw {key[0]}") or draw(*key))
        patch.setattr(run, "save_fair_csv", lambda rows, path: events.append(path.stem) or export(rows, path))
        patch.setattr(run, "write_json", lambda path, record: events.append(path.stem) or write(path, record))
        assert run.main(arguments) == code
    return [event for event, _ in groupby(events)]


def pilot_arguments(binding, output, digest=None, seconds="1e6"):
    """Pilot arguments that the gate accepts unless one of them is overridden."""
    return ["pilot", "--output", str(output), "--binding", str(binding), "--binding-sha256",
            digest or run.file_digest(binding), "--max-seconds", seconds]


@pytest.fixture(scope="module")
def gated(tmp_path_factory):
    """(DEV events, pilot events, BINDING path, {table: frame}) of one tiny gated study."""
    root = tmp_path_factory.mktemp("f28_i06")
    binding = root / "dev" / "BINDING.json"
    probed = recorded(["dev", "--output", str(binding.parent)])
    drawn = recorded(pilot_arguments(binding, root / "pilot"))
    return probed, drawn, binding, {
        path.stem: pd.read_csv(path, float_precision="round_trip") for path in root.glob("*/*.csv")}


def test_the_module_imports_only_numpy_and_the_standard_library():
    """The production module has no other dependency."""
    tree = ast.parse(Path(bet.__file__).read_text())
    found = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    found |= {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
    assert found == {"numpy", "types"}


def test_factor_identities_at_zero_opposite_signs_and_unit_stakes():
    """Zero stakes or projections give exactly one, opposite factors sum to two, and unit stakes give the I09 factor."""
    grid = np.linspace(-4.0, 4.0, 41)
    assert not factor(0.0, grid).any()
    for stake in (0.3, 1.0):
        assert not factor(stake, np.zeros(3)).any() and not factor(-stake, np.zeros(3)).any()
        np.testing.assert_array_equal(factor(-stake, grid), factor(stake, -grid))
        np.testing.assert_allclose(np.exp(factor(stake, grid)) + np.exp(factor(-stake, grid)), 2.0, rtol=1e-13)
    rows, a = np.random.default_rng(3).standard_normal((2, 30, 2)), np.array([3.0, -2.0])
    for stake in (1.0, -1.0):
        legacy = run.center.i09.log_factor(rows, (0.0, 0.0), stake * a, 0.0)
        np.testing.assert_allclose(bet.log_odd_bet_factors(rows, a, stake), legacy, rtol=0.0, atol=1e-12)
    bets = np.random.default_rng(4).uniform(-0.9, 0.9, (2, 30))
    found = np.cumsum(bet.log_odd_bet_factors(rows, a, bets), axis=1)
    np.testing.assert_allclose(found, log_betting_eprocess(np.tanh(rows @ a), bets), rtol=0.0, atol=1e-10)


@pytest.mark.parametrize("stake", [1.0, -1.0, 1.0 - 2.0 ** -53, -0.75, 1e-12])
def test_log_factors_are_stable_in_both_tails(stake):
    """Factors match 60-digit arithmetic from tiny to saturated projections, unit stakes included."""
    projections = [-400.0, -40.0, -18.0, -0.6, -1e-9, 1e-9, 0.6, 18.0, 40.0, 400.0]
    expected = [exact_log_factor(stake, projection) for projection in projections]
    np.testing.assert_allclose(factor(stake, projections), expected, rtol=1e-12, atol=0.0)


def test_the_contract_refuses_other_shapes_stakes_and_values():
    """Each declared shape is accepted; other shapes, stakes beyond one and nonfinite inputs or factors are refused."""
    z = np.ones((2, 5, 3))
    accepted = (
        (np.ones(3), 0.5), (np.ones((5, 3)), np.ones(5)), (np.ones((2, 5, 3)), -np.ones((2, 5))))
    for directions, stakes in accepted:
        assert bet.log_odd_bet_factors(z, directions, stakes).shape == (2, 5)
    refused = (
        (z[0], np.ones(3), 0.5), (z, np.ones(2), 0.5), (z, np.ones((2, 3)), 0.5), (z, np.ones(3), np.ones(2)),
        (z, np.ones(3), np.nextafter(1.0, 2.0)), (z, np.ones(3), np.nan), (z * np.inf, np.ones(3), 0.5),
        (z * 1e200, np.full(3, 1e200), 0.5), (z * -4e307, np.ones(3), 1.0))
    for arguments in refused:
        with pytest.raises(ValueError):
            bet.log_odd_bet_factors(*arguments)


def test_the_two_point_witness_is_exact_and_needs_oddness_and_predictability(monkeypatch):
    """Every past gives factor mean one, the capital keeps mean one, a same-day stake fails, an even feature stops."""
    table = pd.DataFrame(run.witness_rows())
    exact = table[table["claim"] == run.MEAN_ONE]
    assert (len(table), len(exact), exact["n_pasts"].max()) == (15, 14, 8)
    np.testing.assert_allclose(exact[["smallest_mean", "largest_mean"]], 1.0, rtol=0.0, atol=1e-12)
    assert table["quantity"].iloc[-1] == "SAME_DAY_STAKE_CONTROL" and table["smallest_mean"].iloc[-1] > 1.5
    assert np.unique(run.stakes(run.witness_innovations())[:, 66]).size == 2
    run.require_witness(run.witness_rows())
    monkeypatch.setattr(run, "odd_features", np.abs)
    with pytest.raises(RuntimeError, match="CONDITIONAL_FACTOR"):
        run.require_witness(run.witness_rows())


def test_the_capital_is_the_accepted_complete_start_and_sign_mixture(noise):
    """The path equals the IA-CENTER mixture and 32 direct products; unopened mass is one and reflection keeps it."""
    r = run.centred_innovations(run.observe(noise))
    factors, path = run.log_factors(r), run.complete_capital(r)
    np.testing.assert_array_equal(path, run.center.capital_paths(factors)[run.center.TWO_SIDED])
    direct = np.zeros_like(path)
    for start, values in product(run.e0.START_DAYS, factors.values()):
        active = np.where(np.arange(1, run.LENGTH + 1) >= start, values, 0.0)
        direct += np.exp(np.cumsum(active, axis=1)) / 32.0
    np.testing.assert_allclose(np.exp(path), direct, rtol=1e-10)
    np.testing.assert_allclose(path[:, :65], 0.0, rtol=0.0, atol=1e-12)
    np.testing.assert_allclose(run.complete_capital(-r), path, rtol=0.0, atol=1e-10)
    table = pd.DataFrame(run.capital_rows())
    assert (table["initial_capital_total"] == 1.0).all()
    assert table["initial_capital_unopened"].iloc[[0, -1]].tolist() == [1.0, 0.0]


def test_page_is_the_scalar_bilateral_cusum_of_the_same_feature(noise):
    """The Page maximum from day 65 equals the scalar bilateral CUSUM of the working projection."""
    z, shift = run.odd_features(noise), np.array(run.WORKING_SHIFT)
    path = run.bilateral_page(z)
    assert not path[:, :64].any()
    for stream, values in zip(z @ shift, path):
        assert values.max() == pytest.approx(cusum_max_bilateral(stream[64:], 0.5 * float(shift @ shift)), rel=1e-10)


def test_true_centring_recovers_innovations_and_confines_the_pulse(noise):
    """Centred rows are the innovations plus the signed pulse on days 126..250; the signs share days 1..125."""
    np.testing.assert_allclose(run.centred_innovations(run.observe(noise)), noise, rtol=0.0, atol=1e-12)
    signed = {sign: run.observe(noise, value) for sign, value in run.SIGN_VALUES.items()}
    for sign, value in run.SIGN_VALUES.items():
        moved = run.centred_innovations(signed[sign]) - noise
        moved[:, 125:250] -= value * np.array(run.PULSE)
        np.testing.assert_allclose(moved, 0.0, rtol=0.0, atol=1e-12)
    plus, minus = signed.values()
    np.testing.assert_array_equal(plus[:, :125], minus[:, :125])
    assert not np.allclose(plus[:, 250], minus[:, 250])
    assert np.abs(run.conditional_centre(plus[:, :-1])).min() > 0.0
    assert run.scales().min() > 0.0 and np.ptp(run.scales(), axis=0).min() > 0.0


def test_scores_and_stakes_are_causal(noise):
    """Later rows never move an earlier score, and one innovation moves the stake of the next day only."""
    rows = run.observe(noise)
    later = rows.copy()
    later[:, 200:] += 3.0
    before, after = run.score_paths(rows), run.score_paths(later)
    for score in run.SCORES:
        np.testing.assert_array_equal(after[score][:, :200], before[score][:, :200])
        assert (after[score][:, 200:] != before[score][:, 200:]).any()
    r = noise.copy()
    r[:, 100] += 2.0
    changed = run.stakes(r) != run.stakes(noise)
    assert changed[:, 101].all() and not np.delete(changed, 101, axis=1).any()


def test_roles_have_separate_streams_and_batches_do_not_matter(monkeypatch):
    """Every role and base has its own draw; another batch size keeps the readings and the innovation digest."""
    monkeypatch.setattr(run, "ROOT", 11)
    first = {run.innovations(role, (base,))[0, 0, 0] for role in run.ROLES for base in range(2)}
    assert len(first) == 10 and len(set(run.role_keys().values())) == 5
    whole, digest = run.cohort("DEV_ALT", 5, run.summaries)
    monkeypatch.setattr(run, "BATCH_PATHS", 2)
    parts, again = run.cohort("DEV_ALT", 5, run.summaries)
    assert digest == again
    for key, values in whole.items():
        assert values.shape == (2, 5)
        np.testing.assert_allclose(parts[key], values, rtol=0.0, atol=1e-12)


def test_calibration_is_strict_and_the_lifetime_boundary_is_not():
    """The 512-base cutoff is the 488th maximum; equality alarms at capital 20 and never at a CAL cutoff."""
    peaks = np.random.default_rng(5).permutation(np.arange(512.0))
    assert run.strict_cutoff(peaks, run.ALPHA) == (487.0, 488)
    paths = {score: np.zeros((3, run.LENGTH)) for score in run.SCORES}
    level = float(np.log(20.0))
    paths[run.CAPITAL][:2, 129] = level, np.nextafter(level, 0.0)
    paths[run.PAGE][:2, 129] = 2.0, np.nextafter(2.0, 3.0)
    days = run.reader({run.CAPITAL: level, run.PAGE: 2.0})(paths)
    assert [days[name].tolist() for name in run.PROTOCOLS] == [[130, -1, -1], [-1, -1, -1], [-1, 130, -1]]
    fitted = dict.fromkeys(run.SCORES, (487.0, 488))
    table = run.calibration_rows(fitted, {(score, run.PEAK): peaks[None] for score in run.SCORES})
    assert [row["cal_events"] for row in table] == [509, 24, 24]
    assert [row["cal_at_cutoff"] for row in table] == [0, 1, 1]


def test_the_atom_of_the_epoch_maximum_is_reported():
    """Maxima at the initial value count as the atom within roundoff, apart from exact ties."""
    values = {(score, run.PEAK): np.array([[0.0, 0.0, 1e-16, 0.5]]) for score in run.SCORES}
    values.update({(score, run.FINAL): np.zeros((1, 4)) for score in run.SCORES})
    capital, page = run.maxima_rows("CAL", values)
    assert (capital["max_atom_events"], capital["max_atom_n"], capital["largest_exact_tie"]) == (3, 4, 2)
    assert capital["mean_final_capital"] == 1.0 and np.isnan(page["mean_final_capital"])


def test_tables_keep_denominators_signs_and_attained_risks():
    """Known first hits give the exact classes, losses, delays, paired differences and HOLD columns."""
    quiet, loud = np.full((2, 2), -1), np.array([[130, -1], [130, 70]])
    alt = {run.LIFETIME: quiet, run.CAPITAL_EPOCH: loud, run.PAGE_EPOCH: loud}
    hold = dict.fromkeys(run.PROTOCOLS, np.array([[70, -1, 130, -1]]))
    hold[run.LIFETIME] = np.array([[-1, -1, 130, -1]])
    cuts = dict.fromkeys(run.SCORES, 2.0)
    risk = run.risk_columns(run.hold_rows(cuts, hold))
    power = pd.DataFrame(run.outcome_rows(cuts, alt, risk)).set_index(["protocol", "sign"])
    names = ["n_base", "n_paths", "count_early", "count_useful", "count_late", "count_absent", "capped_loss",
             "mean_useful_delay", "hold_risk_events"]
    assert power.loc[(run.PAGE_EPOCH, "PLUS"), names].tolist() == [2, 2, 0, 1, 0, 1, 65.0, 5.0, 2]
    assert power.loc[(run.PAGE_EPOCH, "BOTH"), names].tolist() == [2, 4, 1, 2, 0, 1, 65.0, 5.0, 2]
    paired = pd.DataFrame(run.paired_rows("ALT", alt, risk))
    null = pd.DataFrame(run.paired_rows("HOLD", hold, risk))
    assert (len(power), len(paired), len(null)) == (9, 27, 6)
    boundary = paired[(paired["contrast"] == run.CONTRASTS[0][0]) & (paired["sign"] == "BOTH")].set_index("outcome")
    assert boundary["estimate"].to_dict() == dict(CAPPED_LOSS=-60.0, USEFUL_RECALL=0.5, PREALARM=0.25)
    assert (boundary[["hold_risk_events", "reference_hold_risk_events"]].to_numpy() == [2, 1]).all()
    assert null.groupby("contrast")["estimate"].max().to_dict() == dict(
        zip((name for name, *_ in run.CONTRASTS), (0.25, 0.0, 0.25)))


def test_dev_precedes_a_pilot_that_seals_cal_and_saves_hold_before_alt(gated):
    """DEV opens DEV roles only; the pilot seals CAL before HOLD and saves every HOLD table before ALT."""
    probed, drawn, binding, tables = gated
    assert probed == ["DESIGN", "WITNESS", "draw DEV_NULL", "draw DEV_ALT", "PROFILE", "BINDING", "STATUS"]
    assert drawn == [
        "DESIGN", "WITNESS", "CAPITAL", "draw CAL", "CALIBRATION", "CAL_MAXIMA", "SEAL", "draw HOLD", "HOLD",
        "HOLD_MAXIMA", "HOLD_PAIRED", "draw ALT", "OUTCOMES", "PAIRED", "COST", "STATUS"]
    assert {name: len(table) for name, table in tables.items()} == dict(
        WITNESS=15, PROFILE=3, CAPITAL=18, CALIBRATION=3, CAL_MAXIMA=2, HOLD=3, HOLD_MAXIMA=2, HOLD_PAIRED=6,
        OUTCOMES=9, PAIRED=27, COST=3)
    record, seal = (json.loads(path.read_text()) for path in (
        binding, binding.parents[1] / "pilot" / "SEAL.json"))
    assert set(record["projected_seconds_by_workload"]) == {"CAL", "HOLD", "ALT"}
    assert set(seal["files"]) == {
        "DESIGN.json", "WITNESS.csv", "CAPITAL.csv", "CALIBRATION.csv", "CAL_MAXIMA.csv"}
    cutoffs = tables["CALIBRATION"].set_index("protocol")["cutoff"]
    assert seal["cutoffs"] == {run.CAPITAL: cutoffs[run.CAPITAL_EPOCH], run.PAGE: cutoffs[run.PAGE_EPOCH]}
    assert seal["role_keys"] == record["role_keys"] and tables["COST"]["innovations_sha256"].nunique() == 3


@pytest.mark.parametrize("change", [
    dict(digest="0" * 64), dict(seconds="nan"), dict(ROOT=12), dict(tampered=True), dict(AR=0.3)])
def test_the_gate_refuses_an_unmatched_pilot(gated, tmp_path, monkeypatch, change):
    """Another digest, root, coefficient or DEV table ends before any draw or output directory."""
    binding, change = tmp_path / "dev" / "BINDING.json", dict(change)
    shutil.copytree(gated[2].parent, binding.parent)
    if change.pop("tampered", False):
        (binding.parent / "PROFILE.csv").write_text("altered\n")
    arguments = {name: change.pop(name) for name in ("digest", "seconds") if name in change}
    for name, value in dict(SMALL, **change).items():
        monkeypatch.setattr(run, name, value)
    monkeypatch.setattr(run, "generator", lambda *_: pytest.fail("a role was drawn"))
    with pytest.raises(SystemExit):
        run.main(pilot_arguments(binding, tmp_path / "refused", **arguments))
    assert not (tmp_path / "refused").exists()


def test_a_low_ceiling_blocks_every_final_draw(gated, tmp_path):
    """A projection above the ceiling writes the design and a BLOCKED status only."""
    output = tmp_path / "blocked"
    assert recorded(pilot_arguments(gated[2], output, seconds="1e-9"), code=3) == ["DESIGN", "STATUS"]
    status = json.loads((output / "STATUS.json").read_text())
    assert status["status"] == run.BLOCKED and not status["gate"]["passed"]


def test_the_declared_plan_is_frozen():
    """The plan states sizes, the start grid without the onset, operators and exclusions, and digests its sources."""
    record = json.loads(json.dumps(run.design(), allow_nan=False))
    assert [record["sizes"][role] for role in ("CAL", "HOLD", "ALT")] == [512, 1024, 128]
    assert record["capital"]["start_days"] == list(range(65, 306, 16)) and run.ONSET not in run.e0.START_DAYS
    for name in ("jepadrift/monitors/odd_feature_bet.py", "experiments/dec26_ia_center.py"):
        assert record["code"][name] == run.file_digest(run.REPO / name)
    assert [record["protocols"][name]["operator"] for name in run.PROTOCOLS] == [">=", ">", ">"]
    assert "F28-I07" in record["excluded"] and len(run.design_hash()) == 64
