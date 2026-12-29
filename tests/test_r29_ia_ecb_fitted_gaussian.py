"""Focused synthetic checks of the ECB29-I05 control; no observation from the approved archive is used."""
import gzip
import hashlib
import json
import re
from argparse import Namespace
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from experiments import r29_ia_ecb_contract as shared
from experiments import r29_ia_ecb_dimension as dimension
from experiments import r29_ia_ecb_fitted_gaussian as bounded
from experiments import r29_ia_ecb_pilot as pilot

RESULTS = Path(__file__).resolve().parents[1] / "results"
READY = RESULTS / "ecb29_ia" / "i01" / "ECB_COMMON_READY.json"
RECORD = json.loads(READY.read_text())
POISON = "POISON918273"
CODES = tuple(f"C{index:02d}" for index in range(27))
PROTOCOL = dict(
    json.loads((RESULTS / "r29_ia" / "ecb" / "PROTOCOL.json").read_text()),
    universe=dict(documentary_candidate_codes=list(CODES), exclude={}))
SMALL = dict(FIT=2, CAL=19, HOLD=6, ALT=3)


@pytest.fixture(scope="module")
def source():
    """(TRAIN-only panel, approved exposure, reference contract) of one seeded one-factor panel."""
    sessions = pilot.open_sessions(*shared.analysis_window(PROTOCOL))
    generator = np.random.default_rng(7)
    steps = generator.normal(0.0, 0.005, (len(sessions), 27)) + generator.normal(0.0, 0.005, (len(sessions), 1))
    steps[:, 26] = 0.0
    state = np.full(steps.shape, pilot.VALID, dtype=np.int8)
    panel = pilot.Panel(sessions, CODES, np.exp(np.cumsum(steps, axis=0)), state, {})
    approved = json.loads(json.dumps(shared.exposure_payload(panel, PROTOCOL)))
    metadata = shared.reconcile(panel, PROTOCOL, approved, RECORD["contract"]["provenance"]).metadata
    stop = pilot.role_spans(sessions, PROTOCOL["roles"])["TRAIN"].stop
    train = pilot.Panel(sessions[:stop], CODES, panel.levels[:stop], state[:stop], {})
    return train, approved, json.loads(json.dumps(metadata))


@pytest.fixture(scope="module")
def model(source):
    """Fitted Gaussian of the synthetic TRAIN role."""
    train, approved, reference = source
    return bounded.gaussian_model(bounded.train_grid(train, PROTOCOL, approved, reference))


def run(root, patch, source, load=None):
    """(exit code, output directory) of a reduced CLI run bound to the synthetic READY record."""
    train, approved, reference = source
    patch.setattr(dimension, "GROUP_DIGESTS", reference["group_digests"])
    patch.setattr(bounded, "load_panel", load or (lambda *_: (train, PROTOCOL, approved)))
    for name, value in dict(BASES=SMALL, BATCH=2, STRICT_RANK=19).items():
        patch.setattr(bounded, name, value)
    (root / "READY").write_text(json.dumps(dict(RECORD, contract=reference)))
    paths = dict(input="ARCHIVE", protocol="PROTOCOL", exposure="EXPOSURE", ready="READY", output="output")
    code = bounded.main([part for name, path in paths.items() for part in (f"--{name}", str(root / path))])
    return code, root / "output"


def read(output, name):
    """Parsed aggregate output."""
    return json.loads((output / f"{name}.json").read_text())


@pytest.fixture(scope="module")
def completed(source, tmp_path_factory):
    """Streams of one reduced run, each beside the files already written, and its output directory."""
    root, calls, original = tmp_path_factory.mktemp("run"), [], bounded.role_stream

    def watched(role, base):
        calls.append((role, base, {path.stem for path in (root / "output").iterdir()}))
        return original(role, base)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(bounded, "role_stream", watched)
        code, output = run(root, patch, source)
    assert code == 0
    return calls, output


def refusal(reason):
    """Expectation of one fixed refusal identifier."""
    return pytest.raises(pilot.Refusal, match=f"^{reason}$")


