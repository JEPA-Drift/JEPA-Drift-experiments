"""IA-day B0 bridge: CPU adapter from inputs or frozen latents to one LR-JS scorer and one CAL rule; no runner.

Clock: row t is observed at observed_at, its values exist at available_at and its score is issued at scored_at.
State: center, scale, projection and whitener are fitted once, on FIT rows that precede every monitored row.
Arms: IDENTITY, PCA and RANDOM differ by the retained subspace only; all are whitened by the same FIT rule.
Imports: latent availability and causality are asserted upstream; the time checks here cannot validate an encoder.
Reading: PCA drops low-variance FIT axes; this is not a market or residual decomposition.
"""
import hashlib
from dataclasses import InitVar, dataclass, replace
from types import MappingProxyType

import numpy as np

from experiments.audit_shape_runner import endpoint, mean_interval
from experiments.ia_day_design import ALPHAS, ALT_ROLES, NULL_ROLES, read_only, strict_hits
from experiments.pca_info_direction import _finite
from experiments.pca_info_direction_run import BATCH_PATHS, LENGTH, path_maxima
from experiments.pca_info_direction_transfer import fit_map
from experiments.pca_scale_invariant_run import KERNELS
from jepadrift.stats.covariance import eigh_desc

NAMESPACE, MIN_DIMENSION = 0x4230, 3
KINDS = ("IDENTITY", "PCA", "RANDOM")
CLOCKS = ("observed_at", "available_at", "scored_at")
INPUT, INPUT_CONTRACT = "INPUT_ROWS", "OBSERVED ROWS, NO UPSTREAM ENCODER"
INTERFACE = MappingProxyType(dict(
    entry="latent_panel(inputs, values, available_at, upstream, contract, input_digests)",
    values="FINITE (PATHS, ROWS, WIDTH) LATENTS OF A FROZEN UPSTREAM ENCODER, ONE PER INPUT ROW, SAME ORDER",
    available_at="INTEGER OR DATETIME64, NOT BEFORE THE INPUT ROW IS AVAILABLE AND NOT AFTER ITS SCORE TIME",
    input_digests="PER-PATH DIGESTS OF THE INPUT ROWS THAT THE UPSTREAM ENCODER READ",
    contract="UPSTREAM STATEMENT OF TRAINING DATA, CONTEXT WINDOW AND CAUSALITY; RECORDED, NOT VERIFIED",
    calibration="STRICT CUTOFF OF CAL EPOCH MAXIMA, MAXIMUM OVER NULL CELLS, REFITTED PER REPRESENTATION",
    pairing="SAME SOURCE, ACCESS, ROLE, CELL, ORDERED PATHS, INPUT ROWS, CLOCK, FIT AND CAL COHORTS"))


def digest(*arrays):
    """SHA-256 of the dtype, shape and bytes of each array."""
    state = hashlib.sha256()
    for array in arrays:
        state.update(f"{array.dtype.str}|{array.shape}|".encode())
        state.update(np.ascontiguousarray(array).tobytes())
    return state.hexdigest()


@dataclass(frozen=True)
class Cohort:
    """Named source, information access, role, null cell or target, and ordered (base, sign) paths; null signs are 0."""
    source: str
    access: str
    role: str
    cell: str
    paths: tuple

    def __post_init__(self):
        paths = tuple(map(tuple, self.paths))
        object.__setattr__(self, "paths", paths)
        if self.role not in ("FIT", *NULL_ROLES, *ALT_ROLES) or not (self.source and self.access and self.cell):
            raise ValueError(f"need a named source, access and cell and a known role, got {self.role!r}")
        signs = (1, -1) if self.role in ALT_ROLES else (0,)
        if len(set(paths)) != len(paths) or any(len(path) != 2 or path[1] not in signs for path in paths):
            raise ValueError(f"{self.role} paths must be unique (base, sign) pairs with signs in {signs}")


