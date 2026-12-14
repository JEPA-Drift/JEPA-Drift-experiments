import argparse
import itertools
import json
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from experiments import jepa_g1_explore as candidate, jepa_gaussian_data as history, pca_info_online as pio
from jepadrift.jepa import ca_tjepa, gaussian_adapter as legacy, jr_gaussian as historical


def read(design, filename):
    return pd.read_csv(design / filename, float_precision="round_trip")


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def selected_rows(table, data, network, variant):
    return table[(table.data_id == data) & (table.network_seed == network) & (table.variant == variant)]


def recompute_geometry(net, rows, prep, bank, table):
    full = historical.extract(net, rows, prep, mode="full")
    obs = full["odd"]
    raw_scale = np.maximum(np.abs(full["even"] + obs), np.abs(full["even"] - obs))
    context = historical.extract(net, rows, prep, mode="context", mask=bank.masks[0])["z"]
    maximum = 0.
    for view, z, raw in (("FULL_ODD", obs, raw_scale), ("CONTEXT_1", context, context)):
        row = table[table.view == view].iloc[0]
        floor = np.maximum(1e-8, 4 * 2.0**-24 * np.max(np.abs(raw), axis=0))
        result = historical.geometry(z, floor)
        require(result["status"] == row.view_status, (view, result["status"], row.view_status))
        np.testing.assert_allclose(floor, json.loads(row.raw_floor), atol=1e-12, rtol=1e-6)
        np.testing.assert_allclose(result["C"]["eig"], json.loads(row.C_eig), atol=1e-8, rtol=1e-6)
        if "R" in result:
            np.testing.assert_allclose(result["R"]["rankme"], row.R_rankme, atol=1e-6, rtol=1e-6)
            reference, published = result["R"]["eig"], np.asarray(json.loads(row.R_eig))
            maximum = max(maximum, float(np.max(np.abs(reference - published))))
            np.testing.assert_allclose(reference, published, atol=1e-6, rtol=1e-6)
    return maximum


def report_values(design, inventory, test, geometry, summary):
    keys = ["data_id", "network_seed", "variant"]
    geometry = geometry[geometry.split == "TEST"]
    worst = geometry.groupby(keys).agg(participation=("participation_over_d", "min"),
                                       rankme=("rankme_over_d", "min"), condition=("R_cond", "max"),
                                       scale=("min_sd_over_floor", "min")).reset_index()
    index = inventory.merge(test[[*keys, "predictive_score", "views_pass", "G0", "G1", "G2", "G3"]],
                            on=keys, how="left").merge(worst, on=keys, how="left")
    new = summary[summary.experiment == "E1"].pivot(index=keys, columns="family", values="mean").reset_index()
    index = index.merge(new, on=keys, how="left")
    measured = index.dropna(subset=["views_pass"])
    columns = ["predictive_score", "views_pass", "participation", "rankme", "condition", "scale",
               *history.FAMILIES, "EQUAL_FAMILY"]
    contrasts = pd.DataFrame()
    if len(measured):
        small = measured[measured.variant == "XG1_C004"].set_index(["data_id", "network_seed"])[columns]
        large = measured[measured.variant == "XG1_C040"].set_index(["data_id", "network_seed"])[columns]
        contrasts = (large - small).groupby("data_id").agg(["count", "mean", "min", "max"])
        contrasts.columns = ["_".join(field) for field in contrasts.columns]
        contrasts = contrasts.reset_index()
    differences = read(design, "paired_comparisons.csv")
    references = (differences.groupby(["data_id", "variant", "reference", "family"]).difference
                  .agg(["count", "mean", "min", "max"]).reset_index())
    E0 = summary[summary.experiment == "E0"].pivot(index=["network_seed", "epoch"], columns="family", values="mean")
    E0 = E0.reset_index()
    historical_range = summary[summary.experiment == "E0"].groupby("family")["mean"].agg(["min", "mean", "max"])
    historical_range = historical_range.reset_index()
    model_means = (summary[summary.experiment == "E1"].groupby(["variant", "family"])["mean"]
                   .agg(["count", "mean", "min", "max"]).reset_index())
    return {key: json.loads(table.to_json(orient="records", double_precision=15))
            for key, table in (("fit_table", index), ("contrasts", contrasts), ("references", references), ("E0", E0),
                               ("E0_range", historical_range), ("model_means", model_means))}


