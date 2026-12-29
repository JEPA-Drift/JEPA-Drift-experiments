"""MI03: one synthetic shift transported through a numeraire change and scored by the unchanged LR-JS bank."""
import argparse
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from experiments import mechanism30_ia_mi02 as mi02
from jepadrift.monitors import bridge_scores as kernel

SEED_ROOT, WORLD, TRAINING_DRAW = 202612293003, 0, 0
ROLE_CODES = dict(GEOMETRY=1, FIT=2, CAL=3, HOLD=4, ALT=5)
STREAMS = dict(CAL_SHARED=("CAL", 0), CAL_INDEPENDENT=("CAL", 1), HOLD=("HOLD", 0), ALT=("ALT", 0))
SCENARIOS = dict(SAME_CAL="CAL_SHARED", INDEPENDENT_CAL="CAL_INDEPENDENT")
SOURCE, TRANSFORMED = "SOURCE", "TRANSFORMED"
DIMENSION, SLOT, WIDTH, FIT_ROWS = 26, 7, 8, 4096
EIGENVALUES = np.geomspace(4.0, 0.5, DIMENSION)
CENTRE = np.linspace(-1.0, 1.0, DIMENSION)
INFORMATION = 0.125
GEOMETRY_TOLERANCE, SCORE_TOLERANCE, CONDITION_LIMIT = 1e-9, 1e-8, 1e4
NOTES = dict(
    convention="Rows map as x L and columns as B x with B = L'; slot 7 becomes -x_7 and slot i becomes x_i - x_7",
    covariant="Full whitening with the identity or full metric, and the projection carried as inverse(B)' A",
    shrink_before="Kernel shrinker and full metric on centred unwhitened rows; FULL_ADAPTIVE shrinks after whitening",
    same_cal="Both frames are calibrated on the same CAL bases, so a covariant arm reuses the same order statistic",
    independent_cal="The transformed frame uses a separate CAL draw: a covariant arm then shows CAL redraw only",
    ties="An alarm is strictly above the cutoff; near ties are paths with an eligible score within tolerance of it",
    risk="Small algebraic sample: alarm counts are not risk estimates and support no risk-equivalence claim",
    strata="One clean Gaussian stratum; no composite cutoff is formed",
    historical="FULL26 CONDITION_ABOVE_LIMIT stays binding; the limit here concerns the synthetic matrices only",
    unused_roles="PRETRAIN, DEV, NORM, NULL_PLAN and initialization: NOT_USED")


@dataclass(frozen=True)
class Arm:
    """Encoder and kernel metric, with the step that breaks covariance or an empty text for a covariant arm."""
    encoder: str
    metric: str
    departure: str = ""


ARMS = dict(
    FULL_ISOTROPIC=Arm("WHITENED", "identity"),
    FULL_ADAPTIVE=Arm("WHITENED", "full"),
    PCA8_TRANSPORTED=Arm("TRANSPORTED", "diagonal"),
    PCA8_REFITTED=Arm("REFITTED", "diagonal", "TOP8_REFITTED_IN_NEW_COORDINATES"),
    FULL_DIAGONAL=Arm("WHITENED", "diagonal", "DIAGONAL_EXTRACTED_AFTER_ROTATION"),
    SHRINK_BEFORE_WHITENING=Arm("CENTRED", "full", "IDENTITY_TARGET_IN_UNWHITENED_COORDINATES"))


@dataclass(frozen=True, eq=False)
class Frame:
    """One coordinate system: its row operator, population covariance and shift, FIT estimates and encoders."""
    name: str
    linear: np.ndarray
    population: np.ndarray
    shift: np.ndarray
    centre: np.ndarray
    covariance: np.ndarray
    encoders: dict

    def codes(self, rows, encoder):
        """Centred and encoded rows that are already expressed in this frame."""
        return (rows - self.centre) @ self.encoders[encoder]


def generator(role, base=0, draw=0):
    """Isolated PCG64 stream of one base in one role and calibration draw."""
    key = WORLD, ROLE_CODES[role], TRAINING_DRAW, draw, base
    return np.random.Generator(np.random.PCG64(np.random.SeedSequence(SEED_ROOT, spawn_key=key)))


def row_operator(dimension, slot):
    """Self-inverse row operator L: column `slot` of x L is -x_slot and every other column i is x_i - x_slot."""
    linear = np.eye(dimension)
    linear[slot] = -1.0
    return linear


