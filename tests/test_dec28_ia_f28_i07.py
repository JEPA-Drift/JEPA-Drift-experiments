"""F28-I07: legacy scores, matched laws and pulse KL, conditional centring, causality, scopes, roles, seal and gate."""
import json
import math
import shutil
from itertools import groupby, product

import numpy as np
import pandas as pd
import pytest

from experiments import dec28_ia_f28_i06 as i06
from experiments import dec28_ia_f28_i07 as run
from jepadrift.monitors.odd_feature_bet import log_odd_bet_factors

SMALL = dict(ROOT=11, REPEATS=1, SIZES=dict(DEV_NULL=4, DEV_ALT=2, CAL=20, HOLD=6, ALT=3))


@pytest.fixture(scope="module")
def drawn():
    """(initial states, innovations, centres) of three DEV bases; no test opens a final role at the declared root."""
    return (*run.draw("DEV_NULL", range(3)), run.centre_maps(run.fit_centre("DEV_FIT")))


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
    root = tmp_path_factory.mktemp("f28_i07")
    binding = root / "dev" / "BINDING.json"
    probed = recorded(["dev", "--output", str(binding.parent)])
    piloted = recorded(pilot_arguments(binding, root / "pilot"))
    return probed, piloted, binding, {
        path.stem: pd.read_csv(path, float_precision="round_trip") for path in root.glob("*/*.csv")}


def test_scores_are_the_unchanged_f28_i06_readouts():
    """On F28-I06 rows and residuals, both score paths equal the F28-I06 paths bit for bit."""
    rows = i06.observe(i06.innovations("DEV_NULL", range(2)), 1.0)
    legacy, found = i06.score_paths(rows), run.score_paths(i06.centred_innovations(rows))
    for score in i06.SCORES:
        np.testing.assert_array_equal(found[score], legacy[score])


def test_both_processes_share_every_daily_marginal_law_but_not_the_joint_law():
    """The exact linear maps give the same covariance on each day, and adjacent-day covariance in the AR only."""
    basis = np.eye((run.LENGTH + 1) * run.K).reshape(-1, run.LENGTH + 1, run.K)
    scale, shape = i06.scales(), (run.LENGTH + 1, run.K, run.LENGTH, run.K)
    marginal = scale[:, :, None] * run.CORRELATION * scale[:, None, :]
    adjacent = scale[1:, :, None] * run.CORRELATION * scale[:-1, None, :]
    for process, rho in ((run.MDS, 0.0), (run.AR, run.RHO)):
        maps = run.observe(basis[:, 0], basis[:, 1:])[process].reshape(shape)
        weighted = np.einsum("smdk,mn->sndk", maps, run.CORRELATION)
        np.testing.assert_allclose(np.einsum("sndk,sndl->dkl", weighted, maps), marginal, rtol=1e-12)
        lagged = np.einsum("sndk,sndl->dkl", weighted[:, :, 1:], maps[:, :, :-1])
        np.testing.assert_allclose(lagged, rho * adjacent, rtol=0.0, atol=1e-12)


def test_true_centring_recovers_the_innovations_and_the_signed_pulse_only(drawn):
    """Both valid arms return the shared innovations plus the pulse on days 126..250, hence the same scores."""
    initial, noise, centres = drawn
    for sign in (0.0, 1.0, -1.0):
        target = noise.copy()
        target[:, 125:250] += sign * np.array(i06.PULSE)
        found = run.residuals(run.observe(initial, noise, sign), initial, centres)
        for arm in run.VALID:
            np.testing.assert_allclose(found[arm], target, rtol=0.0, atol=1e-12)
        paths = [run.score_paths(found[arm]) for arm in run.VALID]
        for score in i06.SCORES:
            np.testing.assert_allclose(paths[0][score], paths[1][score], rtol=0.0, atol=1e-10)
    assert np.abs(found[run.AR_RAW] - target).max() > 0.5


def test_the_gaussian_ar_needs_its_conditional_centre_given_the_disclosed_past():
    """Quadrature over the Gaussian law: mean one about the true centre, and a past-dependent mean about zero."""
    nodes, weights = np.polynomial.hermite_e.hermegauss(40)
    first, second = (axis.ravel() for axis in np.meshgrid(nodes, nodes, indexing="ij"))
    mass = np.outer(weights, weights).ravel() / (2.0 * math.pi)
    e = np.stack([first, 0.5 * first + math.sqrt(0.75) * second], axis=-1)

    def mean(past, centre):
        r = (run.RHO * past + run.GAIN * e - centre.slope * past) / centre.spread
        return float(mass @ np.exp(log_odd_bet_factors(i06.odd_features(r[:, None]), i06.DIRECTION, 0.6))[:, 0])

    past = np.ones(run.K)
    for sign in (1.0, -1.0):
        assert mean(sign * past, run.KNOWN[run.AR_TRUE]) == pytest.approx(1.0, abs=1e-12)
    above, below = (mean(sign * past, run.KNOWN[run.AR_RAW]) for sign in (1.0, -1.0))
    assert above > 1.05 and above + below == pytest.approx(2.0, abs=1e-12)


