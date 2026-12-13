import hashlib
import io
import os
import re
import stat
from pathlib import PurePosixPath

from experiments import jepa_gaussian_state as legacy


PUBLISH_CAP = 50 * 2**20
PARTITION_CAP = 2**30
PHASES = ("DESCRIBE", "QUAL", "PROFILE", "AUDIT", "EXPORT")
MANIFEST_KEYS = frozenset({"design_id", "realization_id", "phase", "shard", "upstream", "role",
                           "seed_registry_sha256", "counts", "files", "status"})
QUAL_PREFIX = ("logs", "jepa-gaussian-repair", "qual")
SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z")
SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_READ = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC
_DIR = _READ | os.O_DIRECTORY


class AuthorityRefused(ValueError):
    code = "AUTHORITY_REFUSED"


class NotGranted(AuthorityRefused):
    code = "NOT_GRANTED"


class PathRefused(AuthorityRefused):
    code = "PATH_REFUSED"


class StageGap(ValueError):
    code = "STAGE_GAP"


class StageCorrupt(ValueError):
    code = "BLOCKED_INTEGRITY"


def dumps(obj):
    try:
        return (legacy.canon(obj) + "\n").encode("ascii")
    except (TypeError, ValueError, UnicodeError) as error:
        raise StageCorrupt("not finite canonical JSON") from error


def loads(raw):
    obj = legacy._loads(raw) if type(raw) is bytes else None
    if obj is None or dumps(obj) != raw:
        raise StageCorrupt("invalid or non-canonical JSON bytes")
    return obj


def digest(obj):
    return hashlib.sha256(dumps(obj)).hexdigest()


def rel_parts(path):
    if type(path) is not str or not path or "\x00" in path or "\\" in path:
        raise PathRefused("invalid relative POSIX path")
    pure = PurePosixPath(path)
    if pure.is_absolute() or str(pure) != path or not pure.parts or ".." in pure.parts:
        raise PathRefused("invalid relative POSIX path")
    return pure.parts


def open_dir(root_fd, path, *, create=False):
    parts = rel_parts(path)
    fd = os.dup(root_fd)
    try:
        for part in parts:
            if create:
                try:
                    os.mkdir(part, 0o700, dir_fd=fd)
                except FileExistsError:
                    pass
                else:
                    os.fsync(fd)
            child = os.open(part, _DIR, dir_fd=fd)
            os.close(fd)
            fd = child
        return fd
    except FileNotFoundError:
        os.close(fd)
        raise
    except OSError as error:
        os.close(fd)
        raise PathRefused("cannot open directory without following links") from error


def open_root(path):
    if type(path) is not str or not path.startswith("/") or path == "/":
        raise PathRefused("expected an absolute, non-root path")
    root = os.open("/", _DIR)
    try:
        return open_dir(root, path[1:])
    finally:
        os.close(root)


def read_regular(root_fd, path, limit):
    if type(limit) is not int or not 0 <= limit <= PARTITION_CAP:
        raise PathRefused("invalid file read cap")
    *dirs, name = rel_parts(path)
    folder = open_dir(root_fd, "/".join(dirs)) if dirs else os.dup(root_fd)
    try:
        fd = os.open(name, _READ | os.O_NONBLOCK, dir_fd=folder)
    except FileNotFoundError:
        raise
    except OSError as error:
        raise PathRefused("cannot open a regular file without following links") from error
    finally:
        os.close(folder)
    with os.fdopen(fd, "rb") as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > limit:
            raise PathRefused("file type, link count or size outside policy")
        data = handle.read(info.st_size + 1)
        after = os.fstat(handle.fileno())
        if (len(data) != info.st_size or after.st_mtime_ns != info.st_mtime_ns
                or after.st_ctime_ns != info.st_ctime_ns or after.st_size != info.st_size):
            raise StageCorrupt("file changed while reading")
    return data


def read_npy(root_fd, path, dtype, n):
    import numpy as np
    want = np.dtype(dtype)
    if want.kind not in "biuf" or type(n) is not int or n < 0:
        raise PathRefused("unapproved numeric array schema")
    raw = read_regular(root_fd, path, min(PARTITION_CAP, 4096 + n * want.itemsize))
    stream = io.BytesIO(raw)
    try:
        if np.lib.format.read_magic(stream) != (1, 0):
            raise StageCorrupt("expected NPY 1.0")
        shape, fortran, found = np.lib.format.read_array_header_1_0(stream, max_header_size=4096)
    except (EOFError, TypeError, ValueError) as error:
        raise StageCorrupt("invalid array header") from error
    if shape != (n,) or fortran or found != want or len(raw) - stream.tell() != n * want.itemsize:
        raise StageCorrupt("array bytes differ from the expected numeric schema")
    array = np.frombuffer(raw, dtype=want, count=n, offset=stream.tell())
    if not np.isfinite(array).all():
        raise StageCorrupt("nonfinite array data")
    return array


def in_qual(path):
    parts = rel_parts(path)
    return len(parts) == 5 and parts[:3] == QUAL_PREFIX and all(SAFE_ID.fullmatch(p) for p in parts[3:])


def _exists(root_fd, name):
    try:
        os.stat(name, dir_fd=root_fd, follow_symlinks=False)
        return True
    except FileNotFoundError:
        return False