def symmetric_power(covariance, exponent):
    """Symmetric power of a positive definite matrix, refused above the synthetic condition limit."""
    values, vectors = np.linalg.eigh(covariance)
    if not 0.0 < values[-1] <= CONDITION_LIMIT * values[0]:
        raise RuntimeError("SYNTHETIC_CONDITION_ABOVE_LIMIT")
    return (vectors * values ** exponent) @ vectors.T


def rotation(column, covariance):
    """R = (B S B')^(-1/2) B S^(1/2) for the column map B."""
    moved = column @ covariance @ column.T
    return symmetric_power(moved, -0.5) @ column @ symmetric_power(covariance, 0.5)


def information(shift, covariance, encoder=None):
    """Gaussian information per tick of a row shift, in full or through a full-column-rank encoder."""
    if encoder is not None:
        shift, covariance = shift @ encoder, encoder.T @ covariance @ encoder
    return float(shift @ np.linalg.solve(covariance, shift)) / 2.0


def population():
    """(root, shift) of the declared law: covariance root root' and equal loading of the shift on every axis."""
    axes, triangle = np.linalg.qr(generator("GEOMETRY").standard_normal((DIMENSION, DIMENSION)))
    root = axes * np.sign(np.diagonal(triangle)) * np.sqrt(EIGENVALUES)
    return root, root @ np.full(DIMENSION, np.sqrt(2.0 * INFORMATION / DIMENSION))


def draw_rows(root, shift, role, count, draw=0):
    """(count, 180, 26) source rows; ALT alone adds the shift, at ticks 81 to 144."""
    shape = mi02.HORIZON, DIMENSION
    noise = np.stack([generator(role, base, draw).standard_normal(shape) for base in range(count)])
    rows = CENTRE + noise @ root.T
    if role == "ALT":
        rows[:, mi02.CHANGED] += shift
    return rows


def top_encoder(covariance):
    """Top-eight PCA encoder scaled to unit fitted variance."""
    values, vectors = np.linalg.eigh(covariance)
    return vectors[:, :-WIDTH - 1:-1] / np.sqrt(values[:-WIDTH - 1:-1])


def build_frames(root, shift):
    """SOURCE and TRANSFORMED frames, each fitted afresh on the same FIT rows in its own coordinates."""
    rows = CENTRE + generator("FIT").standard_normal((FIT_ROWS, DIMENSION)) @ root.T
    frames, carried = [], None
    for name, linear in ((SOURCE, np.eye(DIMENSION)), (TRANSFORMED, row_operator(DIMENSION, SLOT))):
        seen = rows @ linear
        covariance = np.cov(seen, rowvar=False)
        refitted = top_encoder(covariance)
        carried = refitted if carried is None else np.linalg.solve(linear, carried)
        encoders = dict(
            CENTRED=np.eye(DIMENSION), WHITENED=symmetric_power(covariance, -0.5), REFITTED=refitted,
            TRANSPORTED=carried)
        frames.append(Frame(
            name, linear, linear.T @ root @ root.T @ linear, shift @ linear, seen.mean(axis=0), covariance, encoders))
    return frames


def gap(values, reference):
    """Largest absolute departure over the largest absolute reference entry."""
    return float(np.abs(values - reference).max() / np.abs(reference).max())


def check_rows(gaps):
    """One row per algebraic check against the geometry tolerance."""
    return [
        dict(check=name, gap=value, tolerance=GEOMETRY_TOLERANCE, passed=value <= GEOMETRY_TOLERANCE)
        for name, value in gaps.items()]


def geometry_checks(source, moved):
    """Transport checks of the map, centre, covariance, metric, shift information, projection and rotation."""
    linear, inverse = moved.linear, np.linalg.inv(moved.linear)
    identity, probe = np.eye(DIMENSION), np.eye(DIMENSION + 1, DIMENSION)
    full = information(source.shift, source.population)
    turns = {
        name: rotation(linear.T, covariance)
        for name, covariance in (("population", source.population), ("fitted", source.covariance))}
    return check_rows(dict(
        map_self_inverse=gap(linear @ linear, identity),
        centre_transport=gap(moved.centre, source.centre @ linear),
        covariance_transport=gap(moved.covariance, linear.T @ source.covariance @ linear),
        metric_transport=gap(
            np.linalg.inv(moved.covariance), inverse @ np.linalg.inv(source.covariance) @ inverse.T),
        declared_information=gap(full, INFORMATION),
        information_transport=gap(information(moved.shift, moved.population), full),
        projected_information_transport=gap(
            information(moved.shift, moved.population, moved.encoders["TRANSPORTED"]),
            information(source.shift, source.population, source.encoders["TRANSPORTED"])),
        projection_codes=gap(moved.codes(probe @ linear, "TRANSPORTED"), source.codes(probe, "TRANSPORTED")),
        population_rotation_orthogonality=gap(turns["population"] @ turns["population"].T, identity),
        fitted_rotation_orthogonality=gap(turns["fitted"] @ turns["fitted"].T, identity),
        whitened_codes_rotation=gap(
            moved.codes(probe @ linear, "WHITENED"), source.codes(probe, "WHITENED") @ turns["fitted"].T)))


