import math
from itertools import accumulate

import numpy as np
import torch

from experiments.jepa_fast.evaluate import FullScan
from experiments.jepa_fast.financial_core import baseline_maps

from .audit_metrics import rank_boundary
from .score import conditional_moments, prior_variance, scan


SPREAD8, HEAD8, BOTTOM8, PC1 = 'SPREAD8', 'HEAD8', 'BOTTOM8', 'PC1'
RANDOM_WHITE, FULL_INPUT, BANK3 = 'RANDOM_WHITE_q', 'FULL_INPUT', 'BANK3'
BANK_MEMBERS = (HEAD8, SPREAD8, BOTTOM8)
RANDOM_BANK4 = 'RANDOM_BANK4'
RANDOM_BANK_MEMBERS = (RANDOM_WHITE, 'RANDOM_WHITE_q1', 'RANDOM_WHITE_q2', 'RANDOM_WHITE_q3')
RANDOM_RESIDUAL_STREAM = 31
MEMORY_BYTES = 2**29


def _normalize(axes, covariance):
    eigenvalues, vectors = np.linalg.eigh(axes.T @ np.linalg.solve(covariance, axes))
    if not np.all(eigenvalues > 0):
        raise ValueError('basis must have full rank in the static metric')
    return axes @ ((vectors / np.sqrt(eigenvalues)) @ vectors.T)


def _train_axes(common, raw_train):
    raw = np.asarray(raw_train, dtype=float)
    p = common.covariance.shape[0]
    if raw.ndim != 3 or raw.shape[-1] != p or raw.shape[0] * raw.shape[1] <= p or not np.isfinite(raw).all():
        raise ValueError('TRAIN geometry requires finite raw trajectories with more rows than coordinates')
    return np.linalg.eigh(np.cov((raw / common.scale).reshape(-1, p), rowvar=False))[1][:, ::-1]


def historical_residual_map(raw_train):
    """Return the P3 TRAIN residual map from the historical benchmark preprocessor."""
    from experiments.jepa_fast import benchmark

    raw = np.asarray(raw_train, dtype=float)
    return benchmark.residual_map(*benchmark.preprocessor(raw.reshape(-1, raw.shape[-1])))


def fallback_residual_map(common, raw_train):
    """Return a TRAIN-only raw-to-standardized map that removes the TRAIN PC1 direction."""
    first = _train_axes(common, raw_train)[:, :1]
    return (np.eye(len(first)) - first @ first.T) / common.scale


def random_white_seed(namespace, panel, draw_index=0):
    """Return the historical primary seed or a preassigned seed for another random bank member."""
    if (not isinstance(draw_index, (int, np.integer)) or isinstance(draw_index, (bool, np.bool_))
            or not 0 <= draw_index < len(RANDOM_BANK_MEMBERS)):
        raise ValueError('draw_index must index a preassigned random bank member')
    words = [namespace, 3, panel] if draw_index == 0 else [namespace, 3, panel, int(draw_index)]
    return int(np.random.SeedSequence(words).generate_state(1)[0])


def random_white_basis(common, raw_train, namespace, panel, residual_map, draw_index=0):
    """Return a preassigned P3 RANDOM_WHITE draw as a static-metric normalized basis."""
    raw = np.asarray(raw_train, dtype=float)
    covariance = np.asarray(common.covariance, dtype=float)
    width = common.basis.shape[1]
    raw_map = baseline_maps(raw.reshape(-1, raw.shape[-1]), residual_map, width,
                            random_white_seed(namespace, panel, draw_index))['RANDOM_WHITE']
    matrix = raw_map * common.scale
    linear = np.linalg.solve(np.linalg.cholesky(matrix @ covariance @ matrix.T), matrix).T
    return covariance @ linear


def _train_checked_axes(common, raw_train):
    covariance = np.asarray(common.covariance, dtype=float)
    p, width = common.basis.shape
    axes = _train_axes(common, raw_train)
    spread = _normalize(axes[:, 1 + np.rint(np.linspace(0, p - 2, width)).astype(int)], covariance)
    if not np.allclose(spread, common.basis, rtol=1e-7, atol=1e-9):
        raise ValueError('raw_train is not the TRAIN sample of this CommonFit')
    return axes


def random_bank_bases(common, raw_train, namespace, panel, *, residual_map=None):
    """Return the four preassigned TRAIN-only random white bases including the historical primary map."""
    _train_checked_axes(common, raw_train)
    if residual_map is None:
        residual_map = historical_residual_map(raw_train)
    return {name: random_white_basis(common, raw_train, namespace, panel, residual_map, index)
            for index, name in enumerate(RANDOM_BANK_MEMBERS)}


