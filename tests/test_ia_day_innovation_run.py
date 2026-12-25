"""T1 panel: labelled oracle innovations, separate scale and mean interventions, causal state and matched cutoffs."""
import json
from itertools import product

import numpy as np
import pandas as pd
import pytest

from experiments import ia_day_design as design
from experiments import ia_day_innovation_run as run
from experiments.pca_info_direction import predictable_direction

SEED, SIZES = 7, dict(n_cal=20, n_hold=4, n_alt=3)
WORLDS, BASES = tuple(product(run.NOISES, run.COEFFICIENTS)), range(2)


@pytest.fixture(scope="module")
def worlds():
    """Every declared world at K20."""
    return run.make_worlds(SEED, design.K20)


@pytest.fixture(scope="module")
def panel(worlds):
    """(ordered draw and save events, {table: frame}) of one small run."""
    events, tables, innovations = [], {}, run.innovations

    def draw(seed, width, background, role, bases, days):
        events.append(("DRAW", role))
        return innovations(seed, width, background, role, bases, days)

    def save(name, rows):
        events.append(("SAVE", name))
        tables[name] = pd.DataFrame(rows)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(run, "innovations", draw)
        run.run_panel(worlds, save, **SIZES)
    return events, tables


@pytest.mark.parametrize("key", WORLDS)
def test_oracle_rows_are_the_generator_innovations(worlds, key):
    """The oracle recovers the scaled latent innovations; with no AR its arms equal the observed arms."""
    world, (background, phi) = worlds[key], key
    operators = run.fit_operators(world)
    raw = run.null_rows(world, "DEV_NULL", BASES)[0][run.CLEAN]
    rows = world.fit.canonical(raw)
    latent = run.innovations(SEED, world.width, background, "DEV_NULL", BASES, design.LENGTH)[:, run.AR_BURN + 1:]
    unit = operators.kernels[run.ORACLE].fit.scale * world.fit.scale
    recovered = operators.standardized(run.ORACLE, rows)[:, 1:] * unit + (1.0 - phi) * world.fit.center
    expected = np.sqrt(1.0 - phi ** 2) * world.population.returns(latent)
    np.testing.assert_allclose(recovered, expected, atol=1e-9)
    assert operators.coefficients[run.ORACLE] == phi and operators.coefficients[run.OBSERVED] == 0.0
    assert operators.coefficients[run.FITTED] == pytest.approx(phi, abs=0.03)
    for name in run.NORMALIZERS:
        oracle, observed = (operators.path(f"{kind}_{name}", rows, world.fit) for kind in (run.ORACLE, run.OBSERVED))
        assert np.array_equal(oracle, observed) == (phi == 0.0)


def test_oracle_is_labelled_and_kept_out_of_working_contrasts(panel):
    """Only oracle arms claim generator access, and no working contrast or PAIRED column refers to one."""
    tables, oracle = panel[1], {arm for arm, (kind, _) in run.ARMS.items() if kind == run.ORACLE}
    for name in ("FITS", "CALIBRATION", "HOLD", "OUTCOMES"):
        table = tables[name]
        flagged = table["arm"].isin(oracle)
        assert ((table["role"] == "ORACLE_OFFLINE_DIAGNOSTIC") == flagged).all()
        assert (table["access"].str.contains("GENERATOR_AR_COEFFICIENT") == flagged).all()
    assert not any(oracle & set(weights) for weights in run.WORKING_CONTRASTS.values())
    assert all(oracle & set(weights) for weights in run.ORACLE_CONTRASTS.values())
    assert not tables["PAIRED"]["offline_oracle"].any() and tables["ORACLE_DIAGNOSTIC"]["offline_oracle"].all()
    assert not any("oracle_innovation" in column for column in tables["PAIRED"])


