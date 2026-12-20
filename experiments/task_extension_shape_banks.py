"""Three-arm half-raw half-shape banks on the frozen C7 rotated scale-switch harness."""
import argparse
from collections import defaultdict
from contextlib import contextmanager
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd

import experiments.task_robust_directions as frozen
from experiments.jepa_cond.audit_metrics import event_outcomes, first_hits, rank_boundary
from experiments.jepa_cond.robust_signed import epoch_log_wealth, predictable_projections, signed_log_factors
from experiments.task_extension_shape_kernel import NAMES, fit_radius, shape_forecasts
from experiments.task_robust_directions import _draw
from jepadrift.pipelines import save_fair_csv


SIZES = dict(FIT=64, CAL=256, HOLD=256, ALT=96, DAYS=375, BURN=32, ONSET=126, HORIZON=125, ALPHA=.05, MAGNITUDE=.50)
CAL_ROLE, HOLD_ROLE, ALT_ROLE, FIT_ROLE = 0, 1, 2, 3
STRATA = ("CLEAN", "ROTATED_SCALE_SWITCH")
ARMS = {name: f"FULL_HALF_{name}_PAST_HALF" for name in NAMES}
BATCH = 32


@contextmanager
def frozen_calendar(days, onset):
    """Bind the frozen ``_draw`` day count and onset to the run's sizes and restore them on exit."""
    # ponytail: _draw reads module-level DAYS and ONSET, so CLI sizes are bound there and always restored.
    saved = frozen.DAYS, frozen.ONSET
    frozen.DAYS, frozen.ONSET = days, onset
    try:
        yield
    finally:
        frozen.DAYS, frozen.ONSET = saved


def mix(full, expert):
    """Return the equal-capital start mixture log(e^full / 2 + e^expert / 2)."""
    return np.logaddexp(full, expert) - np.log(2.)


def _wealth(projection, burn):
    """Return the C7 soft signed epoch log wealth of a projection after ``burn`` days."""
    return epoch_log_wealth(signed_log_factors(projection[:, burn:], soft=.30))


def shape_banks(paths, *, radius, burn=SIZES["BURN"], arms=NAMES, timings=None):
    """Return one half-raw half-shape bank per scatter arm, all sharing one raw bank computed once."""
    unknown = [name for name in arms if name not in NAMES]
    if unknown or not len(arms):
        raise ValueError(f"unknown or missing scatter estimators {unknown!r}")
    full = _wealth(predictable_projections(paths)[0], burn)
    names, forecasts = shape_forecasts(paths, radius=radius, timings=timings)
    banks = {}
    for name in arms:
        started = perf_counter()
        index = names.index(name)
        banks[ARMS[name]] = mix(full, _wealth(forecasts[..., index:index + 1], burn))
        if timings is not None:
            timings[name] = timings.get(name, 0.) + perf_counter() - started
    return banks


def fitted_radius(width, sizes, namespace, *, student):
    """Fit the winsorising radius on a FIT-role CLEAN draw of the run's law and width, ignoring all other cohorts."""
    return fit_radius(np.stack(list(_draw(width, FIT_ROLE, 0, sizes["FIT"], namespace, student=student))))


def composite_cutoff(cal, arm, alpha):
    """Return the largest per-stratum CAL rank boundary of the per-path maxima of ``arm``."""
    return max(rank_boundary(group[arm].max(axis=1), alpha)[0] for group in cal)


def stratum_risks(hold, arm, cutoff):
    """Return the per-stratum HOLD fraction of per-path maxima strictly above ``cutoff``."""
    return [float((group[arm].max(axis=1) > cutoff).mean()) for group in hold]


def _scored(values, count, radius, sizes, shift=None, timings=None):
    """Score ``count`` drawn paths in batches, doubling them into +/- shifted pairs when ``shift`` is set."""
    chunks = defaultdict(list)
    for start in range(0, count, BATCH):
        paths = np.stack([next(values) for _ in range(min(BATCH, count - start))])
        if shift is not None:
            paths = np.repeat(paths, 2, axis=0)
            paths[::2, sizes["ONSET"] - 1:] += shift
            paths[1::2, sizes["ONSET"] - 1:] -= shift
        for arm, scores in shape_banks(paths, radius=radius, burn=sizes["BURN"], timings=timings).items():
            chunks[arm].append(scores)
    return {arm: np.concatenate(parts) for arm, parts in chunks.items()}


