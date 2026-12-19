from dataclasses import replace

import numpy as np
import torch

from experiments.pca_info_online import cost_vectors, masked_scan, online_masks

from .night_geometry import MEMORY_BYTES, _scan, with_bank
from .score import _symmetric_finite, prior_variance


INFO, FULL, PC1, BANK = 'PCA_INFO16', 'PCA_FULL', 'PCA_PC1', 'PCA_BANK3'
BASES = (INFO, FULL, PC1, BANK)
SCALED = 'PCA_BANK3_Q95'
SCALE_FIELDS = ('q95_info', 'q95_full', 'q95_pc1')
WINDOW, GAMMA = 16, 375 / .05


def train_frame(static):
    """Identify ordered TRAIN innovation axes including a separated leading component."""
    c = np.asarray(static, dtype=np.float64)
    if (c.ndim != 2 or c.shape[0] != c.shape[1] or len(c) < 2 or not np.isfinite(c).all()
            or not np.allclose(c, c.T, atol=1e-12, rtol=1e-10)):
        raise ValueError('TRAIN covariance must be finite symmetric with at least two axes')
    eigenvalues, vectors = np.linalg.eigh(c)
    if eigenvalues[0] <= 0 or eigenvalues[-1] <= eigenvalues[-2] * (1 + 1e-8):
        raise ValueError('TRAIN covariance must be positive definite with a separated PC1')
    return np.ascontiguousarray(vectors[:, ::-1])


def whiten(innovation, covariance, frame):
    """Whiten current innovations in PCA order while retaining a distinct PC1 score."""
    e = torch.as_tensor(innovation, dtype=frame.dtype, device=frame.device)
    c = torch.as_tensor(covariance, dtype=e.dtype, device=e.device)
    p = frame.shape[0]
    if e.ndim != 3 or e.shape[-1] != p or c.shape not in ((p, p), (*e.shape, p)) or not torch.isfinite(e).all():
        raise ValueError('need finite (paths, days, p) innovations and a matching covariance forecast')
    if not _symmetric_finite(c):
        raise ValueError('forecast covariance must be finite and symmetric')
    projected = frame.mT @ c @ frame
    chol, status = torch.linalg.cholesky_ex((projected + projected.mT) / 2)
    if torch.any(status):
        raise ValueError('projected covariance must be positive definite')
    return torch.linalg.solve_triangular(chol, (e @ frame).unsqueeze(-1), upper=False).squeeze(-1)


@torch.no_grad()
def info_scores(innovation, covariance, frame, cost):
    """Score INFO and its FULL and PC1 guards using the common past-only policy."""
    y = whiten(innovation, covariance, frame)
    _, horizon, p = y.shape
    values = y.cpu().numpy()
    mask = online_masks(values, WINDOW, cost, 'INFO')
    info, _ = masked_scan(values, mask, prior_variance(horizon, p))
    full = _scan(y, torch.eye(p, dtype=y.dtype, device=y.device), MEMORY_BYTES)
    pc1 = _scan(y[..., :1], torch.ones((1, 1), dtype=y.dtype, device=y.device), MEMORY_BYTES)
    return with_bank({INFO: info, FULL: full, PC1: pc1}, BASES[:-1], BANK), mask


def pca_info_arm(panel, base):
    """Attach the same predictable selector and bank to a fitted covariance forecast."""
    if base.forecast is None or base.alias is not None:
        raise ValueError('PCA-INFO needs a computed covariance forecast')
    frame = torch.as_tensor(train_frame(panel.data.common.covariance), dtype=torch.float64, device=panel.data.device)
    cost = cost_vectors(GAMMA, len(frame))['MIX']

    def scan(batch, covariance):
        return info_scores(batch.innovation, covariance, frame, cost)[0]

    info = dict(base.info, selector='PCA_INFO_V1', pca_frame='TRAIN_INNOVATION_EIGH_DESC',
                whitening='CHOLESKY_PCA_ORDER', info_window=WINDOW, info_cost_gamma=GAMMA,
                info_prior='FULL_WIDTH', pc1_prior='WIDTH_ONE', bank='MAX(INFO,FULL,PC1)')
    return replace(base, bases=BASES, scan=scan, info=info)


def scale_bank(arm, scales):
    """Keep all original scores and add the joint maximum in fixed null-quantile units."""
    scales = np.array(scales, dtype=np.float64, copy=True)
    if scales.shape != (3,) or not np.isfinite(scales).all() or np.any(scales <= 0):
        raise ValueError('the INFO, FULL and PC1 maxima need three finite positive scale factors')

    def scan(batch, covariance):
        scores = arm.scan(batch, covariance)
        scaled = np.maximum.reduce([scores[basis] / scale for basis, scale in zip(BASES[:-1], scales, strict=True)])
        return {**scores, SCALED: scaled}

    info = dict(arm.info, **dict(zip(SCALE_FIELDS, map(float, scales), strict=True)))
    return replace(arm, bases=(*arm.bases, SCALED), scan=scan, info=info)
