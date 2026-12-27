"""C19 evidence matrix and two figures, read from three frozen synthetic pilot aggregates only.

Reading limits:
- A row is one stored ALT row beside the HOLD row of its own key. Nothing is simulated, pooled or interpolated.
- Arms at one nominal alpha differ in attained HOLD risk; no row or figure matches that risk or selects on it.
- Every target is a location change. The nuisance is present in HOLD and ALT alike and is never an ALT SHAPE target.
- C05 START: nuisance from day 1, mean shift from day 126. SYNCHRONOUS126: both from day 126.
- Line numbers count the header as line 1. Fields that a source does not publish stay missing.
"""
import argparse
import hashlib
import io
import json
import math
from itertools import product
from pathlib import Path

import pandas as pd
from matplotlib.figure import Figure

from experiments.dec26_ia_i24 import ENDPOINTS, RECALL, STYLES, same
from experiments.ia_day_figures import COUNTS, LOSS, RISK_LABEL, check_hold, guides, handle, mark, ordered, require
from experiments.pca_info_direction_figures import finish
from jepadrift.pipelines import save_fair_csv

CLOCK = dict(length=375, score_start=65, onset=126, useful_last=250, loss_cap=125)
PEER_CLOCK = dict(length="ticks", score_start="first_score_tick", onset="onset_tick", useful_last="useful_last_tick",
                  loss_cap="loss_cap")
ERRATUM = {"START": 1, "SYNCHRONOUS126": 126}
LEVELS, SHOWN_LEVEL = (0.025, 0.05), 0.05
POLICIES, SCOPES = ("LEGACY4", "WITH_SYNCHRONOUS126"), ("KNOWN_FAMILY", "BROAD")
CASES, CONDITIONS = tuple(ERRATUM), ("CLEAN", "PRIVATE_SCALE_X2")
SIGNS = ("pos", "neg")
RISK = {"risk": "hold_risk", "wilson_lower": "hold_wilson_lower", "wilson_upper": "hold_wilson_upper"}
OUTCOME = {"target": "target", "n_paths": "alt_n_paths", **same(*COUNTS, *RECALL, *LOSS)}
FLOW = [f"n_{stem}_{sign}" for stem in ("alarm", "no_alarm", "invalid") for sign in SIGNS]
STUDIES = {
    "C05": dict(
        commit="ec231a120f7c42e6418f03bda0a82a252cf0f93b", folder="c05_synchronous_pilot",
        path="results/dec27_ia/c05_synchronous_pilot", alt_table="OUTCOMES.csv",
        keys={"stratum": "case", "arm": "arm", "policy": "scope", "nominal_alpha": "nominal_alpha"},
        grid=(CASES, ("BANK_MARGINAL", "BANK_JOINT_FIXED", "BANK_JOINT_ROLLING"), POLICIES, LEVELS),
        keep=(dict(target=["NO_SHIFT"], stratum=CASES), dict(target=["MARKET"], stratum=CASES)),
        shared={**same("source", "calibration_scope", "binding_schedules", "decision", "cutoff", "attainable"), **RISK},
        hold={"source": "law", "calibration_scope": "scope_members", "binding_schedules": "binding_cells",
              "events": "hold_events", "actual_bases": "hold_n", **same("cutoff", "attainable"), **RISK},
        alt={**OUTCOME, "actual_bases": "alt_n_base", "plus_count_early": "prealarm_plus",
             "minus_count_early": "prealarm_minus", "plus_count_useful": "useful_plus",
             "minus_count_useful": "useful_minus"},
        need=(COUNTS, ())),
    "C14": dict(
        commit="1d8c46908e6c7c875b7b55ad2b0a643609d8fb07", folder="c14_calibration_scope_pilot",
        path="results/dec27_ia/c14_calibration_scope_pilot", alt_table="ALT.csv",
        keys={"background": "law", "stratum": "case", "arm": "arm", "scope": "scope", "nominal_alpha": "nominal_alpha"},
        grid=(("GAUSSIAN", "GARCH_T7"), ("CLEAN", "QUARTER_X2"), ("C02_IDENTITY", "C02_DIAGONAL", "C02_FULL"), SCOPES,
              (0.01, *LEVELS)),
        keep=({}, {}),
        shared={**same("family_access", "applies_to", "n_binding", "binding_cells", "cutoff", "attainable", "n_hold"),
                "risk": "hold_risk", "false_alarms": "hold_false_alarms"},
        hold={"family_access": "cutoff_access", "applies_to": "scope_members", "false_alarms": "hold_events",
              "n_hold": "hold_n", **same("binding_cells", "cutoff", "attainable"), **RISK},
        alt={**OUTCOME, "n_base": "alt_n_base", "prealarm_total_plus": "prealarm_plus",
             "prealarm_total_minus": "prealarm_minus", "useful_recall_total_plus": "useful_plus",
             "useful_recall_total_minus": "useful_minus"},
        need=(COUNTS, ())),
    "B03": dict(
        commit="8c64363a87a18f40e72b32b8f405db9809840d69", path="peer_b03", alt_table="ALT.csv",
        keys={"view": "representation", "detector": "arm", "condition": "case", "alpha": "nominal_alpha"},
        grid=(("JEPA", "RECONSTRUCTION", "SHUFFLED_JEPA", "PCA"), ("MEAN_BANK", "RAW_LR_JS", "DIAGONAL_LR_JS"),
              CONDITIONS, LEVELS),
        keep=(dict(record=["ARM"], role=["HOLD"], target=["NONE"], status=["COMPLETE"]),
              dict(record=["ARM"], role=["ALT"], target=["MEAN"], status=["COMPLETE"])),
        shared=same("seal_sha256", "cell", "world_id", "init_id", "windows", "state_sha256", "transform_sha256",
                    "rank_level", "n_cal", "boundary", "stratum_boundary", "binding_strata", "hold_risk_base_any",
                    "hold_risk_sign_mean"),
        hold={"cell": "law", "boundary": "cutoff", "binding_strata": "binding_cells", "n_alarm_any": "hold_events",
              "n_base": "hold_n", "hold_risk_base_any": "hold_risk", "n_alarm_pos": "hold_events_plus",
              "n_alarm_neg": "hold_events_minus"},
        alt={"target": "target", "n_base": "alt_n_base", "n_prealarm_pos": "prealarm_plus",
             "n_prealarm_neg": "prealarm_minus", "n_useful_pos": "useful_plus", "n_useful_neg": "useful_minus",
             "useful_recall": RECALL[0], "mean_loss": LOSS[0]},
        need=(FLOW, (*FLOW, "n_late_pos", "n_late_neg", "hold_csv_sha256")))}
