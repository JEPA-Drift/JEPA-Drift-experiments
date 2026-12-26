"""Focused L01 contract checks; run `python -m pytest` from the repository root."""
from dataclasses import FrozenInstanceError, asdict, replace

import numpy as np
import pytest

from experiments import dec26_l4_l01 as l01
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_run as run

P = l01.PROTOCOL


def test_units_keep_world_and_initialization_separate():
    assert P.seed == run.SEED == 20261225
    assert P.world_ids == (101, 102, 103) and P.init_ids == (0, 1)
    assert P.pilot == l01.Unit(world_id=101, init_id=0) == P.units[0]
    assert [(unit.world_id, unit.init_id) for unit in P.units] == [
        (101, 0), (101, 1), (102, 0), (102, 1), (103, 0), (103, 1)]
    assert P.development_world_id == run.PRIMARY.world_id == 0
    assert P.smoke_world_id == run.SMOKE.world_id == 990001
    assert P.cells == run.CELLS == (d0.LINEAR_SHARED, d0.NONLINEAR_SHARED)
    for ids in ((0, 101), (0, 0), (990001, 0), (104, 0), (101, 2), (101, True), (101.0, 0)):
        with pytest.raises(ValueError):
            l01.Unit(*ids)


def test_primary_checkpoint_is_the_fixed_final_epoch():
    assert P.epochs == 40 and P.checkpoint_rule == "FINAL_EPOCH"
    assert asdict(l01.primary_recipe()) == {**asdict(run.PRIMARY.recipe), "epochs": 40}
    assert P.logged_fields == ("updates", "budget_updates", "epochs_scored")
    assert set(P.logged_fields) <= set(run.COLUMNS)


def test_arms_readouts_and_contrasts():
    arms = {arm.name: arm for arm in P.arms}
    trained = {run.JEPA, run.SHUFFLED_JEPA, run.RECONSTRUCTION}
    assert len(P.arms) == len(run.ARMS) and set(arms) == set(run.ARMS)
    assert run.CONTROLS[run.JEPA][1] == "EMA_TEACHER_LATENT"
    assert all(arm.epochs == (40 if name in trained else 0) for name, arm in arms.items())
    encoders = trained | {run.FROZEN_RANDOM}
    assert encoders == set(run.LEARNED_ARMS)
    assert {name for name, arm in arms.items() if arm.uses_init} == encoders
    assert all(arm.dim == (64 if name == run.RAW else 8) for name, arm in arms.items())
    assert run.LATENT_DIM == 8
    token_pca, mean = arms[run.JEPA].readouts
    assert P.primary_readout == token_pca == l01.Readout("TOKEN_PCA", 8, d0.PRETRAIN, "PRIMARY")
    assert mean == l01.Readout("MEAN", 8, None, "MECHANISTIC_COMPARISON")
    for name, arm in arms.items():
        assert arm.readouts == ((token_pca, mean) if name in encoders else ())
    assert [(c.minuend, c.subtrahend) for c in P.contrasts] == [
        (run.JEPA, run.SHUFFLED_JEPA), (run.JEPA, run.RECONSTRUCTION)]


def test_roles_and_selection():
    roles = tuple(use.role for use in P.roles)
    assert roles == (
        "PRETRAIN", "PRE_DEV", "HEAD_TRAIN", "HEAD_DEV", "NORM", "CAL", "HOLD", "ALT", "DIAG")
    assert roles == tuple(role for role in d0.ROLES if role != d0.GENERATOR_DESIGN)
    assert [use.role for use in P.roles if use.may_select] == [d0.HEAD_DEV]
    assert P.downstream_label == "DOWNSTREAM_SELECTED"


def test_targets_and_evaluation():
    assert P.targets == (
        ("MEAN", 0.05), ("MEAN", 0.2231435513142),
        ("COVARIANCE", 0.05), ("COVARIANCE", 0.2231435513142))
    assert P.strata == monitor.STRATA == ("CLEAN", "PRIVATE_SCALE_X2")
    assert P.alphas == monitor.ALPHAS == (0.01, 0.025, 0.05)
    assert P.evaluation == (
        ("CAL", "PATH_MAXIMA"), ("HOLD", "ATTAINED_RISK"),
        ("ALT", "FIRST_HIT"), ("ALT", "CAPPED_LOSS"))


def test_timeline_and_prealarm_loss():
    assert (P.ticks, P.first_score_tick, P.onset_tick) == (375, 65, 126)
    assert (P.useful_last_tick, P.loss_cap, P.prealarm_loss) == (250, 125, 125)
    assert P.generator_onset == d0.ONSET == 125 == P.onset_tick - 1
    hits = np.array([65, 125, 126, 250, 251, monitor.NO_ALARM])
    outcome = monitor.alarm_outcomes(hits)
    assert outcome["prealarm"].tolist() == [True, True, False, False, False, False]
    assert outcome["useful"].tolist() == [False, False, True, True, False, False]
    assert outcome["loss"].tolist() == [125, 125, 1, 125, 125, 125]


def test_protocol_is_deeply_immutable():
    assert isinstance(hash(P), int)
    for record, name in (
            (P, "epochs"), (P.pilot, "world_id"), (P.arms[0], "epochs"),
            (P.primary_readout, "dim"), (P.contrasts[0], "minuend"), (P.roles[0], "may_select")):
        with pytest.raises(FrozenInstanceError):
            setattr(record, name, None)
    with pytest.raises(TypeError):
        l01.Protocol(epochs=80)
    with pytest.raises(TypeError):
        replace(P, epochs=80)
    with pytest.raises(TypeError):
        P.arms[0] = P.arms[1]
