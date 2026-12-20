"""Compare flattened and supported path-maximum scales for the public two-component bank."""
import argparse
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments.jepa_cond.audit_metrics import first_hits, paired_contrast, rank_boundary
from experiments.jepa_cond.robust_evidence import student_shift_log_factors
from experiments.jepa_cond.robust_signed import epoch_log_wealth, signed_log_factors
from experiments.jepa_cond.temporal import CONTEXT
from experiments.pca_ia_financial_risk import SOURCES, financial_scorer, portable_draw
from experiments.pca_ia_matched_transfer import LENGTH, ONSET, _checked_adapter
from experiments.pca_ia_risk_transport import fit_geometry
from experiments.pca_ia_robust_next import JointNormalizer
from experiments.robust_finance import ALPHAS, HORIZON, _interventions, _outcomes, _summarize
from jepadrift.pipelines import save_fair_csv
from jepadrift.sim import garch_panel


NAMESPACE, QUANTILE = 2026122052, .95
COMPONENTS = ('HUBER_FULL', 'STATIC_TAIL_MOMENTS')
FLAT_BANK, PATH_BANK = 'FLAT_Q95_JOINT_ORIGINAL', 'PATHMAX_Q95_JOINT'
BANKS = (FLAT_BANK, PATH_BANK)
ARMS = (*COMPONENTS, *BANKS)
SCALE_METHOD = {FLAT_BANK: 'ORIGINAL_FLATTENED_PATH_TIME_Q95', PATH_BANK: 'SUPPORTED_PATH_MAXIMUM_Q95'}
LOCATION = ('HUBER_FULL', 'BET_SIGN', 'BET_STUDENT_T7')
ENDPOINT = dict.fromkeys((*COMPONENTS, *BANKS), 'ANY_CHANGE') | dict.fromkeys(LOCATION, 'LOCATION')
CHANGE = {'CLEAN': 'NULL', 'NUISANCE_VOL': 'SCALE', 'MEAN': 'LOCATION', 'TARGET_VOL': 'SCALE',
          'TARGET_CORRELATION': 'CORRELATION'}
TARGETS = {'LOCATION': ('LOCATION',), 'ANY_CHANGE': ('LOCATION', 'SCALE', 'CORRELATION')}
REFERENCES = ((PATH_BANK, FLAT_BANK), (PATH_BANK, 'HUBER_FULL'), (PATH_BANK, 'STATIC_TAIL_MOMENTS'),
              (FLAT_BANK, 'HUBER_FULL'), (FLAT_BANK, 'STATIC_TAIL_MOMENTS'),
              ('BET_STUDENT_T7', 'HUBER_FULL'), ('BET_STUDENT_T7', 'BET_SIGN'))
FIT_ROWS, FIT_SCALE = 1260, np.array((.012, .008, .005, .003))
COUNTS = dict(norm_paths=128, cal_paths=400, hold_paths=1000, alt_bases=128, alphas=ALPHAS)
SMOKE = dict(norm_paths=8, cal_paths=19, hold_paths=8, alt_bases=2, alphas=(.05, .10))


def _context(context):
    if isinstance(context, (bool, np.bool_)) or not isinstance(context, (int, np.integer)) or context < 0:
        raise ValueError(f'CONTEXT must be a non-negative integer, got {context!r}')
    return int(context)


def select_components(scores):
    """Select exactly HUBER_FULL and STATIC_TAIL_MOMENTS, in declared order, from any scorer output."""
    missing = [name for name in COMPONENTS if name not in scores]
    if missing:
        raise ValueError(f'scorer output lacks bank components {missing}')
    return {name: scores[name] for name in COMPONENTS}


def supported_clock(components, *, context=CONTEXT):
    """Validate a common finite clock after CONTEXT, allowing -inf only before support."""
    context, components = _context(context), select_components(components)
    arrays = {name: np.asarray(values) for name, values in components.items()}
    shapes = {values.shape for values in arrays.values()}
    if len(shapes) != 1:
        raise ValueError(f'bank components are not aligned on a common (path, time) clock: {sorted(shapes)}')
    supported = {}
    for name, values in arrays.items():
        if values.ndim != 2 or values.dtype.kind not in 'iuf' or values.shape[0] < 1 or values.shape[1] <= context:
            raise ValueError(f'{name}: need a numeric (path, time) array with time > CONTEXT={context}')
        if np.isnan(values).any() or np.isposinf(values).any():
            raise ValueError(f'{name}: scores contain NaN or +inf')
        values = values[:, context:].astype(float)
        if not np.isfinite(values).all():
            raise ValueError(f'{name}: each path needs finite scores throughout the supported clock')
        supported[name] = values
    return supported


