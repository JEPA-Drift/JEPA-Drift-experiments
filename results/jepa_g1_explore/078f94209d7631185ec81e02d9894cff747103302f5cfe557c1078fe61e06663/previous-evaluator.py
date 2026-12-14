import argparse
import hashlib
import io
import json
import math
import os
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import time
from importlib import metadata
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PACK = Path("/home/m53/jepa_explore_20261214")
RENDEZVOUS = PACK / "handover"
CONFIG = ROOT / "configs/jepa_g1_explore.json"
RESULTS = ROOT / "results/jepa_g1_explore"
LOGS = ROOT / "logs/jepa_g1_explore"
BRANCH = "explore/jepa-g1-20261214"
REVIEW = "NOT_INDEPENDENTLY_REVIEWED"
ENV = {"OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1",
       "MKL_CBWR": "COMPATIBLE", "PYTHONHASHSEED": "42", "PYTHONDONTWRITEBYTECODE": "1", "MPLBACKEND": "Agg"}
PACKAGES = ("numpy", "pandas", "scipy", "torch", "pytest", "matplotlib", "statsmodels", "PyYAML")
NEW_SOURCES = ("configs/jepa_g1_explore.json", "experiments/jepa_g1_explore.py",
               "experiments/jepa_g1_explore_metrics.py", "tests/test_jepa_g1_explore.py",
               "tools/ops/run_jepa_g1_explore.sh")
STOP_REQUESTED = False


def canonical(value):
    """Encode structured values for SHA-256 and deterministic seed addressing."""
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def sha(path):
    """Return a file's SHA-256."""
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def read_json(path):
    return json.loads(path.read_text())


def atomic(path, content):
    """Commit a complete regular file by same-directory replacement."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
    try:
        if callable(content):
            content(temp)
        else:
            temp.write_bytes(content)
        with temp.open("rb") as handle:
            os.fsync(handle.fileno())
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def write_json(path, value):
    atomic(path, canonical(value) + b"\n")


def seed_entry(config, *parts):
    """Derive eight little-endian uint32 digest words from a canonical address."""
    address = [config["namespace"], config["seed_root"], *parts]
    words = [config["seed_root"], *struct.unpack("<8I", hashlib.sha256(canonical(address)).digest())]
    return {"address": address, "uint32_words": words}


def address_book(config):
    """List every scientific RNG stream and the separate profile streams."""
    entries = {}
    profile = ("PROFILE", 0, config["profile"]["network_seed"])
    for domain, data, network in [*(("E1", data, network) for data, network in config["pairs"]), profile]:
        panels = ("TRAIN", "VALID", "TEST") if domain == "E1" else ("TRAIN", "VALID")
        for purpose in (*panels, "mask_bank", "train_slots", "valid_slots"):
            key = (domain, data, purpose)
            entries[key] = seed_entry(config, *key)
        if domain == "E1":
            for purpose in ("test_slots", "random_axes"):
                key = (domain, data, purpose)
                entries[key] = seed_entry(config, *key)
        for purpose in ("init", "batches", "train_masks"):
            key = (domain, data, network, purpose)
            entries[key] = seed_entry(config, *key)
    entries[("EVALUATION", "directions")] = seed_entry(config, "EVALUATION", "directions")
    return list(entries.values())


def git(*args):
    return subprocess.check_output(["git", "-C", ROOT, *args])


def design_descriptor(config):
    """Seal the pinned sources, configuration, contract and installed environment."""
    if git("rev-parse", "HEAD").decode().strip() != config["base_commit"]:
        raise ValueError("base revision changed")
    if git("branch", "--show-current").decode().strip() != BRANCH or git("status", "--porcelain", "-uno"):
        raise ValueError("exploratory branch or tracked worktree changed")
    if any((ROOT / path).exists() for path in ("data", "external", "incoming")):
        raise ValueError("data isolation paths must be absent")
    protocol = PACK / "SPEC_EXPLORATOIRE.md"
    if sha(protocol) != config["protocol_sha256"]:
        raise ValueError("contract hash changed")
    historical = git("ls-files", "-z", "--", "jepadrift/*.py", "experiments/*.py",
                     "configs/pca_info_online.yaml", "configs/jr04_train_dev.json",
                     "requirements.lock", "conda-torch.lock", "conftest.py", "CLAUDE.md",
                     "tools/ops/run_jepa_gaussian_qualification.sh").decode().split("\0")
    files = sorted({*filter(None, historical), *NEW_SOURCES})
    sources = {path: sha(ROOT / path) for path in files}
    runtime = {"python": sys.version.split()[0], "packages": {name: metadata.version(name) for name in PACKAGES},
               "environment": ENV, "architecture": os.uname().machine, "byteorder": sys.byteorder,
               "venv": str((ROOT / ".venv").resolve(strict=True))}
    return {"config": config, "sources": sources, "runtime": runtime,
            "seed_registry_sha256": hashlib.sha256(canonical(address_book(config)) + b"\n").hexdigest()}


def describe():
    """Create the immutable pre-run descriptor without importing numerical libraries."""
    config = read_json(CONFIG)
    descriptor = design_descriptor(config)
    design_id = hashlib.sha256(canonical(descriptor)).hexdigest()
    directory = RESULTS / design_id
    go = PACK / "04_JX_GO_EXECUTION.md"
    write_json(directory / "protocol.json", {"design_id": design_id, "descriptor": descriptor,
               "go_sha256": sha(go), "review_status": REVIEW})
    write_json(directory / "seed_registry.json", address_book(config))
    write_json(directory / "source_manifest.json", descriptor["sources"])
    atomic(directory / "sources.sha256",
           "".join(f"{digest}  {path}\n" for path, digest in descriptor["sources"].items()).encode())
    print(directory)


def permission(design=None):
    """Return C's current resource permission after the stop and identity checks."""
    if STOP_REQUESTED or (PACK / "STOP").is_file() or (PACK / "STOP").is_symlink():
        return False
    scheduler = read_json(RENDEZVOUS / "SCHEDULER.json")
    if scheduler["source_session_uuid"] != read_json(RENDEZVOUS / "C_READY.json")["session_uuid"]:
        raise ValueError("scheduler writer identity differs from C_READY")
    if design is not None and os.environ.get("JX_SCHEDULER_SHA") != sha(RENDEZVOUS / "SCHEDULER.json"):
        return False
    return scheduler["allow_numeric_start"] is True and scheduler["pca_priority_reserved"] is False


