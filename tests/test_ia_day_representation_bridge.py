"""Representation bridge: clock and width checks, causal scoring, common CAL rule and cohort-exact pairing."""
import json
from dataclasses import replace

import numpy as np
import pytest

from experiments import ia_day_design as design
from experiments import ia_day_representation_bridge as bridge
from experiments.audit_shape_runner import endpoint
from experiments.ia_day_precondition import fit_operators
from experiments.pca_ia_continuous import strict_cutoff

SEED, DIMENSION, CUT = 7, 8, 200
CELL = next(cell for cell in design.MATRIX if cell.width == design.K20)
DAYS = np.arange(1, design.LENGTH + 1)
LOADING = 0.2 * np.random.default_rng(11).standard_normal((design.K20, DIMENSION))
ORIGIN = ("P0_SYNTHETIC", "SAME_DAY_ROWS")


def make_inputs(source, role, n, cell=CELL):
    """Input panel of n keyed synthetic bases, plus then minus paths for ALT roles."""
    rows = design.realize(source, cell, role, range(n))[0].rows
    signs = (1, -1) if role in design.ALT_ROLES else (0,)
    paths = tuple((base, sign) for sign in signs for base in range(n))
    return bridge.Panel(bridge.Cohort(*ORIGIN, role, cell.name, paths), rows, DAYS, DAYS, DAYS)


def import_toy(inputs):
    """Row-local synthetic stand-in for an external frozen encoder."""
    return bridge.latent_panel(inputs, np.tanh(inputs.values @ LOADING), inputs.available_at, "TOY_TANH",
                               "ROW LOCAL, FIXED WEIGHTS", inputs.digests)


def view(name, inputs):
    """Panel read by one arm."""
    return import_toy(inputs) if name == "IMPORTED" else inputs


@pytest.fixture(scope="module")
def source():
    """Small-width source."""
    return design.make_source(SEED, design.K20)


@pytest.fixture(scope="module")
def fit(source):
    """FIT panel dated before day 1."""
    days = np.arange(1 - len(source.fit.rows), 1)
    return bridge.Panel(bridge.Cohort(*ORIGIN, "FIT", "CLEAN", ((0, 0),)), source.fit.rows[None], days, days, days)


@pytest.fixture(scope="module")
def encoders(fit):
    """The three controls and one imported representation."""
    return {"IDENTITY": bridge.fit_encoder("IDENTITY", fit), "PCA": bridge.fit_encoder("PCA", fit, DIMENSION),
            "RANDOM": bridge.fit_encoder("RANDOM", fit, DIMENSION, seed=3),
            "IMPORTED": bridge.fit_encoder("IDENTITY", import_toy(fit))}


@pytest.fixture(scope="module")
def outcomes(source, encoders):
    """ALT outcomes of every arm on one cohort after calibration on the same two null cells."""
    nulls = [make_inputs(source, "CAL", 20, cell) for cell in (design.clean(CELL), CELL)]
    alt, table = make_inputs(source, "ALT", 3), {}
    for name, encoder in encoders.items():
        calibration = bridge.calibrate(bridge.score(encoder, view(name, panel)) for panel in nulls)
        table[name] = bridge.evaluate(calibration, bridge.score(encoder, view(name, alt)), 0.05)
    return table


def test_time_boundary(source):
    """Late, premature, unordered, untyped and missing timestamps are rejected; dates are accepted."""
    panel = make_inputs(source, "HOLD", 2)
    cases = (("available_at", DAYS + 1, "future"), ("available_at", DAYS - 1, "precedes"),
             ("observed_at", DAYS[::-1], "order"), ("scored_at", DAYS.astype(float), "timestamps"))
    for name, clock, message in cases:
        with pytest.raises(ValueError, match=message):
            replace(panel, **{name: clock})
    late = DAYS.copy()
    late[CUT] += 1
    with pytest.raises(ValueError, match="future"):
        replace(panel, available_at=late)
    dates = np.datetime64("2000-01-01") + DAYS
    dated = replace(panel, observed_at=dates, available_at=dates, scored_at=dates)
    missing = dates.copy()
    missing[5] = np.datetime64("NaT")
    with pytest.raises(ValueError):
        replace(dated, available_at=missing)
    with pytest.raises(ValueError):
        replace(panel, available_at=dates)


def test_dimension_boundary(source, fit, encoders):
    """Widths, retained dimensions, seeds, epoch length and path counts are checked."""
    panel = make_inputs(source, "HOLD", 2)
    with pytest.raises(ValueError, match="width"):
        encoders["PCA"].encode(replace(panel, values=panel.values[:, :, :-1]))
    bad = (("PCA", design.K20 + 1, None), ("PCA", 2, None), ("PCA", 8.0, None), ("IDENTITY", 5, None),
           ("RANDOM", 5, None), ("PCA", 5, 1), ("OTHER", 5, None))
    for kind, dimension, seed in bad:
        with pytest.raises(ValueError):
            bridge.fit_encoder(kind, fit, dimension, seed)
    with pytest.raises(ValueError):
        bridge.fit_encoder("PCA", panel, DIMENSION)
    with pytest.raises(ValueError, match="paths"):
        replace(panel, values=panel.values[:1])
    short = replace(panel, values=panel.values[:, :100], observed_at=DAYS[:100], available_at=DAYS[:100],
                    scored_at=DAYS[:100])
    with pytest.raises(ValueError, match="epoch"):
        bridge.score(encoders["PCA"], short)


