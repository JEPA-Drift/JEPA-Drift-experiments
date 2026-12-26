"""L07 private endpoint counterexample on the frozen epoch-40 pilot arms, linear cell only.

CLI: python -m experiments.dec26_l4_l07 --device DEVICE --output CSV [--smoke]
The run is the L01 pilot unit, or with --smoke the reserved smoke world at reduced sizes. Exit
status is 0 for a published table, even when an arm failed, so read the status column. The
output parent must exist, nothing is overwritten and an unavailable device raises.

Order: L03 refits the L04 factorial on PRETRAIN and freezes every readout before NORM, CAL, HOLD
or ALT is drawn. NORM sets the monitor reference and CLEAN CAL the thresholds. HOLD and ALT are
measured and select nothing.

Cohorts: S0 sampling and mechanisms on new keys, NORM replicate 3 and replicate 20000 + base for
CAL, HOLD and ALT. Both mechanisms change the same ALT null path, so their rows are dependent.
The null twin is not scored and is not HOLD.

Access: every arm reads the 64 OBSERVED_X columns except DIRECT_ENDPOINT, which is told the
endpoint column. That PRIVILEGED_ENDPOINT diagnostic has no FIT row and enters no contrast. RAW
keeps 64 dimensions, so dim_matched is False for it and for every contrast against it.

Table: the L04 FIT rows, then S0 ARM and CONTRAST rows for each readout and arm. A first alarm in
ticks 126 to 250 is useful under PRIVATE_TARGET and task irrelevant under SHARED_NUISANCE.
Early, late and missing alarms are counted for both, and n_invalid counts unresolved paths. The
hold_ columns are attained HOLD risk. FIT digests compare with a published L04 table only on the
same device and library versions.

Scope: L03 and L04 already used this world, so production rows are PILOT_MECHANISTIC and not a
new replicate. Intervals condition on the fits, CAL and one world. This is a linear
counterexample, not a claim about nonlinear sources.
"""
import argparse
import json
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_l03 as l03
from experiments import masked_night_conditional_run as y2
from experiments import masked_night_counterexamples as s0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.dec26_l4_l01 import DIM, MEAN_8, PROTOCOL, READOUTS, TOKEN_PCA_8
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, HOLD, LINEAR_SHARED, NORM, ONSET, SHARED_DIM, TICKS, make_world,
    sample_pair, sample_rows)
from experiments.masked_night_linear import RAW
from experiments.masked_night_monitor import MEAN_BANK
from experiments.masked_night_reconstruction import (
    JEPA, RECONSTRUCTION, SHUFFLED_JEPA, array_sha256)
from experiments.masked_night_train import COMPLETE, resolve_device

NORM_REPLICATE, BASE_REPLICATE = 3, 20000
DESIGN, PRIVILEGED_ENDPOINT = "PRIVATE_ENDPOINT", "PRIVILEGED_ENDPOINT"
ENDPOINT_KEY = (l03.DIRECT, s0.DIRECT_ENDPOINT)
ENDPOINT_RECORD = {
    "readout": l03.DIRECT, "arm": s0.DIRECT_ENDPOINT, "encoder_fit_role": l03.NOT_FITTED,
    "readout_fit_role": l03.NOT_FITTED}
CONTROLS = {**{arm: labels[0] for arm, labels in e0.CONTROLS.items()},
            s0.DIRECT_ENDPOINT: s0.CONTROLS[s0.DIRECT_ENDPOINT]}
PAIRS = (
    ((TOKEN_PCA_8.name, JEPA), (MEAN_8.name, JEPA)),
    *(((readout.name, JEPA), reference) for readout in READOUTS for reference in (
        (readout.name, SHUFFLED_JEPA), (readout.name, RECONSTRUCTION), (l03.DIRECT, RAW))))
UNUSED = ("e0_csv_sha256", "target_kind", "kl_alt_null", "stratum_boundary", "binding")
COLUMNS = tuple(name for name in dict.fromkeys((
    *l03.L04_COLUMNS, *s0.COLUMNS, "access", "reference_dim", "base_replicate",
    "endpoint_space")) if name not in UNUSED)


