"""Focused F28-L10-R checks on small synthetic scores; run `python -m pytest` from the root."""
import json
from itertools import product
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_parity_control as pc
from experiments import dec28_l4_f28_l05_outcomes as out
from experiments import dec28_l4_f28_l10 as l10
from experiments import dec28_l4_f28_l10_outcomes as l10r
from experiments import masked_night_run as e0
from experiments.masked_night_data import ALT, CAL, CLEAN, HOLD

ACCEPTED = Path(__file__).parents[1] / "results/dec28_l4_f28_l10"
VIEW, BANK, IDENTITY = "JEPA", "RAW_TAIL_UNIT", {"schema", "scope", "use", "role"}


def toy_approved(raw):
    """(Approved, CAL arrays) of {regime: (40, channel) raw maxima} under one small tail map."""
    fitted = np.arange(1.0, 31.0)[:, None] * [1.0, 1.1, 0.9]
    maps = {view: l10.restore_map(fitted) for view in l10.VIEWS}
    scales = {view: np.array([3.0, 2.0, 7.0]) for view in l10.VIEWS}
    frozen, arrays = l10.Frozen({}, scales, maps), {}
    for stratum, view, rule in product(b01.STRATA, l10.VIEWS, l10.LEVELS):
        paths = np.broadcast_to(raw[stratum][:, None, None], (40, 2, 375, 3))
        values = l10r.unit_values(rule, frozen, view, paths)
        arrays[l10r.label(view, rule, l10.NONE, stratum)] = l10.path_maxima(values)
    return l10r.Approved(l10.TOY, {}, {}, {}, None, frozen, {}, {}, {}), arrays


@pytest.fixture(scope="module")
def smoke(tmp_path_factory):
    """Arguments of a finished toy run, approved by the digests of its own files."""
    root = tmp_path_factory.mktemp("l10r")
    public, private = root / "public", root / "private"
    public.mkdir()
    private.mkdir(mode=0o700)
    assert l10r.main(["smoke", "--output-dir", str(public), "--private-dir", str(private)]) == 0
    digests = {name: e0._sha256((public / f"{name}.json").read_bytes())
               for name in (l10.FIT, l10.DEV, *l10r.STAGES)}
    return SimpleNamespace(
        scope=l10.TOY, pins=digests, published=public, output_dir=public, private_dir=private,
        maps=private / l10.MAPS_FILE, device="cpu", code_commit=None,
        **{f"{stage.lower()}_sha256": digests[stage] for stage in l10r.STAGES})


def test_the_pins_are_the_accepted_files():
    """Pinned digests, commit, keys and scale lineage are those of the delivered FIT and DEV."""
    for stage, digest in l10r.PUBLISHED.items():
        body = json.loads(out.read_exact(ACCEPTED / f"{stage}.json", digest))
        assert body["code_commit"] == l10r.FIT_COMMIT
        assert body["design_sha256"] == l10r.DESIGN_SHA256
    sizes = {role: key.n_base for role, key in l10r.COHORTS[l10.PRODUCTION].items()}
    assert sizes == {CAL: 512, HOLD: 1024, ALT: 128}
    fit = json.loads((ACCEPTED / "FIT.json").read_bytes())
    table = out.read_table(out.read_exact(ACCEPTED / "FIT.csv", fit["csv_sha256"]))
    l10r.check_scales(fit, table, l10.PRODUCTION)
    fit["anchor"]["PCA"]["scales"][l10.SPREAD] *= 2.0
    with pytest.raises(ValueError, match="PCA RAW_SECOND_MOMENT scale"):
        l10r.check_scales(fit, table, l10.PRODUCTION)


def test_every_registered_contrast_has_its_own_reference():
    """Each question is read, and a search cost uses the oracle of a channel of its bank."""
    assert {one.question for one in l10r.CONTRASTS} == set(l10.CONTRASTS)
    assert len(set(l10r.CONTRASTS)) == 19
    for one in l10r.CONTRASTS:
        reference = l10.ARMS[one.reference]
        assert reference.target == one.target
        if one.question == "SEARCH_COST":
            assert set(reference.channels) < set(l10.ARMS[one.arm].channels)


