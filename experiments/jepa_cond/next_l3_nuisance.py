"""Compare location alarms under clean and covariance-nuisance calibration."""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from jepadrift.monitors.cusum import cusum_trajectory_vec
from jepadrift.pipelines import save_fair_csv

from . import night_run as night
from .audit_metrics import event_outcomes, first_hits, paired_contrast, rank_boundary, risk_eligible
from .next_emissions import full_emission_covariances, full_emission_forecast
from .next_hmm import fit_hmm
from .next_joint import CORRELATION, LOCATION, SCALE, correlation_cusum
from .next_variance import variance_cusum
from .night_geometry import basis_scores
from .night_info import train_frame, whiten
from .night_source import NightSource, signed_alternatives
from .temporal import CONTEXT


NAMESPACE, PANEL, BATCH = 2026121967, 2, 16
FOLLOWUP_NAMESPACE = 2026121976
ALPHA, INTENSITY, CUSUM_COST = .05, .125, .12
ROTATE, CLEAN = 'COV_ROTATE', 'CLEAN'
NUISANCES = (night.VAR_UP, night.VAR_DOWN, night.CORR_REFLECT, ROTATE)
STATIC, HMM, CLIPPED, SIGN = 'STATIC_GAUSSIAN', 'HMM_GAUSSIAN', 'HMM_CLIPPED', 'STATIC_SIGN'
LOCAL = (STATIC, HMM, CLIPPED, SIGN)
ANY = ('HMM_RAW_HYBRID', 'SIGN_RAW_HYBRID')


def nuisance(paths, scenario, axes):
    """Apply one centered post-onset covariance change in raw coordinates."""
    out = paths.copy()
    post = out[:, night.ONSET - 1:]
    if scenario in night.VAR_TARGETS:
        post *= np.sqrt(night.VAR_TARGETS[scenario])
    elif scenario == night.CORR_REFLECT:
        post[..., ::2] *= -1
    elif scenario == ROTATE:
        a, b = np.split(post @ axes, 2, axis=-1)
        angle = .6 * np.minimum(1., (np.arange(post.shape[1]) + 1) / 16)[:, None]
        c, s = np.cos(angle), np.sin(angle)
        post[:] = np.concatenate((c * a - s * b, s * a + c * b), axis=-1) @ axes.T
    elif scenario != CLEAN:
        raise ValueError(f'unknown nuisance {scenario!r}')
    return out


def bounded_score(projected, *, signs):
    """Scan both directions of a bounded scalar score on each fixed projection."""
    z = np.ascontiguousarray(np.asarray(projected, dtype=np.float64).swapaxes(-1, -2))
    y = np.sign(z) if signs else np.clip(z, -2., 2.)
    return cusum_trajectory_vec(np.stack((y, -y)), CUSUM_COST).max(axis=(0, 2))


@torch.no_grad()
def scores(innovation, static, hmm, basis, device):
    """Return causal location arms and common STATIC scale/correlation anchors."""
    x = innovation[:, CONTEXT:]
    covariance = hmm(innovation)[:, CONTEXT:]
    static_score = basis_scores(x, static, {LOCATION: basis}, device=device)[LOCATION]
    hmm_score = basis_scores(x, covariance, {LOCATION: basis}, device=device)[LOCATION]
    e = torch.as_tensor(x, dtype=torch.float64, device=device)
    c0 = torch.as_tensor(static, dtype=e.dtype, device=device)
    c = torch.as_tensor(covariance, dtype=e.dtype, device=device)
    b = torch.as_tensor(basis, dtype=e.dtype, device=device)
    w = torch.linalg.solve(c, b)
    variance = (w * b).sum(dim=-2)
    z = ((e.unsqueeze(-2) @ w).squeeze(-2) / variance.sqrt()).cpu().numpy()
    fixed = (e @ torch.linalg.solve(c0, b)).cpu().numpy()
    white = whiten(e, c0, torch.eye(c0.shape[0], dtype=e.dtype, device=device))
    return {STATIC: static_score, HMM: hmm_score, CLIPPED: bounded_score(z, signs=False),
            SIGN: bounded_score(fixed, signs=True),
            SCALE: variance_cusum(white.square().sum(-1).cpu().numpy(), len(c0)),
            CORRELATION: correlation_cusum(e, c0)}


