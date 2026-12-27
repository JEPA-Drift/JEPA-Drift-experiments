"""B10-K frozen epoch-40 views of the locked new worlds 111 and 112, qualified on DEV rows.

CLI: python -m experiments.dec27_l4_b10k (--world-id {111,112} | --smoke) --device DEVICE
     --code-commit SHA --output-dir DIR --checkpoint-dir DIR
Exit status is 0 only for a QUALIFIED world. A failed fit or probe exits 1 with its status
published. An error or interrupt raises after stage.json names the stage and the error type.
Nothing is overwritten, retried or selected, and one call fits one world once.

Fit: the recipe object of W101, so recipe_sha256 equals that of L05 and L13. Its n_norm belongs
to that digest only. L13 fits JEPA, RECONSTRUCTION and SHUFFLED_JEPA at initialization 0, keeps
the state after the last epoch, 40 in production, and fits TOKEN_PCA at width 8 on PRETRAIN. PCA
at width 8 is fitted on the same raw PRETRAIN rows. PRE_DEV scores are logged only.

Reload: the L24 entry point is pinned to the W101 table, so load_views is the same lineage check
for one B10 world. It regenerates PRETRAIN and PRE_DEV, binds the fit table and the manifest to
each other, and uses L12 to verify every state, normalizer, budget and readout. It returns the
L24 {arm: FrozenView}, which refuses rows or codes of a wrong type or shape, or nonfinite ones.

Later caches: load_frozen(world_id, output_dir, checkpoint_dir, stage_sha256=SHA, device=DEVICE).
The reviewed digest of stage.json stands in for the W101 table digest that L12 holds in code.
LOCKED_KEYS declares the NORM, CAL, HOLD and ALT keys of the design, and nothing here draws them.

DEV: fresh DIAG keys, separate for smoke. The L24 causal probe runs with each of its 16 rows in
turn as the current row, and dev.csv holds the worst change. No label, target or score is read.

Files: --output-dir gets fit.csv, dev.csv and, written last, stage.json with the outcome, the
digests and the runtime profile. --checkpoint-dir, mode 0700, has the private L13 layout with
three states. Rows, states and private paths stay out of --output-dir.

Smoke: a reduced recipe on the reserved smoke world, labeled SMOKE_ONLY.
"""
import argparse
import io
import json
import resource
import time
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l13 as l13
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import masked_night_mask_ablation as a1
from experiments import masked_night_run as e0
from experiments.dec26_l4_l01 import PROTOCOL
from experiments.masked_night_data import (
    ALT, CAL, DIAG, HOLD, NORM, OBS_DIM, PRE_DEV, PRETRAIN, make_world, sample_rows)
from experiments.masked_night_linear import PCA
from experiments.masked_night_reconstruction import array_sha256
from experiments.masked_night_train import COMPLETE, resolve_device

WORLD_IDS, INIT_ID = (111, 112), 0
SCHEMA, DESIGN, SCOPE = "B10_K_STAGE_V1", "B10_NEW_WORLD_FIT", "LOCKED_NEW_WORLD"
QUALIFIED, FAILED = "QUALIFIED", "FAILED"
FIT, RELOAD, DEV = "FIT", "RELOAD", "DEV"
FIT_CSV, DEV_CSV, STAGE_JSON = "fit.csv", "dev.csv", "stage.json"
ENCODERS = tuple(arm for readout, arm, _ in risk.VIEWS if readout == l12.TOKEN)
LOCKED_KEYS = {
    NORM: b01.Key(NORM, 3900000, 32), CAL: b01.Key(CAL, 3910000, 512),
    HOLD: b01.Key(HOLD, 3920000, 1024), ALT: b01.Key(ALT, 3930000, 128)}
DEV_FIRST, SMOKE_FIRST = 3940000, 3945000
SMOKE_PROFILE = e0.Profile(
    "DEC27_B10_SMOKE", e0.SMOKE.world_id,
    replace(e0.SMOKE.recipe, n_pretrain=1024, batch_size=256), e0.SMOKE.n_norm)
