import ast
import hashlib
import json
import os
import re
import tempfile
from datetime import date
from fractions import Fraction
from math import floor, isfinite
from pathlib import Path, PurePosixPath

import yaml

BASE = "754a14c37831f7ef380fe45fd7506236e5fb60ab"
PLAN = ("prompts/plans/plan-J01.md", "61b34d9c44fd28e3a5928b2458689ef4b3b19c6fca3702b37a8726bc4e3bc9d2")
SPEC = "prompts/jepa-gaussian-mandate.md"
SPEC_SHA256 = "74fe8adceca6574b599297fc1f65e0fee544f3a84644b091317f6e1b4517ee78"
TECHNICAL_GO = "prompts/GO-stream-J01.md"
CONFIG_RECIPE_SHA256 = "4f3cd5c38935a51e4a32ff817064e3586376b87d8199503d228d7149eeed1c5b"
SCHEMA, DESIGN, STAGE, PHASE, GO = (f"jepa_gaussian/{k}/1" for k in ("config", "design", "stage", "phase", "go"))
NAMESPACE = 0x4A455041
ROLES = ("REP_TRAIN", "REP_VALID", "READOUT_FIT", "DEV_NULL", "DEV_ALT", "CAL", "HOLD_NULL", "ALT")
DAY_ROLES, ALT_ROLES = ROLES[:3], ("DEV_ALT", "ALT")
FAMILIES = ("F0_ISOTROPIC_RESIDUAL", "F1_TAIL_RESIDUAL", "F2_STRUCTURED_RESIDUAL", "F_HEAD_RESIDUAL")
MODEL_SEEDS = ("init", "batches", "train_masks", "eval_masks")
PHASES = ("TRAIN", "READOUT", "DEV", "CAL", "HOLD", "ALT", "EXPORT")
MODE_KEYS = ("n", "horizon", "tau", "max_epochs", "batch_days", "patience", "masked", "days", "paths")
BUDGET = ("cpu_seconds", "wall_seconds", "ram_bytes", "disk_bytes", "cpu_jobs", "gpus", "profile_sha256")
BOUND = ("plan_sha256", "spec_sha256", "config_sha256", "environment_id", "sources_sha256")
CLI = "experiments/jepa_gaussian.py"
ENTRIES = ("experiments/jepa_gaussian_data.py", "experiments/jepa_gaussian_eval.py", "experiments/jepa_gaussian_state.py",
           "experiments/jepa_gaussian_run.py", "experiments/jepa_gaussian_export.py", "experiments/jepa_gaussian_budget.py",
           "experiments/jepa_gaussian_profile.py", "jepadrift/jepa/gaussian_adapter.py", CLI)
OPS = ("tools/ops/run_jepa_gaussian_qualification.sh",)
DECLARED = (SPEC, "configs/pca_info_online.yaml", "configs/ca_tjepa.yaml", "requirements.lock", "conda-torch.lock")
J_GLOBS = ("experiments/jepa_gaussian*.py", "jepadrift/jepa/gaussian*.py", "tools/ops/*jepa_gaussian*")
LOCAL = ("experiments", "jepadrift")
NOT_SIGNATORIES = {"", "codex", "claude", "claude code", "tbd", "todo", "unsigned"}
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z")
_SHA = re.compile(r"[0-9a-f]{64}\Z")


class ConfigError(ValueError):
    pass


class SourceError(RuntimeError):
    pass


class AuthorizationRefused(RuntimeError):
    pass


class StageCollision(RuntimeError):
    pass


class StageCorrupt(RuntimeError):
    pass


class StageGap(StageCorrupt):
    pass


def canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False, ensure_ascii=True)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def design_id(desc):
    return sha256(canon(desc).encode())


def _no_constant(name):
    raise ValueError(f"non-finite JSON constant {name}")


def _unique_pairs(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON object key")
    return result


def _loads(raw):
    try:
        return json.loads(raw, parse_constant=_no_constant, object_pairs_hook=_unique_pairs)
    except (TypeError, ValueError):
        return None


class _Strict(yaml.SafeLoader):
    pass


def _mapping(loader, node):
    keys = [loader.construct_object(k, deep=True) for k, _ in node.value]
    if len(set(keys)) != len(keys):
        raise ConfigError(f"duplicate YAML key among {keys}")
    return loader.construct_mapping(node, deep=True)


_Strict.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _mapping)