def run(output, *, width=50, student=True, sizes=None):
    """Score CLASSICAL, WINSOR_RADIAL, and ANGULAR half-raw banks on the C7 harness; write rows and arm seconds."""
    output, sizes = Path(output), {**SIZES, **(sizes or {})}
    namespace, law = int(f"61{width}"), ("UNIT_COVARIANCE_STUDENT_T3" if student else "GAUSSIAN")
    days, burn, onset, horizon, alpha = (sizes[key] for key in ("DAYS", "BURN", "ONSET", "HORIZON", "ALPHA"))
    rng = np.random.default_rng(np.random.SeedSequence([20261220, 527, width, 3]))
    rotation = np.linalg.qr(rng.normal(size=(width, width)))[0]
    tail = np.zeros(width)
    tail[-1] = sizes["MAGNITUDE"]
    targets = (("TAIL_AXIS", tail), ("DIFFUSE", np.full(width, sizes["MAGNITUDE"] / np.sqrt(width))))
    shared = {key.lower(): value for key, value in sizes.items()}
    rows, clock = [], {}
    with frozen_calendar(days, onset):
        radius = fitted_radius(width, sizes, namespace, student=student)

        def score(role, stratum, count, shift=None):
            """Draw and score one cohort of the run's law, width, namespace, and C7 rotation."""
            values = _draw(width, role, stratum, count, namespace, rotation, student=student)
            return _scored(values, count, radius, sizes, shift, clock)

        cal = [score(CAL_ROLE, s, sizes["CAL"]) for s in range(len(STRATA))]
        hold = [score(HOLD_ROLE, s, sizes["HOLD"]) for s in range(len(STRATA))]
        cutoffs = {arm: (("FIXED_1_OVER_ALPHA", -np.log(alpha)), ("COMPOSITE_CAL", composite_cutoff(cal, arm, alpha)))
                   for arm in ARMS.values()}
        for target, shift in targets:
            for stratum, nuisance in enumerate(STRATA):
                alt = score(ALT_ROLE, stratum, sizes["ALT"], shift)
                for name, arm in ARMS.items():
                    for rule, cutoff in cutoffs[arm]:
                        risk = stratum_risks(hold, arm, cutoff)
                        first = first_hits(alt[arm], cutoff).reshape(-1, 2)
                        event = event_outcomes(np.where(first > 0, first + burn, -1), trajectory_days=days,
                                               onset=onset, horizon=horizon)
                        capped = np.where(event["hit"], event["lag"] + 1, horizon)
                        rows.append(dict(width=width, estimator=name, arm=arm, simultaneous_directions=width + 1,
                                         cutoff_rule=rule, log_cutoff=cutoff, target=target, nuisance=nuisance,
                                         recall=event["hit"].mean(), prealarm=event["prealarm"].mean(),
                                         capped_mean_days=capped.mean(), clean_risk=risk[0],
                                         scale_switch_risk=risk[1], worst_risk=max(risk), namespace=namespace,
                                         law=law, composite_nuisance=STRATA[1], radius=radius, **shared))
    seconds = [dict(width=width, estimator=name, arm=arm, namespace=namespace, law=law, timed_paths=clock["PATHS"],
                    total_seconds=clock[name], seconds_per_trajectory=clock[name] / clock["PATHS"], **shared)
               for name, arm in ARMS.items()]
    output.parent.mkdir(parents=True, exist_ok=True)
    save_fair_csv(pd.DataFrame(rows), output)
    save_fair_csv(pd.DataFrame(seconds), output.with_name(f"{output.stem}_arm_seconds.csv"))


def main(argv=None):
    """Parse the pilot command line and run it."""
    parser = argparse.ArgumentParser(description=run.__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--width", type=int, default=50)
    law = parser.add_mutually_exclusive_group()
    law.add_argument("--student-t3", dest="student", action="store_true", help="Student t3 law (default)")
    law.add_argument("--gaussian", dest="student", action="store_false", help="Gaussian law")
    parser.set_defaults(student=True)
    for key, value in SIZES.items():
        parser.add_argument(f"--{key.lower()}", type=type(value), default=value, help=f"default {value}")
    args = parser.parse_args(argv)
    run(args.output, width=args.width, student=args.student, sizes={key: getattr(args, key.lower()) for key in SIZES})


if __name__ == "__main__":
    main()