def check_twins(null, twins):
    """Raise unless both changes are causal and leave every undeclared column bit-identical."""
    private, shared = (twins[name] for name in s0.MECHANISMS)
    others = np.delete(np.arange(null.shape[2]), s0.ENDPOINT)
    kept = {
        "PRIVATE_TARGET prefix": (private, np.s_[:, :ONSET]),
        "SHARED_NUISANCE prefix": (shared, np.s_[:, :ONSET]),
        "PRIVATE_TARGET other columns": (private, np.s_[:, :, others]),
        "SHARED_NUISANCE private columns": (shared, np.s_[:, :, SHARED_DIM:])}
    for name, (changed, part) in kept.items():
        if array_sha256(changed[part]) != array_sha256(null[part]):
            raise ValueError(f"{name} changed against the null twin")


def draw_cohorts(world, screen):
    """NORM rows, ALT null twins and {CAL, HOLD, mechanism: (n, 375, 64) paths} on L07 keys."""
    target = s0._shared_target(world)
    norm = sample_rows(world, NORM, screen.n_norm, replicate=NORM_REPLICATE)
    cohorts = {}
    for role, n in ((CAL, screen.n_cal), (HOLD, screen.n_hold)):
        cohorts[role] = np.stack([
            sample_rows(world, role, TICKS, replicate=BASE_REPLICATE + base) for base in range(n)])
    pairs = [sample_pair(world, target, replicate=BASE_REPLICATE + base)
             for base in range(screen.n_alt)]
    null, shared = (np.stack(side) for side in zip(*pairs))
    private = null.copy()
    private[:, ONSET:, s0.ENDPOINT] += s0.PRIVATE_SHIFT
    twins = {s0.PRIVATE_TARGET: private, s0.SHARED_NUISANCE: shared}
    check_twins(null, twins)
    return norm, null, {**cohorts, **twins}


def _arm_rows(key, screened, facts, alphas):
    # ponytail: repeats the S0 row assembly, share it if a third private-endpoint runner appears.
    readout, arm = key
    for alpha, name in product(alphas, s0.MECHANISMS):
        monitor = screened.monitor(MEAN_BANK, alpha)
        row = {"record": r0.ARM, "readout": readout, "arm": arm, "control": CONTROLS[arm],
               **screened.fields, **facts[name], "alpha": alpha, "status": monitor.status,
               "n_failed": screened.failed.get(name), **s0._hold_fields(monitor)}
        if monitor.threshold is not None:
            row.update(rank_level=monitor.threshold.rank_level,
                       boundary=monitor.threshold.boundary,
                       **s0._outcome_fields(name, monitor.hits[name]))
            if row["n_invalid"] or row["hold_n_invalid"]:
                row["status"] = y2.WITHHELD
        yield row


def _contrast_rows(screens, facts, alphas):
    """First minus second key of each pair on shared bases, with the HOLD risk of both."""
    for pair, alpha, name in product(PAIRS, alphas, s0.MECHANISMS):
        (readout, arm), (reference_readout, reference_arm) = pair
        sides = [screens[key] for key in pair]
        monitors = [side.monitor(MEAN_BANK, alpha) for side in sides]
        row = {"record": r0.CONTRAST, "readout": readout, "arm": arm,
               "reference_readout": reference_readout, "reference_arm": reference_arm,
               "dim": sides[0].fields["dim"], "reference_dim": sides[1].fields["dim"],
               **facts[name], "alpha": alpha, "status": r0.PAIR_UNUSABLE,
               **s0._hold_fields(monitors[0])}
        for field, value in s0._hold_fields(monitors[1]).items():
            row[f"reference_{field}"] = value
        values = [s0._base_values(name, monitor.hits[name]) for monitor in monitors
                  if monitor.hits]
        for metric in s0.METRICS[name]:
            measured = r0._contrast(metric, values) if len(values) == 2 else {}
            yield {**row, "metric": metric, **measured}