FIT_COLUMNS = (
    "record", "source", "protocol", "scope", "design", "profile", "cell", "seed", "world_id",
    "init_id", "device", "recipe_sha256", "n_pretrain", "pretrain_sha256", "n_pre_dev",
    "pre_dev_sha256", "arm", "readout", "dim", "control", "loss_units", "role",
    "encoder_fit_role", "readout_fit_role", "status", "checkpoint_rule", "checkpoint_epoch",
    "updates", "budget_updates", "epochs_scored", "last_mse", "last_target_variance", "fit_rank",
    "fitted_pretrain_sha256", "initial_encoder_sha256", "normalizer_sha256", "state_sha256",
    "readout_sha256")
DEV_COLUMNS = (*l24.COLUMNS, "probed_rows", "probe_rows_sha256")


@dataclass(frozen=True)
class Unit:
    """One B10 world with its recipe, its device and its first DEV replicate."""
    scope: str
    profile: e0.Profile
    device: str
    dev_first: int


def unit_for(world_id, device):
    """The locked unit of world 111 or 112 on the W101 device; None is the smoke unit."""
    if world_id is not None and world_id not in WORLD_IDS:
        raise ValueError(f"world_id must be one of {WORLD_IDS}, got {world_id!r}")
    device = str(resolve_device(device))
    if world_id is None:
        return Unit(l03.SMOKE_ONLY, SMOKE_PROFILE, device, SMOKE_FIRST)
    l12._match("device", device, l12.PRIMARY.device)
    profile = replace(l12.PRIMARY.screen.profile, name="DEC27_B10", world_id=world_id)
    return Unit(SCOPE, profile, device, DEV_FIRST)


def check_split(parts):
    """Raise unless all {role: rows (n, 64)} are finite float64 and share no row."""
    rows = np.concatenate([l24._check(role, part, OBS_DIM) for role, part in parts.items()])
    l12._match("number of distinct rows", len(np.unique(rows, axis=0)), len(rows))


def fit_rows(unit):
    """The original PRETRAIN and PRE_DEV draws of this world, checked as a split."""
    rows = a1._fit_rows(l12.CELL, unit.profile)
    check_split(rows)
    return rows


def describe(unit, rows):
    """Identity and row digests of one fit, and the manifest fields that must repeat them."""
    payload = e0.recipe_payload(unit.profile)
    sets = {role: {"n": len(part), "sha256": array_sha256(part)} for role, part in rows.items()}
    shared = {
        "source": l03.SOURCE, "protocol": l03.PROTOCOL_NAME, "scope": unit.scope,
        "design": DESIGN, "profile": unit.profile.name, "cell": l12.CELL, "seed": e0.SEED,
        "world_id": unit.profile.world_id, "init_id": INIT_ID, "device": unit.device,
        "recipe_sha256": e0._sha256(json.dumps(payload, sort_keys=True).encode()),
        "n_pretrain": sets[PRETRAIN]["n"], "pretrain_sha256": sets[PRETRAIN]["sha256"],
        "n_pre_dev": sets[PRE_DEV]["n"], "pre_dev_sha256": sets[PRE_DEV]["sha256"]}
    return shared, {
        **shared, **payload, "checkpoint_rule": PROTOCOL.checkpoint_rule, "sets": sets}