def _batches(paths, panel, hmm, scale=None):
    rows = []
    for start in range(0, len(paths), BATCH):
        x = panel.data.common.residual(paths[start:start + BATCH])
        chunk = scores(x, panel.static.cpu().numpy(), hmm, panel.bases[night.SPREAD8], panel.data.device)
        if scale is not None:
            for name, location in zip(ANY, (HMM, SIGN), strict=True):
                chunk[name] = np.maximum.reduce([chunk[key] / scale[key] for key in (location, SCALE, CORRELATION)])
        rows.append(chunk)
    return {key: np.concatenate([r[key] for r in rows]) for key in rows[0]}


def _thresholds(cal):
    thresholds, records = {}, []
    for arm in (*LOCAL, *ANY, SCALE, CORRELATION):
        available = (CLEAN, *NUISANCES) if arm in LOCAL else (CLEAN,)
        bounds = {s: rank_boundary(cal[s][arm].max(axis=1), ALPHA)[0] for s in available}
        thresholds[arm, CLEAN] = bounds[CLEAN]
        if arm in LOCAL:
            thresholds[arm, 'COMPOSITE'] = max(bounds.values())
        records.extend(dict(arm=arm, stratum=s, paths=len(cal[s][arm]), threshold=b,
                            composite_binding=arm in LOCAL and b == thresholds[arm, 'COMPOSITE'])
                       for s, b in bounds.items())
    return thresholds, records


def _events(statistic, threshold, signs):
    day = first_hits(statistic, threshold)
    day = np.where(day > 0, day + CONTEXT, -1)
    return event_outcomes(day.reshape(-1, signs))