def plot_historical_geometry(design):
    """Draw the historical nine-view spectra from the exported diagnostics."""
    import matplotlib.pyplot as plt

    source = design / "historical_geometry.csv"
    if not source.is_file():
        return None
    table = pd.read_csv(source, float_precision="round_trip")
    if table.empty:
        return None
    rankme = table.groupby("view")["rankme_over_d"].median().dropna()
    if rankme.empty:
        return None
    worst = rankme.idxmin()
    fig, axis = plt.subplots(figsize=(8, 5))
    for view, rows in table.groupby("view", sort=False):
        arrays = [json.loads(value) for value in rows.R_eig.dropna()]
        if arrays:
            axis.plot(range(1, 9), np.median(arrays, axis=0), marker=".",
                      linewidth=2.8 if view == worst else 1.1, label=view)
    axis.set(xlabel="Rang de la valeur propre", ylabel="Valeur propre médiane de la corrélation")
    axis.legend(ncols=3, fontsize=8)
    fig.suptitle("EXPLORATORY_NOT_CONFIRMATORY")
    fig.tight_layout()
    target = candidate.ROOT / "figures/jepa_g1_explore" / design.name
    for suffix in ("png", "pdf"):
        candidate.atomic(target / f"historical_geometry_spectra.{suffix}",
                         lambda path: fig.savefig(path, format=suffix, dpi=180))
    plt.close(fig)
    return {"worst_view": worst, "median_rankme_over_d": float(rankme.loc[worst])}