def test_both_processes_carry_the_same_conditional_and_joint_path_information():
    """Daily KL is equal on the 125 pulse days and zero elsewhere; the joint AR law gives the same path total."""
    pulse = np.array(i06.PULSE)
    daily = 0.5 * float(pulse @ np.linalg.solve(run.CORRELATION, pulse))
    for process in run.PROCESSES:
        kl = run.conditional_kl(process)
        np.testing.assert_allclose(kl[125:250], daily, rtol=1e-12)
        assert not kl[:125].any() and not kl[250:].any()
        assert run.information(process)["alt_full_path_kl"] == pytest.approx(125 * daily, rel=1e-12)
    days = np.arange(run.LENGTH + 1)
    move = np.zeros(run.LENGTH + 1)
    move[1:] = run.responses(run.KNOWN)[run.AR_RAW][:, 0] / pulse[0]
    joint = daily * float(move @ np.linalg.solve(run.RHO ** np.abs(days[:, None] - days), move))
    assert joint == pytest.approx(125 * daily, rel=1e-10)
    run.require_information(run.information_rows())


def test_the_unfiltered_response_ramps_after_onset_and_persists_after_offset(drawn):
    """Paired residual moves equal the exact response in every arm; only a wrong centre keeps a move after day 250."""
    initial, noise, centres = drawn
    moves = run.responses(centres)
    null = run.residuals(run.observe(initial, noise), initial, centres)
    for sign in (1.0, -1.0):
        signed = run.residuals(run.observe(initial, noise, sign), initial, centres)
        for arm in run.ARMS:
            np.testing.assert_allclose(
                signed[arm] - null[arm], np.broadcast_to(sign * moves[arm], noise.shape), rtol=0.0, atol=1e-12)
    elapsed = np.arange(1, 126)
    ramp = run.GAIN * (1.0 - run.RHO ** elapsed) / (1.0 - run.RHO)
    expected = np.concatenate([np.zeros(125), ramp, ramp[-1] * run.RHO ** elapsed])
    np.testing.assert_allclose(moves[run.AR_RAW], np.outer(expected, i06.PULSE), rtol=0.0, atol=1e-12)
    assert moves[run.AR_RAW][250].min() > 0.2 and np.abs(moves[run.AR_TRUE][250:]).max() < 1e-12


def test_scores_never_read_later_rows(drawn):
    """Changing rows from day 201 keeps every earlier score of every arm; the two signs share days 1..125."""
    initial, noise, centres = drawn
    rows = run.observe(initial, noise)
    later = {process: values.copy() for process, values in rows.items()}
    for values in later.values():
        values[:, 200:] += 3.0
    before, after = (run.residuals(observed, initial, centres) for observed in (rows, later))
    for arm, score in product(run.ARMS, i06.SCORES):
        early, late = (run.score_paths(found[arm])[score] for found in (before, after))
        np.testing.assert_array_equal(late[:, :200], early[:, :200])
        assert (late[:, 200:] != early[:, 200:]).any()
    plus, minus = (run.observe(initial, noise, sign) for sign in (1.0, -1.0))
    for process in run.PROCESSES:
        np.testing.assert_array_equal(plus[process][:, :125], minus[process][:, :125])


def test_the_fitted_centre_is_read_only_least_squares_on_its_own_role(drawn):
    """Intercept and slope match a least-squares solver on the FIT rows; the spread stays at its true value."""
    centre = drawn[2][run.AR_FIT]
    initial, noise = run.draw("DEV_FIT", (0,))
    y = run.observe(initial, noise)[run.AR][0] / i06.scales()
    previous = np.concatenate([initial, y[:-1]])
    for i in range(run.K):
        columns = np.column_stack([np.ones(run.LENGTH), previous[:, i]])
        solved = np.linalg.lstsq(columns, y[:, i], rcond=None)[0]
        np.testing.assert_allclose([centre.intercept[i], centre.slope[i]], solved, rtol=0.0, atol=1e-10)
    assert centre.spread == run.GAIN and not (centre.intercept.flags.writeable or centre.slope.flags.writeable)