def open_qual(root_fd, path, *, create=False):
    if not in_qual(path):
        raise PathRefused("outside the QUAL root")
    stage = open_dir(root_fd, path, create=create)
    if _exists(stage, "design.json"):
        os.close(stage)
        raise AuthorityRefused("historical root marker on QUAL path")
    return stage


def write_new(dir_fd, name, data):
    if len(rel_parts(name)) != 1 or type(data) is not bytes:
        raise PathRefused("payload requires a flat file name and bytes")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
    fd = os.open(name, flags, 0o600, dir_fd=dir_fd)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def _verify_manifest(stage_fd, phase, raw, design_id, parent):
    doc = loads(raw)
    if (type(doc) is not dict or set(doc) != MANIFEST_KEYS or doc["phase"] != phase
            or doc["design_id"] != design_id or type(doc["upstream"]) is not dict
            or doc["upstream"].get("parent_sha256") != parent or type(doc["files"]) is not list):
        raise StageCorrupt("phase or parent mismatch")
    unsigned = {key: value for key, value in doc.items() if key != "realization_id"}
    if digest(unsigned) != doc["realization_id"]:
        raise StageCorrupt("realization digest mismatch")
    previous = ""
    for entry in doc["files"]:
        if type(entry) is not dict or set(entry) != {"path", "size", "sha256", "schema"}:
            raise StageCorrupt("invalid phase file entry")
        name, size = entry["path"], entry["size"]
        if (len(rel_parts(name)) != 1 or name <= previous or name.startswith(".") or name == "manifest.json"
                or type(size) is not int or not 0 <= size <= PARTITION_CAP
                or type(entry["sha256"]) is not str or not SHA256.fullmatch(entry["sha256"])):
            raise StageCorrupt("invalid or noncanonical phase file")
        data = read_regular(stage_fd, f"{phase}/{name}", size)
        if len(data) != size or hashlib.sha256(data).hexdigest() != entry["sha256"]:
            raise StageCorrupt("phase payload no longer matches the manifest")
        previous = name
    directory = open_dir(stage_fd, phase)
    try:
        if set(os.listdir(directory)) != {"manifest.json", *(entry["path"] for entry in doc["files"])}:
            raise StageCorrupt("sealed phase contains an unlisted entry")
    finally:
        os.close(directory)
    return doc


def sealed_chain(stage_fd, chain, design_id):
    if chain != "JR02" or type(design_id) is not str or not SHA256.fullmatch(design_id):
        raise AuthorityRefused("only a JR02 technical design is authorized")
    sealed = []
    previous = None
    for phase in PHASES:
        try:
            raw = read_regular(stage_fd, f"{phase}/manifest.json", 4 * 2**20)
        except FileNotFoundError:
            break
        doc = _verify_manifest(stage_fd, phase, raw, design_id, previous)
        previous = hashlib.sha256(raw).hexdigest()
        sealed.append((phase, previous, doc))
    if any(_exists(stage_fd, phase) for phase in PHASES[len(sealed) + 1:]):
        raise StageGap("later phase exists after an unsealed predecessor")
    return sealed


def require_next(stage_fd, chain, design_id, phase):
    if phase not in PHASES:
        raise AuthorityRefused("scientific phase refused")
    sealed = sealed_chain(stage_fd, chain, design_id)
    if len(sealed) != PHASES.index(phase) or _exists(stage_fd, phase):
        raise StageGap(f"{phase} lacks its sealed predecessor or already exists")
    return sealed[-1][1] if sealed else None


def commit_phase(stage_fd, chain, phase, payloads, *, design_id, upstream, shard=None, role=None,
                 seed_registry_sha256=None, counts=None, status="SEALED"):
    parent = require_next(stage_fd, chain, design_id, phase)
    if type(upstream) is not dict or upstream.get("parent_sha256") != parent:
        raise StageCorrupt("phase parent digest differs")
    if type(payloads) is not dict or not payloads:
        raise StageCorrupt("phase has no payloads")
    files = []
    for name in sorted(payloads):
        schema, data = payloads[name]
        if (len(rel_parts(name)) != 1 or name.startswith(".") or name == "manifest.json" or
                type(schema) is not str or not schema or type(data) is not bytes or len(data) > PARTITION_CAP):
            raise PathRefused("invalid phase payload")
        files.append({"path": name, "schema": schema, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()})
    if sum(entry["size"] for entry in files) > PARTITION_CAP:
        raise PathRefused("phase partition size exceeds 1 GiB")
    core = {"design_id": design_id, "phase": phase, "role": role, "shard": shard, "upstream": upstream,
            "seed_registry_sha256": seed_registry_sha256, "counts": counts or {}, "files": files, "status": status}
    raw = dumps({**core, "realization_id": digest(core)})
    try:
        os.mkdir(phase, 0o700, dir_fd=stage_fd)
    except FileExistsError as error:
        raise StageGap("phase was concurrently reserved") from error
    directory = open_dir(stage_fd, phase)
    try:
        for entry in files:
            write_new(directory, entry["path"], payloads[entry["path"]][1])
        write_new(directory, ".manifest.partial", raw)
        os.link(".manifest.partial", "manifest.json", src_dir_fd=directory, dst_dir_fd=directory, follow_symlinks=False)
        os.unlink(".manifest.partial", dir_fd=directory)
        os.fsync(directory)
    finally:
        os.close(directory)
    os.fsync(stage_fd)
    return hashlib.sha256(raw).hexdigest()