def test_fit_precedes_monitoring(source, fit):
    """An encoder whose FIT rows reach the monitored clock cannot encode, and its state is read-only."""
    later = {name: getattr(fit, name) + 1 for name in bridge.CLOCKS}
    encoder = bridge.fit_encoder("PCA", replace(fit, **later), DIMENSION)
    with pytest.raises(ValueError, match="FIT rows"):
        encoder.encode(make_inputs(source, "HOLD", 1))
    assert not any(array.flags.writeable for array in (encoder.center, encoder.scale, encoder.matrix))


def test_no_future_row_access(source, encoders):
    """Changing rows from one index on leaves every earlier encoded row and score unchanged."""
    panel = make_inputs(source, "ALT", 1)
    values = panel.values.copy()
    values[:, CUT:] += 5.0
    changed = replace(panel, values=values, digests=None)
    for name, encoder in encoders.items():
        before, after = (view(name, item) for item in (panel, changed))
        rows, moved = encoder.encode(before), encoder.encode(after)
        np.testing.assert_allclose(moved[:, :CUT], rows[:, :CUT], atol=1e-10)
        assert np.abs(moved[:, CUT] - rows[:, CUT]).max() > 1e-3
        paths = [bridge.score(encoder, item).path for item in (before, after)]
        np.testing.assert_allclose(paths[1][:, :CUT], paths[0][:, :CUT], atol=1e-8)


def test_identity_matches_the_static_arm(source, encoders):
    """IDENTITY reproduces the existing STATIC_G0 score path."""
    panel = make_inputs(source, "HOLD", 2)
    expected = fit_operators(source.fit).path("STATIC_G0", panel.values, source.fit)
    np.testing.assert_allclose(bridge.score(encoders["IDENTITY"], panel).path, expected, atol=1e-7)


def test_controls_record_the_retained_subspace(fit, encoders):
    """Random projections are seeded, PCA keeps the most FIT variance and records are JSON-ready."""
    again, other = (bridge.fit_encoder("RANDOM", fit, DIMENSION, seed=seed) for seed in (3, 4))
    np.testing.assert_array_equal(again.matrix, encoders["RANDOM"].matrix)
    assert np.abs(other.matrix - again.matrix).max() > 1e-3
    records = json.loads(json.dumps({name: encoder.record() for name, encoder in encoders.items()}))
    assert records["PCA"]["retained_dimension"] == DIMENSION
    assert records["PCA"]["dropped_axes"] == design.K20 - DIMENSION
    assert records["PCA"]["fit_variance_share"] > records["RANDOM"]["fit_variance_share"]
    assert records["IDENTITY"]["fit_variance_share"] == pytest.approx(1.0)
    assert records["IMPORTED"]["upstream"] == "TOY_TANH" and records["IMPORTED"]["input_width"] == DIMENSION
    assert json.loads(json.dumps(bridge.describe()))["epoch"] == 375


def test_every_representation_uses_the_same_cal_rule(outcomes):
    """Each arm has its own maxima, the same CAL cohorts and the largest strict cutoff."""
    reference = outcomes["IDENTITY"].calibration.identities
    assert set(reference) == {CELL.name, design.clean(CELL).name}
    for outcome in outcomes.values():
        maxima = outcome.calibration.maxima
        assert outcome.calibration.identities == reference
        assert outcome.cutoffs[outcome.binding] == max(strict_cutoff(values, 0.05)[0] for values in maxima.values())
        assert all(len(values) == 20 for values in maxima.values())


def test_calibration_is_strict_and_independent(source, encoders, outcomes):
    """Unattainable levels never alarm; non-CAL maxima, reused CAL rows and foreign encoders are rejected."""
    calibration, alt = outcomes["PCA"].calibration, make_inputs(source, "ALT", 3)
    scored = bridge.score(encoders["PCA"], alt)
    assert (bridge.evaluate(calibration, scored, 0.01).days == -1).all()
    with pytest.raises(ValueError, match="CAL panels"):
        bridge.calibrate([scored])
    with pytest.raises(ValueError, match="encoder"):
        bridge.evaluate(calibration, bridge.score(encoders["RANDOM"], alt), 0.05)
    cal = make_inputs(source, "CAL", 2)
    reused = replace(cal, cohort=replace(cal.cohort, role="HOLD"))
    with pytest.raises(ValueError, match="reuse CAL"):
        bridge.evaluate(calibration, bridge.score(encoders["PCA"], reused), 0.05)