def test_exact_witnesses_separate_marginal_conditional_and_mean_zero_symmetry():
    """The raw AR factor averages to one but not given its past; a skewed mean-zero law favours one stake sign."""
    rows = run.witness_rows()
    run.require_witness(rows)
    table = pd.DataFrame(rows)
    assert len(table) == 27
    raw = table[table["case"] == run.AR_RAW].set_index("quantity")
    given = raw.loc["CONDITIONAL_FACTOR"]
    assert (given["smallest_mean"] < 0.95).all() and (given["largest_mean"] > 1.05).all()
    np.testing.assert_allclose(raw.loc["FACTOR", "smallest_mean"].to_numpy(dtype=float), 1.0, rtol=0.0, atol=1e-12)
    assert raw.loc[["COMPLETE_CAPITAL"], "smallest_mean"].min() > 1.001
    skewed = table[table["case"] == "MEAN_ZERO_WITHOUT_REFLECTION"].set_index("component")["smallest_mean"]
    drift = (math.tanh(1.2 + 0.8 * math.tanh(2.0)) - 2.0 * math.tanh(0.6 + 0.8 * math.tanh(1.0))) / 3.0
    assert drift < -0.2 and skewed[i06.center.MINUS] == pytest.approx(1.0 - 0.8 * drift, rel=1e-12)
    assert skewed[i06.center.PLUS] == pytest.approx(1.0 + 0.8 * drift, rel=1e-12)
    with pytest.raises(RuntimeError, match="witness failed"):
        run.require_witness([dict(rows[-1], claim=i06.MEAN_ONE)])


def test_roles_have_separate_streams_and_batches_do_not_matter(monkeypatch, drawn):
    """Every role, base and stream has its own draw; another batch size keeps the readings and the draw digest."""
    assert (run.ROOT, run.NAMESPACE) != (i06.ROOT, i06.NAMESPACE)
    monkeypatch.setattr(run, "ROOT", 11)
    keys = product(run.ROLES, range(2), run.STREAMS)
    assert len({run.generator(*key).standard_normal() for key in keys}) == 28
    reads = dict.fromkeys(run.ARMS, i06.summaries)
    whole, digest = run.cohort("DEV_ALT", 5, reads, drawn[2])
    monkeypatch.setattr(run, "BATCH_PATHS", 2)
    parts, again = run.cohort("DEV_ALT", 5, reads, drawn[2])
    assert digest == again
    for arm in run.ARMS:
        for key, values in whole[arm].items():
            assert values.shape == (2, 5)
            np.testing.assert_allclose(parts[arm][key], values, rtol=0.0, atol=1e-10)


def test_paired_tables_carry_matched_information_and_both_attained_risks():
    """Known first hits give the exact differences beside the pulse KL and the HOLD events of both sides."""
    quiet, loud = np.full((2, 2), -1), np.array([[130, -1], [130, 70]])
    alt = {arm: dict.fromkeys(i06.PROTOCOLS, loud if arm == run.AR_RAW else quiet) for arm in run.ARMS}
    null = dict.fromkeys(i06.PROTOCOLS, np.array([[70, -1, 130, -1]]))
    hold = dict.fromkeys(run.ARMS, null)
    cuts = dict.fromkeys(i06.SCORES, 2.0)
    risk = {arm: i06.risk_columns(i06.hold_rows(cuts, hold[arm])) for arm in run.ARMS}
    table = pd.DataFrame(run.paired_rows("ALT", alt, risk))
    assert (len(table), len(run.paired_rows("HOLD", hold, risk))) == (117, 26)
    chosen = table[(table["contrast"] == run.CENTRE_CONTRASTS[0][0]) & (table["sign"] == "BOTH")
                   & (table["own_protocol"] == i06.CAPITAL_EPOCH)].set_index("outcome")
    assert chosen["estimate"].to_dict() == dict(CAPPED_LOSS=-60.0, USEFUL_RECALL=0.5, PREALARM=0.25)
    assert (chosen[["own_hold_risk_events", "reference_hold_risk_events"]].to_numpy() == 2).all()
    np.testing.assert_allclose(table["own_alt_full_path_kl"], table["reference_alt_full_path_kl"], rtol=1e-12)
    page = table[(table["contrast"] == "PAGE_MINUS_CAPITAL_EPOCH") & (table["own_arm"] == run.AR_RAW)]
    assert set(page.loc[page["sign"] == "BOTH", "n_both_useful"]) == {2}