def valid_budget(b):
    """Check that the measured pilot ceilings are closed and bound to a profile."""
    return (isinstance(b, dict) and set(b) == set(BUDGET)
            and all(type(b[k]) in (int, float) and isfinite(b[k]) and b[k] > 0 for k in BUDGET[:2])
            and all(type(b[k]) is int and b[k] > 0 for k in BUDGET[2:4])
            and type(b["cpu_jobs"]) is int and b["cpu_jobs"] == 1 and type(b["gpus"]) is int and b["gpus"] == 0
            and isinstance(b["profile_sha256"], str) and _SHA.fullmatch(b["profile_sha256"]) is not None)


def load_config(source):
    """Load the frozen J01 configuration and the independently measured budget."""
    raw = source if isinstance(source, bytes) else Path(source).read_bytes()
    try:
        cfg = json.loads(canon(yaml.load(raw, Loader=_Strict)))
        budget = cfg["pilot_budget"]
        recipe = sha256(canon({**cfg, "pilot_budget": None}).encode())
    except (yaml.YAMLError, TypeError, ValueError, KeyError) as exc:
        raise ConfigError(f"invalid J01 configuration: {exc}") from exc
    if recipe != CONFIG_RECIPE_SHA256:
        raise ConfigError("configuration differs from the frozen J01 recipe")
    if budget is not None and not valid_budget(budget):
        raise ConfigError("pilot_budget must bind finite limits to the measured profile")
    return cfg


def _safe(root, rel):
    pure = PurePosixPath(rel) if isinstance(rel, str) else None
    if pure is None or pure.is_absolute() or str(pure) != rel or ".." in pure.parts:
        raise SourceError(f"{rel!r} is not a normalized relative path")
    path = Path(root)
    for part in pure.parts:
        path = path / part
        if path.is_symlink():
            raise SourceError(f"{rel!r} crosses a symlink")
    return path


def _read(root, rel):
    try:
        return _safe(root, rel).read_bytes()
    except OSError as exc:
        raise SourceError(f"{rel} is unreadable") from exc


