import functools
import hashlib
import json
import struct
from pathlib import Path

import numpy as np

from experiments import pca_info_online as pio

NAMESPACE = 0x4A455041
WORD_MAX = 2 ** 32 - 1
CONFIG = Path(__file__).resolve().parents[1] / "configs" / "pca_info_online.yaml"
FRAME_MODE = "pilot"
SIZES = (32, 239)
MAX_ROWS = 4096
I_STAR = 0.25
APPLICATION = "RESIDUAL"
ELIGIBLE = tuple(range(2, 22))
MODES = ("qualification", "profile", "pilot")
ROLES = ("REP_TRAIN", "REP_VALID", "READOUT_FIT", "DEV_NULL", "DEV_ALT", "CAL", "HOLD_NULL", "ALT")
ALT_ROLES = ("DEV_ALT", "ALT")
FAMILIES = ("F0_ISOTROPIC_RESIDUAL", "F1_TAIL_RESIDUAL", "F2_STRUCTURED_RESIDUAL", "F_HEAD_RESIDUAL")


def _integer(value, name, low, high):
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)) or not low <= value <= high:
        raise ValueError(f"{name} must be an integer in [{low}, {high}], got {value!r}")
    return int(value)


def _finite(value, name, ndim):
    array = np.asarray(value)
    if array.ndim != ndim or array.dtype.kind not in "fiu" or 0 in array.shape:
        raise ValueError(f"{name} must be a nonempty real {ndim}-D array, got {array.dtype} of shape {array.shape}")
    with np.errstate(over="ignore"):
        array = array.astype(np.float64, copy=False)
    if not np.isfinite(array).all():
        raise ValueError(f"{name} must be finite in float64")
    return array


def _checked(array, name):
    if not np.isfinite(array).all():
        raise ValueError(f"the {name} are not finite in float64")
    return array


def seed_words(seed, *parts):
    key = [_integer(seed, "seed", 0, WORD_MAX)]
    for part in parts:
        if isinstance(part, str):
            if not part:
                raise ValueError("a seed label must be a nonempty string")
            key.append(str(part))
        else:
            key.append(_integer(part, "a seed part", 0, WORD_MAX))
    payload = json.dumps([NAMESPACE, *key], separators=(",", ":"), ensure_ascii=True)
    return [NAMESPACE, key[0], *struct.unpack("<8I", hashlib.sha256(payload.encode("ascii")).digest())]


@functools.lru_cache(maxsize=None)
def _population(n):
    V, lam = pio.population_frame(pio.load_config(CONFIG), FRAME_MODE, n)
    return tuple(np.frombuffer(a.tobytes(), dtype=np.float64).reshape(a.shape) for a in (V, lam))


def population(n):
    if isinstance(n, bool) or not isinstance(n, (int, np.integer)) or int(n) not in SIZES:
        raise ValueError(f"n must be one of {SIZES}, got {n!r}")
    return _population(int(n))


def _frame(frame):
    if not (isinstance(frame, tuple) and len(frame) == 2 and all(isinstance(a, np.ndarray) for a in frame)):
        raise ValueError("frame must be the (V, lam) pair returned by population")
    V, lam = frame
    if not (V.dtype == np.float64 and lam.dtype == np.float64 and lam.ndim == 1 and lam.size in SIZES
            and V.shape == (lam.size, lam.size)):
        raise ValueError(f"frame needs float64 V (N, N) and lam (N,) with N in {SIZES}")
    if not (np.isfinite(V).all() and np.isfinite(lam).all() and (lam > 0).all()):
        raise ValueError("the population frame must be finite with a strictly positive spectrum")
    return V, lam


def _labels(mode, role, family):
    if not (isinstance(mode, str) and mode in MODES):
        raise ValueError(f"mode must be one of {MODES}, got {mode!r}")
    if not (isinstance(role, str) and role in ROLES):
        raise ValueError(f"role must be one of {ROLES}, got {role!r}")
    if role in ALT_ROLES:
        if not (isinstance(family, str) and family in FAMILIES):
            raise ValueError(f"{role} needs a family in {FAMILIES}, got {family!r}")
        return role, family
    if family is not None:
        raise ValueError(f"the null role {role} takes no family, got {family!r}")
    return (role,)


def _ids(fit_id, path_id):
    return _integer(fit_id, "fit_id", 0, WORD_MAX), _integer(path_id, "path_id", 0, WORD_MAX)


def _rng(words):
    return np.random.default_rng(np.random.SeedSequence(words))


def _shift(V, lam, family, words):
    fixed = pio.DRIFT_FAMILIES[family][1]
    rng = _rng(words)
    if fixed is None:
        draws = rng.standard_normal((1, len(ELIGIBLE)))
    else:
        draws = rng.choice((-1.0, 1.0), size=(1, len(fixed)))
    return pio.population_drift(V, lam, APPLICATION, list(ELIGIBLE), family, I_STAR, draws)["delta"][0]


def inject(X, delta, tau):
    X, delta = _finite(X, "X", 2), _finite(delta, "delta", 1)
    if delta.shape != X.shape[1:]:
        raise ValueError(f"delta {delta.shape} must match the columns of X {X.shape}")
    tau = _integer(tau, "tau", 1, X.shape[0])
    shifted = X.copy()
    with np.errstate(over="ignore", invalid="ignore"):
        shifted[tau - 1:] += delta
    return _checked(shifted, "shifted rows")


def draw_path(frame, rows, *, seed, mode, role, path_id=0, family=None, fit_id=0, tau=1):
    V, lam = _frame(frame)
    rows = _integer(rows, "rows", 1, MAX_ROWS)
    tau = _integer(tau, "tau", 1, rows)
    labels = _labels(mode, role, family)
    ids = _ids(fit_id, path_id)
    g = _rng(seed_words(seed, mode, "path", *labels, *ids)).standard_normal((rows, lam.size))
    X = _checked((g * np.sqrt(lam)) @ V.T, "rows")
    if role not in ALT_ROLES:
        return X, None
    delta = _shift(V, lam, family, seed_words(seed, mode, "delta", *labels, *ids))
    return inject(X, delta, tau), delta


def no_coupling_rows(frame, rows, *, seed, mode, role, path_id=0, fit_id=0):
    V, lam = _frame(frame)
    rows = _integer(rows, "rows", 1, MAX_ROWS)
    if role in ALT_ROLES:
        raise ValueError(f"the no-coupling control draws null roles only, got {role!r}")
    labels = _labels(mode, role, None)
    ids = _ids(fit_id, path_id)
    z = _rng(seed_words(seed, mode, "no_coupling", *labels, *ids)).standard_normal((rows, lam.size + 1))
    residual_sd = np.sqrt((V[:, 1:] ** 2) @ lam[1:])
    return _checked(np.sqrt(lam[0]) * z[:, :1] * V[:, 0] + z[:, 1:] * residual_sd, "no-coupling rows")