@dataclass(frozen=True, eq=False)
class Panel:
    """Read-only (paths, rows, width) values with (paths, rows) clocks.

    Digests name the original input rows: an input panel always hashes its own values and ignores supplied digests,
    a latent panel takes those of origin, which is not stored, so dataclasses.replace on latents fails closed.
    """
    cohort: Cohort
    values: np.ndarray
    observed_at: np.ndarray
    available_at: np.ndarray
    scored_at: np.ndarray
    upstream: str = INPUT
    contract: str = INPUT_CONTRACT
    digests: tuple = None
    origin: InitVar["Panel"] = None

    def __post_init__(self, origin):
        values = read_only(np.array(_finite(self.values, "values", (3,)), order="C"))
        if len(self.cohort.paths) != len(values):
            raise ValueError(f"{len(self.cohort.paths)} named paths do not match {len(values)} value paths")
        clocks = [np.asarray(getattr(self, name)) for name in CLOCKS]
        if {clock.dtype.kind for clock in clocks} not in ({"i"}, {"M"}):
            raise ValueError("timestamps must be all integer or all datetime64")
        clocks = [read_only(np.broadcast_to(clock, values.shape[:2]).copy()) for clock in clocks]
        observed, available, scored = clocks
        if not all((clock[:, 1:] > clock[:, :-1]).all() for clock in (observed, scored)):
            raise ValueError("malformed order: observation and score times must increase strictly along each path")
        if not (observed <= available).all():
            raise ValueError("availability precedes the observation of its row")
        if not (available <= scored).all():
            raise ValueError("future availability: a row must be available by its own score time")
        for name, array in zip(("values", *CLOCKS), (values, *clocks)):
            object.__setattr__(self, name, array)
        if (origin is None) != (self.upstream == INPUT) or (origin is not None and origin.upstream != INPUT):
            raise ValueError("a latent panel needs its original input panel as origin; an input panel takes none")
        digests = tuple(digest(path) for path in values) if origin is None else origin.digests
        object.__setattr__(self, "digests", digests)
        if origin is not None and self.identity != origin.identity:
            raise ValueError("a latent panel must keep the cohort and clock of its origin")

    @property
    def identity(self):
        """Everything two paired panels must share; availability may differ because it is bounded by scored_at."""
        return dict(vars(self.cohort), inputs=self.digests, clock=digest(self.observed_at, self.scored_at))


def latent_panel(inputs, values, available_at, upstream, contract, input_digests):
    """Imported latents aligned with an input Panel; causality of the upstream encoder is asserted by its contract."""
    if inputs.upstream != INPUT or not upstream or upstream == INPUT or not contract:
        raise ValueError("latents need an original input panel, a named upstream encoder and its contract")
    if tuple(input_digests) != inputs.digests:
        raise ValueError("the upstream encoder read other input rows or another path order")
    latent = replace(inputs, values=values, available_at=available_at, upstream=upstream, contract=contract,
                     origin=inputs)
    if not (latent.available_at >= inputs.available_at).all():
        raise ValueError("a latent precedes the availability of its input row")
    return latent


@dataclass(frozen=True, eq=False)
class Encoder:
    """Frozen row-local map z = ((x - center) / scale) @ matrix with the FIT panel that produced it."""
    kind: str
    seed: object
    fit: Panel
    center: np.ndarray
    scale: np.ndarray
    matrix: np.ndarray
    variance_share: float

    @property
    def dimension(self):
        """Number of retained axes."""
        return self.matrix.shape[1]

    def encode(self, panel):
        """(paths, rows, dimension) scorer rows; each output row reads its own input row and the FIT state only."""
        if panel.values.shape[2] != len(self.center):
            raise ValueError(f"width {panel.values.shape[2]} does not match the fitted width {len(self.center)}")
        origin, fitted = ((item.upstream, item.contract, item.cohort.source, item.cohort.access)
                          for item in (panel, self.fit))
        if origin != fitted:
            raise ValueError(f"panel origin {origin} differs from the fitted origin {fitted}")
        if not (self.fit.observed_at.max() < panel.observed_at.min()
                and self.fit.available_at.max() <= panel.scored_at.min()):
            raise ValueError("FIT rows must precede every monitored row and be available by the first score time")
        return ((panel.values - self.center) / self.scale) @ self.matrix

    def record(self):
        """JSON-ready description of the retained subspace and its origin."""
        width = len(self.center)
        return dict(
            kind=self.kind, seed=self.seed, upstream=self.fit.upstream, contract=self.fit.contract, input_width=width,
            retained_dimension=self.dimension, dropped_axes=width - self.dimension,
            fit_variance_share=self.variance_share, reading="SUBSPACE CHOICE ONLY, NO MARKET OR RESIDUAL CLAIM")