def _imports(root, rel):
    package = PurePosixPath(rel).parent.parts
    for node in ast.walk(ast.parse(_read(root, rel), rel)):
        if isinstance(node, ast.Import):
            yield from (a.name.split(".") for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            head = list(package[:len(package) + 1 - node.level]) if node.level else []
            head += node.module.split(".") if node.module else []
            yield head
            yield from (head + [a.name] for a in node.names if a.name != "*")


def _resolve(root, parts):
    stems = ["/".join(parts[:i]) for i in range(1, len(parts) + 1)]
    found = [f for s in stems for f in (f"{s}/__init__.py", f"{s}.py") if _safe(root, f).is_file()]
    if not found and not _safe(root, stems[-1]).is_dir():
        raise SourceError(f"local import {'.'.join(parts)} does not resolve under the stage root")
    return found


def source_inventory(root, *, cli=False):
    root = Path(root)
    present = {p.relative_to(root).as_posix() for g in J_GLOBS for p in root.glob(g)}
    if present != set(ENTRIES) | set(OPS) or (cli and CLI not in ENTRIES):
        raise SourceError(f"J inventory is incomplete or unpinned: present {sorted(present)}")
    todo, seen = list(ENTRIES), set()
    while todo:
        rel = todo.pop()
        if rel not in seen:
            seen.add(rel)
            todo += [f for parts in _imports(root, rel) if parts and parts[0] in LOCAL for f in _resolve(root, parts)]
    return {rel: sha256(_read(root, rel)) for rel in sorted(seen | set(OPS) | set(DECLARED))}


def _entropy(root, key):
    return sha256(json.dumps([NAMESPACE, root, *key], separators=(",", ":"), ensure_ascii=True).encode("ascii"))


def model_seed_keys(mode, fit, network_seed, arm):
    """Return the four training seed keys for one frozen arm."""
    if arm not in ("primary", "no_coupling"):
        raise ValueError(f"unknown model arm {arm!r}")
    return {name: [mode, "network", arm, name, fit, network_seed] for name in MODEL_SEEDS}


def comparator_seed_key(mode, fit):
    """Return the random residual projection seed key."""
    return [mode, "comparators", fit]


def seed_registry(cfg, mode):
    run, seeds, keys = cfg["modes"][mode], cfg["seeds"], []
    for fit in seeds["fit_ids"]:
        for arm in ("primary", "no_coupling"):
            keys.extend(model_seed_keys(mode, fit, seeds["network_seed"], arm).values())
        keys.append(comparator_seed_key(mode, fit))
        keys += [[mode, "no_coupling", role, fit, 0] for role in ROLES[:2]]
        for role in ROLES:
            kinds = ("path", "delta") if role in ALT_ROLES else ("path",)
            for labels in ([role, f] for f in FAMILIES) if role in ALT_ROLES else [[role]]:
                for path in range(1 if role in DAY_ROLES else run["paths"][role]):
                    keys += [[mode, kind, *labels, fit, path] for kind in kinds]
    if len({_entropy(seeds["root"], k) for k in keys}) != len(keys):
        raise ConfigError("two planned seed keys project to the same entropy")
    return {"root": seeds["root"], "purposes": sorted({k[1] for k in keys}), "count": len(keys),
            "sha256": sha256(canon(keys).encode())}


def calibration_rank(n, alpha):
    rank = floor(Fraction(str(alpha)) * (n + 1)) - 1
    return rank if rank >= 0 else None


def describe(root, config, mode, *, environment):
    raw = config if isinstance(config, bytes) else Path(config).read_bytes()
    cfg = load_config(raw)
    if mode not in cfg["modes"]:
        raise ConfigError(f"mode must be one of {sorted(cfg['modes'])}, got {mode!r}")
    go = _read(root, TECHNICAL_GO)
    mandate = _read(root, SPEC)
    spec_start = "# Spécification J - premier pipeline JEPA gaussien\n".encode()
    pieces = mandate.split(spec_start)
    spec = spec_start + pieces[-1].split(b"\n\n---\n", 1)[0] + b"\n"
    if (len(pieces) != 2 or sha256(spec) != SPEC_SHA256 or sha256(_read(root, PLAN[0])) != PLAN[1]
            or not all(h.encode() in go for h in (PLAN[1], SPEC_SHA256, BASE))):
        raise SourceError("the plan or technical GO differs from the pinned J01 plan, spec and base")
    try:
        env = json.loads(canon(environment))
    except (TypeError, ValueError) as exc:
        raise ConfigError("environment must be a JSON-safe attested dict") from exc
    if not (isinstance(env, dict) and env):
        raise ConfigError("environment must be a nonempty attested dict")
    sources = source_inventory(root, cli=mode == "pilot")
    run, alpha = cfg["modes"][mode], cfg["detector"]["alpha"]
    rank = calibration_rank(run["paths"]["CAL"], alpha)
    return {"schema": DESIGN, "mode": mode, "base": BASE, "spec_sha256": SPEC_SHA256, "plan_sha256": PLAN[1],
            "config_sha256": sha256(raw), "config": cfg, "sources": sources,
            "sources_sha256": sha256(canon(sources).encode()), "environment": env,
            "environment_id": sha256(canon(env).encode()), "roles": list(ROLES), "seeds": seed_registry(cfg, mode),
            "sizes": run, "cells": cfg["cells"], "calibration": {"n": run["paths"]["CAL"], "alpha": alpha, "rank": rank,
            "status": "ranked" if rank is not None else "insufficient_calibration"}}


def registered_go(coordination, *, worktree, branch):
    doc = _loads(coordination)
    try:
        permissions = doc["data_permissions"]
        entry = permissions["scientific_go_j"]
        bound = (
            (doc["base_commit"], doc["j_worktree"], doc["j_branch"]) == (BASE, worktree, branch)
            and doc["schema"] == "jepa-coordination/1" and doc["status"] == "COORD_READY"
            and permissions["J_real_inputs"] is False
        )
    except (KeyError, TypeError) as exc:
        raise AuthorizationRefused(f"coordination lacks base/worktree/branch or scientific_go_j: {exc!r}") from exc
    if not (bound and isinstance(entry, dict) and set(entry) == {"design_id", "sha256"}
            and all(isinstance(v, str) and _SHA.match(v) for v in entry.values())):
        raise AuthorizationRefused("coordination registers no scientific GO for this base, worktree and branch")
    return dict(entry)


def authorize_pilot(descriptor, go_bytes, registered):
    did = design_id(descriptor)
    if descriptor.get("mode") != "pilot":
        raise AuthorizationRefused("only a pilot descriptor can be authorized")
    budget = descriptor["config"]["pilot_budget"]
    if not valid_budget(budget):
        raise AuthorizationRefused("pilot_budget is null or lacks finite CPU/wall/RAM/disk with 1 job and 0 GPU")
    if not (isinstance(registered, dict) and set(registered) == {"design_id", "sha256"} and isinstance(go_bytes, bytes)
            and registered["design_id"] == did and registered["sha256"] == sha256(go_bytes)):
        raise AuthorizationRefused("these GO bytes are not the registered researcher GO of this design")
    go = _loads(go_bytes)
    bound = {"schema": GO, "decision": "GO", "design_id": did, "budget": budget,
             "alt_on_null_failed": descriptor["config"]["alt_on_null_failed"], **{k: descriptor[k] for k in BOUND}}
    if not (isinstance(go, dict) and go_bytes == (canon(go) + "\n").encode()
            and set(go) == {*bound, "signatory", "date", "proof", "resume"}
            and all(canon(go[k]) == canon(v) for k, v in bound.items())):
        raise AuthorizationRefused("the GO is not canonical or does not bind exactly this design")
    try:
        valid_date = isinstance(go["date"], str) and date.fromisoformat(go["date"]).isoformat() == go["date"]
    except ValueError:
        valid_date = False
    if not (isinstance(go["signatory"], str) and go["signatory"].strip().lower() not in NOT_SIGNATORIES
            and isinstance(go["proof"], str) and go["proof"].strip() and valid_date and isinstance(go["resume"], bool)):
        raise AuthorizationRefused("the GO lacks a researcher signatory, date, proof or resume boolean")
    return {"design_id": did, "go_sha256": registered["sha256"], "resume": go["resume"],
            "alt_on_null_failed": bound["alt_on_null_failed"], "budget": budget}


def _fsync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _write_new(path, data):
    with open(path, "xb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def _regular(path):
    if path.is_symlink() or not path.is_file():
        raise StageCorrupt(f"{path.name} is missing or not a regular file")
    return path.read_bytes()


def _record(did):
    return (canon({"schema": STAGE, "design_id": did}) + "\n").encode()


def _verify(root, did, phase, index, previous):
    folder = root / phase
    if folder.is_symlink() or not folder.is_dir():
        raise StageCorrupt(f"{phase} is not a real directory")
    raw = _regular(folder / "manifest.json")
    m = _loads(raw)
    head = {"schema": PHASE, "design_id": did, "phase": phase, "index": index, "previous": previous}
    if not (isinstance(m, dict) and raw == (canon(m) + "\n").encode() and set(m) == {*head, "files", "sizes", "meta"}
            and all(canon(m[k]) == canon(v) for k, v in head.items()) and isinstance(m["files"], dict)
            and isinstance(m["sizes"], dict) and set(m["files"]) == set(m["sizes"])
            and {p.name for p in folder.iterdir()} == {*m["files"], "manifest.json"}):
        raise StageCorrupt(f"{phase} manifest does not bind this design, chain and directory")
    for name, digest in m["files"].items():
        data = _regular(folder / name)
        if len(data) != m["sizes"][name] or sha256(data) != digest:
            raise StageCorrupt(f"{phase}/{name} does not match its manifest")
    return sha256(raw), m


def _attach(root, did):
    marker = root / "design.json"
    if root.absolute() != root.resolve():
        raise StageCorrupt(f"{root} crosses a symlink or has an unnormalized path")
    data = b"" if marker.is_symlink() or not marker.is_file() else marker.read_bytes()
    if data != _record(did):
        other = _loads(data)
        if isinstance(other, dict) and isinstance(other.get("design_id"), str):
            raise StageCollision(f"{root} belongs to design {other['design_id']}")
        raise StageCorrupt(f"{root}/design.json is missing or corrupt")
    names = {p.name for p in root.iterdir()} - {"design.json"}
    if any(n not in PHASES and not n.startswith(".tmp-") for n in names):
        raise StageCorrupt(f"{root} holds foreign entries {sorted(names - set(PHASES))}")
    done = [p for p in PHASES if p in names]
    if done != list(PHASES[:len(done)]):
        raise StageGap(f"committed phases {done} leave a gap")
    chain = []
    for index, phase in enumerate(done):
        chain.append((phase, _verify(root, did, phase, index, chain[-1][1] if chain else None)[0]))
    return chain


def open_stage(root, desc, *, resume):
    root, did = Path(root), design_id(desc)
    if root.absolute() != root.resolve():
        raise StageCollision(f"{root} crosses a symlink or has an unnormalized path")
    if resume and not root.is_dir():
        raise StageCollision(f"{root} has no existing staging to resume")
    root.mkdir(mode=0o700, exist_ok=True)
    marker = root / "design.json"
    if os.path.lexists(marker):
        if not resume:
            raise StageCollision(f"{root} already holds a staging; resume is required")
        return _attach(root, did)
    if resume or any(root.iterdir()):
        raise StageCollision(f"{root} holds no committed design record")
    tmp = root / f".tmp-design-{os.getpid()}"
    _write_new(tmp, _record(did))
    try:
        os.link(tmp, marker)
    except FileExistsError as exc:
        raise StageCollision(f"{root} was claimed concurrently") from exc
    finally:
        tmp.unlink()
    _fsync_dir(root)
    return []


def commit_phase(root, desc, phase, files, *, meta=None):
    root, did = Path(root), design_id(desc)
    if phase not in PHASES:
        raise ValueError(f"phase must be one of {PHASES}")
    chain, position = _attach(root, did), PHASES.index(phase)
    if position < len(chain):
        raise StageCollision(f"{phase} is already committed")
    if position > len(chain):
        raise StageGap(f"{phase} cannot follow {[p for p, _ in chain]}")
    if not (isinstance(files, dict) and files and all(isinstance(n, str) and _NAME.match(n) and n != "manifest.json"
                                                      and isinstance(b, bytes) for n, b in files.items())):
        raise ValueError("files must map flat safe names to bytes")
    manifest = {"schema": PHASE, "design_id": did, "phase": phase, "index": position,
                "previous": chain[-1][1] if chain else None, "files": {n: sha256(b) for n, b in files.items()},
                "sizes": {n: len(b) for n, b in files.items()}, "meta": {} if meta is None else meta}
    raw = (canon(manifest) + "\n").encode()
    tmp = Path(tempfile.mkdtemp(prefix=f".tmp-{phase}-", dir=root))
    for name, data in files.items():
        _write_new(tmp / name, data)
    _write_new(tmp / "manifest.json", raw)
    _fsync_dir(tmp)
    try:
        os.rename(tmp, root / phase)
    except OSError as exc:
        raise StageCollision(f"{phase} appeared concurrently; staging kept at {tmp.name}") from exc
    _fsync_dir(root)
    return sha256(raw)


def read_phase(root, desc, phase, names):
    root, did = Path(root), design_id(desc)
    chain = dict(_attach(root, did))
    if phase not in chain:
        raise StageGap(f"{phase} is not committed")
    index = PHASES.index(phase)
    digest, manifest = _verify(root, did, phase, index, chain[PHASES[index - 1]] if index else None)
    names = tuple(names)
    missing = set(names) - set(manifest["files"])
    if missing:
        raise ValueError(f"{phase} has no {sorted(missing)}")
    files = {n: _regular(root / phase / n) for n in names}
    if digest != chain[phase] or any(sha256(b) != manifest["files"][n] for n, b in files.items()):
        raise StageCorrupt(f"{phase} changed while being read")
    return digest, manifest, files
