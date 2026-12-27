"""F28-I05: exact C07 scores, target-blind banks, equal raw KL, separate roles, strict CAL, paired signs, DEV gate."""
import json
import shutil
from itertools import groupby, product

import numpy as np
import pandas as pd
import pytest

from experiments import dec27_ia_c07 as kernel
from experiments import dec27_ia_c07_run as c07
from experiments import dec28_ia_f28_i05 as run
from experiments.ia_day_prior_lr import FinitePrior, make_prior
from jepadrift.sim import gaussian_latent
from jepadrift.stats.covariance import ledoit_wolf

BASES = range(3)
SETTINGS = dict(ROOT=11, REPEATS=1, SIZES=dict(DEV_NULL=4, DEV_ALT=2, CAL=20, HOLD=6, ALT=3))
CLASSES = ["count_early", "count_useful", "count_late", "count_absent"]


@pytest.fixture(scope="module")
def world():
    """The DEV stand-in world at the declared root; no test opens a final role there."""
    return run.make_world("DEV_FIT")


def recorded(arguments, code=0):
    """Draws and saved files in order of one command-line run at the test root and sizes."""
    events, draw, export, write = [], run.generator, run.save_fair_csv, run.write_json
    with pytest.MonkeyPatch.context() as patch:
        for name, value in SETTINGS.items():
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
    root = tmp_path_factory.mktemp("f28_i05")
    binding = root / "dev" / "BINDING.json"
    probed = recorded(["dev", "--output", str(binding.parent)])
    drawn = recorded(pilot_arguments(binding, root / "pilot"))
    return probed, drawn, binding, {
        path.stem: pd.read_csv(path, float_precision="round_trip") for path in root.glob("*/*.csv")}


def test_banks_are_the_c07_start_mixture(world):
    """Every bank equals the C07 online arm on the same map, opens on day 65 and uses the same start grid."""
    raw = run.noise(world.population, "DEV_NULL", run.SPARSE, BASES)
    found = run.bank_scores(raw, world)
    assert tuple(found) == run.BANKS and len(found) == 6
    for geometry, (prior, size) in product(run.ESTIMATED, run.PRIORS.items()):
        historical = c07.arm_scores(raw, c07.make_scorer(world.whitenings[geometry]))
        arm = c07.Arm(size, kernel.FIT_WHITENED, kernel.START_MIXTURE)
        np.testing.assert_allclose(found[run.Arm(prior, geometry)], historical[arm].log_capital, rtol=0, atol=1e-9)
    known = c07.arm_scores(world.whitenings[run.KNOWN].apply(raw), c07.make_scorer(world.whitenings[run.DIAGONAL]))
    for prior, size in run.PRIORS.items():
        arm = c07.Arm(size, kernel.KNOWN_NULL, kernel.START_MIXTURE)
        np.testing.assert_allclose(found[run.Arm(prior, run.KNOWN)], known[arm].log_capital, rtol=0, atol=1e-9)
    assert world.starts.ticks.tolist() == list(c07.START_TICKS) and np.ptp(world.starts.weights) == 0.0
    assert all((path[:, :64] == 0.0).all() and (path[:, 64] != 0.0).all() for path in found.values())


def test_both_estimated_maps_share_one_fit_and_centre(world):
    """Both maps use the same rows and centre, and the reference map whitens the true nonidentity covariance."""
    latent = gaussian_latent(run.FIT_ROWS, run.K20, run.generator("DEV_FIT", run.NO_TARGET, "NOISE"))
    rows, sigma = world.population.returns(latent), world.population.sigma
    diagonal, shrunk, known = (world.whitenings[name] for name in (run.DIAGONAL, run.LEDOIT_WOLF, run.KNOWN))
    assert diagonal.centre is shrunk.centre and not known.centre.any()
    np.testing.assert_allclose(shrunk.centre, rows.mean(axis=0), rtol=0, atol=1e-12)
    np.testing.assert_allclose(diagonal.matrix, np.diag(1.0 / rows.std(axis=0)), rtol=1e-12)
    for item, covariance in ((shrunk, ledoit_wolf(rows)[0]), (known, sigma)):
        np.testing.assert_allclose(item.matrix @ covariance @ item.matrix.T, np.eye(run.K20), rtol=0, atol=1e-9)
    assert 2.0 < np.linalg.cond(sigma) < 100.0 and np.abs(sigma - np.diag(np.diag(sigma))).max() > 0.1


