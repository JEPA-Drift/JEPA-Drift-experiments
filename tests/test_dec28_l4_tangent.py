"""Focused R29-L01 checks on toy and untrained views; run `python -m pytest` from the root."""
import json
from functools import partial
from itertools import combinations

import numpy as np
import pandas as pd
import pytest
import torch

from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b06 as b06
from experiments import dec27_l4_c04_reference as c04
from experiments import dec27_l4_input_center as ic
from experiments import dec27_l4_parity_control as pc
from experiments import dec27_l4_parity_transfer as pt
from experiments import dec28_l4_tangent as tg
from experiments import masked_night_data as d0
from experiments import masked_night_run as e0
from experiments.masked_night_jepa import MaskedJEPA
from experiments.masked_night_reconstruction import (
    FROZEN_RANDOM, JEPA, RECONSTRUCTION, SHUFFLED_JEPA, MaskedReconstruction)
from experiments.masked_night_tokens import fit_normalizer
from experiments.masked_night_train import Checkpoint

COMMIT, PLAN = "0123456789" * 4, tg.PLANS[tg.SYNTHETIC]
MIX = np.eye(64)[:, :8] + np.eye(64)[:, -8:]


def toy(features, loadings=MIX, view=None, affine=False):
    """Control of a torch function of the raw row, deployed as itself unless a view is given."""
    smooth = tg.SmoothMap(features, np.zeros(64), np.ones(64), np.zeros(64), loadings)
    return tg.Control(view or partial(tg.evaluate, smooth), smooth, {}, affine)


def curved(values):
    """A smooth view with odd and even parts."""
    return torch.tanh(values) + 0.2 * values ** 2


def rows_of(control):
    """{center: table row} of one control in the toy world."""
    return {row["center"]: row for row in tg.measure(PLAN, {"TOY": control})[0]}


@pytest.fixture(scope="module")
def pretrain():
    """PRETRAIN rows of the smoke world."""
    world = d0.make_world(e0.SEED, e0.SMOKE.world_id)
    return d0.sample_rows(world, d0.PRETRAIN, e0.SMOKE.recipe.n_pretrain)


@pytest.fixture(scope="module")
def controls():
    """The untrained neural and the PCA control of the synthetic stage."""
    return tg.synthetic_controls()


def test_roles_are_fresh_and_final_roles_are_closed():
    """NORM and DEV are new, CENTER_FIT is that of F28-L01, and no final role can be drawn."""
    plan, old = tg.PLANS[tg.W101], ic.PLANS[ic.W101]
    assert plan.world_id == 101 and list(plan.keys) == ["CENTER_FIT", "NORM", "DEV"]
    assert plan.keys["CENTER_FIT"] == old.keys["CENTER_FIT"] == ("DIAG", 4300000, 1)
    fresh = [plan.keys[d0.NORM], plan.keys[tg.DEV]]
    known = [key for keys in (*pt.KEYS.values(), *pc.KEYS.values(), b01.KEYS, b06.KEYS,
                              ic.RESERVED, *(found.keys for found in ic.PLANS.values()))
             for key in keys.values()]
    known += [c04.reservoir_key(role) for role in c04.FIRST]
    spans = [set(range(key.first, key.first + key.n_base)) for key in (*fresh, *known)]
    assert not spans[0] & spans[1]
    assert not any(new & used for new in spans[:2] for used in spans[2:])
    for role in (d0.CAL, d0.HOLD, d0.ALT):
        with pytest.raises(ValueError, match=f"{role} is closed"):
            ic.draw(plan, role, tg.NULL)
    assert tg.ODD == {"TRUE_CENTER": "ODD_KNOWN", "FIT128": "ODD_FIT128",
                      "FIT1024": "ODD_FIT1024"}