def path_maxima(components, *, context=CONTEXT):
    """Per-path maxima on the supported clock; a path with no supported finite maximum is rejected."""
    return {name: values.max(axis=1) for name, values in supported_clock(components, context=context).items()}


def path_max_scales(components, *, context=CONTEXT, quantile=QUANTILE):
    """Corrected scale: the NORM quantile of supported path maxima, required finite and positive."""
    scales = {}
    for name, maxima in path_maxima(components, context=context).items():
        scales[name] = float(np.quantile(maxima, quantile))
        if not np.isfinite(scales[name]) or scales[name] <= 0:
            raise ValueError(f'path-maximum NORM scale is not positive for {name}: {scales[name]!r}')
    return scales


def flat_scales(components):
    """ORIGINAL comparator, unchanged: JointNormalizer's q95 of flattened (path, time) raw NORM scores."""
    components = select_components(components)
    return dict(JointNormalizer.fit(lambda _: components, ()).scales)


def _unsupported_prefix(values, context):
    values = np.array(values, dtype=float)
    values[:, :context] = -np.inf
    return values


@dataclass(frozen=True)
class FrozenBank:
    """Frozen NORM scales of the original flattened bank and the corrected path-maximum bank."""
    flat: dict
    path: dict
    context: int = CONTEXT

    def __post_init__(self):
        object.__setattr__(self, 'context', _context(self.context))
        for label in ('flat', 'path'):
            scales = dict(getattr(self, label))
            if set(scales) != set(COMPONENTS) or not all(np.isfinite(v) and v > 0 for v in scales.values()):
                raise ValueError(f'{label} scales must be finite and positive for exactly {COMPONENTS}')
            object.__setattr__(self, label, MappingProxyType({name: float(scales[name]) for name in COMPONENTS}))

    @classmethod
    def fit_components(cls, components, *, context=CONTEXT):
        """Freeze both banks from precomputed scores of independent NORM paths."""
        return cls(flat_scales(components), path_max_scales(components, context=context), context)

    @classmethod
    def fit(cls, scorer, norm_paths, *, context=CONTEXT):
        """Score independent NORM paths once and freeze both banks."""
        return cls.fit_components(scorer(np.asarray(norm_paths, dtype=float)), context=context)

    def scales(self, bank):
        """Frozen component scales of one bank."""
        return {FLAT_BANK: self.flat, PATH_BANK: self.path}[bank]

    def normalized(self, components, bank):
        """Components divided by one bank's frozen scales, plus their JOINT maximum."""
        components = select_components(components)
        supported_clock(components, context=self.context)
        raw = {name: np.asarray(values, dtype=float) for name, values in components.items()}
        return JointNormalizer(dict(self.scales(bank))).score(lambda _: raw, ())

    def score(self, components):
        """Raw components and the old and new normalized banks; days before the supported clock are -inf."""
        out = {name: np.asarray(values, dtype=float) for name, values in select_components(components).items()}
        out.update({bank: self.normalized(components, bank)['JOINT'] for bank in BANKS})
        return {name: _unsupported_prefix(values, self.context) for name, values in out.items()}

    def winners(self, components, first, bank):
        """Winning component at each one-based first alarm, else NONE; exact ties go to COMPONENTS order."""
        normalized = self.normalized(components, bank)
        stacked = np.stack([normalized[name] for name in COMPONENTS], axis=-1)
        first = np.asarray(first)
        if (first.shape != stacked.shape[:1] or first.dtype.kind not in 'iu'
                or ((first != -1) & ((first <= self.context) | (first > stacked.shape[1]))).any()):
            raise ValueError('first alarms must be -1 or one-based supported days, one per path')
        alarmed = first > 0
        at = stacked[np.arange(len(first)), np.where(alarmed, first - 1, self.context)]
        tied = alarmed & ((at == at.max(axis=1, keepdims=True)).sum(axis=1) > 1)
        names = np.array((*COMPONENTS, 'NONE'), dtype=object)[np.where(alarmed, at.argmax(axis=1), len(COMPONENTS))]
        return names, tied, np.where(alarmed[:, None], at, np.nan)


def bank_scorer(bank, scorer):
    """Compose a component scorer with a frozen bank; causal and per path whenever the scorer is."""
    return lambda paths: bank.score(scorer(paths))