def fit_unit(unit):
    """(fit table, {arm: ArmResult}, private manifest) of one training run per encoder arm."""
    rows, results, fits = fit_rows(unit), {}, []
    shared, fixed = describe(unit, rows)
    for arm in ENCODERS:
        results[arm], row, _ = l13.fit_encoder(arm, rows, unit.profile, INIT_ID, unit.device)
        fits.append(row)
        print(f"{arm} fit={row['status']}", flush=True)
    initial = {result.digests["initial_encoder"] for result in results.values()}
    l12._match("number of initial encoders", len(initial), 1)
    fields, _ = e0._linear(PCA, rows[PRETRAIN])
    control, loss_units = e0.CONTROLS[PCA]
    fits.append({
        **fields, "record": l03.FIT, "arm": PCA, "readout": l03.DIRECT, "dim": l24.WIDTH,
        "control": control, "loss_units": loss_units, "role": PRETRAIN,
        "encoder_fit_role": PRETRAIN, "readout_fit_role": l03.NOT_FITTED,
        "status": fields["fit_status"]})
    manifest = {
        **fixed, "token_pca_sha256": {row["arm"]: row.get("readout_sha256") for row in fits[:-1]},
        "versions": {"torch": str(torch.__version__), "numpy": np.__version__}}
    table = pd.DataFrame([{**shared, **row} for row in fits], columns=list(FIT_COLUMNS))
    return table, results, manifest


def load_fit(path, sha256, expected):
    """{arm: row} of the exact fit table, with the four views and expected fields on every row."""
    data = Path(path).read_bytes()
    l12._match("fit CSV sha256", e0._sha256(data), sha256)
    table = pd.read_csv(io.BytesIO(data), float_precision="round_trip")
    found = list(zip(table["readout"], table["arm"], table["dim"]))
    l12._match("fit rows", found, list(risk.VIEWS))
    source = table.set_index("arm").to_dict("index")
    for arm, row in source.items():
        for name, value in expected.items():
            l12._match(f"fit {arm} {name}", row.get(name), value)
    return source


def check_manifest(directory, sha256, expected):
    """Raise unless the exact manifest has the expected fields and three COMPLETE states."""
    data = l12._regular(directory, e0.MANIFEST).read_bytes()
    l12._match("manifest sha256", e0._sha256(data), sha256)
    manifest = json.loads(data)
    for name, value in json.loads(json.dumps(expected)).items():
        l12._match(f"manifest {name}", manifest.get(name), value)
    learned = manifest.get("learned", {})
    l12._match("manifest arms", sorted(learned), sorted(ENCODERS))
    for arm in ENCODERS:
        found = learned[arm].get("status"), learned[arm].get("file")
        l12._match(f"manifest {arm} status and file", found, (COMPLETE, f"{arm}.pt"))
        l12._regular(directory, f"{arm}.pt")


def load_views(unit, fit_csv, directory, *, fit_sha256, manifest_sha256):
    """{arm: FrozenView} of the four verified views; any lineage mismatch raises ValueError."""
    rows = fit_rows(unit)
    shared, fixed = describe(unit, rows)
    source = load_fit(fit_csv, fit_sha256, {**shared, "role": PRETRAIN, "status": COMPLETE})
    check_manifest(directory, manifest_sha256, {**fixed, "csv_sha256": fit_sha256})
    initial = {source[arm]["initial_encoder_sha256"] for arm in ENCODERS}
    l12._match("number of initial encoders", len(initial), 1)
    screen = replace(l12.PRIMARY.screen, profile=unit.profile)
    study = l12.Study(screen, INIT_ID, unit.device, len(risk.VIEWS), fit_sha256)
    families = [l12.load_encoder(arm, directory, rows, study, source[arm], unit.device)
                for arm in ENCODERS]
    families.append(l12.linear_family(rows[PRETRAIN]))
    pca = families[-1].views[risk.VIEWS[-1]].fields
    for name in ("state_sha256", "fitted_pretrain_sha256"):
        l12._match(f"fit {PCA} {name}", source[PCA][name], pca[name])
    provenance = {**shared, "source_csv_sha256": fit_sha256, "manifest_sha256": manifest_sha256}
    views = {}
    for key, family in zip(risk.VIEWS, families):
        view, neural = family.views[key], key[0] == l12.TOKEN
        l24._check_fit(key, view.fields)
        fields = {**provenance, **view.fields, "needs_checkpoint": neural,
                  "needs_readout_fit": neural,
                  "checkpoint_rule": PROTOCOL.checkpoint_rule if neural else l24.NOT_APPLICABLE}
        views[key[1]] = l24.FrozenView(MappingProxyType(fields), family.encode, view.project)
    return views


