import hashlib
import math
from itertools import combinations

import numpy as np
import torch

from experiments.jepa_fast import benchmark, train

from .sources import GENERATORS, NAMESPACE, P


D = 8
VARIANTS = ('ORIGINAL', 'MASK10', 'MASK10_FULLREG')
MODELS = ('L_ADD', 'RMLP_GATE')
SEEDS = (101, 102)


def _rng(generator, panel, role, seed=0):
    return np.random.default_rng(np.random.SeedSequence([NAMESPACE, 4, GENERATORS.index(generator), panel, role, seed]))


def check_masks(masks):
    """Require at least one hidden and one visible coordinate on every mask."""
    masks = np.asarray(masks)
    if masks.dtype != bool or masks.ndim != 2 or masks.shape[1] != P or len(masks) == 0:
        raise ValueError('mask bank must contain boolean p20 rows')
    cardinalities = masks.sum(axis=1)
    if np.any((cardinalities < 1) | (cardinalities >= P)):
        raise ValueError('mask cardinality must lie in (0,p)')
    return cardinalities


def _unique_mask(rng, cardinality, used):
    for _ in range(1024):
        coordinates = tuple(sorted(rng.choice(P, cardinality, replace=False)))
        if coordinates not in used:
            used.add(coordinates)
            return coordinates
    raise ValueError(f'bounded mask search exhausted at cardinality {cardinality}')


def _boolean_masks(coordinates):
    rows = np.zeros((len(coordinates), P), dtype=bool)
    for row, hidden in zip(rows, coordinates, strict=True):
        row[list(hidden)] = True
    return rows


def mask_banks(generator, panel):
    """Create the original, exactly-ten and shared held-out diagnostic banks."""
    if generator not in GENERATORS or panel not in (0, 1):
        raise ValueError('mask bank outside registered generator/panel scope')
    rng = _rng(generator, panel, 1)
    used = set()
    sizes = [8] * 8 + rng.integers(6, 11, 56).tolist() + [8] * 16
    original = [_unique_mask(rng, cardinality, used) for cardinality in sizes]
    resize = _rng(generator, panel, 2)
    fixed = []
    reserved = {h for h in original if len(h) == 10}
    for h in original:
        if len(h) == 10:
            fixed.append(h)
            continue
        visible = sorted(set(range(P)) - set(h))
        extensions = list(combinations(visible, 10 - len(h)))
        for i in resize.permutation(len(extensions)):
            candidate = tuple(sorted((*h, *extensions[i])))
            if candidate not in reserved:
                reserved.add(candidate)
                fixed.append(candidate)
                break
        else:
            raise ValueError('no unused ten-coordinate extension remains')
    eval_rng = _rng(generator, panel, 3)
    seen = used | reserved
    heldout = [_unique_mask(eval_rng, k, seen) for k in range(6, 11) for _ in range(8)]
    return tuple(map(_boolean_masks, (original, fixed, heldout)))


def spectrum(values):
    """Measure centered spectra, participation ratio, RankMe, and raw RMS."""
    z = values.detach().double()
    if z.ndim != 2 or len(z) < 2 or not torch.isfinite(z).all():
        raise ValueError('spectra require finite latent data with at least two rows')
    sv = torch.linalg.svdvals(z - z.mean(dim=0)) / math.sqrt(len(z) - 1)
    positive = sv[sv > 0]
    probability = positive / positive.sum() if len(positive) else positive
    eigenvalues = sv.square()
    total = eigenvalues.sum()
    return dict(singular_values=sv.tolist(), rank=int((sv > 1e-6 * sv[0]).sum()),
                participation_ratio=float(total.square() / eigenvalues.square().sum()) if total else 0.,
                rankme=float(torch.exp(-(probability * probability.log()).sum())) if len(positive) else 0.,
                raw_rms=float(z.square().mean().sqrt()))