def command_line():
    phases = ("describe", "technical-check", "profile", "historical", "train-pair", "evaluate", "export")
    parser = argparse.ArgumentParser(description="Bounded G1 exploration on synthetic Gaussian panels.",
                                    epilog="Use the scoped supervisor for numerical phases. "
                                           "Exit 75 indicates stop, deferred resources or an incomplete phase.")
    parser.add_argument("phase", choices=phases)
    parser.add_argument("--design", type=Path, help="directory printed by describe")
    parser.add_argument("--pair", type=int, choices=range(1, 7), help="one-based registered pair ordinal")
    parser.add_argument("--variant", choices=("XG1_C004", "XG1_C040"), help="supervised member of a pair")
    args = parser.parse_args()
    if args.phase != "describe" and args.design is None:
        parser.error("--design is required for numerical phases")
    if args.phase in ("train-pair", "evaluate") and args.pair is None:
        parser.error("--pair is required")
    if args.phase == "train-pair" and args.variant is None:
        parser.error("--variant must be set by the pair supervisor")
    return args


def numeric_guard(design):
    """Refuse numerical imports outside a sealed exploration invocation."""
    lock = Path(read_json(RENDEZVOUS / "C_READY.json")["lock"]["realpath"])
    cg = Path("/proc/self/cgroup").read_text()
    if (design.resolve().parent != RESULTS or len(design.name) != 64
            or any(os.environ.get(key) != value for key, value in ENV.items())
            or os.environ.get("PYTHONPATH") is not None or os.environ.get("PYTHONHOME") is not None
            or ".service" not in cg or "jepa-jx-" not in cg or not permission(design)
            or not os.path.samefile("/proc/self/fd/9", lock)):
        raise SystemExit(75)
    protocol = read_json(design / "protocol.json")
    if (protocol["design_id"] != design.name
            or hashlib.sha256(canonical(protocol["descriptor"])).hexdigest() != design.name
            or read_json(design / "source_manifest.json") != protocol["descriptor"]["sources"]
            or any(ROOT / path != (ROOT / path).resolve() or sha(ROOT / path) != digest
                   for path, digest in protocol["descriptor"]["sources"].items())
            or sha(design / "seed_registry.json") != protocol["descriptor"]["seed_registry_sha256"]
            or sha(PACK / "SPEC_EXPLORATOIRE.md") != protocol["descriptor"]["config"]["protocol_sha256"]):
        raise ValueError("candidate descriptor or registered inputs changed")
    return protocol["descriptor"]["config"]


if __name__ == "__main__":
    ARGS = command_line()
    if ARGS.phase == "describe":
        describe()
        sys.exit(0)
    SETTINGS = numeric_guard(ARGS.design)


import numpy as np
import pandas as pd
import torch

from experiments import jepa_gaussian_data as history
from experiments import jepa_g1_explore_metrics as metrics
from experiments import jr04_training as historical_training
from experiments.jr_gaussian_runtime import _profile_config
from jepadrift.jepa import ca_tjepa, gaussian_adapter as legacy, jr_gaussian as model
from jepadrift.pipelines import save_fair_csv


def rng(config, *parts):
    return historical_training.rng(seed_entry(config, *parts)["uint32_words"])


def panel(config, domain, data, role):
    frame, spectrum = history.population(config["input_dim"])
    draws = rng(config, domain, data, role).standard_normal((config["days"][role], len(spectrum)))
    return (draws * np.sqrt(spectrum)) @ frame.T


def options(config, domain, data, network):
    def words(*parts):
        return seed_entry(config, domain, data, *parts)["uint32_words"]

    return {"seeds": {"init": words(network, "init"), "batches": words(network, "batches"),
                      "train_masks": words(network, "train_masks"), "eval_masks": words("valid_slots")},
            "bank": words("mask_bank"), "slots": words("train_slots")}


def balanced_slots(days, generator):
    slots = np.empty(days, dtype=np.int64)
    slots[generator.permutation(days)] = np.arange(days) % model.BANK_SIZE
    return slots


def context(train, opts):
    prep = legacy.fit_preprocessor(train)
    network = model.build("G1", train.shape[1], opts["seeds"]["init"], device="cpu")
    bank = historical_training.bank(train.shape[1], len(train), opts)
    anchors = model.fit_anchors(network, train, bank, prep)._replace(bank=bank)
    t = model._inputs(network, train, prep)
    train_mask = model._masks(bank.masks[bank.train_slots], t[0].shape)
    return network, prep, anchors, t, train_mask