def audit(design):
    config = candidate.numeric_guard(design)
    ca_tjepa.configure()
    torch.set_num_interop_threads(1)
    inventory = read(design, "fit_inventory.csv")
    test = read(design, "test_metrics.csv")
    train = read(design, "training_metrics.csv")
    geometry = read(design, "geometry_by_view.csv")
    info = read(design, "information_retention.csv")
    summary = read(design, "family_summary.csv")
    keys = ["data_id", "network_seed", "variant"]
    registered = [(r["data_id"], r["network_seed"], r["variant"]) for r in candidate.identities(config)]
    require(list(inventory[keys].itertuples(index=False, name=None)) == registered, "fit identities")
    require(not train.duplicated([*keys, "epoch"]).any(), "duplicate training epochs")
    require(not geometry.duplicated([*keys, "split", "epoch", "view"]).any(), "duplicate geometry rows")
    require((geometry.groupby([*keys, "split", "epoch"]).size() == 9).all(), "geometry views")
    require(not test.duplicated(keys).any(), "duplicate TEST fits")
    require(len(train) == inventory.epochs.sum(), "epoch inventory mismatch")
    require(set(test.epoch) <= {200}, "TEST endpoint")
    require((test.groupby(["data_id", "network_seed"]).size() == 2).all(), "TEST pair completeness")
    require(not info.duplicated(["experiment", *keys, "epoch", "family", "direction_id"]).any(),
            "duplicate information directions")
    np.testing.assert_allclose(info.I_X, .25, atol=1e-10, rtol=0.)
    np.testing.assert_allclose(info[info.variant == "RAW_X"].retention, 1., atol=1e-8, rtol=0.)
    dirs = {json.loads(path.read_text())["directions_sha256"] for path in (design / "evaluations").glob("pair-*.json")}
    require(len(dirs) <= 1, "direction cohort differs by pair")
    ix = ["data_id", "network_seed", "epoch"]
    four = train[train.variant == "XG1_C004"].set_index(ix).sort_index()
    forty = train[train.variant == "XG1_C040"].set_index(ix).sort_index()
    joint = four.index.intersection(forty.index)
    for field in ("order_sha256", "mask_sha256"):
        pd.testing.assert_series_equal(four.loc[joint, field], forty.loc[joint, field])
    require(info.retention.between(-1e-8, 1 + 1e-8).all(), "retention bounds")
    np.testing.assert_allclose(info.I_Z, info.I_X * info.retention, atol=1e-12, rtol=0.)
    group = ["experiment", *keys, "epoch"]
    means = info.groupby([*group, "family"], dropna=False).retention.mean().sort_index()
    witness = summary[summary.family != "EQUAL_FAMILY"].set_index([*group, "family"])["mean"].sort_index()
    pd.testing.assert_index_equal(means.index, witness.index)
    np.testing.assert_allclose(means, witness, atol=1e-12, rtol=0.)
    equal = means.groupby(level=list(range(len(group))), dropna=False).mean().sort_index()
    witness = summary[summary.family == "EQUAL_FAMILY"].set_index(group)["mean"].sort_index()
    pd.testing.assert_index_equal(equal.index, witness.index)
    np.testing.assert_allclose(equal, witness, atol=1e-12, rtol=0.)
    complete = list(test.groupby(["data_id", "network_seed"], sort=False).groups)
    selected = set(complete[:1] + complete[-1:])
    sensitive = info[(info.experiment == "E1") & (info.numeric_status != "STABLE")]
    selected.update(zip(sensitive.data_id, sensitive.network_seed))
    V, lam = history.population(config["input_dim"])
    require(np.linalg.norm(V.T @ V - np.eye(len(lam)), ord=np.inf) <= 1e-12, "non-orthonormal population frame")
    covariance = (V * lam) @ V.T
    generator = candidate.rng(config, "EVALUATION", "directions")
    shifts = {}
    counts = {}
    for family in history.FAMILIES:
        support = pio.DRIFT_FAMILIES[family][1]
        draws = (generator.standard_normal((256, len(history.ELIGIBLE))) if support is None else
                 list(itertools.product((-1., 1.), repeat=len(support))))
        shifts[family] = pio.population_drift(V, lam, history.APPLICATION, list(history.ELIGIBLE),
                                              family, .25, draws)["delta"]
        counts[family] = len(draws)
    for name, count in counts.items():
        delta = shifts[name]
        raw_kl = .5 * np.sum(delta * np.linalg.solve(covariance, delta.T).T, axis=1)
        np.testing.assert_allclose(raw_kl, .25, atol=1e-10, rtol=0.)
        subset = info[info.family == name]
        require((subset.groupby(group, dropna=False).size() == count).all(), (name, count))
    maximum_kl_error, maximum_geometry_error = 0., 0.
    models = []
    for data, seed in sorted(selected):
        data, seed = int(data), int(seed)
        train_rows = candidate.panel(config, "E1", data, "TRAIN")
        test_rows = candidate.panel(config, "E1", data, "TEST")
        opts = candidate.options(config, "E1", data, seed)
        net, prep, anchors, _, _ = candidate.context(train_rows, opts)
        scales, loading = prep
        for variant in config["variants"]:
            inventory_row = selected_rows(inventory, data, seed, variant).iloc[0]
            directory = candidate.fit_directory(design, dict(data_id=data, network_seed=seed, variant=variant))
            checkpoint = directory / "weight-200.pt"
            require(candidate.sha(checkpoint) == inventory_row.checkpoint_sha, (data, seed, variant, "snapshot"))
            state = torch.load(checkpoint, map_location="cpu", weights_only=True)
            historical._checkpoint_model(net, state["model"])
            require(state["epoch"] == 200 and state["journal_sha256"] == candidate.sha(directory / "epoch-200.json"),
                    (data, seed, variant, "epoch binding"))
            weight = net.online.weight.detach().double().numpy()
            linear = (weight - np.outer(weight @ loading, loading) / (loading @ loading + legacy.LAMBDA_F)) / scales
            for batch in (1, 64):
                for sign in (-1, 1):
                    raw = sign * test_rows[:64]
                    odd = historical.extract(net, raw, prep, mode="full", batch_days=batch)["odd"]
                    np.testing.assert_allclose(odd, raw @ linear.T, atol=1e-6, rtol=1e-5)
            projected_covariance = linear @ covariance @ linear.T
            singular = np.linalg.svd((linear @ V) * np.sqrt(lam), compute_uv=False)
            check_ranks = [int(np.sum(singular > tol * singular[0])) for tol in (1e-12, 1e-10, 1e-14)]
            rows = selected_rows(info[info.experiment == "E1"], data, seed, variant)
            for family, delta in shifts.items():
                reference = rows[rows.family == family].sort_values("direction_id")
                for field, rank in zip(("rank", "rank_at_1e_10", "rank_at_1e_14"), check_ranks, strict=True):
                    require((reference[field] == rank).all(), (field, rank))
                if len(set(check_ranks)) > 1:
                    require((reference.numeric_status == "NUMERICALLY_SENSITIVE").all(), check_ranks)
                projected = delta @ linear.T
                try:
                    solved = np.linalg.solve(projected_covariance, projected.T).T
                except np.linalg.LinAlgError:
                    solved = projected @ np.linalg.pinv(projected_covariance, hermitian=True, rcond=1e-14)
                expected = .5 * np.sum(projected * solved, axis=1)
                maximum_kl_error = max(maximum_kl_error, float(np.max(np.abs(reference.I_Z - expected))))
                np.testing.assert_allclose(reference.I_Z, expected, atol=1e-10, rtol=0.)
            layout = selected_rows(geometry[geometry.split == "TEST"], data, seed, variant)
            maximum_geometry_error = max(maximum_geometry_error,
                                         recompute_geometry(net, test_rows, prep, anchors.bank, layout))
            models.append(dict(data_id=data, network_seed=seed, variant=variant, checkpoint_sha=inventory_row.checkpoint_sha))
    return {"selected_models": models, "information_rows_checked": len(info), "geometry_rows_checked": len(geometry),
            "fit_count": len(inventory), "fit_complete": int((inventory.status == "FIT_COMPLETE").sum()),
            "max_kl_error": maximum_kl_error if models else None, "max_geometry_error": maximum_geometry_error if models else None,
            "sensitive_directions": int((info.numeric_status == "NUMERICALLY_SENSITIVE").sum()),
            "paired_epoch_digests_checked": len(joint), "direction_digests": sorted(dirs),
            "scope": "FIRST_LAST_COMPLETE_PAIRS_AND_SENSITIVE", "status": "EXPLORATORY_NOT_CONFIRMATORY",
            "report": report_values(design, inventory, test, geometry, summary),
            "historical_spectra": plot_historical_geometry(design)}


def add_recorded_incident(design):
    lineage_path = design / "lineage.json"
    if not lineage_path.is_file():
        return
    table_path = design / "issues.csv"
    table = pd.read_csv(table_path, float_precision="round_trip")
    key = "EVALUATOR_INIT_BEFORE_TEST"
    if key not in set(table.code):
        lineage = json.loads(lineage_path.read_text())
        rows = table.astype(object).where(table.notna(), None).to_dict(orient="records")
        rows.append({"code": key, "detail": f"{lineage['failed_invocation']}: corrected before opening TEST"})
        candidate.flat_csv(table_path, rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--design", required=True, type=Path)
    design = parser.parse_args().design
    result = audit(design)
    add_recorded_incident(design)
    candidate.write_json(design / "audit_recompute.json", result)
    print(json.dumps(result, sort_keys=True))
