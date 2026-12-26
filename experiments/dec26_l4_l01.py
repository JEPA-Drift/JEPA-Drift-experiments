"""L01 prospective contract: fixed checkpoint, readouts, run units and evaluation schema.

PROTOCOL is fixed before any prospective world is drawn. This module only declares: it draws no
data, trains nothing, calibrates nothing and loads no checkpoint. Names and monitor constants
are imported from the masked_night modules, which stay authoritative.

Units: world_id keys the generator and init_id keys the initial weights. Never merge them or
pass an init_id as a seed or world_id. One init_id gives every arm with uses_init the same
initial encoder. Both cells of a world observe the same source draws, so they are one
independent replicate and not two. The units are a maximum, not a commitment to run them all.

Checkpoint: the primary state of a trained arm is the one after epoch 40, with every epoch
complete and no early stop. PRE_DEV scores are logged and never choose it, so the selected
epoch of the historical E0 run is not the primary checkpoint.

Readouts: TOKEN_PCA is primary and MEAN is the mechanistic comparison, both on encoder arms.
PCA, MASKED_RIDGE and RAW are evaluated on their own embedding. RAW has 64 dimensions, so it is
a reference and not a matched control. Contrasts are minuend minus subtrahend at the primary
readout; on loss, a negative value favors JEPA.

Evaluation: ticks are one-based except generator_onset. CAL path maxima set one threshold per
alpha, HOLD gives attained risk, and ALT gives first hit and loss. An alarm before onset_tick
is the first hit of its path, is never reset, and costs the full loss_cap. PRIVATE_SCALE_X2 is
a stratum name only: the D0 generator does not define its transform.
"""
from dataclasses import dataclass
from itertools import product

from experiments.masked_night_data import (
    ALT, CAL, DIAG, HEAD_DEV, HEAD_TRAIN, HOLD, KL_LEVELS, LINEAR_SHARED, NONLINEAR_SHARED,
    NORM, OBS_DIM, ONSET, PRE_DEV, PRETRAIN, TARGET_KINDS, TICKS)
from experiments.masked_night_linear import MASKED_RIDGE, PCA, RAW
from experiments.masked_night_monitor import (
    ALPHAS, FIRST_TICK, LOSS_CAP, STRATA, USEFUL_FIRST, USEFUL_LAST)
from experiments.masked_night_reconstruction import (
    FROZEN_RANDOM, JEPA, RECONSTRUCTION, SHUFFLED_JEPA)
from experiments.masked_night_train import Recipe

WORLD_IDS, INIT_IDS = (101, 102, 103), (0, 1)
EPOCHS, DIM = 40, 8
PATH_MAXIMA, ATTAINED_RISK = "PATH_MAXIMA", "ATTAINED_RISK"
FIRST_HIT, CAPPED_LOSS = "FIRST_HIT", "CAPPED_LOSS"
FINAL_EPOCH, DOWNSTREAM_SELECTED = "FINAL_EPOCH", "DOWNSTREAM_SELECTED"


@dataclass(frozen=True)
class Unit:
    """One core training unit; swapped, development and smoke identifiers are rejected."""
    world_id: int
    init_id: int

    def __post_init__(self):
        for name, allowed in (("world_id", WORLD_IDS), ("init_id", INIT_IDS)):
            value = getattr(self, name)
            if type(value) is not int or value not in allowed:
                raise ValueError(f"{name} must be one of {allowed}, got {value!r}")


@dataclass(frozen=True)
class Readout:
    """Unlabeled readout of a frozen encoder with dim columns; fit_role None means no fit."""
    name: str
    dim: int
    fit_role: "str | None"
    purpose: str


@dataclass(frozen=True)
class Arm:
    """Arm schema; without readouts, dim is the width of the arm's own embedding."""
    name: str
    dim: int
    epochs: int
    uses_init: bool
    readouts: tuple