def geometry_quantities(source, moved):
    """Descriptive condition numbers, retained information shares and overlap of carried and refitted planes."""
    root, names = np.linalg.cholesky(moved.population), ("TRANSPORTED", "REFITTED")
    first, second = (np.linalg.qr(root.T @ moved.encoders[name])[0] for name in names)
    cosines = np.linalg.svd(first.T @ second, compute_uv=False)
    turn = rotation(moved.linear.T, source.covariance)
    values = dict(
        condition_limit=CONDITION_LIMIT, map_condition=np.linalg.cond(moved.linear),
        rotation_largest_departure_from_identity=np.abs(turn - np.eye(DIMENSION)).max(),
        plane_smallest_cosine=cosines.min(), plane_largest_cosine=cosines.max())
    for frame in (source, moved):
        prefix, full = frame.name.lower(), information(frame.shift, frame.population)
        values[f"{prefix}_population_condition"] = np.linalg.cond(frame.population)
        values[f"{prefix}_fitted_condition"] = np.linalg.cond(frame.covariance)
        for name in names:
            kept = information(frame.shift, frame.population, frame.encoders[name])
            values[f"{prefix}_{name.lower()}_retained_share"] = kept / full
    return [dict(quantity=name, value=float(value)) for name, value in values.items()]


def radial_readings(codes):
    """(ticks, paths, windows) radial energies m |mean|^2 and isotropic cap factors after the James-Stein gain."""
    energies, factors, excess = [], [], codes.shape[2] - 2.0
    for tick in range(kernel.SCORE_START - 1, codes.shape[1]):
        counts = np.minimum(tick, kernel.WINDOWS)
        means = np.stack([codes[:, max(0, tick - window):tick].mean(axis=1) for window in kernel.WINDOWS], axis=1)
        squares = np.sum(means * means, axis=-1)
        gain = 1.0 - excess / np.maximum(counts * squares, excess)
        energies.append(counts * squares)
        factors.append(kernel.CAP / np.maximum(gain * np.sqrt(squares), kernel.CAP))
    return np.stack(energies), np.stack(factors)


def radial_checks(source, moved, rows):
    """Agreement of radial energies and isotropic cap factors after full whitening of the same source rows."""
    energy, factor = radial_readings(source.codes(rows, "WHITENED"))
    moved_energy, moved_factor = radial_readings(moved.codes(rows @ moved.linear, "WHITENED"))
    checks = check_rows(dict(radial_energy=gap(moved_energy, energy), isotropic_cap_factor=gap(moved_factor, factor)))
    return [dict(row, cap_active_share=float((factor < 1.0).mean())) for row in checks]


def score_paths(frame, rows):
    """(paths, eligible ticks) scores of the unchanged bank by arm, on rows expressed in this frame."""
    table = {}
    for name, arm in ARMS.items():
        codes = frame.codes(rows, arm.encoder)
        settings = dict(centre=np.zeros(codes.shape[2]), scale=np.ones(codes.shape[2]), metric=arm.metric)
        parts = [kernel.lr_js_scores(codes[low:high], **settings)[0] for low, high in mi02.batches(0, len(codes))]
        table[name] = np.concatenate(parts)[:, kernel.SCORE_START - 1:]
    return table


def score_tolerance(scores):
    """Absolute score tolerance: the relative one times the largest source score, or times one if larger."""
    return SCORE_TOLERANCE * max(1.0, float(np.abs(scores).max()))


