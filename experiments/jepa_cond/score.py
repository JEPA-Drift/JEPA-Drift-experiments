import math

import torch


def _symmetric_finite(matrix):
    return bool(torch.isfinite(matrix).all() and torch.allclose(matrix, matrix.mT, atol=1e-12, rtol=1e-10))


def conditional_moments(residual, covariance, basis):
    """Return B-transformed predictable score and information through Cholesky solves."""
    e = torch.as_tensor(residual, dtype=torch.float64)
    c = torch.as_tensor(covariance, device=e.device, dtype=e.dtype)
    b = torch.as_tensor(basis, device=e.device, dtype=e.dtype)
    if (e.ndim < 1 or e.shape[-1] == 0 or c.shape[-2:] != (e.shape[-1],) * 2
            or b.ndim != 2 or b.shape[0] != e.shape[-1] or b.shape[1] == 0):
        raise ValueError('incompatible score dimensions')
    if not torch.isfinite(e).all() or not torch.isfinite(b).all() or not _symmetric_finite(c):
        raise ValueError('nonfinite score input or nonsymmetric covariance')
    if torch.linalg.matrix_rank(b) != b.shape[1]:
        raise ValueError('drift basis must have full column rank')
    chol, status = torch.linalg.cholesky_ex(c)
    if torch.any(status):
        raise ValueError('working covariance must be positive definite')
    projected_basis = torch.linalg.solve_triangular(chol, b, upper=False)
    projected_residual = torch.linalg.solve_triangular(chol, e.unsqueeze(-1), upper=False)
    return (projected_basis.mT @ projected_residual).squeeze(-1), projected_basis.mT @ projected_basis


def prior_variance(horizon, dimension, alpha=.05):
    """Return the registered prior variance in the TRAIN-normalized basis."""
    if horizon < 1 or dimension < 1 or not 0 < alpha < 1:
        raise ValueError('invalid prior parameters')
    return 2 * math.log(horizon / alpha) / (horizon * dimension)


def _dynamic_segments(sums, matrices, variance, identity):
    chol, info = torch.linalg.cholesky_ex(matrices + identity / variance)
    white = torch.linalg.solve_triangular(chol, sums.unsqueeze(-1), upper=False).squeeze(-1)
    cost = chol.diagonal(dim1=-1, dim2=-2).log().sum(dim=-1) + identity.shape[0] * math.log(variance) / 2
    return .5 * white.square().sum(dim=-1) - cost, (info != 0).any()


def scan(score, information, variance, *, known_onset=None, end_chunk=8):
    """Scan predictable working scores over segment origins with a fixed Gaussian mixture prior."""
    s = torch.as_tensor(score, dtype=torch.float64)
    a = torch.as_tensor(information, device=s.device, dtype=s.dtype)
    scales = tuple(variance) if isinstance(variance, (tuple, list)) else (variance,)
    if (s.ndim != 3 or min(s.shape) < 1 or not torch.isfinite(s).all() or end_chunk < 1 or not scales
            or any(not math.isfinite(v) or v <= 0 for v in scales)):
        raise ValueError('invalid score, prior or chunk size')
    batch, horizon, dimension = s.shape
    if known_onset is not None and not 1 <= known_onset <= horizon:
        raise ValueError('known onset must be a monitored day')
    constant = a.shape == (dimension, dimension)
    if ((not constant and a.shape != (*s.shape, dimension)) or not _symmetric_finite(a)
            or torch.any(torch.linalg.cholesky_ex(a)[1])):
        raise ValueError('information must be finite symmetric positive definite with matching dimensions')
    if constant:
        eigenvalues, vectors = torch.linalg.eigh(a)
        s = s @ vectors
    else:
        matrix_prefix = torch.cat((a.new_zeros((batch, 1, dimension, dimension)), a.cumsum(dim=1)), dim=1)
        identity = torch.eye(dimension, device=s.device, dtype=s.dtype)
    prefix = torch.cat((s.new_zeros((batch, 1, dimension)), s.cumsum(dim=1)), dim=1)
    first = (known_onset or 1) - 1
    blocks = [s.new_full((batch, first), -math.inf)]
    failed = torch.zeros((), dtype=torch.bool, device=s.device)
    for offset in range(first, horizon, end_chunk):
        stop = min(offset + end_chunk, horizon)
        ends = torch.arange(offset + 1, stop + 1, device=s.device)
        starts = torch.arange(stop, device=s.device) if known_onset is None else ends.new_tensor([first])
        lengths = ends[:, None] - starts[None, :]
        valid = lengths > 0
        sums = prefix[:, ends, None] - prefix[:, None, starts]
        values = []
        if constant:
            spectrum = lengths.clamp_min(0)[..., None] * eigenvalues
            squared = sums.square()
            for v in scales:
                terms = squared * (v / (1 + v * spectrum)) - torch.log1p(v * spectrum)
                values.append(.5 * terms.sum(dim=-1))
        else:
            matrices = matrix_prefix[:, ends, None] - matrix_prefix[:, None, starts]
            matrices = matrices.masked_fill(~valid[..., None, None], 0)
            for v in scales:
                value, invalid = _dynamic_segments(sums, matrices, v, identity)
                failed |= invalid
                values.append(value)
        joint = values[0] if len(values) == 1 else torch.stack(values).logsumexp(dim=0) - math.log(len(values))
        blocks.append(joint.masked_fill(~valid, -math.inf).max(dim=-1).values)
    result = torch.cat(blocks, dim=1)
    if failed or not torch.isfinite(result[:, first:]).all():
        raise FloatingPointError('nonfinite segment score or invalid accumulated information')
    return result