def update(network, optimizer, batch, mask, anchors, step, horizon, coefficient):
    terms = model._losses(network, batch, mask, anchors, step)
    pretext = terms["pretext"].mean()
    variance, covariance = terms["variance"], terms["covariance"]
    loss = pretext + variance + coefficient * covariance
    if not torch.isfinite(loss):
        raise ValueError("nonfinite training objective")
    optimizer.zero_grad()
    loss.backward()
    if not all(p.grad is None or torch.isfinite(p.grad).all() for p in network.parameters()):
        raise ValueError("nonfinite training gradient")
    optimizer.step()
    model._ema(network, ca_tjepa.momentum(step, horizon, .996, .9995))
    if not all(not p.requires_grad and p.grad is None for p in network.target.parameters()):
        raise ValueError("EMA target gradient detected")
    return np.array([float(v.detach()) for v in (loss, pretext, variance, covariance)])


def diagnose(network, prep, anchors, t, train_mask, rows, slots, train, coefficient):
    """Compute fixed evaluation controls and independently inspect all nine views."""
    network.eval()
    v = model._inputs(network, rows, prep)
    valid_mask = model._masks(anchors.bank.masks[slots], v[0].shape)
    view_rows = metrics.nine_views(network, v, anchors.bank.masks)
    state, controls = model._risk_controls(network, t, v, anchors, train_mask, valid_mask, slots)
    model.precision_check(network, prep, train, rows, batches=(1, 64))
    state["integrity"] = all(not p.requires_grad and p.grad is None for p in network.target.parameters())
    state["geometry"] = {"odd": view_rows[0]["view_status"], "z_v": [r["view_status"] for r in view_rows[1:]]}
    gates = model.epoch_gates(state, _profile_config())
    if gates["G0"] != model.PASS:
        raise ValueError("G0 integrity failure")
    _, score = model._predictive_gate(state["risk"])
    measured = sum(r["view_status"] == model.PASS for r in view_rows)
    penalties = []
    with torch.no_grad():
        for i, ids in enumerate(np.array_split(np.arange(len(rows)), math.ceil(len(rows) / 64))):
            terms = model._losses(network, model._slice(v, ids), valid_mask[ids], anchors, i)
            penalties.append((len(ids), float(terms["variance"]), float(terms["covariance"])))
    validation_variance = sum(n * var for n, var, _ in penalties) / len(rows)
    validation_covariance = sum(n * cov for n, _, cov in penalties) / len(rows)
    return {
        **{key: gates[key] for key in ("G0", "G1", "G2", "G3")},
        "historical_cascade_score": gates["score"], "predictive_score": score,
        "geometry_diagnostic": "EXPLORATORY_RULE_PASS" if measured == 9 else "EXPLORATORY_RULE_FAIL",
        "views_pass": measured, "raw_mse": controls["raw_mse"],
        **{f"risk_{key}": val for key, val in controls["risk_means"].items()},
        "loss": controls["risk_means"]["model"] + validation_variance + coefficient * validation_covariance,
        "variance": validation_variance, "covariance": validation_covariance,
        "control_train_means_sha256": controls["means_sha256"],
    }, view_rows


def save_state(path, payload):
    atomic(path, lambda temp: torch.save(payload, temp))


def load_state(path):
    return torch.load(path, map_location="cpu", weights_only=True)


def fit_key(data, network, variant):
    return f"{data}-{network}-{variant}"


def fit_run(directory, config, domain, data, seed, variant, train, valid, opts, *, check=permission):
    """Train one registered identity and commit each epoch before moving on."""
    started = time.process_time()
    directory.mkdir(parents=True, exist_ok=True)
    write_json(directory / "started.json", {"data_id": data, "network_seed": seed, "variant": variant})
    coefficient = config["variants"][variant]
    epochs = config["epochs"] if domain == "E1" else config["profile"]["epochs"]
    network, prep, anchors, t, train_mask = context(train, opts)
    bank = anchors.bank
    slots = balanced_slots(len(valid), historical_training.rng(opts["seeds"]["eval_masks"]))
    optimizer = model._optimizer(network)
    streams = {key: historical_training.rng(opts["seeds"][key]) for key in ("batches", "train_masks")}
    groups = math.ceil(len(train) / 64)
    fingerprints = {"train": model._digest(train), "valid": model._digest(valid),
                    "bank": model._digest(bank.masks, bank.train_slots, slots),
                    "init": model._state_sha(network), "anchor": anchors.digest}
    binding = model._digest(fingerprints, opts, variant, coefficient, epochs, domain, data, seed)
    latest = directory / "resume.pt"
    first, prior_cpu = 1, 0.
    sequence = {"order": "", "mask": ""}
    if latest.exists():
        prior = load_state(latest)
        if (prior["binding"] != binding or not 1 <= prior["epoch"] <= epochs
                or prior["step"] != prior["epoch"] * groups
                or sha(directory / f"epoch-{prior['epoch']:03}.json") != prior["journal_sha256"]):
            raise ValueError("resume state binding mismatch")
        model._checkpoint_model(network, prior["model"])
        optimizer.load_state_dict(prior["optimizer"])
        for key, stream in streams.items():
            stream.bit_generator.state = prior["rng"][key]
        first, prior_cpu, sequence = prior["epoch"] + 1, prior["cpu_seconds"], prior["sequence"]
    else:
        save_state(directory / "weight-000.pt", {"epoch": 0, "binding": binding,
                   "model": network.state_dict(), "weights_sha256": fingerprints["init"]})
    for epoch in range(first, epochs + 1):
        if check is not None and not check(directory):
            return False
        network.train()
        sums = np.zeros(4)
        ordered, masks = [], []
        step = (epoch - 1) * groups
        for ids in np.array_split(streams["batches"].permutation(len(train)), groups):
            mask = legacy.draw_masks(train.shape[1], len(ids), streams["train_masks"])
            sums += len(ids) * update(network, optimizer, model._slice(t, ids), mask, anchors, step,
                                      200 * groups, coefficient)
            ordered.append(ids)
            masks.append(mask.numpy())
            step += 1
        for key, arrays in (("order", ordered), ("mask", masks)):
            sequence[key] = model._digest(sequence[key], *arrays)
        optimizer.zero_grad()
        diagnostic, layout = diagnose(network, prep, anchors, t, train_mask, valid, slots, train, coefficient)
        weight_sha = model._state_sha(network)
        record = {"epoch": epoch, "step": step, "weights_sha256": weight_sha, "sequence": sequence,
                  "fingerprints": fingerprints, "metrics": diagnostic, "geometry": layout,
                  "train_loss": dict(zip(("objective", "pretext", "variance", "covariance"),
                                         (sums / len(train)).tolist(), strict=True))}
        journal = directory / f"epoch-{epoch:03}.json"
        write_json(journal, record)
        if epoch in config["snapshots"] or epoch == epochs:
            save_state(directory / f"weight-{epoch:03}.pt", {"epoch": epoch, "binding": binding,
                       "model": network.state_dict(), "weights_sha256": weight_sha, "journal_sha256": sha(journal)})
        cpu = prior_cpu + time.process_time() - started
        save_state(latest, {"binding": binding, "epoch": epoch, "step": step, "model": network.state_dict(),
                   "optimizer": optimizer.state_dict(), "rng": {k: v.bit_generator.state for k, v in streams.items()},
                   "sequence": sequence, "journal_sha256": sha(journal), "cpu_seconds": cpu})
    return True