@pytest.mark.parametrize("target", run.TARGETS)
def test_true_direction_is_sign_blind_on_the_unknown_onset_clock(world, target):
    """The reference equals a two-sign C07 mixture per path and ignores the supplied sign and later rows."""
    shifts = run.target_shifts(world.population, "DEV_ALT", target, BASES)
    raw = c07.signed_paths(run.noise(world.population, "DEV_ALT", target, BASES), shifts)
    supplied, known = np.concatenate([shifts, shifts]), world.whitenings[run.KNOWN]
    path = run.true_direction_score(raw, supplied, world)
    for index, theta in enumerate(supplied @ known.matrix.T):
        pair = FinitePrior([theta, -theta], [0.5, 0.5])
        direct = kernel.start_mixture_score(
            known.apply(raw[index:index + 1]), pair, world.starts, input_tag=kernel.KNOWN_NULL)
        np.testing.assert_allclose(path[index], direct.log_capital[0], rtol=0, atol=1e-9)
    np.testing.assert_allclose(run.true_direction_score(raw, -supplied, world), path, rtol=0, atol=1e-9)
    later = raw.copy()
    later[:, 200:] += 1.0
    np.testing.assert_allclose(
        run.true_direction_score(later, supplied, world)[:, :200], path[:, :200], rtol=0, atol=1e-9)
    assert run.ORACLE.scope == run.PRIVILEGED and "UP TO SIGN" in run.labels(target, run.ORACLE)["access"]


def test_banks_and_targets_never_read_each_other(world, monkeypatch):
    """Banks build and score without a target draw, targets without a bank or row; directions move the reference only."""
    raw = run.noise(world.population, "DEV_NULL", run.DIFFUSE, BASES)
    expected = run.target_shifts(world.population, "DEV_ALT", run.DIFFUSE, BASES)
    with monkeypatch.context() as patch:
        patch.setattr(run, "unit_direction", lambda *_: pytest.fail("a target was drawn"))
        blind = run.make_world("DEV_FIT")
        banks = run.bank_scores(raw, blind)
    for prior, size in run.PRIORS.items():
        np.testing.assert_array_equal(blind.priors[prior].shifts, make_prior(run.K20, c07.J, 64).shifts[:size])
    with monkeypatch.context() as patch:
        patch.setattr(kernel, "nested_prior", lambda *_: pytest.fail("a bank was read"))
        patch.setattr(run, "gaussian_latent", lambda *_: pytest.fail("a row was drawn"))
        found = run.target_shifts(world.population, "DEV_ALT", run.DIFFUSE, BASES)
    np.testing.assert_allclose(found, expected, rtol=0, atol=1e-12)
    first, second = (run.all_scores(raw, shifts, world) for shifts in (expected, expected[::-1]))
    for arm in run.BANKS:
        np.testing.assert_allclose(first[arm], banks[arm], rtol=0, atol=1e-9)
        np.testing.assert_allclose(second[arm], banks[arm], rtol=0, atol=1e-9)
    assert np.abs(first[run.ORACLE] - second[run.ORACLE]).max() > 1e-3


@pytest.mark.parametrize("target, size", [(run.SPARSE, 5), (run.DIFFUSE, 20)])
def test_targets_have_the_c07_daily_kl_in_raw_coordinates(world, target, size):
    """Every raw shift has the C07 daily KL; sparse supports have five equal magnitudes and change between bases."""
    shifts = run.target_shifts(world.population, "DEV_ALT", target, range(12))
    energy = 0.5 * np.sum(shifts * np.linalg.solve(world.population.sigma, shifts.T).T, axis=1)
    np.testing.assert_allclose(energy, 0.2231435513142, rtol=1e-9)
    assert (np.count_nonzero(shifts, axis=1) == size).all()
    if target == run.SPARSE:
        magnitudes = np.abs(shifts[shifts != 0.0]).reshape(12, size)
        np.testing.assert_allclose(magnitudes, np.repeat(magnitudes[:, :1], size, axis=1), rtol=1e-12)
        assert len({tuple(np.flatnonzero(shift)) for shift in shifts}) > 1


def test_every_role_target_stream_and_base_has_its_own_draws(monkeypatch):
    """No two keys share a stream, whatever the role, target, stream or base."""
    monkeypatch.setattr(run, "ROOT", 11)
    keys = list(product(run.ROLES, (run.NO_TARGET, *run.TARGETS), run.STREAMS, range(2)))
    assert len({run.generator(*key).random() for key in keys}) == len(keys) == 84