def test_role_streams_are_isolated_reproducible_and_batch_free(model):
    codes = bounded.ROLE_CODES
    drawn = {
        (role, base): bounded.role_stream(role, base).standard_normal(4).tobytes()
        for role in codes for base in range(3)}
    assert len(set(codes.values())) == 4 and len(set(drawn.values())) == 12
    direct = np.random.Generator(np.random.PCG64(np.random.SeedSequence((20261229, 5, codes["HOLD"], 2))))
    assert drawn["HOLD", 2] == direct.standard_normal(4).tobytes()
    assert bounded.BASES == dict(FIT=128, CAL=512, HOLD=1024, ALT=128)
    whole = bounded.latent_draws(model, "CAL", 0, 4)
    assert np.array_equal(whole[2:], bounded.latent_draws(model, "CAL", 2, 4))


def test_every_base_is_drawn_once_and_only_after_its_prerequisites(completed):
    calls = completed[0]
    assert [call[:2] for call in calls] == [(role, base) for role, count in SMALL.items() for base in range(count)]
    required = dict(FIT={"DESIGN"}, CAL={"WITNESS"}, HOLD={"CAL_RECEIPT"}, ALT={"CAL_RECEIPT", "HOLD"})
    assert all(required[role] <= files for role, _, files in calls)
    assert not any("CALIBRATION" in files for role, _, files in calls if role in ("FIT", "CAL"))


def test_cutoffs_are_sealed_and_ignore_the_final_roles(tmp_path, monkeypatch, source, completed):
    output = completed[1]
    digest = hashlib.sha256((output / "CALIBRATION.json").read_bytes()).hexdigest()
    later = ("CAL_RECEIPT", "HOLD", "ALT", "ESTIMATION")
    assert {read(output, name)["calibration_sha256"] for name in later} == {digest}
    monkeypatch.setattr(bounded, "ROLE_CODES", dict(bounded.ROLE_CODES, HOLD=13, ALT=14))
    code, other = run(tmp_path, monkeypatch, source)
    assert code == 0 and read(other, "CALIBRATION")["arms"] == read(output, "CALIBRATION")["arms"]


def test_a_changed_calibration_file_stops_the_run_before_alt(tmp_path, monkeypatch, source):
    original = bounded.role_stream

    def tampering(role, base):
        if role == "HOLD":
            with open(tmp_path / "output" / "CALIBRATION.json", "a") as stream:
                stream.write(" ")
        return original(role, base)

    monkeypatch.setattr(bounded, "role_stream", tampering)
    code, output = run(tmp_path, monkeypatch, source)
    status = read(output, "STATUS")
    assert (code, status["phase"], status["reason"]) == (4, "ALT", "CALIBRATION_ARCHIVE_CHANGED")
    assert status["roles"]["ALT"] == pilot.NOT_REACHED and not (output / "ALT.json").exists()


def test_variants_share_one_raw_base_and_change_only_the_registered_ticks(model, completed):
    raw = bounded.raw_rows(model, bounded.latent_draws(model, "ALT", 0, 2))
    unchanged, plus, minus = bounded.variant_copies(model, raw)
    expected = np.zeros((180, 26))
    expected[80:144] = model.shift
    assert np.array_equal(unchanged, raw)
    for copy, sign in ((plus, 1.0), (minus, -1.0)):
        assert np.allclose(copy - raw, sign * expected, rtol=0.0, atol=1e-15)
    for arm in read(completed[1], "ALT")["arms"].values():
        assert len({row["prealarm"] for row in arm["outcomes"].values()}) == 1


def test_the_shift_keeps_its_exact_information_at_every_width(model):
    table = bounded.information_table(model)
    assert set(table) == {"RAW", *bounded.ARMS} and all(value == pytest.approx(0.125) for value in table.values())
    for width in bounded.ARMS.values():
        mapped = model.shift @ dimension.linear_map(model.grid.fit, width)
        assert np.allclose(mapped, 0.5 * np.eye(width)[0], rtol=0.0, atol=1e-9)
    with refusal("RETAINED_INFORMATION_MISMATCH"):
        bounded.information_table(replace(model, shift=1.01 * model.shift))


