import argparse
import ast
import hashlib
import os
import stat
from datetime import date
from pathlib import PurePosixPath

import yaml

from experiments import jepa_gaussian_state as legacy
from experiments import jr_gaussian_state as state


BASE = "49ef98eff7201d418b484ef4ba1d16073174495a"
GO_SCHEMA = "jepa_gaussian_repair/go/1"
GO_KIND = "JR02_TECHNICAL_GO"
REGISTERED = "REGISTERED_JR02_TECHNICAL_GO"
QUAL_ROLES = frozenset({"QUAL_TRAIN", "QUAL_VALID", "QUAL_CHECK", "QUAL_SCAN_NULL", "QUAL_SCAN_SHIFT", "QUAL_PROFILE"})
SOURCE_DIRS = frozenset({"experiments", "jepadrift", "tools", "configs", "prompts", "tests"})
LOCAL_PACKAGES = frozenset({"experiments", "jepadrift", "tools", "tests"})
BUDGET = frozenset({"cpu_jobs", "cpu_seconds_total", "wall_seconds_total", "wall_seconds_per_unit",
                    "ram_bytes", "disk_bytes_total", "gpus"})


def _sha(value):
    return isinstance(value, str) and state.SHA256.fullmatch(value) is not None


def _source_path(name):
    parts = state.rel_parts(name)
    if name not in ("conftest.py", "requirements.lock", "conda-torch.lock", "Makefile") and (
            parts[0] not in SOURCE_DIRS or PurePosixPath(name).suffix not in (".py", ".sh", ".yaml", ".json", ".md")):
        raise state.AuthorityRefused("source outside the JR inventory")
    return parts


def _validate_desc(desc):
    if (type(desc) is not dict or desc.get("base") != BASE or not _sha(desc.get("technical_design_id"))
            or not _sha(desc.get("plan_sha256")) or not _sha(desc.get("spec_sha256"))
            or not _sha(desc.get("config_sha256"))):
        raise state.AuthorityRefused("invalid JR02 description")
    roles, sources = desc.get("roles"), desc.get("sources")
    if (type(roles) is not list or not roles or any(type(role) is not str or role not in QUAL_ROLES for role in roles)
            or len(roles) != len(set(roles)) or type(sources) is not dict or not sources):
        raise state.AuthorityRefused("role or source inventory outside QUAL")
    for path, digest in sources.items():
        _source_path(path)
        if not _sha(digest):
            raise state.AuthorityRefused("source digest is not a SHA-256")
    environment, budget = desc.get("environment"), desc.get("budget")
    if (type(environment) is not dict or environment.get("device") != "cpu"
            or environment.get("route") != "C00_JR_LOCAL_CPU" or environment.get("threads") != 1
            or type(budget) is not dict or set(budget) != BUDGET
            or any(type(v) is not int or v < 0 for v in budget.values()) or budget["gpus"] != 0
            or any(not budget[key] for key in BUDGET - {"gpus"})
            or budget["wall_seconds_per_unit"] > budget["wall_seconds_total"]):
        raise state.AuthorityRefused("ungranted environment or CPU budget")
    if not all(type(desc.get(k)) is str and state.SAFE_ID.fullmatch(desc[k]) for k in ("review_id", "run_id")):
        raise state.AuthorityRefused("invalid QUAL output identity")
    if type(desc.get("resume")) is not bool or (desc.get("parent") is not None and not _sha(desc["parent"])):
        raise state.AuthorityRefused("invalid parent or resume flag")


def describe(config, scope, environment):
    if type(config) is not bytes or not 0 < len(config) <= 64 * 1024 or type(scope) is not dict:
        raise state.AuthorityRefused("invalid QUAL config or scope")
    try:
        raw = yaml.load(config, Loader=legacy._Strict)
    except (ValueError, yaml.YAMLError) as error:
        raise state.AuthorityRefused("invalid config bytes") from error
    if type(raw) is not dict or raw.get("scope") != "QUAL_ONLY":
        raise state.AuthorityRefused("only a QUAL config is authorized")
    permitted = {"base", "technical_design_id", "plan_sha256", "spec_sha256", "sources", "roles", "budget",
                 "parent", "resume", "review_id", "run_id"}
    if set(scope) != permitted:
        raise state.AuthorityRefused("invalid run scope")
    desc = {**scope, "environment": environment, "config_sha256": hashlib.sha256(config).hexdigest(),
            "schema": "jepa_gaussian_repair/qual_run/1"}
    _validate_desc(desc)
    return state.loads(state.dumps(desc))