def identities(config):
    for pair, (data, seed) in enumerate(config["pairs"], 1):
        for variant in config["variants"]:
            yield {"pair": pair, "data_id": data, "network_seed": seed, "variant": variant}


def fit_directory(design, entry):
    return design / "fits" / fit_key(entry["data_id"], entry["network_seed"], entry["variant"])


def sealed_weight(network, directory, epoch):
    path = directory / f"weight-{epoch:03}.pt"
    state = load_state(path)
    if state["epoch"] != epoch or (epoch and state["journal_sha256"] != sha(directory / f"epoch-{epoch:03}.json")):
        raise ValueError(f"unbound checkpoint {path}")
    model._checkpoint_model(network, state["model"])
    if state["weights_sha256"] != model._state_sha(network):
        raise ValueError(f"weight digest differs in {path}")
    return sha(path), state


def train_pair(design, config, pair, variant):
    previous = [entry for entry in identities(config) if entry["pair"] < pair]
    for entry in previous:
        path = fit_directory(design, entry)
        if not (path / "resume.pt").is_file() or load_state(path / "resume.pt")["epoch"] != config["epochs"]:
            raise ValueError("matrix prefix contains an incomplete pair")
    data, seed = config["pairs"][pair - 1]
    run = fit_directory(design, {"data_id": data, "network_seed": seed, "variant": variant})
    train, valid = (panel(config, "E1", data, role) for role in ("TRAIN", "VALID"))
    return fit_run(run, config, "E1", data, seed, variant, train, valid, options(config, "E1", data, seed))


def profile(design, config):
    data, seed = 0, config["profile"]["network_seed"]
    directory = design / "profile"
    train, valid = (panel(config, "PROFILE", data, role) for role in ("TRAIN", "VALID"))
    start = time.monotonic()
    complete = fit_run(directory, config, "PROFILE", data, seed, "XG1_C004", train, valid,
                       options(config, "PROFILE", data, seed))
    epochs = config["profile"]["epochs"]
    if complete:
        state = load_state(directory / "resume.pt")
        write_json(directory / "profile.json", {"epochs": epochs, "process_cpu_s": state["cpu_seconds"],
                   "wall_s": time.monotonic() - start, "projected_fit_cpu_s": state["cpu_seconds"] / epochs * config["epochs"],
                   "status": config["status"], "review_status": REVIEW})
    return complete


def family_inputs(config):
    frame = history.population(config["input_dim"])
    V, lam = frame
    np.testing.assert_allclose(V.T @ V, np.eye(len(lam)), atol=1e-12, rtol=0.)
    families = tuple(metrics.directions(frame, rng(config, "EVALUATION", "directions"), config["information"]))
    expected = [config["information"]["isotropic_directions"], 16, 16, 16]
    if [len(rows) for _, rows in families] != expected:
        raise ValueError("the registered KL family counts differ")
    return frame, families


def evaluated_information(config, frame, families, binding, linear):
    return [dict(binding, **item) for item in metrics.information_rows(linear, frame, families, config["information"])]


def frozen_pair(design, config, pair):
    """Require both endpoint journals, checkpoints and shared histories before opening TEST."""
    data, seed = config["pairs"][pair - 1]
    endpoints = []
    for variant in config["variants"]:
        entry = {"pair": pair, "data_id": data, "network_seed": seed, "variant": variant}
        directory = fit_directory(design, entry)
        latest = load_state(directory / "resume.pt")
        if latest["epoch"] != config["epochs"]:
            raise ValueError("TEST requires a complete frozen pair")
        journal = directory / f"epoch-{config['epochs']:03}.json"
        if sha(journal) != latest["journal_sha256"]:
            raise ValueError("endpoint journal is not bound to resume state")
        record = read_json(journal)
        endpoints.append((entry, directory, latest, record))
    a, b = [item[3] for item in endpoints]
    if a["fingerprints"] != b["fingerprints"] or a["sequence"] != b["sequence"]:
        raise ValueError("pair does not share weights at initialization, panels, bank, batches and masks")
    return endpoints