def test_pairing_averages_signs_and_applies_the_dimension_policy(outcomes):
    """Differences are per base; unequal dimensions pair only when the policy allows it."""
    for name in ("RANDOM", "IMPORTED"):
        row = bridge.pair(outcomes["PCA"], outcomes[name], same_dimension=True)
        losses = [endpoint(outcomes[arm].days)[1].reshape(2, 3).mean(axis=0) for arm in ("PCA", name)]
        assert row["n_base"] == 3 and row["outcome"] == "CAPPED_LOSS"
        assert row["estimate"] == pytest.approx(float(np.mean(losses[0] - losses[1])))
    assert bridge.pair(outcomes["PCA"], outcomes["PCA"], same_dimension=True)["estimate"] == 0.0
    with pytest.raises(ValueError, match="dimension"):
        bridge.pair(outcomes["IDENTITY"], outcomes["PCA"], same_dimension=True)
    row = bridge.pair(outcomes["IDENTITY"], outcomes["PCA"], same_dimension=False)
    assert [row[side]["retained_dimension"] for side in ("arm", "reference")] == [design.K20, DIMENSION]


def test_pairing_requires_the_same_source_cohort(source, outcomes):
    """Source, access, role, cell, path order, input rows, clock and CAL cohorts must all agree."""
    panel, arm, reference = make_inputs(source, "ALT", 3), outcomes["PCA"], outcomes["RANDOM"]
    cohort = panel.cohort
    assert panel.identity == arm.identity == reference.identity
    changes = dict(source="OTHER", access="NEXT_DAY_ROWS", role="DEV_ALT", cell="OTHER")
    variants = {name: replace(panel, cohort=replace(cohort, **{name: value})) for name, value in changes.items()}
    variants["paths"] = replace(panel, cohort=replace(cohort, paths=cohort.paths[::-1]), values=panel.values[::-1])
    variants["inputs"] = replace(panel, values=panel.values + 1.0)
    variants["clock"] = replace(panel, **{name: DAYS + 1 for name in bridge.CLOCKS})
    for name, variant in variants.items():
        with pytest.raises(ValueError, match=f"'{name}'"):
            bridge.pair(arm, replace(reference, identity=variant.identity), same_dimension=True)
    foreign = replace(reference, calibration=replace(reference.calibration, identities={}))
    with pytest.raises(ValueError, match="calibration"):
        bridge.pair(arm, foreign, same_dimension=True)


def test_input_identity_is_bound_to_its_rows(source, outcomes):
    """Carried or supplied digests never outlive their rows, and only a checked input panel lends them to latents."""
    panel, arm = make_inputs(source, "ALT", 3), outcomes["PCA"]
    moved = replace(panel, values=panel.values + 1.0)
    forged = replace(moved, digests=panel.digests)
    assert moved.digests == forged.digests == tuple(map(bridge.digest, moved.values))
    stale = bridge.evaluate(arm.calibration, bridge.score(arm.calibration.encoder, forged), 0.05)
    with pytest.raises(ValueError, match="'inputs'"):
        bridge.pair(stale, arm, same_dimension=True)
    hold = replace(make_inputs(source, "HOLD", 2), values=make_inputs(source, "CAL", 2).values)
    with pytest.raises(ValueError, match="reuse CAL"):
        bridge.evaluate(arm.calibration, bridge.score(arm.calibration.encoder, hold), 0.05)
    latent, other = import_toy(panel), replace(panel.cohort, source="OTHER")
    assert latent.identity == panel.identity and latent.digests != tuple(map(bridge.digest, latent.values))
    with pytest.raises(ValueError, match="origin"):
        replace(latent, values=latent.values + 1.0)
    with pytest.raises(ValueError, match="cohort"):
        replace(latent, cohort=other, origin=panel)
    assert replace(latent, upstream=bridge.INPUT).digests != panel.digests


def test_imported_latents_state_their_origin(source, encoders):
    """Latents need the encoded input digests, a contract and an availability between input and score time."""
    inputs = replace(make_inputs(source, "HOLD", 2), scored_at=DAYS + 1)
    values = np.tanh(inputs.values @ LOADING)

    def load(available_at=DAYS + 1, contract="CAUSAL", digests=inputs.digests):
        return bridge.latent_panel(inputs, values, available_at, "TOY_TANH", contract, digests)

    assert load().identity == inputs.identity
    for options, message in ((dict(available_at=DAYS + 2), "future"), (dict(available_at=DAYS - 1), "precedes"),
                             (dict(contract=""), "contract"), (dict(digests=inputs.digests[::-1]), "order")):
        with pytest.raises(ValueError, match=message):
            load(**options)
    with pytest.raises(ValueError, match="origin"):
        encoders["IMPORTED"].encode(load())
    with pytest.raises(ValueError, match="precedes"):
        bridge.latent_panel(replace(inputs, available_at=DAYS + 1), values, DAYS, "TOY_TANH", "CAUSAL", inputs.digests)