def _imports(data, path):
    package = PurePosixPath(path).parent.parts
    for node in ast.walk(ast.parse(data, path)):
        if isinstance(node, ast.Import):
            yield from (tuple(alias.name.split(".")) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            parent = package[:len(package) + 1 - node.level] if node.level else ()
            module = tuple(node.module.split(".")) if node.module else ()
            stem = parent + module
            yield stem
            yield from (stem + (alias.name,) for alias in node.names if alias.name != "*")


def _present(root_fd, path):
    *prefix, name = _source_path(path)
    try:
        directory = state.open_dir(root_fd, "/".join(prefix)) if prefix else os.dup(root_fd)
    except FileNotFoundError:
        return False
    try:
        try:
            info = os.stat(name, dir_fd=directory, follow_symlinks=False)
        except FileNotFoundError:
            return False
        if not stat.S_ISREG(info.st_mode):
            raise state.PathRefused("source inventory contains an irregular file")
        return True
    finally:
        os.close(directory)


def source_manifest(root_fd, paths):
    pending, hashes = set(paths), {}
    while pending:
        path = pending.pop()
        _source_path(path)
        data = state.read_regular(root_fd, path, 4 * 2**20)
        hashes[path] = hashlib.sha256(data).hexdigest()
        if path.endswith(".py"):
            for name in _imports(data, path):
                if not name or name[0] not in LOCAL_PACKAGES:
                    continue
                for length in range(1, len(name) + 1):
                    prefix = "/".join(name[:length])
                    candidates = (prefix + "/__init__.py",)
                    if length > 1:
                        candidates += (prefix + ".py",)
                    for candidate in candidates:
                        if candidate not in hashes and candidate not in pending and _present(root_fd, candidate):
                            pending.add(candidate)
    return {path: hashes[path] for path in sorted(hashes)}


def _effective_budget(document, registration):
    raw = registration.get("technical_amendment")
    if raw is None:
        return document["budget"]
    if (type(raw) is not bytes or registration.get("technical_amendment_sha256") != hashlib.sha256(raw).hexdigest()):
        raise state.NotGranted("amendment receipt mismatch")
    amendment = legacy._loads(raw)
    state.dumps(amendment)
    if (type(amendment) is not dict or amendment.get("decision") != "GO"
            or amendment.get("design_id") != document["design_id"]
            or amendment.get("base_go_sha256") != registration["go_sha256"]
            or amendment.get("kind") != "JR02_TECHNICAL_GO_AUDIT_REMEDIATION_AMENDMENT"
            or amendment.get("sequence") != 10):
        raise state.NotGranted("amendment does not cover this technical scope")
    return amendment["budget"]


def authorize(desc, signed_go, registration):
    _validate_desc(desc)
    if type(signed_go) is not bytes or not signed_go or type(registration) is not dict:
        raise state.NotGranted("registered written authorization required")
    if (registration.get("status") != REGISTERED or not registration.get("writer_thread")
            or registration.get("design_id") != desc["technical_design_id"]
            or registration.get("go_sha256") != hashlib.sha256(signed_go).hexdigest()):
        raise state.NotGranted("coordination does not bind this GO")
    try:
        go = state.loads(signed_go)
        if (go["schema"] != GO_SCHEMA or go["kind"] != GO_KIND or go["decision"] != "GO"
                or go["identity_class"] != "TECHNICAL_QUAL_ONLY" or go["design_id"] != desc["technical_design_id"]
                or go["descriptor_sha256"] != desc["technical_design_id"] or go["base_commit"] != desc["base"]
                or go["plan_sha256"] != desc["plan_sha256"]
                or type(go["authority"]) is not str or not go["authority"].strip()
                or go.get("publication", "NONE") != "NONE"):
            raise state.NotGranted("GO decision or technical identity mismatch")
        effective_spec = registration.get("effective_spec_sha256", go["spec_sha256"])
        if (desc["spec_sha256"] != effective_spec or
                ("effective_spec_sha256" in registration and (registration.get("base_spec_sha256") != go["spec_sha256"]
                 or registration.get("technical_amendment") is None))):
            raise state.NotGranted("registered or historical SPEC differs")
        if "expires" in go:
            try:
                expires = date.fromisoformat(go["expires"])
            except (TypeError, ValueError) as error:
                raise state.NotGranted("invalid GO expiration") from error
            if go["expires"] != expires.isoformat():
                raise state.NotGranted("invalid GO expiration")
            if expires < date.today():
                raise state.NotGranted("GO has expired")
        host, roles = go["host_and_device"], go["scope"]["allowed_roles"]
        if (host["device"] != "cpu" or host["route"] != desc["environment"]["route"]
                or host["threads_per_worker"] != desc["environment"]["threads"]
                or ("hostname" in host and host["hostname"] != os.uname().nodename)
                or type(roles) is not list or not set(desc["roles"]) <= set(roles) <= QUAL_ROLES):
            raise state.NotGranted("host, device or roles outside GO")
        effective = _effective_budget(go, registration)
        if effective["gpus"] != 0 or any(type(effective[k]) is not int or v > effective[k]
                                         for k, v in desc["budget"].items()):
            raise state.NotGranted("run reservation exceeds the signed CPU budget")
        descriptor_path = go.get("descriptor_path")
        if descriptor_path is not None and _source_path(descriptor_path)[0] != "prompts":
            raise state.NotGranted("descriptor outside the project prompts")
    except (KeyError, TypeError, state.StageCorrupt) as error:
        raise state.NotGranted("invalid authorization schema") from error
    try:
        fd = state.open_root(registration.get("worktree"))
        try:
            if descriptor_path is not None:
                exact = state.read_regular(fd, descriptor_path, 1 << 20)
                if hashlib.sha256(exact).hexdigest() != go["descriptor_sha256"]:
                    raise state.AuthorityRefused("descriptor drift")
            if source_manifest(fd, desc["sources"]) != desc["sources"]:
                raise state.AuthorityRefused("source inventory drift")
        finally:
            os.close(fd)
    except (OSError, state.PathRefused, SyntaxError) as error:
        raise state.AuthorityRefused("source inventory drift or invalid worktree") from error
    return {"design_id": desc["technical_design_id"], "run_sha256": state.digest(desc),
            "go_sha256": registration["go_sha256"], "budget": dict(desc["budget"]), "roles": tuple(desc["roles"])}


def phase_grant(stage, role):
    if stage == "QUAL" and role in QUAL_ROLES - {"QUAL_PROFILE"}:
        return stage, role
    if stage == "PROFILE" and role == "QUAL_PROFILE":
        return "QUAL", role
    raise state.AuthorityRefused("role not open at the current JR02 phase")


def main(argv=None):
    cli = argparse.ArgumentParser()
    verbs = cli.add_subparsers(dest="phase", required=True)
    spec = verbs.add_parser("describe")
    spec.add_argument("--config", required=True)
    spec.add_argument("--scope", required=True)
    spec.add_argument("--environment", required=True)
    args = cli.parse_args(argv)
    fd = state.open_root(os.getcwd())
    try:
        config = state.read_regular(fd, args.config, 64 * 1024)
        scope = state.loads(state.read_regular(fd, args.scope, 256 * 1024))
        environment = state.loads(state.read_regular(fd, args.environment, 16 * 1024))
        print(state.dumps(describe(config, scope, environment)).decode("ascii"), end="")
    finally:
        os.close(fd)


if __name__ == "__main__":
    main()