def test_ranks_keep_ties_and_saturation_strict():
    """Saturated maxima tie at a cutoff that nothing crosses, and a changed count is refused."""
    rng = np.random.default_rng(10)
    raw = {stratum: np.round(rng.gamma(4.0, 3.0, size=(40, 3))) for stratum in b01.STRATA}
    raw[CLEAN][:4] = 99.0
    approved, arrays = toy_approved(raw)
    rows = l10r.seal_cuts(approved, arrays)
    cut = l10r.read_cuts(approved, rows, arrays)[VIEW, BANK][l10.SPREAD]
    assert cut.boundary == approved.frozen.maps[VIEW].levels[0]
    row = next(row for row in rows if (row["view"], row["arm"]) == (VIEW, BANK))
    found = row["ranks"][l10.SPREAD][CLEAN]
    assert found["n_above"] == 0 and found["n_tied"] == found["n_saturated"] >= 4
    scores = np.full((1, 2, 375, 3), 1e6)
    units = l10r.unit_values(l10.TAIL, approved.frozen, VIEW, scores)[..., [0, 2]]
    assert (l10r.read_members(units, [cut.boundary] * 2) == -1).all()
    found["n_tied"] -= 1
    with pytest.raises(ValueError, match=f"sealed {VIEW} {BANK}"):
        l10r.read_cuts(approved, rows, arrays)


def test_a_failed_cal_path_closes_hold():
    """An arm that needs a failed channel has no cutoff, and no final role opens without it."""
    rng = np.random.default_rng(11)
    raw = {stratum: rng.gamma(4.0, 3.0, size=(40, 3)) for stratum in b01.STRATA}
    raw[CLEAN][3, 0] = np.nan
    approved, arrays = toy_approved(raw)
    cuts = l10r.read_cuts(approved, l10r.seal_cuts(approved, arrays), arrays)
    lost = {name for (_, name), cut in cuts.items() if cut is None}
    channel = l10.LOCATIONS[l10.RAW]
    assert lost == {name for name, arm in l10.ARMS.items() if channel in arm.channels}
    approved = approved._replace(cuts=cuts, records={CAL: {}})
    with pytest.raises(ValueError, match="cutoffs missing before HOLD"):
        l10r.open_role(approved, HOLD)
    with pytest.raises(ValueError, match="approved records before ALT"):
        l10r.open_role(approved, ALT)


def test_a_failure_before_the_alarm_is_invalid_and_withheld():
    """An alarm before the failure counts, a later one does not, and both readings agree."""
    values = np.zeros((2, 2, 375, 2))
    values[0, 0, 129:, 0], values[0, 0, 199:, 1] = 2.0, np.nan
    values[0, 1, 149:, 0], values[0, 1, 99:, 1] = 2.0, np.nan
    values[1, 0, 64:], values[1, 1, 125:] = 1.0, 2.0
    members = l10r.read_members(values, [1.0, 1.0])
    assert members.tolist() == [[[130, 0], [0, 0]], [[-1, -1], [126, 126]]]
    assert l10r.bank_hits(members).tolist() == [[130, 0], [-1, 126]]
    for base, sign in product(range(2), range(2)):
        paths = [[None if np.isnan(value) else value for value in column]
                 for column in values[base, sign, 64:].T.tolist()]
        assert l10r.direct_members(paths, [1.0, 1.0]) == members[base, sign].tolist()
    for stage in (HOLD, ALT):
        fields = l10r.outcome(l10.ARMS[BANK], stage, members)
        expected = l10r.direct_arm(stage, l10.ARMS[BANK], members.tolist())
        wrong = [name for name, value in expected.items()
                 if not out.agree(fields.get(name, np.nan), value)]
        assert wrong == [] and fields["n_invalid_neg"] == fields["n_first_tie"] == 1
        assert "mean_delay" not in fields