def test_scores_match_the_accepted_arm_reset_by_epoch_and_ignore_the_sign(model):
    raw = bounded.raw_rows(model, bounded.latent_draws(model, "HOLD", 0, 3))
    rows = bounded.projected(model, raw)
    for name, width in bounded.ARMS.items():
        scores = bounded.score_rows(rows[..., :width])
        accepted = pilot.score_arm(model.grid.fit, pilot.Arm(name, width, "diagonal", False), raw, None)
        alone = bounded.score_rows(rows[[1], :, :width])
        mirrored = bounded.score_rows(-rows[..., :width])
        assert np.isneginf(scores[:, :64]).all() and np.isfinite(scores[:, 64:]).all()
        for other, expected in ((accepted, scores), (alone, scores[[1]]), (mirrored, scores)):
            assert np.allclose(other, expected, rtol=1e-9, atol=1e-9)


def test_the_clock_witness_refuses_early_scores_and_later_information():
    scores = np.where(np.arange(180) >= 64, 1.0, -np.inf)[None]
    bounded.check_clock(scores, scores)
    early, leaked = scores.copy(), scores.copy()
    early[0, 63], leaked[0, 79] = 0.0, 2.0
    for first, second in ((early, early), (scores, leaked)):
        with refusal("CLOCK_WITNESS_FAILED"):
            bounded.check_clock(first, second)


def test_cutoffs_use_strict_rank_488_of_512_and_ties_never_cross():
    paths = np.full((512, 180), -1.0)
    paths[:, :64], paths[:, 100] = -np.inf, np.random.default_rng(3).permutation(512)
    row = bounded.calibration_payload(dict(PCA8=paths))["arms"]["PCA8"]
    assert (row["cutoff"], row["rank"], row["cal_epochs"]) == (487.0, 488, 512)
    hold = bounded.hold_payload(dict(PCA8=paths), dict(PCA8=row["cutoff"]))["arms"]["PCA8"]
    assert (hold["epochs_alarmed"], hold["attained_risk"]) == (24, 24 / 512)
    tied = np.minimum(paths, 480.0)
    cutoff = bounded.calibration_payload(dict(PCA8=tied))["arms"]["PCA8"]["cutoff"]
    assert cutoff == 480.0 and not pilot.first_hits(tied, cutoff).any()
    with refusal("CAL_RANK_MISMATCH"):
        bounded.calibration_payload(dict(PCA8=paths[:511]))


def crossing(*ticks):
    """(3, 2, 180) scores that exceed one half only at the given one-based ticks, zero meaning never."""
    scores = np.zeros((3, 2, 180))
    for cell, tick in np.ndenumerate(np.array(ticks)):
        if tick:
            scores[(*cell, tick - 1)] = 1.0
    return scores


def test_signs_are_paired_inside_each_base_before_arms_are_compared():
    scores = {
        "PCA8": crossing((0, 70), (90, 70), (81, 70)), "PCA20": crossing((0, 70), (144, 70), (145, 70)),
        bounded.REFERENCE: crossing((0, 0), (81, 81), (81, 81))}
    payload = bounded.alternative_payload(scores, dict.fromkeys(scores, 0.5))
    arms, between = payload["arms"], payload["between_arms"]
    plus, late = arms["PCA8"]["outcomes"]["PLUS"], arms["PCA20"]["outcomes"]["MINUS"]
    assert (plus["useful"], plus["prealarm"], plus["useful_conditional_delay"]) == (1, 1, 10.0)
    assert (late["late"], late["mean_capped_loss"]) == (1, 64.0)
    assert arms["PCA8"]["outcomes"]["UNCHANGED"]["miss"] == 1
    means = [arms[name]["sign_paired_loss_minus_twin"]["mean_difference"] for name in scores]
    assert means == [-29.25, 0.0, -63.0]
    row = between["PCA20_MINUS_PCA8"]["sign_paired_loss"]
    assert (row["mean_difference"], row["larger"], row["equal"]) == (29.25, 1, 1)
    assert row["standard_error"] == pytest.approx(29.25)
    assert between["PCA8_MINUS_REFERENCE"]["sign_paired_loss"]["mean_difference"] == 33.75