def test_the_lock_has_the_published_lineage_and_the_rule(tmp_path):
    """The FIT centers are those of F28-L01, and a changed history or rule is refused."""
    published, plan = tg.read_published(), tg.PLANS[tg.W101]
    lock = tg.make_lock(plan, published)
    assert lock["rule"] == tg.RULE and lock["closed_roles"] == ["CAL", "HOLD", "ALT"]
    assert {role: found["allocation"] for role, found in lock["roles"].items()} == {
        "CENTER_FIT": tg.REUSED, "NORM": tg.FRESH, "DEV": tg.FRESH}
    assert {name: found["access"] for name, found in lock["centers"].items()} == {
        "TRUE_CENTER": ic.PRIVILEGED, "FIT128": ic.DEPLOYABLE, "FIT1024": ic.DEPLOYABLE}
    assert lock["target_shift"]["final_alt"] is False
    assert "masked_night_readout_ablation.py" in lock["sources"]
    path = tmp_path / "lock.json"
    path.write_text(json.dumps(lock))
    assert tg.read_lock(path, lock["lock_sha256"], plan, published) == lock
    with pytest.raises(ValueError, match="published lock sha256"):
        tg.read_lock(path, "f" * 64, plan, published)
    path.write_text(json.dumps({**lock, "rule": {**lock["rule"], "decision_rtol": 1.0}}))
    with pytest.raises(ValueError, match="lock rule"):
        tg.read_lock(path, lock["lock_sha256"], plan, published)
    history = json.loads(tg.F28_LOCK.read_text())
    path.write_text(json.dumps({**history, "encode_rows": 1}))
    with pytest.raises(ValueError, match="F28-L01 lock content"):
        tg.read_published(path)


def test_an_affine_view_equals_its_tangent(controls):
    """O_c = T_c at every center for the real PCA control, with equal response and rank 8."""
    table, tangents, costs = tg.measure(PLAN, {"PCA": controls["PCA"]})
    assert [row["status"] for row in table] == [tg.QUALIFIED] * 3
    for row in table:
        assert row["affine_gap"] <= ic.AFFINE_RTOL and row["gap_relative"] < 1e-9
        assert row["jacobian_rank"] == row["width"] == row["tangent_n_active"] == 8
        assert row["response_cosine"] == pytest.approx(1.0)
    smooth = controls["PCA"].smooth
    for tangent in tangents.values():
        np.testing.assert_allclose(
            tangent.jacobian, smooth.gain[:, None] * smooth.loadings, rtol=0.0, atol=1e-14)
    assert costs["PCA"]["odd_view_passes"] == 2 and costs["PCA"]["tangent_view_passes"] == 0
    assert costs["PCA"]["tangent_multiply_adds_per_row"] == 512


def test_a_false_affine_claim_fails():
    """The affine identity is checked and not assumed."""
    with pytest.raises(ValueError, match="differs from its affine tangent"):
        tg.measure(PLAN, {"TOY": toy(curved, affine=True)})


def test_a_nonlinear_jacobian_is_the_analytic_one():
    """A curved view has its known derivative at each center and a tangent that is not its code."""
    table, tangents, _ = tg.measure(PLAN, {"TOY": toy(curved)})
    assert [row["status"] for row in table] == [tg.QUALIFIED] * 3
    for (_, center), tangent in tangents.items():
        at = tangent.center
        slope = 1.0 - np.tanh(at) ** 2 + 0.4 * at
        np.testing.assert_allclose(tangent.jacobian, slope[:, None] * MIX, rtol=0.0, atol=1e-12)
        np.testing.assert_array_equal(tangent(at[None]), np.zeros((1, 8)))
        with pytest.raises(ValueError):
            tangent.jacobian.setflags(write=True)
    assert min(row["gap_relative"] for row in table) > 1e-2


@pytest.mark.parametrize("arm", (JEPA, RECONSTRUCTION, SHUFFLED_JEPA, FROZEN_RANDOM))
def test_the_production_map_is_reproduced_before_use(arm, pretrain):
    """Restore, normalization, tokens and readout agree with the deployed view, then derive."""
    generator = torch.Generator().manual_seed(29)
    model = MaskedReconstruction(generator, **e0.ARCHITECTURE) if arm == RECONSTRUCTION else (
        MaskedJEPA(generator, **e0.ARCHITECTURE))
    state = (model.online if arm == FROZEN_RANDOM else model).state_dict()
    checkpoint = Checkpoint(
        0, 0, e0.ARCHITECTURE, fit_normalizer(pretrain, d0.PRETRAIN), state)
    control = tg.checkpoint_control(arm, checkpoint, pretrain)
    rows = ic.draw(PLAN, ic.DEV, tg.NULL)[0, :64]
    gap, size = tg.primal_gap(control, rows)
    assert 0.0 < gap <= tg.RULE["primal_rtol"]
    found = tg.differentiate(control, rows[0], size)
    assert found.fields["status"] == tg.QUALIFIED, found.fields
    step = 1e-3 * np.random.default_rng(0).standard_normal(64) * control.smooth.unit
    ends = tg.evaluate(control.smooth, np.stack([rows[0] + step, rows[0] - step]))
    expected = (ends[0] - ends[1]) / 2.0
    np.testing.assert_allclose(
        found.tangent((rows[0] + step)[None])[0], expected, rtol=0.0,
        atol=1e-3 * np.abs(expected).max())


