import hashlib
import json
import os
import re
import stat
import tempfile
from pathlib import Path


STAGES = ("SOURCE", "FIT_CAL", "CATALOGUE", "ADMISSION", "PRE_EVAL", "REPLAY", "ASSOCIATIONS", "AUDIT")
PARENT = dict(zip(STAGES[1:], STAGES[:-1], strict=True))
SCHEMA = "pca_native_ps_stage/v1"
MAX_STAGE_BYTES = 16 * 1024 * 1024
KEYS = {"schema", "design_id", "stage", "parent", "payload_sha256", "payload"}


def canonical(value):
    """Encode a canonical finite JSON descriptor for hashing and sealing."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("ascii")


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _path(root, design_id, stage):
    if stage not in STAGES or not isinstance(design_id, str) or re.fullmatch(r"[0-9a-f]{64}", design_id) is None:
        raise ValueError("unknown stage or invalid design_id")
    root = Path(root)
    if not root.is_dir() or root.is_symlink():
        raise ValueError("stage root must be a real directory")
    return root / f"{stage}.json"


def _read_bounded(path):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    except OSError as error:
        raise ValueError(f"stage {path.stem} is not sealed or could not be opened safely") from error
    with os.fdopen(fd, "rb") as handle:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or not 1 <= before.st_size <= MAX_STAGE_BYTES:
            raise ValueError(f"stage {path.stem} is not a bounded regular file")
        raw = handle.read(before.st_size + 1)
        if len(raw) != before.st_size or os.fstat(fd).st_ctime_ns != before.st_ctime_ns:
            raise ValueError(f"stage {path.stem} changed while being read")
    return raw


def _parent(root, design_id, stage):
    if stage not in PARENT:
        return None
    parent = PARENT[stage]
    return {"stage": parent, "sha256": read_stage(root, design_id, parent)["sha256"]}


def read_stage(root, design_id, stage):
    """Load a canonical stage and verify its payload and the chain of parent seals."""
    raw = _read_bounded(_path(root, design_id, stage))
    record = json.loads(raw)
    if (not isinstance(record, dict) or set(record) != KEYS or canonical(record) + b"\n" != raw
            or (record["schema"], record["design_id"], record["stage"]) != (SCHEMA, design_id, stage)):
        raise ValueError(f"stage {stage} is not a canonical record for this design")
    if record["payload_sha256"] != _sha(canonical(record["payload"])):
        raise ValueError(f"stage {stage} payload digest mismatch")
    if record["parent"] != _parent(root, design_id, stage):
        raise ValueError(f"stage {stage} parent digest mismatch")
    return {**record, "sha256": _sha(raw)}


def seal_stage(root, design_id, stage, payload):
    """Publish atomically without overwriting and return the same hash on an identical retry."""
    path = _path(root, design_id, stage)
    record = {"schema": SCHEMA, "design_id": design_id, "stage": stage, "parent": _parent(root, design_id, stage),
              "payload_sha256": _sha(canonical(payload)), "payload": payload}
    raw = canonical(record) + b"\n"
    if len(raw) > MAX_STAGE_BYTES:
        raise ValueError(f"stage {stage} exceeds the byte limit")
    fd, temp = tempfile.mkstemp(prefix=f".{stage}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temp, path)
        except FileExistsError:
            if _read_bounded(path) != raw:
                raise ValueError(f"stage {stage} is already sealed with differing content") from None
        dir_fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    finally:
        os.unlink(temp)
    return _sha(raw)