def run(output, device, null_paths=256, nuisance_paths=128, alt_bases=64, *, eval_namespace=NAMESPACE):
    """Evaluate target-specific and hybrid alarms with independent clean and nuisance strata."""
    if min(null_paths, nuisance_paths) < 19 or alt_bases < 2:
        raise ValueError('at least 19 paths per CAL stratum and two ALT bases are required')
    night._configure(device)
    source = NightSource(night.F3, PANEL, NAMESPACE)
    evaluation = NightSource(night.F3, PANEL, eval_namespace)
    train, dev = source.draw('TRAIN', 64, 512), source.draw('VALID', 128, night.T)
    panel = night.Panel(source, train, dev, device, historical=False)
    common = panel.data.common
    static = common.covariance
    raw_axes = train_frame(np.cov(train.reshape(-1, train.shape[-1]), rowvar=False))
    training = common.residual(train)
    fitted = fit_hmm(training, static)
    hmm = full_emission_forecast(fitted, full_emission_covariances(training, fitted))
    dev_scores = _batches(dev, panel, hmm)
    scale = {arm: float(np.quantile(value.max(axis=1), .95)) for arm, value in dev_scores.items()}
    if any(not np.isfinite(value) or value <= 0 for value in scale.values()):
        raise ValueError(f'invalid normal VALID scales: {scale}')

    def samples(role):
        return {case: nuisance(evaluation.draw(role, null_paths if case == CLEAN else nuisance_paths,
                                              night.T, cell=i), case, raw_axes)
                for i, case in enumerate((CLEAN, *NUISANCES))}

    def compute(raw):
        return _batches(raw, panel, hmm, scale)

    cal = {case: compute(raw) for case, raw in samples('CAL').items()}
    thresholds, cal_rows = _thresholds(cal)
    hold = {case: compute(raw) for case, raw in samples('HOLD').items()}
    alt = evaluation.draw('ALT', alt_bases, night.T, cell=0)
    alt_paths = {label: signed_alternatives(nuisance(alt, condition, raw_axes), night.ONSET,
                                          source.delta(INTENSITY, support))
                 for label, support, condition in (('HEAD', 'HEAD', CLEAN), ('TAIL', 'TAIL', CLEAN),
                                                   ('TAIL_ROTATE', 'TAIL', ROTATE))}
    variants = {case: compute(paths.reshape(-1, *paths.shape[2:])) for case, paths in alt_paths.items()}
    identity = dict(namespace=eval_namespace, fit_namespace=NAMESPACE, generator=night.F3, panel=PANEL, epoch=night.T,
                    start_day=CONTEXT + 1, onset=night.ONSET, horizon=night.H, alpha=ALPHA)
    location_rows, any_rows, paired_rows, losses, clean_risk = [], [], [], {}, {}
    for (arm, mode), threshold in thresholds.items():
        declared = LOCATION if arm in LOCAL else 'ANY_CHANGE' if arm in ANY else arm
        rows = location_rows if arm in LOCAL else any_rows
        by_case = {case: _events(values[arm], threshold, 1) for case, values in hold.items()}
        risk = float(by_case[CLEAN]['alarm'].mean())
        clean_risk[arm, mode] = risk
        worst = max(float(by_case[case]['alarm'].mean()) for case in NUISANCES) if arm in LOCAL else np.nan
        base = dict(identity, arm=arm, calibration=mode, declared_target=declared, threshold=threshold,
                    clean_hold_risk=risk, worst_nuisance_hold_risk=worst)
        for case, event in by_case.items():
            rows.append(dict(base, role='HOLD', case=case, observed_target=CLEAN if case == CLEAN else 'COVARIANCE',
                             bases=len(event['alarm']), signs=1, **_summarize(event, delay=False)))
        for case, values in variants.items():
            event = _events(values[arm], threshold, 2)
            targets = LOCATION if case != 'TAIL_ROTATE' else 'LOCATION_AND_COVARIANCE'
            rows.append(dict(base, role='ALT', case=case, observed_target=targets, bases=alt_bases, signs=2,
                             **_summarize(event, delay=arm in (*LOCAL, *ANY))))
            if arm in LOCAL:
                losses[arm, mode, case] = event['loss'].mean(axis=1)
    for (arm, mode, case), loss in losses.items():
        if arm != HMM:
            ref = HMM, mode, case
        elif mode == 'COMPOSITE':
            ref = HMM, CLEAN, case
        else:
            continue
        fpr, ref_fpr = clean_risk[arm, mode], clean_risk[ref[:2]]
        paired_rows.append(dict(identity, arm=arm, calibration=mode, case=case, reference_arm=ref[0],
                                reference_calibration=ref[1], clean_hold_risk=fpr, reference_hold_risk=ref_fpr,
                                risk_comparable=risk_eligible(fpr, ref_fpr), **paired_contrast(loss, losses[ref])))
    output.mkdir(parents=True, exist_ok=True)
    for name, rows in (('location', location_rows), ('joint', any_rows), ('paired', paired_rows),
                       ('calibration', [dict(identity, **row) for row in cal_rows])):
        save_fair_csv(pd.DataFrame(rows), output / f'l3_{name}.csv')


def _summarize(event, *, delay):
    return dict(alarm=float(event['alarm'].mean()), window_alert=float(event['hit'].mean()),
                prealarm=float(event['prealarm'].mean()), late=float(event['late'].mean()),
                capped_loss=float(event['loss'].mean()) if delay else np.nan)


def main(argv=None):
    """Run the fresh F3 nuisance pilot."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cuda')
    parser.add_argument('--followup', action='store_true', help='larger independent nuisance and location cohorts')
    args = parser.parse_args(argv)
    if args.followup:
        run(args.output, args.device, 2048, 1024, 512, eval_namespace=FOLLOWUP_NAMESPACE)
    else:
        run(args.output, args.device)


if __name__ == '__main__':
    main()