def test_nan_is_refused_and_not_read_as_missing(controls):
    """The tangent keeps the full-row convention of the deployed views."""
    tangent = tg.measure(PLAN, {"PCA": controls["PCA"]})[1]["PCA", "FIT1024"]
    rows = ic.draw(PLAN, ic.DEV, tg.NULL)[0, :4].copy()
    rows[0, 0] = np.nan
    for call in (tangent, controls["PCA"].view, controls[FROZEN_RANDOM].view):
        with pytest.raises(ValueError, match="must be finite"):
            call(rows)


def test_a_low_rank_tangent_keeps_its_width_and_shows_its_rank():
    """Three directions in eight columns stay three directions in eight columns."""
    row = rows_of(toy(torch.tanh, loadings=MIX[:, [0, 1, 2, 0, 1, 2, 0, 1]]))["FIT1024"]
    assert row["status"] == tg.QUALIFIED
    assert row["width"] == 8 and row["tangent_n_active"] == 8 and row["jacobian_rank"] == 3
    assert row["jacobian_effective_rank"] <= 3.0 + 1e-9
    assert row["tangent_effective_rank"] <= 3.0 + 1e-9


def test_a_bad_derivative_is_withheld_with_its_reason():
    """No gradient, a wrong gradient, a kink and another primal each have their own status."""
    detached = rows_of(toy(lambda values: torch.tanh(values.detach())))
    halved = rows_of(toy(lambda values: 0.5 * values + 0.5 * values.detach()))
    kink = rows_of(toy(torch.relu))["TRUE_CENTER"]
    other = toy(curved)
    other = rows_of(other._replace(view=lambda rows: 1.01 * tg.evaluate(other.smooth, rows)))
    assert {row["status"] for row in detached.values()} == {tg.UNSUPPORTED}
    assert all("RuntimeError" in row["limitation"] for row in detached.values())
    assert {row["status"] for row in halved.values()} == {tg.UNSTABLE}
    assert kink["status"] == tg.UNSTABLE and "fd_gap" in kink["limitation"]
    assert {row["status"] for row in other.values()} == {tg.PRIMAL_MISMATCH}
    for row in (*detached.values(), *halved.values(), kink, *other.values()):
        assert "tangent_sha256" not in row and "gap_rms" not in row


def test_an_even_view_has_no_tangent_at_its_center():
    """A zero Jacobian gives a withheld control and no invented direction."""
    row = rows_of(toy(torch.cos))["TRUE_CENTER"]
    assert row["jacobian_rank"] == 0 and row["status"] == tg.NO_ACTIVE
    assert row["limitation"] == "no active NORM column: odd tangent"


def test_a_tangent_that_reads_later_rows_fails(monkeypatch):
    """The causal witness is no constant."""
    monkeypatch.setattr(tg.Tangent, "__call__", lambda self, rows: (
        (rows - self.center) @ self.jacobian + rows.mean()))
    with pytest.raises(ValueError, match="tangent codes read later rows"):
        tg.measure(PLAN, {"TOY": toy(curved)})


def test_only_the_privileged_tangent_reads_the_truth(monkeypatch):
    """Another true center leaves every operational tangent and its NORM scale as they were."""
    before = rows_of(toy(curved))
    monkeypatch.setattr(ic, "true_center", lambda null: np.full(64, 0.25))
    after = rows_of(toy(curved))
    names = "tangent_sha256", "tangent_transform_sha256", "odd_transform_sha256", "gap_rms"
    moved = {center for center in before
             if any(before[center][name] != after[center][name] for name in names)}
    assert moved == {"TRUE_CENTER"}
    assert {center for center, row in before.items() if row["depends_on_truth"]} == moved