def score_gaps(label, scores):
    """Largest tick-level and path-maximum score differences between the frames on one shared stream."""
    table = []
    for name, arm in ARMS.items():
        first, second = scores[SOURCE][name], scores[TRANSFORMED][name]
        largest, limit = float(np.abs(second - first).max()), score_tolerance(first)
        table.append(dict(
            stream=label, arm=name, departure=arm.departure or "COVARIANT", paths=len(first), max_score_gap=largest,
            max_path_maximum_gap=float(np.abs(second.max(axis=1) - first.max(axis=1)).max()), tolerance=limit,
            exactly_equal=largest == 0.0, within_tolerance=largest <= limit))
    return table


def cutoff_gap(first, second):
    """Absolute cutoff difference, zero for two equal cutoffs including two infinite ones."""
    return 0.0 if first == second else abs(second - first)


def calibrate(label, scores):
    """(cutoffs by frame, arm and alpha, table) of one CAL stream scored in both frames."""
    cutoffs, table = {}, []
    for name in ARMS:
        maxima = {frame: values[name].max(axis=1) for frame, values in scores.items()}
        n, limit = len(maxima[SOURCE]), score_tolerance(scores[SOURCE][name])
        for alpha in mi02.ALPHAS:
            held = {}
            for frame, values in maxima.items():
                cutoffs[frame, name, alpha], k = mi02.strict_cutoff(values, alpha)
                held[frame] = int(np.argsort(values, kind="stable")[n - k]) if k else -1
            first, second = cutoffs[SOURCE, name, alpha], cutoffs[TRANSFORMED, name, alpha]
            table.append(dict(
                cal_stream=label, arm=name, alpha=alpha, n_cal=n, k=k, rank=n + 1 - k, marginal_bound=k / (n + 1),
                status="ATTAINABLE" if k else "UNATTAINABLE_NONTRIVIAL_CONTROL", source_cutoff=first,
                transformed_cutoff=second, cutoff_gap=cutoff_gap(first, second), tolerance=limit,
                source_paths_at_cutoff=int((maxima[SOURCE] == first).sum()),
                same_order_path=held[SOURCE] == held[TRANSFORMED]))
    return cutoffs, table


def disagreements(source, transformed, cutoffs, tolerance):
    """Path counts of strict alarm and first-tick disagreements, before and after setting near ties aside."""
    pairs = tuple(zip((source, transformed), cutoffs))
    first, second = (mi02.first_alarms(scores, cutoff) for scores, cutoff in pairs)
    near = np.any([(np.abs(scores - cutoff) <= tolerance).any(axis=1) for scores, cutoff in pairs], axis=0)
    flipped, moved = np.isinf(first) != np.isinf(second), first != second
    return dict(
        paths=len(first), source_alarms=int(np.isfinite(first).sum()),
        transformed_alarms=int(np.isfinite(second).sum()), near_tie_paths=int(near.sum()),
        alarm_disagreements_before_tolerance=int(flipped.sum()),
        tick_disagreements_before_tolerance=int(moved.sum()),
        alarm_disagreements_after_tolerance=int((flipped & ~near).sum()),
        tick_disagreements_after_tolerance=int((moved & ~near).sum()))


def contrast_rows(role, scores, cutoffs):
    """Alarm disagreements of the frames on shared paths under each cutoff scenario, with the steps that differ."""
    table = []
    for scenario, stream in SCENARIOS.items():
        for name, arm in ARMS.items():
            steps = [arm.departure] * bool(arm.departure) + ["CAL_REDRAW"] * (scenario == "INDEPENDENT_CAL")
            first, second = scores[SOURCE][name], scores[TRANSFORMED][name]
            for alpha in mi02.ALPHAS:
                pair = cutoffs["CAL_SHARED"][SOURCE, name, alpha], cutoffs[stream][TRANSFORMED, name, alpha]
                table.append(dict(
                    scenario=scenario, role=role, arm=name, alpha=alpha,
                    difference_from="+".join(steps) or "ROUNDING_ONLY", source_cutoff=pair[0],
                    transformed_cutoff=pair[1], cutoff_gap=cutoff_gap(*pair),
                    **disagreements(first, second, pair, score_tolerance(first))))
    return table


def failures(tables):
    """Names of the algebraic checks and covariant arms that missed their tolerance."""
    covariant = [name for name, arm in ARMS.items() if not arm.departure]
    checks = tables["GEOMETRY_CHECKS"] + tables["RADIAL_CHECKS"]
    broken = [row["check"] for row in checks if not row["passed"]]
    for name in covariant:
        scores = [row for row in tables["SCORE_GAPS"] if row["arm"] == name]
        cutoffs = [row for row in tables["CUTOFFS"] if row["arm"] == name]
        alarms = [row for row in tables["ALARM_CONTRASTS"] if (row["arm"], row["scenario"]) == (name, "SAME_CAL")]
        if not all(row["within_tolerance"] for row in scores):
            broken.append(f"{name}_SCORES")
        if any(row["cutoff_gap"] > row["tolerance"] for row in cutoffs):
            broken.append(f"{name}_CUTOFFS")
        if any(row["tick_disagreements_after_tolerance"] for row in alarms):
            broken.append(f"{name}_ALARMS")
    return broken