def train_bases(common, raw_train, namespace, panel, *, residual_map=None):
    """Return TRAIN-only drift bases normalized so that B.T @ solve(C0, B) is the identity."""
    covariance = np.asarray(common.covariance, dtype=float)
    p, width = common.basis.shape
    axes = _train_checked_axes(common, raw_train)
    if residual_map is None:
        residual_map = historical_residual_map(raw_train)
    return {SPREAD8: np.array(common.basis, dtype=float),
            HEAD8: _normalize(axes[:, 1:width + 1], covariance),
            BOTTOM8: _normalize(axes[:, p - width:], covariance),
            RANDOM_WHITE: random_white_basis(common, raw_train, namespace, panel, residual_map),
            FULL_INPUT: np.linalg.cholesky(covariance),
            PC1: _normalize(axes[:, :1], covariance)}


def projection_sensitivity(common, basis, raw_delta):
    """Return the standardized innovation drift of a raw level shift and its share captured by a basis."""
    b = np.asarray(basis, dtype=float)
    covariance = np.asarray(common.covariance, dtype=float)
    delta = np.asarray(raw_delta, dtype=float) / common.scale
    if b.ndim != 2 or b.shape[0] != len(covariance) or delta.shape != (len(covariance),) or not np.isfinite(delta).all():
        raise ValueError('incompatible basis or raw delta')
    weighted = np.linalg.solve(covariance, b)
    information = b.T @ weighted
    result = {}
    for phase, shift in (('onset', delta), ('steady', delta - delta @ common.coefficient)):
        drift = weighted.T @ shift
        captured = float(drift @ np.linalg.solve(information, drift))
        total = float(shift @ np.linalg.solve(covariance, shift))
        result.update({f'{phase}_innovation': shift, f'{phase}_drift': drift, f'{phase}_captured': captured,
                       f'{phase}_total': total, f'{phase}_fraction': captured / total if total > 0 else math.nan})
    return result


def _tensor(values, device):
    if device is None and isinstance(values, torch.Tensor):
        device = values.device
    return torch.as_tensor(values, dtype=torch.float64, device=device)