def test_a_failed_path_keeps_its_scores_up_to_the_failure():
    """One stale path loses its second moment alone, and no earlier score or unit moves."""
    codes = np.random.default_rng(28).standard_normal((4, 2, 375, 8))
    codes = 3.0 + np.arange(1.0, 9.0) * codes
    fits = {(VIEW, part): pc.fit_arm(f"{part}_{VIEW}8", codes) for part in l10.LOCATIONS}
    whole, broken, others = l10.channel_scores(fits, VIEW, codes), codes.copy(), [0, 2, 3]
    broken[1, 0, 200:] = broken[1, 0, 200]
    with pytest.raises(ValueError, match="1 failed paths"):
        l10.channel_scores(fits, VIEW, broken)
    scores = l10r.open_scores(fits, VIEW, broken)
    np.testing.assert_array_equal(scores[others], whole[others])
    assert np.isnan(scores[1, 0, -1]).tolist() == [False, False, True]
    assert not np.isnan(scores[1, 1]).any() and not np.isnan(scores[1, 0, :200]).any()
    frozen = l10.Frozen({}, {}, {VIEW: l10.restore_map(l10.path_maxima(whole))})
    units = l10r.unit_values(l10.TAIL, frozen, VIEW, scores)
    expected = l10.tail_paths(frozen.maps[VIEW], whole)
    np.testing.assert_array_equal(units[1, 0, :200], expected[1, 0, :200])
    np.testing.assert_array_equal(np.isnan(units), np.isnan(scores))


def test_the_smoke_repeats_the_witness_of_the_design_stage(smoke):
    """All records exist, and the toy risks, losses and first members are the approved ones."""
    witness, hold, alt = (pd.read_csv(smoke.published / f"{name}.csv", float_precision="round_trip")
                          for name in (l10.DEV, HOLD, ALT))
    assert hold["record"].value_counts().to_dict() == {"RISK": 72, "RISK_CONTRAST": 152}
    assert alt["record"].value_counts().to_dict() == {
        "CONTRAST": 624, "TARGET": 120, "WORST_CONTRAST": 56, "WORST": 48}
    for record, table in ((l10.RISK, hold), (l10.TARGET, alt), (l10.WORST, alt)):
        expected, found = (part[part["record"] == record] for part in (witness, table))
        for name in set(expected.columns[expected.notna().any()]) - IDENTITY:
            left, right = ([None if pd.isna(value) else value for value in part[name]]
                           for part in (expected, found))
            assert left == right, f"{record} {name}"


def test_approval_refuses_changed_digests_tables_and_ticks(smoke):
    """A verified run is closed, and one changed digest, field or member tick is refused."""
    approved = l10r.run_verify(smoke)
    with pytest.raises(ValueError, match="CAL.json sha256"):
        l10r.run_verify(SimpleNamespace(**{**vars(smoke), "cal_sha256": "0" * 64}))
    with pytest.raises(ValueError, match="approved records before HOLD"):
        l10r.open_role(l10r.bind(smoke), HOLD)
    with pytest.raises(ValueError, match="must still be closed"):
        l10r.run_stage(smoke, ALT)
    table = out.read_table((smoke.published / "ALT.csv").read_bytes())
    l10r.check_direct(table, approved, ALT)
    table.loc[0, "mean_loss"] += 1.0
    with pytest.raises(ValueError, match="differences"):
        l10r.check_direct(table, approved, ALT)
    place = l10r.label(VIEW, BANK, l10.TARGETS[0], CLEAN)
    members = approved.values[ALT][place].copy()
    members[0, 0, 0] = 70 if members[0, 0, 0] != 70 else 71
    arrays = {**approved.values[ALT], place: members}
    with pytest.raises(ValueError, match="ALT replayed"):
        l10r.replay(approved._replace(values={**approved.values, ALT: arrays}), ALT)