def synthetic_fit(rows=FIT_ROWS, *, namespace=NAMESPACE):
    """Public synthetic FIT panel: GARCH-t factors with declared scales under a seeded rotation."""
    rng = np.random.default_rng(np.random.SeedSequence(namespace, spawn_key=(len(SOURCES),)))
    rotation = np.linalg.qr(rng.standard_normal((len(FIT_SCALE), len(FIT_SCALE))))[0]
    return (garch_panel(rows, len(FIT_SCALE), .05, .93, 7, rng, burn=500) * FIT_SCALE) @ rotation.T


def _cases(draw, basis, variance, hold_paths, alt_bases):
    """Clean HOLD, then the reused ALT location, scale, correlation and nuisance interventions."""
    hold = draw('HOLD', hold_paths)
    yield 'HOLD', 'CLEAN', 'NA', np.nan, 1, hold
    for case in _interventions(hold, basis, variance, alt=False):
        yield ('HOLD', *case)
    for case in _interventions(draw('ALT', alt_bases), basis, variance, alt=True):
        yield ('ALT', *case)


def _evaluate(case, bank, raw, scores, cutoffs, signs):
    """Risk, delay, winning-channel and paired rows for one case under fixed CLEAN CAL cutoffs."""
    metrics, paired, winners, events = [], [], [], {}
    for (arm, alpha), cutoff in cutoffs.items():
        target = case['role'] == 'ALT' and case['change'] in TARGETS[ENDPOINT[arm]]
        events[arm, alpha] = event = _outcomes(scores[arm], cutoff, signs)
        row = dict(case, arm=arm, endpoint=ENDPOINT[arm], target=target, alpha=alpha, cutoff=cutoff)
        extra = {}
        if arm in BANKS:
            first = first_hits(scores[arm], cutoff)
            names, tied, at = bank.winners(raw, first, arm)
            extra = {f'win_{name}': int((names == name).sum()) for name in COMPONENTS}
            extra['win_ties'] = int(tied.sum())
            for i in np.flatnonzero(first > 0):
                lag = int(first[i]) - ONSET
                winners.append(dict(row, base=int(i) // signs, sign=int(i) % signs, first_day=int(first[i]),
                                    delay=lag + 1 if 0 <= lag < HORIZON else None, winner=names[i],
                                    tied=bool(tied[i]), **{f'normalized_{name}': at[i, k]
                                                           for k, name in enumerate(COMPONENTS)}))
        metrics.append(dict(row, **_summarize(event, target), **extra))
    for arm, reference in REFERENCES:
        roles = {case['change'] in TARGETS[ENDPOINT[name]] for name in (arm, reference)}
        if len(roles) != 1:
            continue
        target = roles.pop()
        for alpha in dict.fromkeys(alpha for _, alpha in cutoffs):
            if (arm, alpha) not in events or (reference, alpha) not in events:
                continue
            left, right = events[arm, alpha], events[reference, alpha]
            if target and case['role'] == 'ALT':
                metric = 'CAPPED_LOSS'
                contrast = paired_contrast(left['loss'].mean(axis=1), right['loss'].mean(axis=1))
            else:
                metric = 'RISK'
                contrast = paired_contrast(left['alarm'].any(axis=1), right['alarm'].any(axis=1), binary=True)
            paired.append(dict(case, arm=arm, endpoint=ENDPOINT[arm], reference=reference,
                               reference_endpoint=ENDPOINT[reference], alpha=alpha, metric=metric, **contrast))
    return metrics, paired, winners