def load_frozen(world_id, publication, directory, *, stage_sha256, device):
    """Views of a QUALIFIED world, from the reviewed digest of its stage.json; None is smoke."""
    unit, publication = unit_for(world_id, device), Path(publication)
    data = (publication / STAGE_JSON).read_bytes()
    l12._match("stage sha256", e0._sha256(data), stage_sha256)
    stage = json.loads(data)
    found = tuple(stage.get(name) for name in ("schema", "status", "world_id", "init_id"))
    l12._match("stage outcome", found, (SCHEMA, QUALIFIED, unit.profile.world_id, INIT_ID))
    l12._match("stage files", sorted(stage["files"]), sorted((FIT_CSV, DEV_CSV)))
    for name, digest in stage["files"].items():
        l12._match(f"{name} sha256", e0._sha256((publication / name).read_bytes()), digest)
    return load_views(unit, publication / FIT_CSV, directory, fit_sha256=stage["files"][FIT_CSV],
                      manifest_sha256=stage["manifest_sha256"])


def draw_dev(unit):
    """Fresh DIAG rows (3, 16, 64) for the L24 probe, distinct from every fitted row."""
    world = make_world(e0.SEED, unit.profile.world_id)
    batches = np.stack([
        sample_rows(world, DIAG, l24.PROBE_ROWS, replicate=unit.dev_first + offset)
        for offset in range(len(l24.PROBE_REPLICATES))])
    check_split({**fit_rows(unit), DIAG: batches.reshape(-1, OBS_DIM)})
    return batches


def qualify(view, batches):
    """Worst L24 probe result of one view over every row taken in turn as the current row."""
    found = pd.DataFrame([l24.probe(view, np.roll(batches, shift, axis=1))
                          for shift in range(l24.PROBE_ROWS)])
    worst = found[list(l24.MEASURES)].max().to_dict()
    worst["current_response"] = float(found["current_response"].min())
    failed = sorted(set(found["probe_status"]) - {l24.PASS})
    return {**worst, "probe_status": ";".join(failed) or l24.PASS}


def dev_table(unit, views):
    """One row per view with its lineage and its worst causal probe, failed or not."""
    batches = draw_dev(unit)
    drawn = {**l24.PROBE, "probe_first_replicate": unit.dev_first,
             "probed_rows": l24.PROBE_ROWS, "probe_rows_sha256": array_sha256(batches)}
    return pd.DataFrame(
        [{**l24.INTERFACE, **view.fields, **drawn, **qualify(view, batches)}
         for view in views.values()], columns=list(DEV_COLUMNS))


def encode_seconds(unit, views):
    """{arm: seconds} for one B01 batch of DEV rows, after one untimed call."""
    world, seconds = make_world(e0.SEED, unit.profile.world_id), {}
    rows = sample_rows(world, DIAG, b01.ENCODE_ROWS,
                       replicate=unit.dev_first + len(l24.PROBE_REPLICATES))
    for arm, view in views.items():
        view(rows)
        started = time.perf_counter()
        view(rows)
        seconds[arm] = round(time.perf_counter() - started, 6)
    return seconds


@contextmanager
def _stage(record, name):
    """Name the running stage in the record and time it, also when it raises."""
    record["stage"], started = name, time.perf_counter()
    try:
        yield
    finally:
        record["profile"]["seconds"][name] = round(time.perf_counter() - started, 3)