def test_standard_errors_apply_the_design_effect_to_independent_units(monkeypatch):
    paths = np.zeros((8, 180))
    paths[:2, 100] = 1.0
    scores = {
        "PCA8": crossing((0, 70), (90, 70), (81, 70)), "PCA20": crossing((0, 70), (144, 70), (145, 70)),
        bounded.REFERENCE: crossing((0, 0), (81, 81), (81, 81))}
    assert bounded.DEFF == 1.0
    for deff in (1.0, 4.0):
        monkeypatch.setattr(bounded, "DEFF", deff)
        hold = bounded.hold_payload(dict(PCA8=paths), dict(PCA8=0.5))
        alternative = bounded.alternative_payload(scores, dict.fromkeys(scores, 0.5))
        assert hold["design_effect"] == dict(deff=deff, independent_unit="SIMULATED_HOLD_EPOCH")
        assert alternative["design_effect"] == dict(
            deff=deff, independent_unit="SIMULATED_ALT_BASE_WITH_SIGNS_AVERAGED")
        row = alternative["between_arms"]["PCA20_MINUS_PCA8"]["sign_paired_loss"]
        assert hold["arms"]["PCA8"]["standard_error"] == pytest.approx(np.sqrt(deff * 0.25 * 0.75 / 8))
        assert (row["backgrounds"], row["standard_error"]) == (2, pytest.approx(29.25 * np.sqrt(deff)))


def test_mean_readings_match_the_accepted_direction_replay(model):
    raw = bounded.raw_rows(model, bounded.latent_draws(model, "ALT", 0, 3))
    rows = bounded.projected(model, bounded.variant_copies(model, raw)[1])[..., :8]
    target = model.shift @ dimension.linear_map(model.grid.fit, 8)
    readings = bounded.mean_readings(rows, np.repeat(target[None], 3, axis=0))
    trace = dimension.causal_trace(rows)
    directions, gains = trace.directions[:, 80:144], trace.gains[:, 80:144]
    kept = gains > 0.0
    assert kept.any() and not kept.all() and np.allclose(readings[1], gains, rtol=1e-12, atol=1e-12)
    norms = np.linalg.norm(directions[kept], axis=-1) * np.linalg.norm(target)
    assert np.allclose(readings[2][kept], directions[kept] @ target / norms, rtol=1e-9, atol=1e-9)
    row = bounded.estimation_payload(dict(PCA8=readings))["arms"]["PCA8"]["16"]
    assert row["js_mean_norm"] < row["ordinary_mean_norm"]
    assert row["zero_gain_share"] == pytest.approx(1.0 - kept[..., 0].mean())


def test_train_and_ready_lineage_mismatches_are_refused(tmp_path, source):
    train, approved, reference = source
    levels, swapped = train.levels.copy(), (CODES[1], CODES[0], *CODES[2:])
    levels[5, 3] *= 1.01
    fitted = dict(reference["digests"]["fitted"], covariance="0" * 64)
    other = dict(reference, digests=dict(reference["digests"], fitted=fitted))
    for panel, contract, reason in (
            (replace(train, levels=levels), reference, "TRAIN_DERIVED_DIGEST_MISMATCH"),
            (train, other, "TRAIN_FITTED_DIGEST_MISMATCH"),
            (replace(train, codes=swapped), reference, "TRAIN_EXPOSURE_MISMATCH")):
        with refusal(reason):
            bounded.train_grid(panel, PROTOCOL, approved, contract)
    assert bounded.bound_ready(READY)[0] == RECORD["contract"]
    lineage = dict(RECORD["lineage"], native_contract_sha256="0" * 64)
    (tmp_path / "READY").write_text(json.dumps(dict(RECORD, lineage=lineage)))
    with refusal("READY_LINEAGE_MISMATCH"):
        bounded.bound_ready(tmp_path / "READY")


def test_inadmissible_covariances_are_refused(model):
    grid = model.grid
    deviations = grid.fit.deviations.copy()
    deviations[-1] = 0.0
    for change in (
            dict(rule=shared.FLOOR_RULE), dict(covariance=np.full((26, 26), np.nan)),
            dict(covariance=-grid.covariance), dict(fit=replace(grid.fit, deviations=deviations))):
        with refusal("COVARIANCE_INADMISSIBLE"):
            bounded.gaussian_model(replace(grid, **change))