@dataclass(frozen=True)
class Contrast:
    """Paired difference, minuend minus subtrahend, within one world, cell and init_id."""
    minuend: str
    subtrahend: str


@dataclass(frozen=True)
class RoleUse:
    """Only permitted use of one data role; may_select never extends to the primary analysis."""
    role: str
    use: str
    may_select: bool = False


TOKEN_PCA_8 = Readout("TOKEN_PCA", DIM, PRETRAIN, "PRIMARY")
MEAN_8 = Readout("MEAN", DIM, None, "MECHANISTIC_COMPARISON")
READOUTS = (TOKEN_PCA_8, MEAN_8)
ARMS = (
    Arm(JEPA, DIM, EPOCHS, True, READOUTS),
    Arm(SHUFFLED_JEPA, DIM, EPOCHS, True, READOUTS),
    Arm(RECONSTRUCTION, DIM, EPOCHS, True, READOUTS),
    Arm(FROZEN_RANDOM, DIM, 0, True, READOUTS),
    Arm(PCA, DIM, 0, False, ()),
    Arm(MASKED_RIDGE, DIM, 0, False, ()),
    Arm(RAW, OBS_DIM, 0, False, ()))
ROLE_USES = (
    RoleUse(PRETRAIN, "FIT_ARMS_AND_TOKEN_PCA"),
    RoleUse(PRE_DEV, "LOGGED_DIAGNOSTIC"),
    RoleUse(HEAD_TRAIN, "DOWNSTREAM_HEAD_FIT"),
    RoleUse(HEAD_DEV, DOWNSTREAM_SELECTED, may_select=True),
    RoleUse(NORM, "MONITOR_REFERENCE"),
    RoleUse(CAL, PATH_MAXIMA),
    RoleUse(HOLD, ATTAINED_RISK),
    RoleUse(ALT, "FIRST_HIT_AND_LOSS"),
    RoleUse(DIAG, "DIAGNOSTIC_ONLY"))


@dataclass(frozen=True, init=False)
class Protocol:
    """The contract; init=False makes field overrides and dataclasses.replace raise."""
    seed: int = 20261225
    cells: tuple = (LINEAR_SHARED, NONLINEAR_SHARED)
    world_ids: tuple = WORLD_IDS
    init_ids: tuple = INIT_IDS
    pilot: Unit = Unit(WORLD_IDS[0], INIT_IDS[0])
    units: tuple = tuple(Unit(*ids) for ids in product(WORLD_IDS, INIT_IDS))
    development_world_id: int = 0
    smoke_world_id: int = 990001
    epochs: int = EPOCHS
    checkpoint_rule: str = FINAL_EPOCH
    logged_fields: tuple = ("updates", "budget_updates", "epochs_scored")
    arms: tuple = ARMS
    primary_readout: Readout = TOKEN_PCA_8
    contrasts: tuple = (Contrast(JEPA, SHUFFLED_JEPA), Contrast(JEPA, RECONSTRUCTION))
    roles: tuple = ROLE_USES
    downstream_label: str = DOWNSTREAM_SELECTED
    targets: tuple = tuple(product(TARGET_KINDS, KL_LEVELS))
    strata: tuple = STRATA
    alphas: tuple = ALPHAS
    evaluation: tuple = (
        (CAL, PATH_MAXIMA), (HOLD, ATTAINED_RISK), (ALT, FIRST_HIT), (ALT, CAPPED_LOSS))
    ticks: int = TICKS
    first_score_tick: int = FIRST_TICK
    onset_tick: int = USEFUL_FIRST
    useful_last_tick: int = USEFUL_LAST
    loss_cap: int = LOSS_CAP
    prealarm_loss: int = LOSS_CAP
    generator_onset: int = ONSET


PROTOCOL = Protocol()


def primary_recipe():
    """Fresh existing Recipe with its defaults and the fixed epoch count."""
    return Recipe(epochs=PROTOCOL.epochs)