def test_a_leaking_operational_center_fails(monkeypatch):
    """The access witness catches an operational arm that is given the true center."""
    monkeypatch.setitem(tg.ODD, "FIT1024", "ODD_KNOWN")
    with pytest.raises(ValueError, match="ODD_KNOWN failed access"):
        control = toy(curved)
        centers = ic.fit_centers(PLAN, tg.NULL)[1]
        dev = ic.draw(PLAN, ic.DEV, tg.NULL)
        codes = ic.encode({"TOY": control.view}, dev, centers)["TOY"]
        tangent = tg.differentiate(control, centers["FIT1024"], 1.0).tangent
        tg.check_access(control, tangent, tg.ODD["FIT1024"], {
            **centers, "TRUE_CENTER": centers["FIT1024"] - 1.0}, 1.0, codes, dev)


def test_the_synthetic_stage_draws_no_final_role(monkeypatch, capsys):
    """The whole toy stage qualifies on FIT, NORM and DEV rows of the smoke world alone."""
    drawn, sample = set(), d0.sample_rows

    def record(world, role, n, *, replicate=0):
        """Note the generator coordinates and draw."""
        drawn.add((world.world_id, role))
        return sample(world, role, n, replicate=replicate)

    monkeypatch.setattr(d0, "sample_rows", record)
    monkeypatch.setattr(d0, "sample_pair", None)
    assert tg.main(["synthetic"]) == 0
    assert drawn == {(990001, role) for role in ("PRETRAIN", "PRE_DEV", "DIAG", "NORM")}
    printed = capsys.readouterr().out
    assert printed.count(f" {tg.QUALIFIED} ") == 6 and "status=READY" in printed


def test_the_ready_file_leads_to_the_exact_tangents(tmp_path, monkeypatch, controls):
    """lock and qualify write the small deliverables, and a consumer gets checked tangents."""
    lock, output, private = (tmp_path / name for name in ("lock.json", "public", "private"))
    monkeypatch.setattr(tg, "load_controls", lambda *args, **options: (
        {"PCA": controls["PCA"]}, {FROZEN_RANDOM: "NO_VERIFIED_L12_VIEW"}))
    assert tg.main(["lock", "--output", str(lock)]) == 0
    command = [
        "qualify", "--lock", str(lock), "--lock-sha256",
        json.loads(lock.read_text())["lock_sha256"], "--source-csv", "l05.csv",
        "--checkpoint-dir", "l13", "--device", "cuda:0", "--code-commit", COMMIT,
        "--output-dir", str(output), "--private-dir", str(private)]
    assert tg.main(command) == 0
    body = json.loads((output / tg.READY_FILE).read_text())
    assert body["status"] == tg.READY and body["scope"]["final_roles_read"] == []
    assert body["unavailable"] == {FROZEN_RANDOM: "NO_VERIFIED_L12_VIEW"}
    assert body["roles"]["CENTER_FIT"]["allocation"] == tg.REUSED
    assert {"odd_median_seconds", "tangent_median_seconds"} <= set(body["cost"]["views"]["PCA"])
    table = pd.read_csv(output / tg.TABLE_FILE)
    assert list(table) == list(tg.COLUMNS) and len(table) == 3
    assert {path.name for path in output.iterdir()} == {tg.READY_FILE, tg.TABLE_FILE}
    arrays = private / tg.ARRAYS_FILE
    tangents = tg.load_tangents(output / tg.READY_FILE, arrays)
    assert list(tangents) == [("PCA", center) for center in ic.CENTERS]
    pairs = combinations([tangent.sha256 for tangent in tangents.values()], 2)
    assert all(left != right for left, right in pairs)
    with pytest.raises(FileExistsError):
        tg.main(command)
    arrays.write_bytes(arrays.read_bytes() + b"x")
    with pytest.raises(ValueError, match="tangent arrays"):
        tg.load_tangents(output / tg.READY_FILE, arrays)