def fit_encoder(kind, fit, dimension=None, seed=None):
    """Encoder of one kind from a FIT panel only; seed is required by RANDOM and rejected elsewhere."""
    width = fit.values.shape[2]
    dimension = width if dimension is None else dimension
    if fit.cohort.role != "FIT" or kind not in KINDS or (seed is None) == (kind == "RANDOM"):
        raise ValueError(f"need a FIT panel, a kind in {KINDS} and a seed for RANDOM only")
    if (isinstance(dimension, bool) or not isinstance(dimension, (int, np.integer))
            or not MIN_DIMENSION <= dimension <= width or (kind == "IDENTITY" and dimension != width)):
        raise ValueError(f"invalid dimension {dimension!r} for {kind} at width {width}; James-Stein needs at least 3")
    rows = fit.values.reshape(-1, width)
    center, scale = rows.mean(axis=0), rows.std(axis=0)
    if not (scale > 0.0).all():
        raise ValueError("a FIT column has zero variance")
    canonical, basis = (rows - center) / scale, np.eye(width)
    if kind == "PCA":
        basis = eigh_desc(canonical.T @ canonical / len(canonical))[1][:, :dimension]
    elif kind == "RANDOM":
        root = np.random.SeedSequence([seed, NAMESPACE], spawn_key=(width, int(dimension)))
        basis = np.linalg.qr(np.random.default_rng(root).standard_normal((width, dimension)))[0]
    projected = canonical @ basis
    matrix = basis @ fit_map(projected).whitener.T
    share = float(np.sum(projected * projected) / np.sum(canonical * canonical))
    return Encoder(kind, seed, fit, *map(read_only, (center, scale, matrix)), share)


@dataclass(frozen=True, eq=False)
class Scored:
    """(paths, LENGTH) LR-JS Page paths of one panel under one encoder."""
    encoder: Encoder
    panel: Panel
    path: np.ndarray


def score(encoder, panel):
    """Scored panel under the frozen RAW_LR_JS kernel, in bounded batches of complete epochs."""
    if panel.values.shape[1] != LENGTH:
        raise ValueError(f"an epoch has {LENGTH} rows, got {panel.values.shape[1]}")
    rows = encoder.encode(panel)
    parts = [KERNELS["RAW_LR_JS"](rows[start:start + BATCH_PATHS]) for start in range(0, len(rows), BATCH_PATHS)]
    return Scored(encoder, panel, read_only(np.concatenate(parts)))


@dataclass(frozen=True, eq=False)
class Calibration:
    """CAL epoch maxima and cohort identities of one encoder, both keyed by null cell."""
    encoder: Encoder
    maxima: MappingProxyType
    identities: dict


def calibrate(cells):
    """Calibration from one Scored CAL panel per null cell, all under the same encoder."""
    cells = tuple(cells)
    names = [item.panel.cohort.cell for item in cells]
    if not cells or len(set(names)) != len(names) or any(
            item.panel.cohort.role != "CAL" or item.encoder is not cells[0].encoder for item in cells):
        raise ValueError("calibration needs CAL panels of distinct null cells under one encoder")
    maxima = {name: read_only(path_maxima(item.path)) for name, item in zip(names, cells)}
    return Calibration(cells[0].encoder, MappingProxyType(maxima),
                       {name: item.panel.identity for name, item in zip(names, cells)})