def objective(model, x, mask_groups, loading, anchors, *, full_only):
    """Use the pinned prediction loss and retain the original one-third full-view coefficient."""
    if not full_only:
        total, prediction, regularizer, _ = train.one_update(model, x, mask_groups, loading, anchors, None, False, False)
        return total, prediction, regularizer
    mask = mask_groups.repeat_interleave(len(x) // len(mask_groups), dim=0)
    masked = train.neutralize(x, loading, mask)
    estimate = model.predict(model.context(masked, mask), mask)
    target = model.targets(masked, mask)
    prediction = ((estimate - target) / anchors['target']).square().mean()
    full = model.encode_full(train.neutralize(x, loading)) / anchors['full']
    regularizer = train.vicreg(full) / 3
    return prediction + regularizer, prediction, regularizer


def fit(spec, x, loading, masks, variant):
    """Fit one dense cell on the preselected TRAIN data and common update schedule."""
    if (variant not in VARIANTS or spec.recipe not in MODELS or spec.seed not in SEEDS
            or spec.p != P or spec.d != D or spec.batch != 128 or not 1 <= spec.steps <= 800 or len(x) != spec.n_train):
        raise ValueError('dense fit outside the registered P2 grid')
    check_masks(masks)
    model = train.make_model(spec)
    bank = torch.as_tensor(masks)
    anchors = train.fit_anchors(model, x, loading, bank, False)
    params = [p for p in model.parameters() if p.requires_grad]
    optimizer = torch.optim.AdamW(params, lr=3e-4, weight_decay=.01)
    rng = _rng(spec.generator, spec.panel, 4, spec.seed)
    logs = []
    for step in range(spec.steps):
        examples = rng.choice(len(x), spec.batch, replace=False)
        masks_now = bank[rng.choice(64, 4, replace=False)]
        optimizer.zero_grad(set_to_none=True)
        loss, prediction, regularizer = objective(model, x[examples], masks_now, loading, anchors,
                                                  full_only=variant == 'MASK10_FULLREG')
        if not torch.isfinite(loss):
            raise FloatingPointError(f'nonfinite P2 loss at update {step + 1}')
        loss.backward()
        optimizer.step()
        beta = .9995 - (.9995 - .996) * .5 * (1 + math.cos(math.pi * step / 799))
        model.ema_update(beta)
        if (step + 1) % 100 == 0 or step + 1 == spec.steps:
            gradient = torch.stack([parameter.grad.norm() for parameter in params]).norm()
            if not torch.isfinite(gradient):
                raise FloatingPointError(f'nonfinite P2 gradient at update {step + 1}')
            logs.append(dict(update=step + 1, prediction=float(prediction.detach()), regularizer=float(regularizer.detach()),
                             gradient_norm=float(gradient), cardinality=masks_now.sum(dim=1).tolist()))
    return model, anchors, logs


def common_target(raw_train):
    """Freeze raw scaling, market loading and the common TRAIN target projection."""
    scale, market = benchmark.preprocessor(raw_train)
    x = torch.as_tensor(raw_train / scale, dtype=torch.float32)
    loading = torch.as_tensor(market, dtype=torch.float32)
    values, axes = torch.linalg.eigh(torch.cov(train.neutralize(x, loading).double().T))
    scales = values[-D:].flip(0).sqrt()
    if not torch.isfinite(scales).all() or torch.any(scales <= 0):
        raise ValueError('common target is rank deficient on TRAIN')
    projection = axes[:, -D:].flip(1) / scales
    signature = hashlib.sha256(projection.numpy().tobytes() + scale.tobytes() + market.tobytes()).hexdigest()
    return x, scale, loading, projection, signature


def _reader(fit_context, fit_target, context, *, ridge):
    mean, center = fit_context.mean(dim=0), fit_target.mean(dim=0)
    design = fit_context - mean
    covariance = design.T @ design
    cross = design.T @ (fit_target - center)
    if ridge:
        penalty = 1e-6 * covariance.diagonal().mean().clamp_min(1e-12)
        weight = torch.linalg.solve(covariance + penalty * torch.eye(covariance.shape[0], dtype=design.dtype), cross)
    else:
        weight = torch.linalg.pinv(covariance, hermitian=True) @ cross
    return center + (context - mean) @ weight


@torch.no_grad()
def diagnose(model, anchors, x, dev, loading, projection, held, trajectory_days):
    """Score held-out masked contexts against the same target, probes and controls."""
    counts = check_masks(held)
    if len(dev) < 2 * trajectory_days or len(dev) % trajectory_days:
        raise ValueError('shuffling requires at least two independent complete DEV trajectories')
    full = train.neutralize(dev, loading)
    full_report = dict(context=spectrum(model.encode_full(full)), common_target=spectrum(full.double() @ projection))
    rows = []
    for index, (h, cardinality) in enumerate(zip(torch.as_tensor(held), counts, strict=True)):
        fit, evaluate = train.neutralize(x, loading, h), train.neutralize(dev, loading, h)
        y_train = fit.masked_fill(~h, 0).double() @ projection
        y_dev = evaluate.masked_fill(~h, 0).double() @ projection
        fit_context = model.context(fit, h).double()
        context = model.context(evaluate, h).double()
        zero = model.context(torch.zeros_like(evaluate), h).double()
        predictions = {
            'model': _reader(fit_context, y_train, context, ridge=True),
            'centroid': y_train.mean(dim=0),
            'mask_only': _reader(fit_context, y_train, zero, ridge=True),
            'shuffled': _reader(fit_context, y_train, context.roll(trajectory_days, dims=0), ridge=True),
            'analytic': _reader(fit[:, ~h].double(), y_train, evaluate[:, ~h].double(), ridge=False),
        }
        errors = {label: (prediction - y_dev).square().mean(dim=0) for label, prediction in predictions.items()}
        teacher = model.targets(evaluate, h)
        own = ((model.predict(context.float(), h) - teacher) / anchors['target']).square().mean()
        rows.append(dict(mask=index, cardinality=int(cardinality), own_teacher_mse=float(own),
                         context=spectrum(context), target=spectrum(y_dev), teacher=spectrum(teacher),
                         coordinate_mse=errors['model'].tolist(),
                         **{f'mse_{label}': float(error.mean()) for label, error in errors.items()}))
    return full_report, rows


@torch.no_grad()
def local_sensitivity(model, x, loading, directions):
    """Evaluate the squared local mean derivative in the deployed latent covariance metric."""
    def encode(raw):
        return model.encode_full(train.neutralize(raw, loading))

    latent = encode(x).double()
    precision = torch.linalg.pinv(torch.cov(latent.T), hermitian=True)
    result = {}
    for name, drift in directions.items():
        tangent = torch.as_tensor(drift, dtype=x.dtype).expand_as(x)
        _, derivative = torch.func.jvp(encode, (x,), (tangent,))
        mean = derivative.double().mean(dim=0)
        result[name] = float(mean @ precision @ mean)
    return result