@pytest.mark.parametrize("key", WORLDS)
def test_covariance_and_mean_interventions_are_separate(worlds, key):
    """D is a mean-free step on a quarter of the coordinates; the mean path is the same with and without D."""
    world, phi, day = worlds[key], key[1], design.ONSET - 1
    (rows, scales), (delta, mean) = run.null_rows(world, "DEV_ALT", BASES), run.targets(world, "DEV_ALT", BASES)
    np.testing.assert_array_equal(rows[run.SCALE][:, :day], rows[run.CLEAN][:, :day])
    np.testing.assert_allclose(rows[run.SCALE], scales[run.SCALE] * rows[run.CLEAN], atol=1e-12)
    assert (scales[run.CLEAN] == 1.0).all()
    assert ((scales[run.SCALE][:, day:] == 2.0).sum(axis=2) == design.K20 // 4).all()
    assert not mean[:, :day].any()
    innovation = run.ar_residuals(mean, phi)[:, day:]
    np.testing.assert_allclose(innovation - np.sqrt(1.0 - phi ** 2) * delta[:, None], 0.0, atol=1e-9)
    for stratum in run.STRATA:
        plus, minus = np.split(run.signed(rows[stratum], mean), 2)
        np.testing.assert_allclose((plus + minus) / 2, rows[stratum], atol=1e-12)
        np.testing.assert_allclose((plus - minus) / 2, mean, atol=1e-12)
    clean, scaled = (design.daily_j(world.population, delta, scales[stratum])[:, day] for stratum in run.STRATA)
    np.testing.assert_allclose(clean, design.STRONG_J, rtol=1e-9)
    assert (scaled != clean).all()


@pytest.mark.parametrize("arm", run.ARMS)
def test_no_learned_state_sees_the_current_target_before_scoring(worlds, arm):
    """Rows changed from onset on leave the onset divisors, onset directions and all earlier scores unchanged."""
    world, day = worlds[run.NOISES[1], 0.3], design.ONSET - 1
    operators, raw = run.fit_operators(world), run.null_rows(world, "DEV_NULL", BASES)[0][run.CLEAN]
    rows = world.fit.canonical(raw)
    changed = rows.copy()
    changed[:, day:] += 5.0
    (before, state), (after, moved) = (operators.transform(arm, values) for values in (rows, changed))
    np.testing.assert_allclose(moved[:, :day + 1], state[:, :day + 1], rtol=1e-12)
    np.testing.assert_allclose(after[:, :day], before[:, :day], atol=1e-10)
    assert (after[:, day] != before[:, day]).any()
    assert (moved[:, day + 1] != state[:, day + 1]).any() == (run.ARMS[arm][1] == "RMS")
    for window in run.WINDOWS:
        old, new = (predictable_direction(values, window, **run.LR_FAMILIES["LR_JS"])[:, :day + 1]
                    for values in (before, after))
        np.testing.assert_allclose(new, old, atol=1e-10)
    old, new = (operators.path(arm, values, world.fit) for values in (rows, changed))
    np.testing.assert_allclose(new[:, :day], old[:, :day], atol=1e-10)
    assert (new[:, day:] != old[:, day:]).any()


def test_rms_comparison_shares_rows_center_scale_and_whitener(worlds):
    """RMS off and on differ by past divisors only, started at the FIT mean square of the same kind of rows."""
    for world in worlds.values():
        operators, rows = run.fit_operators(world), world.fit.rows[None, :50]
        for kind in run.ROWS:
            kernel, standard = operators.kernels[kind], operators.standardized(kind, rows)
            whitener = kernel.fitted["G0"].whitener
            static, _ = operators.transform(f"{kind}_STATIC", rows)
            scaled, divisors = operators.transform(f"{kind}_RMS", rows)
            np.testing.assert_allclose(static, standard @ whitener.T, atol=1e-12)
            np.testing.assert_allclose(scaled, standard / divisors @ whitener.T, atol=1e-12)
            np.testing.assert_allclose(divisors[:, 0], 1.0, rtol=1e-9)
            np.testing.assert_allclose(np.mean(kernel.fit.rows ** 2, axis=0), 1.0, rtol=1e-9)
            assert not kernel.fit.center.any() and not whitener.flags.writeable
        other = design.CanonicalFit(world.fit.rows, world.fit.center, world.fit.scale)
        with pytest.raises(ValueError):
            operators.path("OBSERVED_STATIC", rows, other)


def cut_key(row):
    """World, calibration stratum, arm and level of one table row."""
    return tuple(row[name] for name in ("background", "ar_coefficient", "calibration", "arm", "nominal_alpha"))


def test_every_null_uses_its_declared_cal_cutoff(panel):
    """All cutoffs are saved from CAL draws first; HOLD reads the declared strata and ALT the matching one."""
    events, tables = panel
    frozen = events.index(("SAVE", "CALIBRATION"))
    assert {role for kind, role in events[:frozen] if kind == "DRAW"} == {"CAL"}
    assert {role for kind, role in events[frozen:] if kind == "DRAW"} == {"HOLD", "ALT"}
    cutoffs = {cut_key(row): row["cutoff"] for row in tables["CALIBRATION"].to_dict("records")}
    assert len(cutoffs) == len(tables["CALIBRATION"])
    hold, outcomes = tables["HOLD"], tables["OUTCOMES"]
    for row in (*hold.to_dict("records"), *outcomes.to_dict("records")):
        assert row["cutoff"] == cutoffs[cut_key(row)]
    assert set(zip(hold["stratum"], hold["calibration"])) == set(run.READINGS)
    assert (hold["matched"] == (hold["stratum"] == hold["calibration"])).all()
    assert (outcomes["stratum"] == outcomes["calibration"]).all()


def test_contrasts_are_weighted_loss_differences(panel):
    """Each contrast is its declared combination of arm losses; ignoring a zero AR costs exactly nothing."""
    tables = panel[1]
    sizes = dict(FITS=24, CALIBRATION=144, HOLD=216, OUTCOMES=144, PAIRED=240, ORACLE_DIAGNOSTIC=240)
    assert {name: len(tables[name]) for name in sizes} == sizes
    loss = {cut_key(row): row["capped_loss_estimate"] for row in tables["OUTCOMES"].to_dict("records")}
    for name, contrasts in (("PAIRED", run.WORKING_CONTRASTS), ("ORACLE_DIAGNOSTIC", run.ORACLE_CONTRASTS)):
        table = tables[name]
        for row in table[table["outcome"] == "CAPPED_LOSS"].to_dict("records"):
            weights = contrasts[row["contrast"]]
            expected = sum(weight * loss[cut_key(dict(row, arm=arm))] for arm, weight in weights.items())
            assert row["estimate"] == pytest.approx(expected, abs=1e-9)
            if row["ar_coefficient"] == 0.0 and row["contrast"].startswith("IGNORED_AR"):
                assert row["estimate"] == 0.0


def test_main_writes_the_plan_and_aggregates_only(tmp_path):
    """A tiny run writes the plan and every aggregate table, and refuses an existing directory."""
    output = tmp_path / "panel"
    argv = ["--output", str(output), "--n-cal", "2", "--n-hold", "2", "--n-alt", "2"]
    assert run.main(argv) == 0
    names = {"FITS", "CALIBRATION", "HOLD", "OUTCOMES", "PAIRED", "ORACLE_DIAGNOSTIC", "COST"}
    assert {path.stem for path in output.glob("*.csv")} == names
    meta = json.loads((output / "DESIGN.json").read_text())
    assert meta["seed"] == run.SEED != design.SEED and meta["width"] == design.K20
    assert meta["oracle"]["sees"] == "GENERATOR AR COEFFICIENT" and len(meta["order"]) == 9
    with pytest.raises(SystemExit):
        run.main(argv)