def evaluate(design, config, pair):
    data, seed = config["pairs"][pair - 1]
    result = design / "evaluations" / f"pair-{pair}.json"
    endpoints = frozen_pair(design, config, pair)
    endpoint_hashes = {entry["variant"]: sha(folder / f"weight-{config['epochs']:03}.pt")
                       for entry, folder, _, _ in endpoints}
    if result.exists():
        previous = read_json(result)
        if previous["endpoint_hashes"] != endpoint_hashes:
            raise ValueError("TEST already opened against different checkpoints")
        if previous["phase"] != "COMPLETE":
            raise ValueError("an incomplete TEST record is retained without reopening TEST")
        return True
    train = panel(config, "E1", data, "TRAIN")
    opts = options(config, "E1", data, seed)
    net, prep, anchors, t, train_mask = context(train, opts)
    slots = balanced_slots(len(test), rng(config, "E1", data, "test_slots"))
    frame, families = family_inputs(config)
    settings = config["information"]
    fit_metrics, views, info = [], [], []
    record = {"endpoint_hashes": endpoint_hashes, "metrics": fit_metrics, "geometry": views,
              "information": info, "directions_sha256": model._digest(*(a for _, a in families)),
              "phase": "TEST_OPENED"}
    write_json(result, record)
    test = panel(config, "E1", data, "TEST")
    init_sha, _ = sealed_weight(net, endpoints[0][1], 0)
    if model._state_sha(net) != endpoints[0][3]["fingerprints"]["init"]:
        raise ValueError("INIT evidence differs from common network initialization")
    references = metrics.reference_maps(train, test[:64], prep, rng(config, "E1", data, "random_axes"), settings)
    references["INIT_G1"] = metrics.checked_map(net, test[:64], prep, settings)
    references["RAW_X"] = np.eye(train.shape[1])
    for label, linear in references.items():
        info += evaluated_information(config, frame, families, {
            "experiment": "E1", "pair": pair, "data_id": data, "network_seed": seed, "variant": label,
            "epoch": 0, "checkpoint_sha": init_sha if label == "INIT_G1" else None,
            "map_sha256": model._digest(linear),
        }, linear)
    for entry, directory, latest, endpoint in endpoints:
        if not permission(design):
            return False
        checkpoint_sha, weight = sealed_weight(net, directory, config["epochs"])
        if (weight["binding"] != latest["binding"] or weight["weights_sha256"] != endpoint["weights_sha256"]
                or anchors.digest != endpoint["fingerprints"]["anchor"]
                or model._digest(test) in (endpoint["fingerprints"]["train"], endpoint["fingerprints"]["valid"])):
            raise ValueError("reconstruction or TEST isolation check failed")
        binding = dict(entry, experiment="E1", split="TEST", epoch=weight["epoch"], checkpoint_sha=checkpoint_sha,
                       weights_sha256=weight["weights_sha256"])
        evaluation, layout = diagnose(net, prep, anchors, t, train_mask, test, slots, train,
                                      config["variants"][entry["variant"]])
        fit_metrics.append(dict(binding, **evaluation, test_sha256=model._digest(test)))
        views.extend(dict(binding, **item) for item in layout)
        linear = metrics.checked_map(net, test[:64], prep, settings)
        info += evaluated_information(config, frame, families, dict(binding, map_sha256=model._digest(linear)), linear)
        write_json(result, record)
    record["phase"] = "COMPLETE"
    write_json(result, record)
    return True


def historical_source_copy(design, handover):
    base = Path(handover["source_worktree"])
    root = base / "logs/jepa-gaussian-repair/jr04-checkpoints" / handover["design_id"] / "SCREEN"
    allowed = {}
    if handover["design_id"] != "66cb4dea01fafa6b93087abe2433815c95053ceed9ea6778ea1f215d71289bbc":
        raise ValueError("historical source design mismatch")
    for entry in handover["inputs"]:
        if entry["handover_use"] != "copy":
            continue
        path = Path(entry["absolute_path"])
        relative = path.relative_to(root)
        if (path.resolve() != path or not path.is_file() or path.suffix not in (".json", ".npy")
                or path.stat().st_size != entry["size"] or sha(path) != entry["sha256"]):
            continue
        target = design / "inputs" / relative
        if not target.exists():
            atomic(target, lambda temp: shutil.copyfile(path, temp))
        if sha(path) != entry["sha256"] or sha(target) != entry["sha256"]:
            raise ValueError(f"source or copy changed during transfer: {relative}")
        allowed[str(path)] = (target, entry["sha256"])
    return allowed