@pytest.mark.parametrize("target", run.TARGETS)
def test_null_paths_stay_clean_and_signs_share_their_base(world, monkeypatch, target):
    """Null directions are fresh and never injected; both signs share innovations, direction and days 1..125."""
    seen, score = [], run.all_scores
    monkeypatch.setattr(run, "all_scores", lambda *inputs: seen.append(inputs[:2]) or score(*inputs))
    run.null_cohort(world, "DEV_NULL", target, len(BASES), c07.maxima)
    assert run.alt_cohort(world, "DEV_ALT", target, len(BASES), c07.maxima)[run.ORACLE].shape == (2, len(BASES))
    (null, unused), (paths, supplied) = seen
    background, shifts = (draw(world.population, "DEV_ALT", target, BASES) for draw in (run.noise, run.target_shifts))
    np.testing.assert_allclose(null, run.noise(world.population, "DEV_NULL", target, BASES), rtol=0, atol=1e-12)
    np.testing.assert_allclose(unused, run.target_shifts(world.population, "DEV_NULL", target, BASES), atol=1e-12)
    assert not np.isclose(unused, shifts).all(axis=1).any()
    np.testing.assert_allclose(supplied, np.concatenate([shifts, shifts]), rtol=0, atol=1e-12)
    plus, minus = np.split(paths, 2)
    np.testing.assert_array_equal(plus[:, :125], minus[:, :125])
    for signed, change in ((plus, shifts), (minus, -shifts)):
        moved = signed - background
        moved[:, 125:] -= change[:, None]
        np.testing.assert_allclose(moved, 0.0, rtol=0, atol=1e-12)


def test_cal_rank_and_crossing_are_strict():
    """The 512-base cutoff is the 488th maximum, and equality with it is no alarm."""
    cuts = run.freeze_cuts({arm: np.random.default_rng(3).permutation(np.arange(512.0)) for arm in run.ARMS})
    assert set(cuts.values()) == {(487.0, 488)}
    path = np.zeros((2, run.LENGTH))
    path[:, 129] = 487.0, np.nextafter(487.0, np.inf)
    assert run.reader(cuts)(run.BANKS[0], path).tolist() == [-1, 130]


def test_tables_keep_denominators_risks_and_scopes():
    """Known first hits give the exact classes, losses, delays, paired differences and HOLD columns."""
    large, small = np.array([[130, -1], [130, 70]]), np.full((2, 2), -1)
    alt = {target: {arm: small if arm.prior == run.SMALL else large for arm in run.ARMS} for target in run.TARGETS}
    quiet, loud = np.array([-1, -1, 130, -1]), np.array([70, -1, 130, -1])
    hold = {target: {arm: quiet if arm.prior == run.SMALL else loud for arm in run.ARMS} for target in run.TARGETS}
    cuts = dict.fromkeys(run.TARGETS, run.freeze_cuts({arm: np.arange(20.0) for arm in run.ARMS}))
    table = run.hold_rows(cuts, hold)
    risk, bank = run.risk_columns(table), run.Arm(run.LARGE, run.DIAGONAL)
    found = risk[run.SPARSE, bank.name]
    assert (found["hold_risk_events"], found["hold_risk_n"], found["hold_prealarm_events"]) == (2, 4, 1)
    power = pd.DataFrame(run.outcome_rows(cuts, alt, risk)).set_index(["target", "arm", "sign"]).sort_index()
    names = ["n_base", "n_paths", *CLASSES, "capped_loss", "mean_useful_delay", "hold_risk_events"]
    for sign, expected in dict(PLUS=[2, 2, 0, 1, 0, 1, 65.0, 5.0, 2], BOTH=[2, 4, 1, 2, 0, 1, 65.0, 5.0, 2]).items():
        assert power.loc[(run.SPARSE, bank.name, sign), names].tolist() == expected
    assert len(power) == 42
    main, access = (pd.DataFrame(run.paired_rows(contrasts, alt, hold, risk))
                    for contrasts in (run.MAIN_CONTRASTS, run.ACCESS_CONTRASTS))
    assert (len(main), len(access)) == (36, 90) and set(main["arm_scope"]) | set(main["reference_scope"]) == {run.MAIN}
    pooled = main[main["sign"] == run.BOTH].groupby("outcome")["estimate"].unique()
    assert {name: values.tolist() for name, values in pooled.items()} == dict(
        CAPPED_LOSS=[-60.0], PREALARM=[0.25], USEFUL_RECALL=[0.5])
    columns = ["n_base", "arm_hold_risk_events", "reference_hold_risk_events", "arm_hold_risk_n", "hold_arm_only",
               "hold_reference_only"]
    assert (main[columns].to_numpy() == [2, 2, 1, 4, 1, 0]).all()
    fitted = access[access["contrast"] == "FIT_MINUS_KNOWN_NULL"]
    assert len(fitted) == 72 and (fitted["estimate"] == 0.0).all()
    for paired in (main, access):
        assert run.ORACLE.name not in set(paired["arm"]) | set(paired["reference"])