def run(output, *, norm_paths, cal_paths, hold_paths, alt_bases, alphas=ALPHAS, sources=SOURCES,
        fit_rows=FIT_ROWS, winner_output=None):
    """Compare the original flattened and supported path-maximum NORM banks on public synthetic paths."""
    counts = (norm_paths, cal_paths, hold_paths, alt_bases, fit_rows)
    if (any(isinstance(n, bool) or not isinstance(n, (int, np.integer)) for n in counts)
            or min(norm_paths, hold_paths, alt_bases) < 2 or fit_rows <= 2 * len(FIT_SCALE)):
        raise ValueError('need integer counts, two or more NORM, HOLD and ALT paths and a longer FIT')
    if not alphas or any(not 0 < a < 1 or int(Decimal(str(a)) * (cal_paths + 1)) < 1 for a in alphas):
        raise ValueError('every alpha needs a CAL rank: int(alpha * (cal_paths + 1)) >= 1')
    if not sources or not set(sources) <= set(SOURCES):
        raise ValueError(f'sources must be members of {SOURCES}')
    fit = synthetic_fit(fit_rows)
    center, basis, variance = fit_geometry(fit)
    scorer = financial_scorer(basis, variance)
    metrics, paired, scales, winners = [], [], [], []
    for source in sources:
        draw = portable_draw(source, fit - center, basis, variance, namespace=NAMESPACE)
        norm = select_components(scorer(draw('NORM', norm_paths)))
        bank, maxima = FrozenBank.fit_components(norm), path_maxima(norm)
        info = dict(source=source, namespace=NAMESPACE, fit='SYNTHETIC_GARCH_T_FIT', fit_rows=fit_rows,
                    epoch=LENGTH, burn=CONTEXT, first_supported_day=CONTEXT + 1, onset=ONSET, horizon=HORIZON,
                    delay_definition='LAG_PLUS_ONE', calibration='CLEAN_CAL', norm_paths=norm_paths,
                    cal_paths=cal_paths)
        scales.extend(dict(info, bank=name, method=SCALE_METHOD[name], quantile=QUANTILE, component=component,
                           scale=bank.scales(name)[component],
                           norm_path_max_median=float(np.median(maxima[component])))
                      for name in BANKS for component in COMPONENTS)
        def all_scores(paths, raw):
            projected = ((paths @ basis) / np.sqrt(variance))[:, CONTEXT:]
            levels = bank.score(raw)
            levels['BET_SIGN'] = _unsupported_prefix(np.pad(
                epoch_log_wealth(signed_log_factors(projected)), ((0, 0), (CONTEXT, 0))), CONTEXT)
            levels['BET_STUDENT_T7'] = _unsupported_prefix(np.pad(
                epoch_log_wealth(student_shift_log_factors(projected)), ((0, 0), (CONTEXT, 0))), CONTEXT)
            return levels

        def score(paths):
            return all_scores(paths, scorer(paths))

        cal_base = draw('CAL', cal_paths)
        _checked_adapter(score, cal_base[:3])
        cal = score(cal_base)
        nuisances = [score(paths) for _, _, _, _, paths in _interventions(cal_base, basis, variance, alt=False)]
        clean = {(arm, alpha): rank_boundary(values.max(axis=1), alpha)[0]
                 for arm, values in cal.items() for alpha in alphas}
        composite = {(arm, alpha): max(rank_boundary(group[arm].max(axis=1), alpha)[0]
                                       for group in (cal, *nuisances)) for arm in LOCATION for alpha in alphas}
        for role, kind, support, strength, signs, paths in _cases(draw, basis, variance, hold_paths, alt_bases):
            raw = scorer(paths)
            case = dict(info, role=role, case=kind, change=CHANGE[kind], support=support,
                        gaussian_j_proxy=strength, bases=len(paths) // signs, signs=signs)
            scored = all_scores(paths, raw)
            for mode, cutoffs in (('CLEAN_CAL', clean), ('COMPOSITE_CAL', composite)):
                active = {(arm, alpha): cutoff for (arm, alpha), cutoff in cutoffs.items()
                          if role != 'HOLD' or kind == 'CLEAN' or arm in LOCATION}
                results = _evaluate(dict(case, calibration=mode), bank, raw, scored, active, signs)
                for table, rows in zip((metrics, paired, winners), results):
                    table.extend(rows)
        print(f'{source}: path-maximum scales {dict(bank.path)}, original flattened {dict(bank.flat)}', flush=True)
    output.mkdir(parents=True, exist_ok=True)
    for label, rows in (('metrics', metrics), ('paired', paired), ('scales', scales)):
        save_fair_csv(pd.DataFrame(rows), output / f'c2_bank_{label}.csv')
    if winner_output is not None:
        winner_output.parent.mkdir(parents=True, exist_ok=True)
        save_fair_csv(pd.DataFrame(winners), winner_output)


def main(argv=None):
    parser = argparse.ArgumentParser(description=run.__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--smoke', action='store_true',
                        help='bounded preset: 8 NORM, 19 CAL, 8 HOLD, 2 ALT bases, alphas .05 .10')
    for name in ('norm_paths', 'cal_paths', 'hold_paths', 'alt_bases'):
        parser.add_argument(f"--{name.replace('_', '-')}", type=int)
    parser.add_argument('--alphas', type=float, nargs='+')
    parser.add_argument('--sources', nargs='+', choices=SOURCES, default=list(SOURCES))
    parser.add_argument('--winner-output', type=Path)
    args = parser.parse_args(argv)
    preset = SMOKE if args.smoke else COUNTS
    options = dict(preset, **{name: getattr(args, name) for name in preset if getattr(args, name) is not None})
    options['alphas'] = tuple(options['alphas'])
    run(args.output, sources=tuple(args.sources), winner_output=args.winner_output, **options)


if __name__ == '__main__':
    main()