def historical(design, config):
    target = design / "historical.json"
    listed = RENDEZVOUS / "JR_INPUTS.json"
    if not listed.is_file():
        write_json(target, {"status": "E0_SKIPPED_MISSING_WEIGHTS", "inventory": [], "geometry": [],
                            "information": [], "issues": [{"code": "E0_INPUTS_PENDING"}]})
        return
    handover = read_json(listed)
    receipt = ROOT / "logs/jepa-gaussian-repair/RECEIPT-JR04.md"
    if ("NO_ELIGIBLE_CHECKPOINT" not in receipt.read_text() or handover["source_commit"] != config["base_commit"]):
        raise ValueError("historical source binding changed")
    allowed = historical_source_copy(design, handover)
    inventory, views, info, issues = [], [], [], []
    bundles = {item["seed"]: item for item in handover["checkpoint_bundles"]}
    train, valid = [historical_training.panel("SCREEN", role, 100) for role in ("REP_TRAIN", "REP_VALID")]
    frame, families = family_inputs(config)
    referenced = {source: digest for source, (_, digest) in sorted(allowed.items())}
    if target.exists() and read_json(target).get("input_sha256") == referenced:
        return
    for item in handover["checkpoints"]:
        seed, epoch, kind = (item[key] for key in ("seed", "epoch", "state_kind"))
        row = {"experiment": "E0", "split": "HISTORICAL_VALID", "pair": None, "data_id": None,
               "network_seed": seed, "variant": "HISTORICAL_G1", "epoch": epoch, "state_kind": kind}
        try:
            bundle = bundles[seed]
            sidecar_path, sidecar_sha = allowed[bundle["sidecar_path"]]
            _, header_sha = allowed[bundle["header_path"]]
            if sidecar_sha != bundle["sidecar_sha256"] or header_sha != bundle["header_sha256"]:
                raise ValueError("handover sidecar/header digest differs")
            sidecar = read_json(sidecar_path)
            opts = historical_training.scientific_options("SCREEN", 100, seed, "G1")
            net, regenerated, anchors, t, train_mask = context(train, opts)
            prep = tuple(np.array(sidecar["frozen"][key], dtype=np.float64) for key in ("s", "b"))
            if not all(np.array_equal(a, b) for a, b in zip(prep, regenerated, strict=True)):
                raise ValueError("historical preprocessing did not reproduce")
            tensors, digests = {}, {}
            for entry in item["tensor_table"]:
                local, digest = allowed[entry["absolute_path"]]
                if digest != entry["sha256"]:
                    raise ValueError("historical tensor digest differs")
                value = np.load(io.BytesIO(local.read_bytes()), allow_pickle=False)
                if value.dtype.str != entry["dtype"] or list(value.shape) != entry["stored_flat_shape"]:
                    raise ValueError("historic tensor dtype or shape differs")
                key = entry["logical_path"][-1]
                tensors[key] = torch.from_numpy(value.reshape(entry["shape"]))
                digests[key] = digest
            model._checkpoint_model(net, {key: tensors[key] for key in net.state_dict()})
            checkpoint_sha = model._digest(header_sha, digests)
            row.update(checkpoint_sha=checkpoint_sha, weights_sha256=model._state_sha(net),
                       header_sha256=header_sha, sidecar_sha256=sidecar_sha, train_sha256=model._digest(train),
                       valid_sha256=model._digest(valid), prep_sha256=model._digest(*prep),
                       mask_bank_sha256=model._digest(anchors.bank.masks, anchors.bank.train_slots),
                       code_base=config["base_commit"], anchor_sha256=anchors.digest)
            if anchors.digest == bundle["anchor_sha256"]:
                slots = balanced_slots(len(valid), historical_training.rng(opts["seeds"]["eval_masks"]))
                diagnostic, layout = diagnose(net, prep, anchors, t, train_mask, valid, slots, train, .04)
                row.update(diagnostic, g2_recompute="COMPLETE")
            else:
                layout = metrics.nine_views(net, model._inputs(net, valid, prep), anchors.bank.masks)
                row["g2_recompute"] = "G2_RECOMPUTE_UNAVAILABLE"
                issues.append({"code": "ANCHOR_DIGEST_UNVERIFIED", "network_seed": seed, "epoch": epoch})
            linear = metrics.checked_map(net, valid[:64], prep, config["information"])
            info += evaluated_information(config, frame, families, {
                key: row[key] for key in ("experiment", "data_id", "network_seed", "variant", "epoch", "checkpoint_sha")
            }, linear)
            views.extend(dict(row, **record) for record in layout)
            row["weight_status"] = "VERIFIED"
        except KeyError as error:
            row.update(weight_status="NOT_AVAILABLE", g2_recompute="G2_RECOMPUTE_UNAVAILABLE")
            issues.append({"code": "HISTORICAL_INPUT_NOT_AVAILABLE", "network_seed": seed,
                           "epoch": epoch, "detail": str(error)})
        inventory.append(row)
    measured = sum(row["weight_status"] == "VERIFIED" for row in inventory)
    status = "E0_COMPLETE" if measured == len(inventory) and not issues else ("E0_PARTIAL" if measured
                                                                           else "E0_SKIPPED_MISSING_WEIGHTS")
    write_json(target, {"status": status, "inventory": inventory, "geometry": views,
                        "information": info, "issues": issues, "input_sha256": referenced})


def flat_csv(path, rows, columns=()):
    """Write a stable FAIR table and verify its float round-trip."""
    records = [
        {key: json.dumps(value, separators=(",", ":")) if isinstance(value, (list, dict)) else value
         for key, value in row.items()}
        for row in rows
    ]
    table = pd.DataFrame.from_records(records, columns=columns or None)
    if len(table.columns):
        table["scientific_status"] = "EXPLORATORY_NOT_CONFIRMATORY"
        table["review_status"] = REVIEW

    def emit(target):
        save_fair_csv(table, target)
        restored = pd.read_csv(target, float_precision="round_trip")
        if list(restored.columns) != list(table.columns) or len(restored) != len(table):
            raise ValueError(f"CSV round-trip shape changed: {path.name}")
        for key in table.select_dtypes(include="floating"):
            if not np.array_equal(table[key].to_numpy(), restored[key].to_numpy(dtype=float), equal_nan=True):
                raise ValueError(f"CSV round-trip lost precision: {path.name}/{key}")

    atomic(path, emit)