def test_dev_precedes_a_pilot_that_freezes_cal_and_hold_before_alt(gated):
    """DEV opens DEV roles only; the pilot writes its CAL rules before HOLD and every HOLD risk before ALT."""
    probed, drawn, binding, tables = gated
    assert probed == ["DESIGN", "draw DEV_FIT", "draw DEV_NULL", "draw DEV_ALT", "draw DEV_NULL", "draw DEV_ALT",
                      "PROFILE", "BINDING", "STATUS"]
    assert drawn == [
        "DESIGN", "draw FIT", "GEOMETRY", "draw CAL", "CUTOFFS", "CAL_RULES", "draw HOLD", "HOLD", "draw ALT",
        "TARGETS", "OUTCOMES", "PAIRED_MAIN", "PAIRED_ACCESS", "COST", "STATUS"]
    assert {name: len(table) for name, table in tables.items()} == dict(
        PROFILE=6, GEOMETRY=3, CUTOFFS=14, HOLD=14, TARGETS=6, OUTCOMES=42, PAIRED_MAIN=36, PAIRED_ACCESS=90, COST=6)
    assert tables["PROFILE"][["target", "workload"]].to_numpy().tolist() == [
        list(key) for key in product(run.TARGETS, ("CAL", "HOLD", "ALT"))]
    assert (tables["CUTOFFS"]["rank_k"] == 20).all() and (tables["HOLD"]["hold_risk_n"] == 6).all()
    for name in ("raw_daily_j_min", "raw_daily_j_max", "working_rows_daily_kl_min", "working_rows_daily_kl_max"):
        np.testing.assert_allclose(tables["TARGETS"][name], c07.J, rtol=1e-9)
    signed = tables["OUTCOMES"].groupby("sign")[CLASSES].sum()
    assert (signed.loc["PLUS"] + signed.loc["MINUS"] == signed.loc["BOTH"]).all()
    rules = json.loads((binding.parents[1] / "pilot" / "CAL_RULES.json").read_text())
    cutoffs = tables["CUTOFFS"].set_index(["target", "arm"])["cutoff"]
    assert all(rules["cutoffs"][target][arm]["cutoff"] == value for (target, arm), value in cutoffs.items())


@pytest.mark.parametrize("change", [
    dict(digest="0" * 64), dict(seconds="nan"), dict(ROOT=12), dict(tampered=True),
    dict(SIZES=dict(SETTINGS["SIZES"], HOLD=7))])
def test_the_gate_refuses_an_unmatched_pilot(gated, tmp_path, monkeypatch, change):
    """Another digest, root, size plan or DEV table ends before any draw or output directory."""
    binding, change = tmp_path / "dev" / "BINDING.json", dict(change)
    shutil.copytree(gated[2].parent, binding.parent)
    if change.pop("tampered", False):
        (binding.parent / "PROFILE.csv").write_text("altered\n")
    arguments = {name: change.pop(name) for name in ("digest", "seconds") if name in change}
    for name, value in dict(SETTINGS, **change).items():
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
    """The plan states the sizes, clock, start grid, contrasts and working-score reading, and digests C07."""
    record = json.loads(json.dumps(run.design(), allow_nan=False))
    assert [record["sizes"][role] for role in ("CAL", "HOLD", "ALT")] == [512, 1024, 128]
    assert record["calibration"]["alpha"] == 0.05 and record["score"]["start_ticks"] == list(c07.START_TICKS)
    assert (record["clock"]["onset"], record["clock"]["useful_last"], record["clock"]["length"]) == (126, 250, 375)
    assert record["code"]["experiments/dec27_ia_c07.py"] == run.file_digest(kernel.__file__)
    assert len(record["contrasts"]["main"]) == 2 and len(record["contrasts"]["access"]) == 5
    for arm in run.BANKS[:4]:
        assert "NO MEAN-ONE CLAIM" in record["arms"][arm.name]["score_reading"]
    assert len(run.design_hash()) == 64
