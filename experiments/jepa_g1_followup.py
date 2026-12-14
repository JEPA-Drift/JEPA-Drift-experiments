import argparse
import fcntl
import hashlib
import json
import os
import signal
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PACK = Path("/home/m53/jepa_explore_20261214/complement_20261214")
PERMISSION = PACK / "handover/C_PERMISSION.json"
LOCK = Path("/home/m53/JEPA-Drift-experiments/logs/.jepa_execution.lock")
RESULTS = ROOT / "results/jepa_g1_followup"
LOGS = ROOT / "logs/jepa_g1_followup"
CONFIG = ROOT / "configs/jepa_g1_followup.json"
PARENT_CONFIG = ROOT / "configs/jepa_g1_explore.json"
SOURCES = ("configs/jepa_g1_followup.json", "experiments/jepa_g1_followup.py",
           "experiments/jepa_g1_followup_metrics.py", "tests/test_jepa_g1_followup.py",
           "tools/ops/run_jepa_g1_followup.sh")
AUDITOR = "tools/ops/audit_jepa_g1_followup.py"
ENV = {"OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_CBWR": "COMPATIBLE",
       "PYTHONHASHSEED": "42", "PYTHONDONTWRITEBYTECODE": "1", "MPLBACKEND": "Agg"}
STOP = False


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        handle.write(encode(obj) + b"\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(handle.name, path)


def unchanged(config):
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    if head != config["base"] or subprocess.check_output(["git", "status", "--porcelain", "-uno"], cwd=ROOT):
        raise ValueError("pinned HEAD or tracked worktree differs")


def register(config):
    records = []
    for data in (0, 1):
        for role in ("PROBE_FIT", "TEST_R", "TEST_R_SLOTS", "TEST_R_SHUFFLE", "TEST_C", "TEST_C_SLOTS"):
            address = [config["namespace"], config["seed_root"], role, data]
            words = [config["seed_root"], *struct.unpack("<8I", hashlib.sha256(encode(address)).digest())]
            records.append(dict(address=address, uint32_words=words))
    return records


def parent_path(config):
    return ROOT / "results/jepa_g1_explore" / config["parent"]


def describe():
    config = read(CONFIG)
    unchanged(config)
    parent_root = parent_path(config)
    subprocess.run(["sha256sum", "--strict", "--status", "-c", parent_root / "MANIFEST.sha256"], cwd=ROOT, check=True)
    subprocess.run(["sha256sum", "--strict", "--status", "-c", "SHA256SUMS.txt"], cwd=PACK, check=True)
    inputs = [PACK / name for name in ("03_JX_EXECUTION.md", "05_SPEC_COMPLEMENT.md", "ANALYSE.md",
                                       "04_AUDITEUR_INDEPENDANT.md", "06_EXPORT_PRESENTATION.md", "SHA256SUMS.txt")]
    sources = {path: sha(ROOT/path) for path in (*SOURCES,AUDITOR)}
    binding = {"base": config["base"], "parent_design_id": config["parent"],
               "parent_manifest_sha256": sha(parent_root/"MANIFEST.sha256"),
               "parent_registry_sha256": sha(parent_root/"seed_registry.json"),
               "parent_config_sha256": sha(PARENT_CONFIG), "pack": {p.name: sha(p) for p in inputs},
               "sources": sources, "config": config, "seed_registry": register(config),
               "python": sys.version.split()[0], "runtime_environment": ENV}
    design = RESULTS / hashlib.sha256(encode(binding)).hexdigest()
    write(design/"protocol.json", binding)
    write(design/"source_manifest.json", sources)
    write(design/"seed_registry.json", binding["seed_registry"])
    (design/"auditor.sha256").write_text(sources[AUDITOR]+"\n")
    write(design/"parent_bindings.json", {k: v for k, v in binding.items() if k.startswith("parent_")})
    print(design)


def check_sources(design):
    proto = read(design/"protocol.json")
    config = read(CONFIG)
    unchanged(config)
    if (design.resolve().parent != RESULTS or design.name != hashlib.sha256(encode(proto)).hexdigest()
            or proto["config"] != config or proto["seed_registry"] != read(design/"seed_registry.json")):
        raise ValueError("follow-up descriptor binding differs")
    for path, digest in proto["sources"].items():
        if sha(ROOT/path) != digest:
            raise ValueError(f"source mismatch: {path}")
    if (sha(parent_path(config)/"MANIFEST.sha256") != proto["parent_manifest_sha256"]
            or sha(PARENT_CONFIG) != proto["parent_config_sha256"]
            or sha(parent_path(config)/"seed_registry.json") != proto["parent_registry_sha256"]):
        raise ValueError("parent bindings differ")
    for name, digest in proto["pack"].items():
        if sha(PACK/name) != digest:
            raise ValueError(f"pack mismatch: {name}")
    return config


def permission():
    if STOP or any(os.path.lexists(p) for p in (PACK/"STOP", PACK.parent/"STOP")):
        raise InterruptedError("STOP")
    record = read(PERMISSION)
    expected_owner = "01a26860-43e4-7f51-a380-2717128f3e7a"
    if (record["source_session_uuid"] != expected_owner or record["source_commit"] != read(CONFIG)["base"]
            or record["allow_numeric_start"] is not True or record["pca_priority_reserved"] is not False
            or record["permission_version"] <= 3 or Path(record["lock_realpath"]) != LOCK
            or Path(record["interpreter_realpath"]).resolve() != Path(sys.executable).resolve()
            or Path(record["supervisor_entrypoint"]).resolve() != ROOT / SOURCES[-1]
            or record["max_workers"] not in (1, 2) or record["threads_per_worker"] != 1
            or record["parent_spent_cpu_s"] < 868.089851 or not 0 < record["memory_bytes"] <= 8*2**30
            or not 15 < record["wall_cap_per_invocation_s"] <= 600):
        raise InterruptedError("C permission does not admit this numerical invocation")
    return record


def spent_records():
    records = []
    for marker in LOGS.glob("jx-*/active"):
        evidence = marker.parent/"receipt.json"
        if not evidence.is_file():
            raise RuntimeError(f"missing receipt: {marker.parent}")
        row = read(evidence)
        if row["cpu_usage_us"] is None or not row["drained"]:
            raise RuntimeError(f"unclosed accounting: {evidence}")
        records.append(row)
    return records


def allowance(record, phase, rows, config):
    spent = sum(row["cpu_usage_us"] for row in rows) / 1e6
    phase_spent = sum(row["cpu_usage_us"] for row in rows if row["budget_phase"] == phase) / 1e6
    total = min(config["total_cpu_s"], record["additional_cap_cpu_s"],
                min(config["parent_cap_cpu_s"], record["aggregate_cap_cpu_s"]) - record["parent_spent_cpu_s"])
    phase_key = "qualification_review_export" if phase=="support" else phase
    phase_cap = min(config["phase_cpu_s"][phase],record.get("cpu_accounting",{}).get("caps_cpu_s",{}).get(
        phase_key,config["phase_cpu_s"][phase]))
    return min(total - spent, phase_cap - phase_spent), spent, phase_spent


def stop_signal(_sig, _frame):
    global STOP
    STOP = True


def cgroup_path():
    rel = Path("/proc/self/cgroup").read_text().strip().removeprefix("0::")
    return Path("/sys/fs/cgroup") / rel.lstrip("/")


def cpu(cgroup):
    return int(dict(line.split() for line in (cgroup/"cpu.stat").read_text().splitlines())["usage_usec"])


def supervise(args):
    action, design, job = args.action, args.design, args.job
    config = check_sources(design)
    category = "C" if action.startswith("C-") else action if action in ("A", "B") else "support"
    record = permission()
    digest = sha(PERMISSION)
    group = cgroup_path()
    if not group.name.startswith("jepa-jx-followup-") or not group.name.endswith(".service"):
        raise RuntimeError("unscoped numerical cgroup")
    actual_wall = float(os.environ["JX_UNIT_WALL"])
    actual_memory = int((group/"memory.max").read_text())
    expected_lock = read(PACK.parent/"handover/C_READY.json")["lock"]
    fd = os.open(LOCK, os.O_RDONLY | os.O_NOFOLLOW)
    if fd != 9:
        os.dup2(fd, 9)
        os.close(fd)
    file = os.fstat(9)
    if not stat.S_ISREG(file.st_mode) or (file.st_dev, file.st_ino) != (expected_lock["device"], expected_lock["inode"]):
        raise RuntimeError("physical lock identity differs")
    fcntl.flock(9, fcntl.LOCK_EX | fcntl.LOCK_NB)
    if digest != sha(PERMISSION) or permission() != record or record["memory_bytes"] != actual_memory or (
            float(record["wall_cap_per_invocation_s"]) != actual_wall):
        raise InterruptedError("C admission changed before locking")
    start = time.monotonic()
    check_sources(design)
    rows = spent_records()
    if action != "lock-check" and not any(row["action"] == "lock-check" and row["exit_code"] == 0
                                          and row["design_id"] == design.name for row in rows):
        raise InterruptedError("a successful lock qualification is required for this design")
    remaining, spent, previous_phase = allowance(record, category, rows, config)
    if remaining < 3 or (action == "C-fit" and not previous_phase and remaining < 900):
        raise InterruptedError("NOT_RUN_BUDGET")
    if category == "C":
        if not (design/"ab/MANIFEST.sha256").is_file() or read(design/"ab/status.json")["status"] != "AB_COMPLETE":
            raise InterruptedError("C requires delivered A+B")
        subprocess.run(["sha256sum","--strict","--status","-c","MANIFEST.sha256"],cwd=design/"ab",check=True)
    cpu(group)
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, stop_signal)
    env = {**os.environ, **ENV, "JX_FOLLOWUP_NUMERIC": digest,
           "MPLCONFIGDIR": str(job/"matplotlib")}
    env.pop("PYTHONHOME", None)
    env.pop("PYTHONPATH", None)
    work = [sys.executable, "-B", "-m", "experiments.jepa_g1_followup", "inner", action, str(design)]
    if args.pair:
        work += ["--pair", str(args.pair)]
    if action == "audit":
        audit_path = ROOT/AUDITOR
        if sha(audit_path) != (design/"auditor.sha256").read_text().strip():
            raise RuntimeError("auditor hash mismatch")
        work = [sys.executable, "-B", "-m", "tools.ops.audit_jepa_g1_followup", str(design)]
    (job/"active").touch(exist_ok=False)
    child, result, reason, usage = None, 74, "SUPERVISOR_ERROR", None
    try:
        child = subprocess.Popen(work, cwd=ROOT, env=env, pass_fds=(9,), start_new_session=True)
        requested = None
        while child.poll() is None:
            usage = cpu(group)
            abort = (STOP or any(os.path.lexists(p) for p in (PACK/"STOP", PACK.parent/"STOP"))
                     or not PERMISSION.is_file() or sha(PERMISSION) != digest)
            limit = usage/1e6 >= remaining - 2 or time.monotonic()-start >= actual_wall - 18
            if requested is None and (abort or limit):
                requested = time.monotonic()
                reason = "RESOURCE_REVOKED_OR_STOP" if abort else "PARTIAL_BUDGET"
                try:
                    os.killpg(child.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
            if requested is not None and (time.monotonic()-requested > 2 or usage/1e6 >= remaining - .25):
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            time.sleep(.15)
        result = child.wait()
        if requested is None:
            reason = "COMPLETE" if result == 0 else "CHILD_FAILED"
    except (OSError, KeyError) as error:
        print(f"Supervisor incident: {error}", file=sys.stderr)
        reason = "CPU_OR_PROCESS_COUNTER_LOST"
    finally:
        if child is not None and child.poll() is None:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            child.wait()
        drained = {int(p) for p in (group/"cgroup.procs").read_text().split()} == {os.getpid()}
        observed = None if reason == "CPU_OR_PROCESS_COUNTER_LOST" else cpu(group)
        if observed is None or not drained or observed/1e6 > remaining:
            result = 74
        write(job/"receipt.json", dict(action=action, pair=args.pair, design_id=design.name, budget_phase=category,
              cpu_usage_us=observed, previous_spent_s=spent, previous_phase_spent_s=previous_phase,
              budget_remaining_s=remaining, memory_peak_bytes=int((group/"memory.peak").read_text()),
              wall_s=time.monotonic()-start, permission_sha256=digest, exit_code=result,
              reason=reason, drained=drained, cgroup=str(group)))
    return result if result >= 0 else 128-result


def admitted(design):
    config = check_sources(design)
    if (sha(PERMISSION) != os.environ.get("JX_FOLLOWUP_NUMERIC") or not os.path.samefile("/proc/self/fd/9", LOCK)
            or not cgroup_path().name.startswith("jepa-jx-followup-") or
            any(os.environ.get(key) != value for key, value in ENV.items())):
        raise InterruptedError("numerical supervisor admission is absent")
    permission()
    return config


def load_runtime():
    global np, pd, torch, parent, history, geo, historical, pio, ca_tjepa, metrics
    import numpy as np
    import pandas as pd
    import torch
    from experiments import jepa_g1_explore as parent, jepa_gaussian_data as history, pca_info_online as pio
    from experiments import jepa_g1_explore_metrics as geo, jepa_g1_followup_metrics as metrics
    from jepadrift.jepa import ca_tjepa, jr_gaussian as historical

    ca_tjepa.configure()
    torch.set_num_interop_threads(1)
    if not all(Path(module.__file__).resolve().is_relative_to(ROOT) for module in (parent, history, geo, historical, pio, metrics)):
        raise RuntimeError("project module provenance differs")
    return {lib.__name__: {"version": str(lib.__version__), "path": str(Path(lib.__file__).resolve())}
            for lib in (np, pd, torch)}


def authorized(_=None):
    try:
        permission()
        return sha(PERMISSION) == os.environ.get("JX_FOLLOWUP_NUMERIC")
    except (InterruptedError, OSError):
        return False


def rng(design, role, data):
    entries = read(design/"seed_registry.json")
    record = next(e for e in entries if e["address"][2:] == [role, data])
    return np.random.default_rng(np.random.SeedSequence(record["uint32_words"]))


def simulation_frame():
    return history.population(read(PARENT_CONFIG)["input_dim"])


def evaluation_inputs(pconfig):
    frame, families = parent.family_inputs(pconfig)
    if not all(np.array_equal(a,b) for a,b in zip(frame,simulation_frame(),strict=True)):
        raise ValueError("the evaluator and sample generator use different Gaussian frames")
    return frame, families


def fresh(design, config, role, data, frame):
    V, lam = frame
    return (rng(design, role, data).standard_normal((config["rows"], len(lam))) * np.sqrt(lam)) @ V.T


def csv(path, rows):
    parent.flat_csv(path, rows)


def read_csv(path):
    return pd.read_csv(path, float_precision="round_trip")


def pairs(config):
    pconfig = read(PARENT_CONFIG)
    original = parent_path(config)
    for pair, (data, seed) in enumerate(pconfig["pairs"], 1):
        if not authorized():
            raise InterruptedError("resource permission changed")
        train = parent.panel(pconfig, "E1", data, "TRAIN")
        opts = parent.options(pconfig, "E1", data, seed)
        net, prep, anchors, batch, train_mask = parent.context(train, opts)
        prior = parent.frozen_pair(original, pconfig, pair)
        records = {}
        init_hashes = []
        prehash = historical._digest(*prep)
        for entry, folder, latest, journal in prior:
            if journal["fingerprints"]["init"] != historical._state_sha(net):
                net, _, _, _, _ = parent.context(train, opts)
            initial, _ = parent.sealed_weight(net, folder, 0)
            init_hashes.append(historical._state_sha(net))
            checkpoint, state = parent.sealed_weight(net, folder, 200)
            if (state["binding"] != latest["binding"] or journal["fingerprints"]["anchor"] != anchors.digest
                    or journal["fingerprints"]["train"] != historical._digest(train)
                    or journal["fingerprints"]["init"] != init_hashes[-1]):
                raise ValueError(f"parent checkpoint evidence differs: {folder.name}")
            binding = dict(entry, checkpoint_sha=checkpoint, init_sha=initial, initial_tensor_sha=init_hashes[-1],
                           preprocessing_sha=prehash, anchor_sha=anchors.digest)
            weight, target = (item.weight.detach().double().numpy() for item in (net.online, net.target))
            mats = [metrics.transforms(prep, mask) for mask in anchors.bank.masks]
            visible = np.stack([weight @ v for v, _ in mats])
            masked = np.stack([target @ m for _, m in mats])
            full = geo.total_map(weight, prep)
            for k, mask in enumerate(anchors.bank.masks):
                sample = train[:16]
                projected = historical.extract(net, sample, prep, mode="context", mask=mask)["z"]
                label = historical.extract(net, sample, prep, mode="target", mask=mask)["y"]
                np.testing.assert_allclose(sample @ visible[k].T, projected, atol=1e-6, rtol=1e-5)
                np.testing.assert_allclose(sample @ masked[k].T, label, atol=1e-6, rtol=1e-5)
            bias = anchors.bank.masks @ net.B.detach().double().numpy().T
            H = np.eye(8) + net.A.detach().double().numpy()
            id_means = np.stack([(train[anchors.bank.train_slots == k] @ m.T).mean(0) for k, m in enumerate(masked)])
            records[entry["variant"]] = dict(binding=binding, full=full, visible=visible, target=masked, bias=bias,
                                             H=H, identity=id_means, folder=folder)
        if len(set(init_hashes)) != 1:
            raise ValueError("the parent initial tensors are not paired")
        common = dict(pair=pair, data=data, seed=seed, train=train, net=net, prep=prep, anchors=anchors, opts=opts,
                      batch=batch, train_mask=train_mask, records=records, pconfig=pconfig)
        yield common


def risks(y, z, slots, H, bias, id_means, constant, shuffle, scales):
    slopes = np.broadcast_to(H, (8, y.shape[1], z.shape[1]))
    estimate = np.einsum("nij,nj->ni", slopes[slots], z) + bias[slots]
    shuffled = np.einsum("nij,nj->ni", slopes[slots], z[shuffle]) + bias[slots]
    error = estimate - y
    result = {}
    for label, obs in (("model", estimate), ("id", id_means[slots]), ("constant", constant),
                       ("latent_zero", bias[slots]), ("shuffle", shuffled)):
        e = obs-y
        result[f"risk_{label}"] = float(np.mean((e / scales)**2))
        result[f"raw_{label}"] = float(np.mean(e**2))
    result["score"] = 1 - result["risk_model"]/result["risk_id"]
    if not np.isfinite(list(result.values())).all() or not np.isfinite(error).all():
        raise ValueError("nonfinite TEST readout")
    return result


def shuffle_slots(slots, generator=None):
    order = np.arange(len(slots))
    for k in range(8):
        rows = np.flatnonzero(slots == k)
        if generator is not None:
            rows = generator.permutation(rows)
        order[rows] = np.roll(rows, 1)
    return order


def at_slots(rows, maps, slots):
    out = np.empty((len(rows), maps.shape[1]))
    for k in range(8):
        selected = slots == k
        out[selected] = rows[selected] @ maps[k].T
    return out


def retention(basis, directions):
    result = {}
    for family, rows in directions.items():
        result[family] = float(np.mean(np.sum((rows @ basis.T)**2, axis=1)/np.sum(rows**2, axis=1)))
    return result


def phase_a(design, config):
    target = design/"A"
    target.mkdir(exist_ok=True)
    parent_root = parent_path(config)
    ref = read_csv(parent_root/"family_summary.csv")
    tests = read_csv(parent_root/"test_metrics.csv")
    table = PACK/"evidence"
    pconfig = read(PARENT_CONFIG)
    parent.historical(target, pconfig)
    recomputed = read(target/"historical.json")
    if recomputed["status"] != "E0_COMPLETE":
        raise ValueError("historical state reconstruction incomplete")
    hist_rows = recomputed["geometry"]
    order = ("RAW_SCALE_GUARD", "CORRELATION_RANK", "CORRELATION_CONDITION",
             "CORRELATION_PARTICIPATION", "CORRELATION_RANKME")
    expected_hist = read_csv(table/"historical_geometry_recomputed.csv").set_index(["network_seed", "epoch", "view"])
    for h in hist_rows:
        reasons = h["reasons"].split("|")
        h["first_failure"] = next((name for name in order if name in reasons), "NONE")
        reference = expected_hist.loc[h["network_seed"], h["epoch"], h["view"]]
        if h["reasons"] != reference["reasons"]:
            raise ValueError("historical failure reasons differ")
        np.testing.assert_allclose(h["rankme_over_d"], reference["rankme_over_d"], atol=2e-6, rtol=0.)
    csv(design/"historical_failures.csv", hist_rows)
    frame, input_directions = evaluation_inputs(pconfig)
    V, lam = frame
    root = V*np.sqrt(lam)
    covariance = root@root.T
    directions = {family: delta @ V / np.sqrt(lam) for family, delta in input_directions}
    checks, angles, leverage, risk, white, endpoints, summary = [], [], [], [], [], [], []
    expected_angles = read_csv(table/"subspace_angles.csv").set_index(["data_id","network_seed","variant"])
    expected_risk = read_csv(table/"predictive_population_decomposition.csv").set_index(["data_id","network_seed","variant"])
    expected_white = read_csv(table/"train_only_whitening.csv").set_index(["data_id","network_seed","variant","view"])
    for pair in pairs(config):
        data, seed, train, prep = (pair[key] for key in ("data", "seed", "train", "prep"))
        test = parent.panel(pconfig, "E1", data, "TEST")
        slots = parent.balanced_slots(len(test), parent.rng(pconfig, "E1", data, "test_slots"))
        train_slots = pair["anchors"].bank.train_slots
        shuffle = shuffle_slots(slots)
        scales = pair["anchors"].spaces["target"].a
        full_transform = metrics.transforms(prep, np.zeros(len(prep[0]), dtype=bool))[0]
        residual = train @ full_transform.T
        pca = np.linalg.svd(residual - residual.mean(0), full_matrices=False)[2][:8]@full_transform
        pca_basis = metrics.row_space(pca, root)
        if seed == 101:
            for family, observed in retention(pca_basis, directions).items():
                published = ref[(ref.experiment=="E1") & (ref.variant=="PCA8_RESIDUAL_TRAIN")
                                & (ref.data_id==data) & (ref.network_seed==seed) & (ref.family==family)]["mean"].item()
                checks.append(dict(data_id=data, network_seed=seed, variant="PCA8_RESIDUAL_TRAIN", family=family,
                                   observed=observed, published=published, absolute_error=abs(observed-published)))
                np.testing.assert_allclose(observed, published, atol=1e-8, rtol=0.)
        for variant, model in pair["records"].items():
            binding = model["binding"]
            endpoints.append(binding)
            key = data, seed, variant
            full, visible, masked, H, bias, identity = (model[name] for name in ("full","visible","target","H","bias","identity"))
            basis = metrics.row_space(full, root)
            singular = np.linalg.svd(basis @ pca_basis.T, compute_uv=False)
            overlap = float(np.mean(singular**2))
            degrees = np.rad2deg(np.arccos(np.clip(singular, -1, 1)))
            angles.append(dict(binding, mean_cos2=overlap, angles_degrees=degrees.tolist()))
            np.testing.assert_allclose(overlap, expected_angles.loc[key,"mean_cos2"], atol=2e-6, rtol=0.)
            lev = np.sum(basis**2, axis=0)
            allocation = dict(pc1=lev[0], pc2_pc21=lev[1:21].sum(), pc22_pc239=lev[21:].sum(),
                              f0_expectation=lev[1:21].mean())
            for pc, value in enumerate(lev, 1):
                leverage.append(dict(binding, pc=pc, leverage=float(value), **allocation))
            retained = retention(basis, directions)
            for family, observed in retained.items():
                published = ref[(ref.experiment=="E1") & (ref.variant==variant) & (ref.data_id==data)
                                & (ref.network_seed==seed) & (ref.family==family)]["mean"].item()
                checks.append(dict(binding, family=family, observed=observed, published=published,
                                   absolute_error=abs(observed-published)))
                np.testing.assert_allclose(observed, published, atol=1e-8, rtol=0.)
                support = pio.DRIFT_FAMILIES[family][1]
                if support:
                    np.testing.assert_allclose(observed, lev[np.array(support)-1].mean(), atol=1e-10, rtol=0.)
            parent.sealed_weight(pair["net"],model["folder"],200)
            train_full = historical.extract(pair["net"],train,prep,mode="full")["odd"]
            np.testing.assert_allclose(train@full.T,train_full,atol=1e-6,rtol=1e-5)
            whitening = metrics.whitener(train_full)
            wh_basis = metrics.row_space(whitening@full, root)
            wh_retained = retention(wh_basis, directions)
            np.testing.assert_allclose(list(wh_retained.values()), list(retained.values()), atol=1e-10, rtol=0.)
            delta = max(abs(wh_retained[name]-retained[name]) for name in retained)
            nats_delta = 0.
            for rows in directions.values():
                before_kl = .5*np.sum((rows@basis.T)**2,axis=1)
                after_kl = .5*np.sum((rows@wh_basis.T)**2,axis=1)
                np.testing.assert_allclose(before_kl,after_kl,atol=1e-10,rtol=0.)
                nats_delta = max(nats_delta,float(np.max(np.abs(before_kl-after_kl))))
            for view, linear in zip(geo.VIEWS, [full,*visible], strict=True):
                obs = test@linear.T
                whitened = obs@whitening.T
                details = [geo.geometry_details(x, historical._raw_floor(x)) for x in (obs, whitened)]
                reference = expected_white.loc[(*key,view)]
                if (details[0]["view_status"]=="PASS", details[1]["view_status"]=="PASS") != (
                        bool(reference.before_pass_all), bool(reference.after_pass_all)):
                    raise ValueError(f"whitening reproduction differs: {key}/{view}")
                white.append(dict(binding, view=view, max_kl_retention_error=delta, max_kl_nats_error=nats_delta,
                                  whitener_sha=historical._digest(whitening),
                                  **{f"{stage}_{field}": value for stage, detail in zip(("before","after"),details,strict=True)
                                     for field,value in detail.items()}))
            population = metrics.population_risks(visible, masked, covariance, H, bias, identity, scales)
            constant = at_slots(train, masked, train_slots).mean(0)
            empirical = risks(at_slots(test,masked,slots), at_slots(test,visible,slots), slots, H, bias, identity,
                              constant, shuffle, scales)
            observed = {field: float(np.mean([row[field] for row in population])) for field in population[0]}
            actual, baseline = observed["actual"], observed["identity"]
            scores = dict(learned_population_score=1-actual/baseline,
                          shared_oracle_score=1-observed["shared_optimal"]/baseline,
                          mask_oracle_score=1-observed["irreducible"]/baseline)
            ref_risk = expected_risk.loc[key]
            np.testing.assert_allclose([actual,*scores.values()],
                                       [ref_risk.pop_model,ref_risk.pop_actual_score,ref_risk.pop_shared_score,
                                        ref_risk.pop_optimal_score], atol=config["comparison_atol"], rtol=0.)
            np.testing.assert_allclose(actual, sum(observed[x] for x in ("irreducible","shared_restriction","optimization_gap")),
                                       atol=1e-12,rtol=0.)
            published = tests[(tests.data_id==data)&(tests.network_seed==seed)&(tests.variant==variant)].iloc[0]
            np.testing.assert_allclose([empirical["risk_model"],empirical["risk_id"]],[published.risk_model,published.risk_id],
                                       atol=config["comparison_atol"],rtol=0.)
            for k, row in enumerate(population,1):
                risk.append(dict(binding, mask=k, **row, biases=bias[k-1].tolist()))
            risk.append(dict(binding, mask=0, **observed, **scores, **empirical,
                             published_risk_model=published.risk_model,published_risk_id=published.risk_id))
            summary.append(dict(binding, overlap=overlap, **allocation, **scores))
    for name, rows in (("principal_angles",angles),("information_leverage",leverage),
                       ("population_risk_decomposition",risk),("whitening_diagnostic",white),
                       ("parent_reproduction",checks),("frozen_inputs",endpoints),("phase_a_summary",summary)):
        csv(design/f"{name}.csv",rows)
    write(target/"status.json", {"status":"A_COMPLETE","historical_states":len(recomputed["inventory"]),
                                "historical_views":len(hist_rows),"fits":len(endpoints),
                                "retention_max_error":max(x["absolute_error"] for x in checks)})


def phase_b(design, config):
    folder = design/"B"
    folder.mkdir(exist_ok=True)
    if read(design/"A/status.json")["status"] != "A_COMPLETE":
        raise ValueError("A evidence is required before B")
    frame = simulation_frame()
    fitted = []
    for pair in pairs(config):
        data, ix, records = pair["data"], pair["pair"], pair["records"]
        source = folder/f"fit-{ix}.json"
        probe = fresh(design, config, "PROBE_FIT", data, frame)
        bank = pair["anchors"].bank.masks
        mask_rank = int(np.linalg.matrix_rank(bank.astype(float)))
        if mask_rank != 8:
            raise ValueError("parent mask indicators cannot express eight distinct intercepts")
        probe_hash = historical._digest(probe)
        checkpoints = {name: item["binding"]["checkpoint_sha"] for name,item in records.items()}
        if source.exists():
            saved = read(source)
            if saved["checkpoints"] != checkpoints or saved["probe_sha"] != probe_hash:
                raise ValueError("saved B calibration binding differs")
            fitted.extend(saved["readouts"])
            continue
        readouts = []
        for encoder, z in records.items():
            xblocks = [probe @ matrix.T for matrix in z["visible"]]
            for target, y in records.items():
                yblocks = [probe @ matrix.T for matrix in y["target"]]
                blocks = list(zip(xblocks,yblocks,strict=True))
                for reader, subgroups in (("SHARED_OLS", [blocks]), ("MASK_OLS", [[block] for block in blocks])):
                    solutions = [metrics.ols(group,config["relative_cutoff"]) for group in subgroups]
                    ranks = [s["rank"] for s in solutions]
                    sensitive = [len({int(np.sum(np.array(s["singular"]) >
                                     tol*s["singular"][0])) for tol in (config["relative_cutoff"],
                                                                      *config["sensitivity_cutoffs"])}) > 1
                                 for s in solutions]
                    readouts.append(dict(pair=ix,data_id=data,network_seed=pair["seed"],encoder=encoder,target=target,
                                         reader=reader,H=np.concatenate([np.array(s["H"])[None] for s in solutions]).tolist(),
                                         intercept=np.concatenate([s["intercepts"] for s in solutions]).tolist(),
                                         ranks=ranks,rank_sensitive=any(sensitive), features=[s["scale"] for s in solutions],
                                         singular_values=[s["singular"] for s in solutions], mask_bank_rank=mask_rank,
                                         probe_sha=probe_hash,encoder_sha=checkpoints[encoder],target_sha=checkpoints[target],
                                         anchor_sha=pair["anchors"].digest, fit_status="FULL_RANK" if min(ranks)==8 else "RANK_DEFICIENT"))
        write(source,dict(checkpoints=checkpoints,probe_sha=probe_hash,readouts=readouts))
        fitted.extend(readouts)
    csv(design/"probe_fit_inventory.csv",fitted)
    if len(fitted)!=48:
        raise ValueError("B calibration matrix is incomplete")
    digest = {f.name:sha(f) for f in folder.glob("fit-*.json")}
    opened = folder/"test_open.json"
    if opened.exists() and read(opened)["readout_files"] != digest:
        raise ValueError("B reader collection changed after TEST_R opening")
    if not opened.exists():
        write(opened,dict(readout_files=digest,phase="TEST_R_OPENED"))
    evaluated = []
    for pair in pairs(config):
        data, ix, records = pair["data"], pair["pair"], pair["records"]
        pconfig, train_slots = pair["pconfig"], pair["anchors"].bank.train_slots
        test = fresh(design, config, "TEST_R", data, frame)
        slots = parent.balanced_slots(len(test), rng(design,"TEST_R_SLOTS",data))
        shuffle = shuffle_slots(slots,rng(design,"TEST_R_SHUFFLE",data))
        source = folder/f"test-{ix}.json"
        binding = dict(test_sha=historical._digest(test),slots_sha=historical._digest(slots,shuffle),
                       readouts_sha=digest[f"fit-{ix}.json"])
        if any(binding["test_sha"]==historical._digest(parent.panel(pconfig,"E1",data,role))
               for role in ("TRAIN","VALID","TEST")):
            raise ValueError("TEST_R aliases a parent panel")
        if source.exists():
            saved = read(source)
            if saved["binding"] != binding:
                raise ValueError("saved TEST_R pair has changed bindings")
            evaluated.extend(saved["metrics"])
            continue
        axes = {name: at_slots(test, item["visible"], slots) for name, item in records.items()}
        targets = {name: at_slots(test,item["target"],slots) for name,item in records.items()}
        constants = {name: at_slots(pair["train"],item["target"],train_slots).mean(0) for name,item in records.items()}
        scales = pair["anchors"].spaces["target"].a
        readouts = [row for row in fitted if row["pair"] == ix]
        for name, item in records.items():
            readouts.append(dict(encoder=name,target=name,reader="LEARNED",H=item["H"],intercept=item["bias"],
                                 encoder_sha=item["binding"]["checkpoint_sha"],target_sha=item["binding"]["checkpoint_sha"],
                                 fit_status="FROZEN_PARENT"))
        block = []
        for row in readouts:
            select = {key:row[key] for key in ("encoder","target","reader","encoder_sha","target_sha","fit_status")}
            encoder, target = row["encoder"], row["target"]
            values = risks(targets[target],axes[encoder],slots,np.array(row["H"]),np.array(row["intercept"]),
                           records[target]["identity"],constants[target],shuffle,scales)
            block.append(dict(select,pair=ix,data_id=data,network_seed=pair["seed"],**binding,
                              anchor_sha=pair["anchors"].digest,**values))
        write(source,dict(binding=binding,metrics=block))
        evaluated.extend(block)
        csv(design/"readout_test_metrics.csv",evaluated)
    contrasts = []
    for ix in range(1,7):
        rows = [r for r in evaluated if r["pair"]==ix]
        for a in rows:
            for b in rows:
                kind = ("READER_AT_FIXED_ENCODER_TARGET" if (a["encoder"],a["target"])==(b["encoder"],b["target"])
                        and a["reader"]!=b["reader"] else "ENCODER_AT_FIXED_TARGET_READER"
                        if a["target"]==b["target"] and a["encoder"]!=b["encoder"] and a["reader"]==b["reader"]
                        else None)
                if kind is not None:
                    contrasts.append(dict(data_id=a["data_id"],network_seed=a["network_seed"],kind=kind,
                                          encoder=a["encoder"],target=a["target"],reader=a["reader"],
                                          reference_encoder=b["encoder"],reference_reader=b["reader"],
                                          delta_score=a["score"]-b["score"],delta_risk=a["risk_model"]-b["risk_model"]))
    csv(design/"readout_crossed_comparisons.csv",contrasts)
    if len(evaluated)!=60:
        raise ValueError("B evaluation matrix is incomplete")
    write(folder/"status.json",dict(status="B_COMPLETE",calibrated=len(fitted),test_cells=len(evaluated)))


def midpoint(design, config, pair_number):
    pconfig = read(PARENT_CONFIG)
    variant = config["middle_variant"]
    pconfig["variants"][variant] = config["middle_coefficient"]
    data, seed = pconfig["pairs"][pair_number-1]
    directory = design/"C"/"fits"/parent.fit_key(data,seed,variant)
    for ix,(p,s) in enumerate(pconfig["pairs"][:pair_number-1],1):
        latest = design/"C"/"fits"/parent.fit_key(p,s,variant)/"resume.pt"
        if not latest.is_file() or parent.load_state(latest)["epoch"] != 200:
            raise ValueError(f"C prefix incomplete at pair {ix}")
    train,valid = (parent.panel(pconfig,"E1",data,role) for role in ("TRAIN","VALID"))
    options = parent.options(pconfig,"E1",data,seed)
    expected = parent_path(config)/"fits"/parent.fit_key(data,seed,"XG1_C004")
    complete = parent.fit_run(directory,pconfig,"E1",data,seed,variant,train,valid,options,check=authorized)
    latest = parent.load_state(directory/"resume.pt") if (directory/"resume.pt").is_file() else {}
    if (directory/"weight-000.pt").is_file():
        old_init = parent.load_state(expected/"weight-000.pt")["model"]
        new_init = parent.load_state(directory/"weight-000.pt")["model"]
        if list(new_init) != list(old_init) or not all(torch.equal(new_init[k], old_init[k]) for k in old_init):
            raise ValueError("C initial tensors are not byte-identical to the parent")
    for epoch in range(1,latest.get("epoch",0)+1):
        a = read(directory/f"epoch-{epoch:03}.json")
        b = read(expected/f"epoch-{epoch:03}.json")
        if a["fingerprints"] != b["fingerprints"] or a["sequence"] != b["sequence"]:
            raise ValueError(f"C pairing differs at epoch {epoch}")
    return complete


def midpoint_inventory(design, config):
    rows = []
    for data,seed in read(PARENT_CONFIG)["pairs"]:
        variant = config["middle_variant"]
        folder = design/"C"/"fits"/parent.fit_key(data,seed,variant)
        resume, endpoint = folder/"resume.pt", folder/"weight-200.pt"
        epochs = parent.load_state(resume)["epoch"] if resume.is_file() else 0
        is_complete = epochs==200 and endpoint.is_file()
        rows.append(dict(data_id=data,network_seed=seed,variant=variant,coefficient=config["middle_coefficient"],
                         epoch=epochs,checkpoint_sha=sha(endpoint) if is_complete else None,
                         status="FIT_COMPLETE" if is_complete else "FIT_INCOMPLETE" if (folder/"started.json").is_file()
                         else "NOT_RUN_BUDGET"))
    csv(design/"middle_coefficient_inventory.csv",rows)
    return rows


def midpoint_evaluate(design, config):
    pconfig = read(PARENT_CONFIG)
    inventory = midpoint_inventory(design,config)
    if not all(row["status"]=="FIT_COMPLETE" for row in inventory):
        raise ValueError("TEST_C requires all six endpoints")
    frozen = {f"{entry['data_id']}-{entry['network_seed']}":entry["checkpoint_sha"] for entry in inventory}
    for pair in pairs(config):
        for name, item in pair["records"].items():
            frozen[f"{pair['data']}-{pair['seed']}-{name}"] = item["binding"]["checkpoint_sha"]
    opened = design/"C"/"test_open.json"
    if opened.exists() and read(opened) != frozen:
        raise ValueError("C endpoints changed after TEST_C opening")
    if not opened.exists():
        write(opened,frozen)
    frame,families = evaluation_inputs(pconfig)
    result, geometry, information = [], [], []
    for pair in pairs(config):
        data,seed,ix = pair["data"],pair["seed"],pair["pair"]
        source = design/"C"/f"test-{ix}.json"
        if source.exists():
            block = read(source)
        else:
            test = fresh(design,config,"TEST_C",data,frame)
            slots = parent.balanced_slots(len(test),rng(design,"TEST_C_SLOTS",data))
            sha_test = historical._digest(test)
            other_rows = [fresh(design,config,role,data,frame) for role in ("TEST_R","PROBE_FIT")]
            other_rows.extend(parent.panel(pconfig,"E1",data,role) for role in ("TRAIN","VALID","TEST"))
            if sha_test in {historical._digest(rows) for rows in other_rows}:
                raise ValueError("TEST_C aliases an existing panel")
            variant = config["middle_variant"]
            records = {name:item["folder"] for name,item in pair["records"].items()}
            records[variant] = design/"C"/"fits"/parent.fit_key(data,seed,variant)
            block = dict(metrics=[],geometry=[],information=[])
            for name in ("XG1_C004",variant,"XG1_C040"):
                checkpoint,_ = parent.sealed_weight(pair["net"],records[name],200)
                coefficient = config["middle_coefficient"] if name==variant else pconfig["variants"][name]
                diagnostic,views = parent.diagnose(pair["net"],pair["prep"],pair["anchors"],pair["batch"],
                                                   pair["train_mask"],test,slots,pair["train"],coefficient)
                key = dict(data_id=data,network_seed=seed,variant=name,epoch=200,checkpoint_sha=checkpoint,
                           test_sha=sha_test,anchor_sha=pair["anchors"].digest,coefficient=coefficient)
                linear = geo.checked_map(pair["net"],test[:64],pair["prep"],pconfig["information"])
                rows = parent.evaluated_information(pconfig,frame,families,key,linear)
                family = {label: float(np.mean([r["retention"] for r in rows if r["family"]==f]))
                          for label,(f,_) in zip(("F0","F1","F2","HEAD"),families,strict=True)}
                if any(row["numeric_status"].endswith("_BREACH") for row in rows):
                    raise ValueError(f"TEST_C retention breach {key}")
                block["metrics"].append(dict(key,**diagnostic,**family,equal_family=float(np.mean(list(family.values())))))
                block["geometry"].extend(dict(key,**view) for view in views)
                block["information"].extend(rows)
            write(source,block)
        result.extend(block["metrics"])
        geometry.extend(block["geometry"])
        information.extend(block["information"])
    csv(design/"coefficient_comparison.csv",result)
    csv(design/"coefficient_geometry.csv",geometry)
    csv(design/"coefficient_information_retention.csv",information)
    write(design/"C/status.json",dict(status="C_COMPLETE",endpoint_tests=len(result),views=len(geometry)))


def render_table(frame):
    def cell(value):
        return "—" if pd.isna(value) else f"{value:.4f}".replace(".",",") if isinstance(value,float) else str(value)
    rows = ["| "+" | ".join(map(str,frame.columns))+" |",
            "| "+" | ".join("---" for _ in frame.columns)+" |"]
    return "\n".join(rows+["| "+" | ".join(map(cell,row))+" |" for row in frame.itertuples(index=False,name=None)])


def export(design, config, final=False):
    import matplotlib.pyplot as plt

    dest = design if final else design/"ab"
    dest.mkdir(exist_ok=True)
    tables = ("historical_failures","principal_angles","information_leverage","population_risk_decomposition",
              "whitening_diagnostic","parent_reproduction","frozen_inputs","phase_a_summary",
              "probe_fit_inventory","readout_test_metrics","readout_crossed_comparisons","middle_coefficient_inventory",
              "coefficient_comparison","coefficient_geometry","coefficient_information_retention")
    if not final:
        for name in (*tables,"protocol","seed_registry","source_manifest","parent_bindings"):
            for suffix in (".csv",".json"):
                path = design/(name+suffix)
                if path.is_file() and (name in tables[:11] or suffix==".json"):
                    shutil.copyfile(path,dest/path.name)
    figures = dest/"figures"
    figures.mkdir(exist_ok=True)
    a_status, b_status = ((design/phase/"status.json").is_file() for phase in ("A","B"))
    parent_data = read_csv(parent_path(config)/"test_metrics.csv")
    csv(dest/"parent_test_metrics.csv",parent_data.to_dict(orient="records"))
    parents = parent_data.groupby("variant").agg(fits=("variant","size"), gate_predictive=("G2",lambda a:int((a=="PASS").sum())),
                                                views_passing=("views_pass","sum"), score=("predictive_score","mean")).reset_index()
    parent_summary = read_csv(parent_path(config)/"family_summary.csv")
    retained = parent_summary[(parent_summary.experiment=="E1") & (parent_summary.family=="EQUAL_FAMILY")]
    means = retained.groupby("variant")["mean"].mean()
    report = ["# Complément G1 à encodeur figé","","`EXPLORATORY_NOT_CONFIRMATORY` · revue à renseigner dans [l’audit](audit_report.md).",
              "", "## Mesures du parent","", render_table(parents), "",
              "La rétention moyenne à poids égaux vaut {:.1%} à 0,04, {:.1%} à 0,40 et {:.1%} pour la PCA8, analyse en composantes principales à huit axes.".format(
                  means["XG1_C004"],means["XG1_C040"],means["PCA8_RESIDUAL_TRAIN"]),
              "", "[Mesures parent par fit](parent_test_metrics.csv). Deux panneaux gaussiens et trois graines par panneau.", ""]
    slides = ["# Prédiction et information à encodeur figé","","## La géométrie se répare à 0,40","","Les six paires passent de zéro à neuf vues conformes. Les douze ajustements franchissent la porte prédictive.",
              "",render_table(parents[["variant","fits","gate_predictive","views_passing"]]),"",
              "---","","## Géométrie, prédiction et rupture","","Le score prédictif relatif, la diversité des coordonnées et la KL, divergence de Kullback–Leibler sur les ruptures, mesurent des propriétés distinctes.",""]
    if a_status:
        a = read_csv(design/"phase_a_summary.csv")
        risk = read_csv(design/"population_risk_decomposition.csv")
        population = risk[risk["mask"]==0]
        fields = ["learned_population_score","shared_oracle_score","mask_oracle_score"]
        a_summary = a.groupby("variant")[["overlap","f0_expectation"]].mean().reset_index()
        pop_summary = population.groupby("variant")[fields].mean().reset_index()
        report += ["## Calculs gaussiens sur les poids figés","",
                   "Les sept états historiques donnent 63 diagnostics. Les scores oracle utilisent la covariance vraie du simulateur.",
                   "",render_table(a_summary),"",render_table(pop_summary),"",
                   "[Motifs historiques](historical_failures.csv) · [Angles](principal_angles.csv) · [Leviers](information_leverage.csv) · [Risques](population_risk_decomposition.csv) · [Blanchiment](whitening_diagnostic.csv).",""]
        white=read_csv(design/"whitening_diagnostic.csv")
        count = white.groupby("variant").agg(before=("before_view_status",lambda a:int((a=="PASS").sum())),
                                              after=("after_view_status",lambda a:int((a=="PASS").sum()))).reset_index()
        slides += [render_table(count),"",
                   "Un blanchiment appris sur la vue complète TRAIN et appliqué aux neuf vues change les diagnostics de diversité. La rétention de KL reste identique à la tolérance numérique.", ""]
        ax = count.set_index("variant").plot.bar(rot=0,ylabel="Vues conformes sur 54",xlabel="Coefficient")
        for ext in ("png","pdf"):
            ax.figure.savefig(figures/f"whitening.{ext}",bbox_inches="tight")
        plt.close(ax.figure)
    else:
        report += ["## Calculs sur poids figés","","Phase A incomplète. Les sorties présentes sont conservées.",""]
    if b_status:
        b=read_csv(design/"readout_test_metrics.csv")
        diag=b[b.encoder==b.target]
        panel = diag.groupby(["data_id","encoder","reader"])["score"].agg(["mean","min","max"]).reset_index()
        summary = panel.groupby(["encoder","reader"])["mean"].mean().reset_index()
        frozen = b.groupby(["data_id","encoder","target","reader"])["score"].agg(["mean","min","max"]).reset_index()
        csv(dest/"readout_panel_summary.csv",frozen.to_dict(orient="records"))
        csv(dest/"readout_diagonal_summary.csv",summary.to_dict(orient="records"))
        report += ["## Lecteurs ajustés à poids figés","",
                   "TEST_R contient 4 000 observations gaussiennes neuves par panneau. Les moindres carrés ordinaires (OLS) sont ajustés sur PROBE_FIT, séparé de TEST_R. Les comparaisons entre encodeurs tiennent la cible fixe. Les intercepts, témoins et permutations de contrôle suivent les huit masques de la banque.",
                   "",render_table(panel),"",render_table(summary),"",
                   "[Matrice croisée 60 cellules](readout_test_metrics.csv) · [Comparaisons à cible ou couple fixes](readout_crossed_comparisons.csv) · [Moyennes et étendues des lecteurs croisés](readout_panel_summary.csv).",""]
        slides += ["---","","## Un lecteur par masque est testé à encodeur figé","",
                   "Les scores de l’oracle gaussien décrivent un potentiel sous covariance connue. Le tableau présente les scores empiriques sur TEST_R. La rétention d’information du latent reste identique.",
                   "",render_table(summary),"","Les lecteurs par masque s’appliquent aux huit masques de cette banque.",""]
        ax=summary.pivot(index="encoder",columns="reader",values="mean").plot.bar(rot=0,ylabel="Score moyen TEST_R")
        for ext in ("png","pdf"):
            ax.figure.savefig(figures/f"probe_scores.{ext}",bbox_inches="tight")
        plt.close(ax.figure)
    else:
        report += ["## Lecteurs ajustés","","Phase B incomplète. Le statut et les tables présentes documentent le préfixe mesuré.",""]
    if final:
        c_inventory = midpoint_inventory(design,config)
        if (design/"coefficient_comparison.csv").is_file():
            c = read_csv(design/"coefficient_comparison.csv")
            columns = ["data_id","network_seed","coefficient","predictive_score","views_pass","equal_family"]
            metrics_c = ["predictive_score","views_pass","equal_family","F0","F1","F2","HEAD"]
            panel = c.groupby(["data_id","coefficient"])[metrics_c].agg(["mean","min","max"])
            panel.columns = ["_".join(field) for field in panel.columns]
            panel = panel.reset_index()
            overall = panel.groupby("coefficient").agg({
                key: key.rsplit("_",1)[1] for key in panel if key not in ("data_id","coefficient")
            }).reset_index()
            overall.insert(0,"data_id","equal_panel")
            csv(dest/"coefficient_panel_summary.csv",pd.concat([panel,overall],ignore_index=True).to_dict(orient="records"))
            report += ["## Troisième coefficient sur TEST_C","","La comparaison porte sur les 18 endpoints gelés et sur le même TEST_C neuf, par panneau.","",render_table(c[columns]),"",
                       "[Comparaison et empreintes des 18 endpoints](coefficient_comparison.csv) · [Moyennes et étendues par panneau](coefficient_panel_summary.csv).",""]
            slides += ["---","","## Annexe. Trois coefficients sur TEST_C","",render_table(c[columns]),""]
            avg=c.groupby(["data_id","coefficient"])[["predictive_score","equal_family"]].mean()
            axes=avg.unstack(0).plot(marker="o",subplots=True)
            for ext in ("png","pdf"):
                axes[0].figure.savefig(figures/f"three_coefficients.{ext}",bbox_inches="tight")
            plt.close(axes[0].figure)
        else:
            report += ["## Coefficient intermédiaire","",render_table(pd.DataFrame(c_inventory)[["data_id","network_seed","epoch","status"]]),""]
    report += ["## Portée","","Résultats descriptifs de deux panneaux gaussiens. Les graines sont imbriquées dans chaque panneau. Les 304 translations servent à la mesure de KL. La portée du lecteur dépendant du masque est limitée à la banque testée.",""]
    for path, content in ((dest/"report.md",report),(dest/"presentation_update.md",slides)):
        path.write_text("\n".join(content))
    stage = "AB_COMPLETE" if a_status and b_status else "AB_PARTIAL"
    write(dest/"status.json",dict(status=stage,phase_c="C_COMPLETE" if (design/"C/status.json").is_file() else "PENDING" if not final else "NOT_RUN_OR_INCOMPLETE"))
    if not final:
        seal(dest)


def seal(folder):
    files = sorted(path for path in folder.rglob("*")
                   if path.is_file() and path.name not in ("MANIFEST.sha256","audit_report.md","execution_receipts.jsonl","STATUS.md")
                   and not path.is_relative_to(folder/"A/inputs"))
    (folder/"MANIFEST.sha256").write_text("".join(f"{sha(path)}  {path.relative_to(folder)}\n" for path in files))


def scientific(args):
    config = admitted(args.design)
    for sig in (signal.SIGTERM,signal.SIGINT,signal.SIGXCPU):
        signal.signal(sig,stop_signal)
    if args.action == "lock-check":
        fd = os.open(LOCK,os.O_RDONLY|os.O_NOFOLLOW)
        try:
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            return 0
        finally:
            os.close(fd)
        raise RuntimeError("an independent descriptor acquired the physical lock")
    runtime = load_runtime()
    design, action = args.design, args.action
    if action == "tests":
        import pytest

        result = pytest.main(["-q","-p","no:cacheprovider","tests/test_jepa_g1_followup.py"])
        write(design/"technical_tests.json",dict(exit_code=int(result),runtime=runtime))
        return int(result)
    if action == "A":
        phase_a(design,config)
    elif action == "B":
        phase_b(design,config)
    elif action == "C-fit":
        return 0 if midpoint(design,config,args.pair) else 75
    elif action == "C-evaluate":
        midpoint_evaluate(design,config)
    elif action in ("export-ab","export-final"):
        export(design,config,final=action=="export-final")
    return 0


def cli():
    parser = argparse.ArgumentParser(description="Frozen G1 complement under the shared cgroup supervisor.")
    parser.add_argument("mode",choices=("describe","admission","supervise","inner"))
    parser.add_argument("action",nargs="?",choices=("lock-check","tests","A","B","export-ab","C-fit","C-evaluate","export-final","audit"))
    parser.add_argument("design",nargs="?",type=Path)
    parser.add_argument("--job",type=Path)
    parser.add_argument("--pair",type=int,choices=range(1,7))
    args = parser.parse_args()
    try:
        if args.mode=="describe":
            describe()
            return 0
        if args.mode=="admission":
            check_sources(args.design)
            record = permission()
            spent_records()
            print(encode(record).decode())
            return 0
        if args.action=="C-fit" and not args.pair:
            parser.error("C-fit requires a pair ordinal")
        return supervise(args) if args.mode=="supervise" else scientific(args)
    except (InterruptedError,FileNotFoundError,BlockingIOError) as error:
        print(f"Admission or phase stopped: {error}",file=sys.stderr)
        return 75


if __name__=="__main__":
    sys.exit(cli())