def summary_tables(info):
    ids = ("experiment", "data_id", "network_seed", "variant", "epoch", "checkpoint_sha")
    groups = {}
    for row in info:
        key = tuple(row.get(k) for k in ids)
        groups.setdefault(key, {}).setdefault(row["family"], []).append(row)
    summary = []
    means = {}
    for key, families in groups.items():
        if set(families) != set(history.FAMILIES):
            raise ValueError(f"incomplete direction families for {key}")
        family_values = []
        for family in history.FAMILIES:
            rows = families[family]
            values = np.asarray([row["retention"] for row in rows])
            valid = all(not row["numeric_status"].endswith("_BREACH") for row in rows)
            family_values.append(float(values.mean()) if valid else None)
            summary.append(dict(zip(ids, key), family=family, n=len(values), mean=family_values[-1],
                                q10=float(np.quantile(values, .1)) if valid else None,
                                median=float(np.median(values)) if valid else None,
                                q90=float(np.quantile(values, .9)) if valid else None,
                                sensitive=sum(row["numeric_status"] == "NUMERICALLY_SENSITIVE" for row in rows)))
        equal_mean = float(np.mean(family_values)) if None not in family_values else None
        summary.append(dict(zip(ids, key), family="EQUAL_FAMILY", n=sum(map(len, families.values())), mean=equal_mean,
                            q10=None, median=None, q90=None,
                            sensitive=sum(r["numeric_status"] == "NUMERICALLY_SENSITIVE"
                                          for rows in families.values() for r in rows)))
        if key[0] == "E1":
            means[(key[1], key[2], key[3])] = dict(zip((*history.FAMILIES, "EQUAL_FAMILY"),
                                                       (*family_values, equal_mean)))
    comparisons = []
    for data, seed, variant in means:
        if variant not in ("XG1_C004", "XG1_C040"):
            continue
        baselines = ["INIT_G1", "PCA8_RESIDUAL_TRAIN", "RANDOM8"]
        if variant == "XG1_C040":
            baselines.append("XG1_C004")
        for baseline in baselines:
            for family, value in means[(data, seed, variant)].items():
                reference = means[data, seed, baseline][family]
                comparisons.append({"data_id": data, "network_seed": seed, "variant": variant,
                                    "reference": baseline, "family": family, "mean": value, "reference_mean": reference,
                                    "difference": None if value is None or reference is None else value - reference})
    return summary, comparisons


def export(design, config):
    """Regenerate tables and figures from sealed fit journals and evaluated pairs."""
    inventory, training, views, tests, information, issues = [], [], [], [], [], []
    for entry in identities(config):
        directory = fit_directory(design, entry)
        latest = directory / "resume.pt"
        state = load_state(latest) if latest.is_file() else {}
        epochs = state.get("epoch", 0)
        status = ("FIT_COMPLETE" if epochs == config["epochs"] else
                  "FIT_INCOMPLETE" if (directory / "started.json").is_file() else "NOT_STARTED")
        snapshot = directory / f"weight-{config['epochs']:03}.pt"
        inventory.append(dict(entry, status=status, epochs=epochs, cpu_seconds=state.get("cpu_seconds"),
                              checkpoint_sha=sha(snapshot) if status == "FIT_COMPLETE" else None))
        for epoch in range(1, epochs + 1):
            journal = directory / f"epoch-{epoch:03}.json"
            record = read_json(journal)
            if epoch == epochs and sha(journal) != state["journal_sha256"]:
                raise ValueError("unbound journal at export")
            selected = directory / f"weight-{epoch:03}.pt"
            row = dict(entry, experiment="E1", epoch=epoch, split="VALID", weights_sha256=record["weights_sha256"],
                       checkpoint_sha=sha(selected) if selected.is_file() else None)
            training.append(dict(row, **record["metrics"], **{"train_"+k: v for k, v in record["train_loss"].items()},
                                 order_sha256=record["sequence"]["order"], mask_sha256=record["sequence"]["mask"]))
            views.extend(dict(row, **item) for item in record["geometry"])
    for path in sorted((design / "evaluations").glob("pair-*.json")):
        record = read_json(path)
        tests += record["metrics"]
        views += record["geometry"]
        information += record["information"]
        if record["phase"] != "COMPLETE":
            issues.append({"code": "TEST_INCOMPLETE", "detail": path.stem})
    historical_json = design / "historical.json"
    if historical_json.is_file():
        record = read_json(historical_json)
        information += record["information"]
        issues += record["issues"]
        flat_csv(design / "historical_checkpoint_inventory.csv", record["inventory"], () if record["inventory"] else
                 ("network_seed", "epoch", "state_kind", "weight_status"))
        flat_csv(design / "historical_geometry.csv", record["geometry"], () if record["geometry"] else
                 ("network_seed", "epoch", "view", "view_status"))
    issues.extend({k: row.get(k) for k in ("data_id", "network_seed", "variant", "epoch", "family", "direction_id")}
                  | {"code": row["numeric_status"]} for row in information
                  if row["numeric_status"] != "STABLE")
    summary, comparisons = summary_tables(information)
    for name, rows, keys in (
        ("fit_inventory", inventory, ("pair", "data_id", "network_seed", "variant", "status")),
        ("training_metrics", training, ("data_id", "network_seed", "variant", "epoch", "predictive_score")),
        ("geometry_by_view", views, ("data_id", "network_seed", "variant", "epoch", "split", "view", "view_status")),
        ("test_metrics", tests, ("data_id", "network_seed", "variant", "epoch", "predictive_score")),
        ("information_retention", information, ("variant", "family", "direction_id", "I_X", "I_Z", "retention")),
        ("family_summary", summary, ("variant", "family", "mean")),
        ("paired_comparisons", comparisons, ("data_id", "network_seed", "variant", "reference", "family", "difference")),
        ("issues", issues, ("code", "detail")),
    ):
        flat_csv(design / f"{name}.csv", rows, () if rows else keys)
    export_figures(design)