def _execute(unit, output, directory, record):
    """Fit and freeze, reload from disk, then probe; a failed arm ends before the reload."""
    files, profile = record["files"], record["profile"]
    with _stage(record, FIT):
        table, results, manifest = fit_unit(unit)
        record["fit_status"] = dict(zip(table["arm"], table["status"]))
        profile["fit_seconds"] = {
            arm: round(result.fit.wall_seconds, 3) for arm, result in results.items()}
        files[FIT_CSV] = e0.publish(table, output / FIT_CSV, checkpoint_dir=directory,
                                    results=results, manifest=manifest)
        record["manifest_sha256"] = e0._sha256((directory / e0.MANIFEST).read_bytes())
    if set(record["fit_status"].values()) != {COMPLETE}:
        return
    with _stage(record, RELOAD):
        views = load_views(unit, output / FIT_CSV, directory, fit_sha256=files[FIT_CSV],
                           manifest_sha256=record["manifest_sha256"])
    with _stage(record, DEV):
        table = dev_table(unit, views)
        record["probe_status"] = dict(zip(table["arm"], table["probe_status"]))
        files[DEV_CSV] = e0.publish(table, output / DEV_CSV)
        profile["encode_rows"] = b01.ENCODE_ROWS
        profile["encode_seconds"] = encode_seconds(unit, views)
    if set(record["probe_status"].values()) == {l24.PASS}:
        record["status"] = QUALIFIED


def run_unit(unit, output, directory, *, code_commit):
    """Run one unit once and return the record that stage.json keeps, also after an error."""
    record = {
        "schema": SCHEMA, "status": FAILED, "stage": None, "error": None, "scope": unit.scope,
        "seed": e0.SEED, "world_id": unit.profile.world_id, "init_id": INIT_ID,
        "device": unit.device, "code_commit": code_commit, "fit_status": {}, "probe_status": {},
        "files": {}, "manifest_sha256": None,
        "locked_keys": {role: key._asdict() for role, key in LOCKED_KEYS.items()},
        "locked_keys_drawn": False, "profile": {"seconds": {}},
        "versions": {"torch": str(torch.__version__), "numpy": np.__version__}}
    output.mkdir()
    try:
        _execute(unit, output, directory, record)
    except BaseException as error:
        # The message can name a private path, so only the type is published.
        record["error"] = type(error).__name__
        raise
    finally:
        usage = resource.getrusage(resource.RUSAGE_SELF)
        record["profile"]["peak_rss_kib"] = usage.ru_maxrss
        if unit.device.startswith("cuda"):
            peak = torch.cuda.max_memory_allocated(unit.device)
            record["profile"]["peak_cuda_bytes"] = peak
        with open(output / STAGE_JSON, "x") as file:
            file.write(json.dumps(record, indent=2, sort_keys=True) + "\n")
    return record


def main(argv=None):
    """Fit and qualify one world from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="B10-K frozen fit and DEV handoff of one world")
    world = parser.add_mutually_exclusive_group(required=True)
    world.add_argument("--world-id", type=int, choices=WORLD_IDS)
    world.add_argument("--smoke", action="store_true", help="reduced run on the smoke world")
    parser.add_argument("--device", required=True, help="cuda:0, or also cpu with --smoke")
    parser.add_argument("--code-commit", type=b01._commit, required=True,
                        help="full SHA-1 of the checkout that runs this module")
    parser.add_argument("--output-dir", type=Path, required=True,
                        help="new directory of the reviewed tables and stage.json")
    parser.add_argument("--checkpoint-dir", type=Path, required=True,
                        help="new private local directory of the three fitted states")
    args = parser.parse_args(argv)
    if args.output_dir.resolve() == args.checkpoint_dir.resolve():
        parser.error("--output-dir and --checkpoint-dir must differ")
    for path in (args.output_dir, args.checkpoint_dir):
        e0._check_new(path)
    unit = unit_for(args.world_id, args.device)
    record = run_unit(unit, args.output_dir, args.checkpoint_dir, code_commit=args.code_commit)
    digest = e0._sha256((args.output_dir / STAGE_JSON).read_bytes())
    print(f"profile={json.dumps(record['profile'], sort_keys=True)}")
    print(f"{record['status']} world_id={record['world_id']} stage={record['stage']} "
          f"stage_sha256={digest}")
    return 0 if record["status"] == QUALIFIED else 1


if __name__ == "__main__":
    raise SystemExit(main())