IDENTITY = ("study", "law", "case", "representation", "arm", "scope", "nominal_alpha")
COLUMNS = (
    "row_id", *IDENTITY, "data_scope", "native_replay", "target_class", "target", "mean_shift_first_day",
    "null_nuisance", "nuisance_first_day", "nuisance_timing", "input_access", "cutoff_access", "scope_members", "cutoff",
    "attainable", "binding_cells", "cutoff_reference", "hold_unit", "hold_events", "hold_n", *RISK.values(),
    "hold_events_plus", "hold_events_minus", "alt_n_base", "alt_n_paths", *COUNTS, "prealarm_plus", "prealarm_minus",
    "useful_plus", "useful_minus", *RECALL, *LOSS, "endpoint", "risk_reading", "source_commit", "hold_table", "hold_line",
    "hold_sha256", "alt_table", "alt_line", "alt_sha256", "sha256_pin")
READING = dict(
    data_scope="SYNTHETIC_PILOT_ONLY", native_replay="UNRESOLVED_NO_NATIVE_ROW", target_class="LOC",
    endpoint="FIRST_HIT_USEFUL_DAYS_126_TO_250_LOSS_CAP_125",
    risk_reading="COMMON_NOMINAL_ALPHA_NOT_MATCHED_ATTAINED_RISK")
MEASURED = ["cutoff", "binding_cells", "hold_events", "hold_n", *RISK.values(), *COUNTS, "prealarm_plus",
            "prealarm_minus", "useful_plus", "useful_minus", *RECALL, *LOSS]
SIZES = (8, 6.5, 5)


def parse(data):
    """Table of CSV bytes with exact floats; only NaN and empty cells are missing."""
    return pd.read_csv(io.BytesIO(data), float_precision="round_trip", keep_default_na=False, na_values=["NaN", ""])