def _scan(score, information, memory_bytes):
    batch, horizon, width = score.shape
    variance = prior_variance(horizon, width)
    if information.ndim == 2:
        identity = torch.eye(width, device=score.device, dtype=score.dtype)
        if torch.allclose(information, identity, atol=1e-10, rtol=1e-10):
            full = FullScan(horizon, width, score.device)
            rows = max(1, memory_bytes // (4 * score.element_size() * horizon**2))
            return np.concatenate([full(part) for part in score.split(rows)])
        return scan(score, information, variance).cpu().numpy()
    per_end = 4 * 8 * horizon * width * width
    ends = int(min(8, max(1, memory_bytes // (per_end * batch))))
    rows = int(max(1, min(batch, memory_bytes // (per_end * ends))))
    parts = [scan(score[i:i + rows], information[i:i + rows], variance, end_chunk=ends)
             for i in range(0, batch, rows)]
    return torch.cat(parts).cpu().numpy()


def _dynamic(e, c, mats, memory_bytes):
    n, horizon, p = e.shape
    if not torch.isfinite(c).all() or not torch.allclose(c, c.mT, atol=1e-12, rtol=1e-10):
        raise ValueError('forecast covariance must be finite and symmetric')
    for b in mats:
        if not torch.isfinite(b).all() or torch.linalg.matrix_rank(b) != b.shape[1]:
            raise ValueError('drift basis must be finite with full column rank')
    stacked = torch.cat(mats, dim=1)
    widths = [b.shape[1] for b in mats]
    offsets = [0, *accumulate(widths)]
    rows = int(max(1, memory_bytes // (8 * horizon * p * (2 * stacked.shape[1] + 2 * p))))
    parts = [[] for _ in mats]
    for start in range(0, n, rows):
        chol, status = torch.linalg.cholesky_ex(c[start:start + rows])
        if torch.any(status):
            raise ValueError('working covariance must be positive definite')
        white = torch.linalg.solve_triangular(chol, e[start:start + rows].unsqueeze(-1), upper=False)
        projected = torch.linalg.solve_triangular(chol, stacked, upper=False)
        moments = (projected.mT @ white).squeeze(-1)
        for k, width in enumerate(widths):
            block = projected[..., offsets[k]:offsets[k] + width]
            parts[k].append(_scan(moments[..., offsets[k]:offsets[k] + width], block.mT @ block, memory_bytes))
    return [np.concatenate(part) for part in parts]


@torch.no_grad()
def basis_scores(innovation, covariance, bases, *, device=None, memory_bytes=MEMORY_BYTES):
    """Return registered conditional scan scores per basis as path by one-based-day arrays."""
    e = _tensor(innovation, device)
    c = torch.as_tensor(covariance, dtype=torch.float64, device=e.device)
    if e.ndim != 3 or min(e.shape) < 1 or not bases or memory_bytes < 1:
        raise ValueError('innovation must be paths by days by coordinates with at least one basis')
    n, horizon, p = e.shape
    names = list(bases)
    mats = [torch.as_tensor(bases[name], dtype=torch.float64, device=e.device) for name in names]
    if any(b.ndim != 2 or b.shape[0] != p or b.shape[1] < 1 for b in mats):
        raise ValueError('each basis must be p by d')
    if c.shape == (p, p):
        return {name: _scan(*conditional_moments(e, c, b), memory_bytes) for name, b in zip(names, mats)}
    if c.shape != (n, horizon, p, p):
        raise ValueError('covariance must be static p by p or one forecast per path and day')
    return dict(zip(names, _dynamic(e, c, mats, memory_bytes)))


def bank_scores(scores, members=BANK_MEMBERS):
    """Return the per-path per-day maximum over bank member scores without rescanning."""
    values = [np.asarray(scores[name], dtype=float) for name in members]
    if len(values) < 2 or any(v.shape != values[0].shape or v.ndim != 2 for v in values):
        raise ValueError('bank members require equally shaped path by day scores')
    return np.maximum.reduce(values)


def with_bank(scores, members=BANK_MEMBERS, name=BANK3):
    """Return the member scores with the joint bank score added under its own arm name."""
    return {**scores, name: bank_scores(scores, members)}


def score_arms(innovation, covariances, bases, *, device=None, members=BANK_MEMBERS, memory_bytes=MEMORY_BYTES):
    """Score each basis under each forecast and add the joint banks whose members are present."""
    e = _tensor(innovation, device)
    result = {}
    for arm, covariance in covariances.items():
        scores = basis_scores(e, covariance, bases, memory_bytes=memory_bytes)
        result[arm] = with_bank(scores, members) if set(members) <= set(scores) else scores
        if set(RANDOM_BANK_MEMBERS) <= set(scores):
            result[arm] = with_bank(result[arm], RANDOM_BANK_MEMBERS, RANDOM_BANK4)
    return result


def path_maxima(scores):
    """Return the per-path maximum of each path by day score matrix."""
    return {name: np.asarray(values).max(axis=-1) for name, values in scores.items()}


def calibrate(maxima, alpha=.05):
    """Return strict CAL rank boundaries with one joint boundary per bank."""
    return {name: rank_boundary(values, alpha) for name, values in maxima.items()}


def random_residual_deltas(eigenvectors, eigenvalues, intensity, bases, key):
    """Return one raw RANDOM_RESIDUAL delta per ALT base with REF Mahalanobis norm sqrt(2J) and no PC1 part."""
    u = np.asarray(eigenvectors, dtype=float)
    lam = np.asarray(eigenvalues, dtype=float)
    ids = np.asarray(bases)
    seed = tuple(int(k) for k in key)
    p = len(lam)
    if (lam.ndim != 1 or p < 2 or u.shape != (p, p) or not np.isfinite(u).all() or not np.isfinite(lam).all()
            or np.any(lam <= 0) or np.any(np.diff(lam) > 0) or not np.allclose(u.T @ u, np.eye(p), atol=1e-8)):
        raise ValueError('reference eigensystem must be orthonormal with positive descending eigenvalues')
    if (not math.isfinite(intensity) or intensity < 0 or ids.ndim != 1 or ids.dtype.kind not in 'iu'
            or np.any(ids < 0) or any(k < 0 for k in seed)):
        raise ValueError('invalid intensity, base identifiers or stream key')
    frame = u[:, 1:] * np.sqrt(lam[1:])
    result = np.empty((len(ids), p))
    for row, base in enumerate(ids):
        generator = np.random.default_rng(np.random.SeedSequence([*seed, RANDOM_RESIDUAL_STREAM, int(base)]))
        direction = generator.standard_normal(p - 1)
        result[row] = math.sqrt(2 * intensity) * (frame @ (direction / np.linalg.norm(direction)))
    return result