def export_figures(design):
    """Draw the prespecified figures from the FAIR CSV tables."""
    import matplotlib.pyplot as plt

    location = ROOT / "figures/jepa_g1_explore" / design.name
    location.mkdir(parents=True, exist_ok=True)

    def table(name):
        return pd.read_csv(design / f"{name}.csv", float_precision="round_trip")

    def save(figure, name):
        figure.suptitle("EXPLORATORY_NOT_CONFIRMATORY", fontsize=9)
        figure.tight_layout()
        for suffix in ("png", "pdf"):
            atomic(location / f"{name}.{suffix}", lambda path: figure.savefig(path, format=suffix, dpi=180))
        plt.close(figure)

    view = table("geometry_by_view")
    test = view[view["split"] == "TEST"]
    if test.empty and (design / "historical_geometry.csv").exists():
        test = table("historical_geometry")
    if len(test):
        fig, ax = plt.subplots(figsize=(8, 5))
        for key, data in test.groupby("view", sort=False):
            spectra = [json.loads(value) for value in data["R_eig"].dropna()]
            if spectra:
                ax.plot(range(1, 9), np.median(spectra, axis=0), marker=".", label=key)
        ax.set(xlabel="Correlation eigenvalue index", ylabel="Median eigenvalue")
        ax.legend(ncols=3, fontsize=8)
        save(fig, "geometry_spectra")
    valid = table("training_metrics")
    if len(valid):
        fields = ["data_id", "network_seed", "variant", "epoch"]
        filtered = view[(view["split"] == "VALID") & view["epoch"].isin((50, 100, 200))]
        if len(filtered):
            worst = filtered.groupby(fields)["rankme_over_d"].min().rename("worst")
            joined = valid.merge(worst, on=fields)
            fig, ax = plt.subplots(figsize=(8, 5))
            for (variant, epoch), data in joined.groupby(["variant", "epoch"]):
                ax.scatter(data["predictive_score"], data["worst"], label=f"{variant} e{epoch}")
            ax.set(xlabel="VALID predictive score", ylabel="Minimum RankMe / d")
            ax.legend(fontsize=8)
            save(fig, "prediction_geometry")
    family = table("family_summary")
    if len(family):
        pick = family[family["experiment"] == "E1"]
        if pick.empty:
            pick = family
        index = [*history.FAMILIES, "EQUAL_FAMILY"]
        bars = pick.groupby(["family", "variant"])["mean"].mean().unstack().reindex(index)
        ax = bars.plot.bar(figsize=(11, 5), rot=18, ylabel="Mean retained KL fraction")
        save(ax.get_figure(), "information_by_family")


def request_stop(_signal, _frame):
    global STOP_REQUESTED
    STOP_REQUESTED = True


def numeric_main(args, config):
    """Dispatch a numerical phase inside the authorized process envelope."""
    import resource

    ca_tjepa.configure()
    torch.set_num_interop_threads(1)
    for signum in (signal.SIGTERM, signal.SIGINT, signal.SIGXCPU):
        signal.signal(signum, request_stop)
    if not torch.are_deterministic_algorithms_enabled() or torch.get_num_threads() != 1:
        raise ValueError("deterministic single-thread Torch configuration failed")
    pr = read_json(args.design / "protocol.json")["descriptor"]["runtime"]
    for package in (np, pd, torch):
        if str(package.__version__) != pr["packages"][package.__name__] or not Path(package.__file__).resolve().is_relative_to(pr["venv"]):
            raise ValueError(f"numerical package provenance mismatch: {package.__name__}")
    for source in (metrics, model, history, historical_training):
        if not Path(source.__file__).resolve().is_relative_to(ROOT):
            raise ValueError(f"exploratory source provenance mismatch: {source.__name__}")
    if args.phase == "technical-check":
        import pytest

        reused = os.environ.get("JX_REUSE_BASELINE_FIXTURE") == "1"
        skip = ["--deselect=tests/test_jepa_g1_explore.py::test_historical_updates_and_resume"] if reused else []
        code = pytest.main(["-q", "-p", "no:cacheprovider", "--basetemp", str(args.design / "test-tmp"),
                            "tests/test_jepa_g1_explore.py", *skip])
        write_json(args.design / "technical_check.json", {"exit_code": int(code), "review_status": REVIEW,
                   "baseline_fixture_reused": reused,
                   "runtime": {p.__name__: {"version": str(p.__version__), "path": str(Path(p.__file__).resolve())}
                               for p in (np, pd, torch)}, "threads": torch.get_num_threads(),
                   "memory_peak_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024})
        return int(code)
    if args.phase == "profile":
        return 0 if profile(args.design, config) else 75
    if args.phase == "historical":
        historical(args.design, config)
    elif args.phase == "train-pair":
        return 0 if train_pair(args.design, config, args.pair, args.variant) else 75
    elif args.phase == "evaluate":
        return 0 if evaluate(args.design, config, args.pair) else 75
    elif args.phase == "export":
        export(args.design, config)
    return 0


if __name__ == "__main__":
    sys.exit(numeric_main(ARGS, SETTINGS))