def pins(path):
    """{file name: digest} of one sha256sum manifest."""
    pairs = [line.split(maxsplit=1) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    found = {Path(name.strip().lstrip("*")).name: digest.lower() for digest, name in pairs}
    require(len(found) == len(pairs), f"{path}: a file is pinned twice")
    return found


def fetch(folder, names, manifest=None):
    """{name: (bytes, SHA-256)} of local files; with a manifest every file must match its pin."""
    files, pinned = {}, pins(manifest) if manifest else {}
    for name in names:
        data = (folder / name).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        require(manifest is None or pinned.get(name) == digest,
                f"{folder / name}: SHA-256 {digest} is not the pinned {pinned.get(name)}")
        files[name] = data, digest
    return files


def select(data, name, spec, keep, columns):
    """{key: record} of the declared rows with file line numbers; the keys must be exactly the declared grid."""
    table, keys = parse(data), list(spec["keys"])
    missing = [column for column in (*keep, *keys, *columns) if column not in table.columns]
    require(not missing, f"{name}: missing columns {missing}")
    table = table.assign(source_line=range(2, len(table) + 2))
    for column, values in keep.items():
        table = table[table[column].isin(values)]
    found = list(table[keys].itertuples(index=False, name=None))
    require(len(set(found)) == len(found), f"{name}: duplicate keys")
    wrong = sorted(set(found) ^ set(product(*spec["grid"])), key=str)
    require(not wrong, f"{name}: missing or undeclared keys {wrong}")
    return dict(zip(found, table.to_dict("records")))


def check(record, null):
    """Denominators, first-hit counts, signs, attained risk and intervals of one normalized row must agree."""
    paths, counts = record["alt_n_paths"], [record[name] for name in COUNTS]
    signs = [[record[f"{name}_{sign}"] for sign in ("plus", "minus")] for name in ("prealarm", "useful")]
    spans = [[record[name] for name in names] for names in (list(RISK.values()), RECALL, LOSS)]
    valid = (record["hold_risk"] == record["hold_events"] / record["hold_n"]
             and record["attainable"] == math.isfinite(record["cutoff"])
             and paths == 2 * record["alt_n_base"] > 0 and sum(counts) == paths
             and [sum(pair) for pair in signs] == counts[:2]
             and all(sum(sides) <= record["alt_n_base"] for sides in zip(*signs))
             and record[RECALL[0]] == record["count_useful"] / paths and 0 < record[LOSS[0]] <= CLOCK["loss_cap"]
             and all(all(map(math.isnan, span[1:])) if record["study"] == "B03" else ordered(*span) for span in spans))
    require(valid, f"{record['row_id']}: denominators, counts, risk or intervals are invalid")
    if "count_absent" in null:
        check_hold({record["row_id"]: {**null, "events": record["hold_events"], "n_hold": record["hold_n"]}},
                   record["hold_table"])


def compose(study, files, detail):
    """Normalized rows of one study; HOLD and ALT must hold the same keys and repeat the same shared values."""
    spec, records = STUDIES[study], []
    tables, shared = ("HOLD.csv", spec["alt_table"]), spec["shared"]
    columns = ((*spec["hold"], *shared, *spec["need"][0]), (*spec["alt"], *shared.values(), *spec["need"][1]))
    hold, alt = (select(files[name][0], f"{study} {name}", spec, keep, names)
                 for name, keep, names in zip(tables, spec["keep"], columns))
    for key in product(*spec["grid"]):
        null, row = hold[key], alt[key]
        wrong = [name for name, other in shared.items() if null[name] != row[other]]
        require(not wrong, f"{study}: HOLD and ALT disagree on {wrong} at {key}")
        record = {**dict.fromkeys(COLUMNS, math.nan), **READING, "study": study, "source_commit": spec["commit"]}
        record.update({out: null[name] for name, out in {**spec["keys"], **spec["hold"]}.items()})
        record.update({out: row[name] for name, out in spec["alt"].items()})
        for side, name, source in zip(("hold", "alt"), tables, (null, row)):
            record.update({f"{side}_table": f"{spec['path']}/{name}", f"{side}_line": source["source_line"],
                           f"{side}_sha256": files[name][1]})
        record["cutoff_reference"] = f"{record['hold_table']}:{record['hold_line']}"
        record.update(detail(null, row))
        record["row_id"] = ";".join(f"{name}={record[name]}" for name in IDENTITY)
        check(record, null)
        records.append(record)
    return records


def check_clock(clock, source):
    """The pilot must use the common first-hit clock."""
    require({name: clock.get(name) for name in CLOCK} == CLOCK, f"{source}: the first-hit clock is not {CLOCK}")


def timing(step, shift):
    """Nuisance and mean-shift days of one condition, both read from its design."""
    null = step["factor"] == 1
    return dict(null_nuisance="NONE" if null else f"{step['shape']}_SCALE_X{step['factor']:g}_ON_{step['support']}",
                nuisance_first_day=math.nan if null else step["day"], mean_shift_first_day=shift,
                nuisance_timing="NO_NUISANCE" if null else "STATED_IN_DESIGN")


def schur_rows(results):
    """C05 MARKET rows of START and SYNCHRONOUS126 under both calibration policies."""
    folder = results / STUDIES["C05"]["folder"]
    files = fetch(folder, ("HOLD.csv", "OUTCOMES.csv", "DESIGN.json"))
    design = json.loads(files["DESIGN.json"][0])
    check_clock(design["clock"], folder)
    cells, shift = design["schedules"]["cells"], design["targets"]["first_shift_day"]
    days = {case: cells[case]["nuisance"]["day"] for case in CASES}
    require(days == ERRATUM and shift == CLOCK["onset"], f"{folder}: nuisance or mean days differ from the erratum")
    labels = dict(representation="CANONICAL_ROWS", input_access=design["score"]["access"],
                  cutoff_access="ONE_COMPOSITE_CUTOFF_WITHOUT_SCHEDULE_LABEL", hold_unit="ONE_NULL_PATH_PER_BASE",
                  sha256_pin="NONE_PUBLISHED_COMMIT_ONLY")
    return compose("C05", files, lambda null, row: {**labels, **timing(cells[null["stratum"]]["nuisance"], shift)})


def scope_rows(results):
    """All C14 rows under both calibration scopes; the files must match the published SHA256SUMS."""
    folder = results / STUDIES["C14"]["folder"]
    files = fetch(folder, ("HOLD.csv", "ALT.csv", "DESIGN.json"), folder / "SHA256SUMS")
    design = json.loads(files["DESIGN.json"][0])
    check_clock(design["clock"], folder)
    strata, shift = design["strata"], design["target"]["first_day"]
    labels = dict(representation="CANONICAL_ROWS", input_access=design["score"], hold_unit="ONE_NULL_PATH_PER_BASE",
                  sha256_pin="PUBLISHED_SHA256SUMS")
    return compose("C14", files, lambda null, row: {**labels, **timing(strata[null["stratum"]]["nuisance"], shift)})


def peer_rows(peer, manifest):
    """All B03 ARM rows; HOLD, ALT and SEAL must match the peer manifest and each other."""
    files = fetch(peer, ("HOLD.csv", "ALT.csv", "SEAL.json"), manifest)
    seal = json.loads(files["SEAL.json"][0])
    design, grid = seal["design"], STUDIES["B03"]["grid"]
    check_clock({name: design["clock"][other] for name, other in PEER_CLOCK.items()}, peer)
    cuts = {(entry["view"], entry["detector"], entry["cut"]["alpha"]): (index, entry["cut"])
            for index, entry in enumerate(seal["cuts"])}
    complete = len(cuts) == len(seal["cuts"]) and set(cuts) == set(product(grid[0], grid[1], LEVELS))
    require(complete and tuple(design["strata"]) == CONDITIONS, f"{peer}: SEAL cutoffs are missing or duplicate")
    labels = dict(
        scope="SEALED_COMPOSITE", scope_members="+".join(CONDITIONS), hold_unit="ANY_OF_TWO_SIGN_LAYOUTS_PER_BASE",
        input_access="FROZEN_VIEW_CODES_WITH_DIAGONAL_TRANSFORM_FROM_NORM_ROLE",
        cutoff_access="ONE_COMPOSITE_CUTOFF_WITHOUT_CONDITION_LABEL", sha256_pin="PEER_MANIFEST_ARGUMENT",
        mean_shift_first_day=design["clock"]["onset_tick"])

    def detail(null, row):
        index, cut = cuts[null["view"], null["detector"], null["alpha"]]
        sealed = (cut["boundary"], cut["rank_level"], cut["n_base"], cut["stratum_boundaries"][null["condition"]],
                  cut["binding"], seal["seal_sha256"])
        stored = (null["boundary"], null["rank_level"], null["n_cal"], null["stratum_boundary"],
                  null["binding_strata"].split(), null["seal_sha256"])
        require(sealed == stored, f"{peer}: SEAL and HOLD disagree on cut {index}")
        require(row["hold_csv_sha256"] == files["HOLD.csv"][1], f"{peer}: ALT names another HOLD.csv digest")
        alarms = [null[f"n_alarm_{sign}"] for sign in SIGNS]
        valid = (all(side[f"n_alarm_{sign}"] + side[f"n_no_alarm_{sign}"] == side["n_base"]
                     and side[f"n_invalid_{sign}"] == 0 for side in (null, row) for sign in SIGNS)
                 and max(alarms) <= null["n_alarm_any"] <= sum(alarms)
                 and null["hold_risk_sign_mean"] == sum(alarms) / (2 * null["n_base"]))
        require(valid, f"{peer}: signed alarm counts are invalid on cut {index}")
        clean = null["condition"] == "CLEAN"
        counts = {name: sum(row[f"n_{stem}_{sign}"] for sign in SIGNS)
                  for name, stem in zip(COUNTS, ("prealarm", "useful", "late", "no_alarm"))}
        return {**labels, **counts, "attainable": math.isfinite(null["boundary"]), "alt_n_paths": 2 * row["n_base"],
                "null_nuisance": "NONE" if clean else null["condition"],
                "nuisance_timing": "NO_NUISANCE" if clean else "NOT_STATED_IN_PEER_FILES",
                "cutoff_reference": f"{STUDIES['B03']['path']}/SEAL.json#cuts[{index}]"}

    return compose("B03", files, detail)


def build(results, peer, manifest):
    """The evidence matrix of the three studies, one row per declared cell."""
    table = pd.DataFrame([*schur_rows(results), *scope_rows(results), *peer_rows(peer, manifest)], columns=list(COLUMNS))
    require(table["row_id"].is_unique, "a matrix row is duplicated")
    return table


def panel_figure(rows, endpoints, column, faces, title, caption):
    """Stored endpoints against attained HOLD risk; colour and shape give the arm, the face gives the split value."""
    arms = list(rows["arm"].drop_duplicates())
    panels = list(rows[["law", "case"]].drop_duplicates().itertuples(index=False, name=None))
    complete = (len(arms) == len(STYLES) and len(rows) == len(panels) * len(arms) * len(faces)
                and rows[column].isin(list(faces)).all() and not rows.duplicated(["law", "case", "arm", column]).any())
    require(complete, f"{title}: need every arm at every displayed {column} in every panel")
    figure = Figure(figsize=(2.9 * len(panels) + 2.8, 3 * len(endpoints) + 1.6), layout="constrained")
    axes = figure.subplots(len(endpoints), len(panels), sharex=True, sharey="row", squeeze=False)
    for (names, label), line in zip(endpoints, axes):
        for (law, case), axis in zip(panels, line):
            cells = rows[(rows["law"] == law) & (rows["case"] == case)].set_index([column, "arm"])
            for level in sorted(rows["nominal_alpha"].unique()):
                axis.axvline(level, color="0.5", linestyle=":", linewidth=1.2)
            for face, (arm, style, size) in product(faces, zip(arms, STYLES, SIZES)):
                cell, filled = cells.loc[(face, arm)], face == next(iter(faces))
                mark(axis, cell["hold_risk"], cell[names[0]], (*style, filled),
                     (cell["hold_wilson_lower"], cell["hold_wilson_upper"]), (cell[names[1]], cell[names[2]]))
                axis.lines[-1].set_markersize(size + 3 * filled)
            axis.set(xlabel=RISK_LABEL, ylabel=label)
            axis.xaxis.label.set_size(8)
            axis.margins(y=.15)
            axis.grid(alpha=.25)
            axis.label_outer()
    for (law, case), axis in zip(panels, axes[0]):
        cell = rows[(rows["law"] == law) & (rows["case"] == case)].iloc[0]
        nuisance = ("no nuisance" if cell["nuisance_timing"] == "NO_NUISANCE"
                    else f"nuisance from day {cell['nuisance_first_day']:g}")
        axis.set_title(f"{law}, {case}\n{nuisance}\nmean shift from day {cell['mean_shift_first_day']:g}", fontsize=9)
    handles = [handle(arm, *style) for arm, style in zip(arms, STYLES)]
    handles += [handle(text, marker="o", face=None if place == 0 else "white")
                for place, text in enumerate(faces.values())]
    handles += [*guides(), handle("Nominal level", "0.5", linestyle=":")]
    bases, paths, nulls = ("/".join(f"{size:.0f}" for size in rows[name].drop_duplicates())
                           for name in ("alt_n_base", "alt_n_paths", "hold_n"))
    levels = " and ".join(f"{level:g}" for level in sorted(rows["nominal_alpha"].unique()))
    return finish(figure, title, handles,
                  f"{caption} The horizontal axis gives observed HOLD risk at nominal CAL level {levels}, "
                  f"from {nulls} null paths of the panel's own condition. Endpoints use {bases} ALT bases, {paths} "
                  "signed paths. Where one arm's two markers coincide, the open one lies inside the filled one. "
                  "Intervals condition on the realized FIT and cutoffs. Exact values are in the evidence matrix. "
                  "Synthetic data only; transport to native data is unresolved.")


def figures(table):
    """{file stem: Figure} of the C05 MARKET timing and the C14 scope effects, from the exported matrix."""
    schur, keys = table[table["study"] == "C05"], ["case", "arm", "nominal_alpha"]
    shown, other = (schur[schur["scope"] == scope] for scope in POLICIES)
    require(shown.set_index(keys)[MEASURED].equals(other.set_index(keys)[MEASURED]),
            "C05: the two calibration policies differ, so one policy cannot stand for both")
    binding = "/".join(shown["binding_cells"].drop_duplicates())
    scopes = table[(table["study"] == "C14") & (table["nominal_alpha"] == SHOWN_LEVEL)]
    return dict(
        c05_market_timing=panel_figure(
            shown, ENDPOINTS, "nominal_alpha", {0.05: "CAL nominal 0.05", 0.025: "CAL nominal 0.025"},
            "C05 Schur banks, MARKET location shift",
            f"{POLICIES[0]} calibration policy. {POLICIES[1]} gives equal cutoffs, risks and outcomes here because "
            f"{binding} sets every cutoff under both."),
        c14_scope_effects=panel_figure(
            scopes, ENDPOINTS[:1], "scope", {SCOPES[0]: "Known-family cutoff", SCOPES[1]: "Broad cutoff"},
            "C14 calibration scope, sparse location shift, K = 20",
            "All arms under both scopes; the matrix keeps the other nominal levels."))


def main(argv=None):
    """Command-line entry point: write the matrix and the two figures to a new directory."""
    parser = argparse.ArgumentParser(description="C19 evidence matrix and figures from frozen local aggregates.")
    parser.add_argument("--results", type=Path, required=True, help="campaign root holding the C05 and C14 folders")
    parser.add_argument("--peer", type=Path, required=True, help="local folder holding the B03 HOLD, ALT and SEAL files")
    parser.add_argument("--peer-sha256", type=Path, required=True,
                        help="sha256sum manifest of the three peer files, made at the pinned peer commit")
    parser.add_argument("--output", type=Path, required=True, help="new directory for the matrix and the figures")
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error("need a new output directory")
    buffer = io.StringIO()
    save_fair_csv(build(args.results, args.peer, args.peer_sha256), buffer)
    drawn = figures(parse(buffer.getvalue().encode()))
    args.output.mkdir(parents=True)
    (args.output / "EVIDENCE.csv").write_text(buffer.getvalue(), encoding="utf-8")
    for (stem, figure), suffix in product(drawn.items(), (".png", ".pdf")):
        figure.savefig(args.output / f"{stem}{suffix}", dpi=200)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