def design_rows(sizes):
    """Frozen counts, seeds, law, clock, arms, tolerances, scope notes and code digests as field-value rows."""
    sources = dict(runner=__file__, adapter=mi02.__file__, kernel=kernel.__file__)
    record = dict(
        NOTES, schema="MI03_TRANSPORT_V1", counts=dict(sizes, FIT_ROWS=FIT_ROWS), generator="PCG64",
        seed_root=SEED_ROOT, spawn_key="(world, role code, training draw, calibration draw, base)", world=WORLD,
        training_draw=TRAINING_DRAW, role_codes=ROLE_CODES, streams=STREAMS, dimension=DIMENSION, slot=SLOT,
        width=WIDTH, eigenvalues=EIGENVALUES.tolist(), centre=CENTRE.tolist(), information_nats=INFORMATION,
        clock=dict(first_score=kernel.SCORE_START, horizon=mi02.HORIZON, onset=mi02.ONSET, duration=mi02.DURATION),
        alphas=mi02.ALPHAS, primary_alpha=mi02.PRIMARY_ALPHA, arms={name: vars(arm) for name, arm in ARMS.items()},
        geometry_tolerance=GEOMETRY_TOLERANCE, score_tolerance=SCORE_TOLERANCE, condition_limit=CONDITION_LIMIT,
        numpy=np.__version__,
        sha256={name: hashlib.sha256(Path(path).read_bytes()).hexdigest() for name, path in sources.items()})
    return [dict(field=name, value=json.dumps(value)) for name, value in record.items()]


def run(output, cal, hold, alt):
    """Freeze the design, calibrate both CAL streams, compare the frames on HOLD and ALT and save every table."""
    sizes = dict(CAL=cal, HOLD=hold, ALT=alt)
    mi02.save(output, "DESIGN", design_rows(sizes))
    root, shift = population()
    source, moved = build_frames(root, shift)
    tables = dict(
        GEOMETRY_CHECKS=geometry_checks(source, moved), GEOMETRY_QUANTITIES=geometry_quantities(source, moved),
        RADIAL_CHECKS=[], SCORE_GAPS=[], CUTOFFS=[], ALARM_CONTRASTS=[])
    cutoffs = {}
    for label, (role, draw) in STREAMS.items():
        rows = draw_rows(root, shift, role, sizes[role], draw)
        scores = {frame.name: score_paths(frame, rows @ frame.linear) for frame in (source, moved)}
        tables["SCORE_GAPS"] += score_gaps(label, scores)
        if role == "CAL":
            cutoffs[label], table = calibrate(label, scores)
            tables["CUTOFFS"] += table
        else:
            tables["ALARM_CONTRASTS"] += contrast_rows(role, scores, cutoffs)
        if role == "ALT":
            tables["RADIAL_CHECKS"] += radial_checks(source, moved, rows)
    for name, table in tables.items():
        mi02.save(output, name, table)
    return tables


def main(argv=None):
    """Command-line entry point; it returns one when a covariant check misses its tolerance, after saving."""
    parser = argparse.ArgumentParser(description="MI03 synthetic transport of one shift through a numeraire change.")
    for name, count in (("cal", 256), ("hold", 256), ("alt", 128)):
        parser.add_argument(f"--{name}", type=int, default=count, help=f"independent {name.upper()} bases")
    parser.add_argument("--output", type=Path, required=True, help="new or empty output directory")
    args = parser.parse_args(argv)
    if min(args.cal, args.hold, args.alt) < 2:
        parser.error("every count must be at least 2")
    args.output.mkdir(parents=True, exist_ok=True)
    if any(args.output.iterdir()):
        parser.error("--output must be a new or empty directory")
    broken = failures(run(args.output, args.cal, args.hold, args.alt))
    print("MI03", "CHECKS_FAILED " + " ".join(broken) if broken else "CHECKS_PASSED")
    return 1 if broken else 0


if __name__ == "__main__":
    raise SystemExit(main())