def test_level_values_outside_train_are_never_parsed(tmp_path, monkeypatch):
    levels = {"2008-01-02": "1.5", "2010-12-31": "1.6", "2011-01-03": POISON, "2017-06-01": POISON}
    lines = ["CURRENCY,TIME_PERIOD,OBS_VALUE,OBS_STATUS", *(f"C00,{day},{level},A" for day, level in levels.items())]
    files = dict(ARCHIVE=gzip.compress("\n".join(lines).encode()), PROTOCOL=json.dumps(PROTOCOL).encode())
    for name, data in files.items():
        (tmp_path / name).write_bytes(data)
        monkeypatch.setattr(pilot, f"{name}_SHA256", hashlib.sha256(data).hexdigest())
    provenance = dict(
        archive_sha256=pilot.ARCHIVE_SHA256, protocol_sha256=pilot.PROTOCOL_SHA256, vintage=PROTOCOL["vintage"],
        manifest_sha256=PROTOCOL["manifest_sha256"], attribution=shared.ATTRIBUTION,
        code_sha256=shared.file_sha256(pilot.__file__))
    (tmp_path / "EXPOSURE").write_text(json.dumps(dict(schema=pilot.SCHEMA, provenance=provenance)))
    seen, original = [], pilot.classify
    monkeypatch.setattr(pilot, "classify", lambda level, status: seen.append(level) or original(level, status))
    args = Namespace(input=tmp_path / "ARCHIVE", protocol=tmp_path / "PROTOCOL", exposure=tmp_path / "EXPOSURE")
    reference = dict(provenance=dict(exposure_sha256=shared.file_sha256(args.exposure)))
    panel = bounded.load_panel(args, reference)[0]
    assert seen == ["1.5", "1.6"] and len(panel.sessions) == 770
    assert panel.counts["outside_analysis_window"] == 2
    with refusal("EXPOSURE_LINEAGE_MISMATCH"):
        bounded.load_panel(args, dict(provenance=dict(exposure_sha256="0" * 64)))


def nodes(value):
    """Every nested value of a parsed JSON document, containers included."""
    parts = value.values() if isinstance(value, dict) else value if isinstance(value, list) else ()
    return [value, *(node for part in parts for node in nodes(part))]


def test_outputs_are_bounded_labelled_and_free_of_private_values(source, model, completed):
    paths = list(completed[1].iterdir())
    assert {path.name for path in paths} == {f"{name}.json" for name in (
        "DESIGN", "WITNESS", "CALIBRATION", "CAL_RECEIPT", "HOLD", "ALT", "ESTIMATION", "STATUS")}
    assert all(path.stat().st_size < 32000 for path in paths)
    assert not any(re.search(r"(19|20)\d\d-\d\d-\d\d", path.read_text()) for path in paths)
    grid, fit = model.grid, model.grid.fit
    arrays = [fit.centre, fit.loadings, fit.deviations, grid.covariance, grid.shifts, model.factor, source[0].levels]
    for role, count in SMALL.items():
        latent = bounded.latent_draws(model, role, 0, count)
        arrays += [latent, bounded.raw_rows(model, latent)]
    private = set(np.concatenate([array.ravel() for array in arrays]).tolist()) - {0.0, 1.0}
    records = [json.loads(path.read_text()) for path in paths]
    found = nodes(records)
    published = {node for node in found if isinstance(node, float)}
    assert published and not private & published
    assert max(len(node) for node in found if isinstance(node, list)) <= 8
    for record in records:
        assert record["label"] == "FITTED_SYNTHETIC" and record["gates"] == dimension.GATES
    assert read(completed[1], "DESIGN")["ordinary_mean"]["operational_comparison"] == "UNAVAILABLE"


def test_internal_failures_expose_fixed_identifiers_only(tmp_path, monkeypatch, capsys, source):
    def broken(*_):
        raise RuntimeError(POISON)

    code, output = run(tmp_path, monkeypatch, source, broken)
    captured = capsys.readouterr()
    assert (code, captured.out, captured.err) == (4, "", f"{pilot.FAILED} TRAIN UNEXPECTED_FAILURE\n")
    assert [path.name for path in output.iterdir()] == ["STATUS.json"]
    assert POISON not in (output / "STATUS.json").read_text()