@dataclass(frozen=True, eq=False)
class Outcome:
    """One-based first strict hit days (-1 if absent) of one HOLD or ALT panel at the binding CAL cutoff."""
    calibration: Calibration
    identity: dict
    alpha: float
    days: np.ndarray
    cutoffs: dict
    binding: str


def evaluate(calibration, scored, alpha):
    """Outcome under the common rule: strict cutoffs of CAL epoch maxima, the largest null cell binding."""
    identity = scored.panel.identity
    if scored.encoder is not calibration.encoder:
        raise ValueError("the panel was scored under another encoder than its calibration")
    if identity["role"] not in ("HOLD", "ALT") or alpha not in ALPHAS:
        raise ValueError(f"evaluation needs a HOLD or ALT panel and alpha in {ALPHAS}")
    if any(set(identity["inputs"]) & set(null["inputs"]) for null in calibration.identities.values()):
        raise ValueError("evaluated paths reuse CAL rows")
    days, cutoffs, binding = strict_hits(calibration.maxima, scored.path, alpha)
    return Outcome(calibration, identity, alpha, read_only(days), cutoffs, binding)


def mismatch(left, right):
    """Names of the identity entries that differ."""
    return [name for name in left if left[name] != right[name]]


def pair(arm, reference, *, same_dimension):
    """Per-base arm-minus-reference row: capped loss on ALT, epoch alarm on HOLD, signs averaged within a base."""
    if names := mismatch(arm.identity, reference.identity):
        raise ValueError(f"pairing needs one ordered cohort; mismatch: {names}")
    left, right = arm.calibration, reference.calibration
    if names := mismatch(left.encoder.fit.identity, right.encoder.fit.identity):
        raise ValueError(f"pairing needs one FIT panel; mismatch: {names}")
    if arm.alpha != reference.alpha or left.identities != right.identities:
        raise ValueError("pairing needs the same alpha and the same calibration cohorts")
    dimensions = left.encoder.dimension, right.encoder.dimension
    if same_dimension and dimensions[0] != dimensions[1]:
        raise ValueError(f"the same-dimension policy rejects retained dimensions {dimensions}")
    null = arm.identity["role"] == "HOLD"
    values, base = ((item.days > 0 if null else endpoint(item.days)[1]).astype(float) for item in (arm, reference))
    index = {}
    owner = np.array([index.setdefault(name, len(index)) for name, _ in arm.identity["paths"]])
    difference = np.bincount(owner, weights=values - base) / np.bincount(owner)
    return dict(
        arm=left.encoder.record(), reference=right.encoder.record(), same_dimension_policy=bool(same_dimension),
        source=arm.identity["source"], access=arm.identity["access"], role=arm.identity["role"],
        cell=arm.identity["cell"], nominal_alpha=arm.alpha, outcome="EPOCH_ALARM" if null else "CAPPED_LOSS",
        arm_cutoff=arm.cutoffs[arm.binding], reference_cutoff=reference.cutoffs[reference.binding],
        n_base=len(difference), **mean_interval(difference), comparison="COMMON_NOMINAL_ALPHA_NOT_MATCHED_RISK",
        status="EXPLORATORY")


def describe():
    """JSON-ready interface record for an external latent producer; it names no dataset or checkpoint."""
    return dict(
        stage="IA_DAY_B0_REPRESENTATION_BRIDGE", status="CODE_ONLY_INTERFACE", interface=dict(INTERFACE), kinds=KINDS,
        epoch=LENGTH, alphas=ALPHAS, scorer="RAW_LR_JS", minimum_dimension=MIN_DIMENSION,
        preprocessing="FIT CENTER AND SCALE, ORTHONORMAL SUBSPACE, FIT_MAP WHITENER; ALL FROZEN",
        limits="TIME CHECKS DO NOT VALIDATE HOW AN EXTERNAL EMBEDDING WAS PRODUCED")