def run_pilot(*, device, smoke=False):
    """Refit and freeze the pilot arms, then screen both mechanisms; returns table and setup."""
    device, init_id = resolve_device(device), PROTOCOL.pilot.init_id
    screen = l03.screen_for(None if smoke else PROTOCOL.pilot)
    profile = screen.profile
    encoders, records = l03.freeze_arms(
        LINEAR_SHARED, profile, init_id, device=device, factorial=True)
    encoders[ENDPOINT_KEY] = COMPLETE, {"dim": 1}, s0.endpoint_rows
    world = make_world(e0.SEED, profile.world_id)
    norm, null, cohorts = draw_cohorts(world, screen)
    facts = s0.mechanism_facts(world)
    for name, fact in facts.items():
        fact.update(role=ALT, bank=MEAN_BANK, stratum=CLEAN, endpoint_space=s0.PRIVATE_COORDINATE,
                    n_base=len(cohorts[name]), rows_sha256=array_sha256(cohorts[name]))
    labels = {"source": l03.SOURCE, "protocol": l03.PROTOCOL_NAME, "design": DESIGN,
              "scope": l03.SMOKE_ONLY if smoke else l03.PILOT_MECHANISTIC, "init_id": init_id,
              "norm_replicate": NORM_REPLICATE, "base_replicate": BASE_REPLICATE}
    recipe = json.dumps(e0.recipe_payload(profile), sort_keys=True)
    setup = {**s0.setup_payload(screen), **labels, "cell": LINEAR_SHARED,
             "checkpoint_rule": PROTOCOL.checkpoint_rule, "arms": tuple(encoders),
             "references": PAIRS, "recipe_sha256": e0._sha256(recipe.encode())}
    identity = {
        **labels, "profile": profile.name, "cell": LINEAR_SHARED, "seed": e0.SEED,
        "world_id": profile.world_id, "device": str(device),
        "recipe_sha256": setup["recipe_sha256"],
        "setup_sha256": e0._sha256(json.dumps(setup, sort_keys=True).encode()),
        "pretrain_sha256": records[0]["pretrain_sha256"],
        "pre_dev_sha256": records[0]["pre_dev_sha256"], "n_norm": screen.n_norm,
        "n_cal": screen.n_cal, "n_hold": screen.n_hold, "n_alt": screen.n_alt,
        "norm_sha256": array_sha256(norm), "cal_sha256": array_sha256(cohorts[CAL]),
        "hold_sha256": array_sha256(cohorts[HOLD]), "null_twin_sha256": array_sha256(null)}
    screens, rows = {}, list(records)
    for key, (status, fields, encode) in encoders.items():
        screens[key] = r0.ArmScreen(status, fields)
        if encode is not None:
            screens[key] = s0._measure(encode, fields, norm, cohorts, screen.alphas)
        rows.extend(_arm_rows(key, screens[key], facts, screen.alphas))
        print(f"{' '.join(key)} status={screens[key].status}", flush=True)
    rows.extend(_contrast_rows(screens, facts, screen.alphas))
    table = pd.DataFrame([{**row, **identity} for row in rows], columns=list(COLUMNS))
    privileged = table["arm"] == s0.DIRECT_ENDPOINT
    table["access"] = np.where(privileged, PRIVILEGED_ENDPOINT, s0.OBSERVED_X)
    table["dim_matched"] = (table["dim"] == DIM) & table["reference_dim"].fillna(DIM).eq(DIM)
    return l03._identify(table, [*records, ENDPOINT_RECORD]), setup


def main(argv=None):
    """Run the linear pilot from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="L07 private endpoint on the linear pilot")
    parser.add_argument("--device", required=True, help="cpu or cuda[:index], never a fallback")
    parser.add_argument("--output", type=Path, required=True, help="new CSV path")
    parser.add_argument("--smoke", action="store_true", help="reduced run on the smoke world")
    args = parser.parse_args(argv)
    e0._check_new(args.output)
    table, setup = run_pilot(device=args.device, smoke=args.smoke)
    digest = e0.publish(table, args.output)
    print(f"setup={json.dumps(setup, sort_keys=True)}")
    print(f"torch={torch.__version__} numpy={np.__version__}")
    print(f"{args.output} rows={len(table)} csv_sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