def test_only_true_centres_keep_the_lifetime_bound(gated):
    """Raw and fitted centres carry a counterfactual at capital 20; every epoch reading keeps the rank scope only."""
    for name in ("SCOPES", "CALIBRATION", "HOLD", "OUTCOMES"):
        table = gated[3][name]
        assert table["arl"].str.startswith("NOT ASSESSED").all()
        lifetime, epoch = (table[(table["protocol"] == i06.LIFETIME) == flag] for flag in (True, False))
        valid = lifetime["arm"].isin(run.VALID)
        assert valid.any() and (lifetime.loc[valid, "lifetime_bound"] == 0.05).all()
        invalid = lifetime[~valid]
        assert invalid[["lifetime_bound", "nominal_alpha"]].isna().to_numpy().all()
        assert set(invalid["risk_scope"]) == {run.COUNTERFACTUAL}
        assert set(invalid["mean_one"]) == {run.MEAN_ONE_INVALID}
        assert epoch["lifetime_bound"].isna().all() and set(epoch["risk_scope"]) == {i06.EPOCH_SCOPE}


def test_dev_precedes_a_pilot_that_freezes_fit_seals_cal_and_saves_hold_before_alt(gated):
    """DEV opens DEV roles only; FIT is drawn once before CAL, CAL is sealed before HOLD, and HOLD saved before ALT."""
    probed, piloted, binding, tables = gated
    before = ["DESIGN", "WITNESS", "INFORMATION", "SCOPES"]
    assert probed == [*before, "draw DEV_FIT", "draw DEV_NULL", "draw DEV_ALT", "PROFILE", "BINDING", "STATUS"]
    assert piloted == [
        *before, "draw FIT", "FIT", "RESPONSE", "draw CAL", "CALIBRATION", "CAL_MAXIMA", "SEAL", "draw HOLD", "HOLD",
        "HOLD_MAXIMA", "HOLD_PAIRED", "draw ALT", "OUTCOMES", "PAIRED", "COST", "STATUS"]
    assert {name: len(table) for name, table in tables.items()} == dict(
        WITNESS=27, INFORMATION=2, SCOPES=12, PROFILE=3, FIT=2, RESPONSE=44, CALIBRATION=12, CAL_MAXIMA=8, HOLD=12,
        HOLD_MAXIMA=8, HOLD_PAIRED=26, OUTCOMES=36, PAIRED=117, COST=4)
    record, seal = (json.loads(path.read_text()) for path in (
        binding, binding.parents[1] / "pilot" / "SEAL.json"))
    assert set(record["projected_seconds_by_workload"]) == {"CAL", "HOLD", "ALT"}
    assert set(seal["files"]) == {"DESIGN.json", *(f"{name}.csv" for name in (
        "WITNESS", "INFORMATION", "SCOPES", "FIT", "RESPONSE", "CALIBRATION", "CAL_MAXIMA"))}
    assert seal["fit"] == {name: tables["FIT"][name].tolist() for name in ("intercept", "slope")}
    cutoff = tables["CALIBRATION"].set_index(["arm", "protocol"])["cutoff"]
    for arm, protocol in product(run.ARMS, (i06.CAPITAL_EPOCH, i06.PAGE_EPOCH)):
        assert seal["cutoffs"][arm][i06.PROTOCOLS[protocol]["score"]] == cutoff[arm, protocol]
    same = tables["PAIRED"][tables["PAIRED"]["contrast"] == run.CENTRE_CONTRASTS[-1][0]]
    assert not same[["n_own_larger", "n_reference_larger"]].to_numpy().any()


@pytest.mark.parametrize("change", [
    dict(digest="0" * 64), dict(seconds="nan"), dict(ROOT=12), dict(tampered=True), dict(RHO=0.3)])
def test_the_gate_refuses_an_unmatched_pilot(gated, tmp_path, monkeypatch, change):
    """Another digest, ceiling, root, coefficient or DEV table ends before any draw or output directory."""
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
    """The plan states sizes, coefficient, level, valid arms and run-length exclusion, and digests its sources."""
    record = json.loads(json.dumps(run.design(), allow_nan=False))
    assert [record["sizes"][role] for role in ("CAL", "HOLD", "ALT")] == [512, 1024, 128]
    assert record["processes"]["ar"] == 0.4 and record["alpha"] == 0.05
    assert record["valid_mean_one_arms"] == list(run.VALID) and record["arl"].startswith("NOT ASSESSED")
    for name in ("experiments/dec28_ia_f28_i06.py", "jepadrift/monitors/odd_feature_bet.py"):
        assert record["code"][name] == run.file_digest(i06.REPO / name)
