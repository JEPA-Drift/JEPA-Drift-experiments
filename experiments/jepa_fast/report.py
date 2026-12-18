import argparse
import json
import math
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

from . import financial_core as fc
from .decide import BASELINES, open_table
from .run_grid import WAVES, export_tables, write_json
from .trials import LABEL, paired

BASE_COMMIT = "61d66c471c0d20e5d6f9e09186089eb187166249"
BRANCH = "explore/jepa-fast-20261217-l4"
G_TABLES = ("fits", "diagnostics", "prediction", "detection", "paired", "resources")
F_TABLES = ("fits", "diagnostics", "prediction", "risk", "events_metrics", "paired", "resources")
G_FAMILIES = ("F0", "F1", "F2", "HEAD")
PRIMARY_CHOICES = ("g-screen-selection", "g-promotion-selection", "f-selection")
PAIRED_COLUMNS = ("wave", "stage", "generator_id", "p", "d", "d_eff", "extension", "variant", "sensor", "policy",
                  "recipe", "panel", "seed", "draw", "config_id", "config_id_20", "config_id_97", "reference",
                  "support", "J_ref", "H", "contrast", "n_cal", "n_hold", "n_base", "n_pairs", "mean", "mean_ref",
                  "delta", "se", "paired_lo95", "paired_hi95", "discordant_up", "discordant_down", "fpr", "fpr_ref", "risk_status")


def dimensional_pairs(local):
    """Use exactly matched p20 and nested p97 synthetic base first hits."""
    simple = local / "stages" / "f-dev"
    nested = local / "stages" / "f-nested"
    if not (simple / "events_metrics.csv").is_file() or not (nested / "events_metrics.csv").is_file():
        return []
    a = open_table(simple / "events_metrics.csv")
    b = open_table(nested / "events_metrics.csv")
    a = a[a.H.eq(125) & a.J_ref.isin([.002, .008, .125])]
    b = b[b.H.eq(125) & b.J_ref.isin([.002, .008, .125])]
    keys = ["generator_id", "recipe", "panel", "seed", "draw", "H", "J_ref", "support", "n_cal", "n_hold", "n_base", "policy", "sensor"]
    result = []
    for (generator, panel), group in a.merge(b, on=keys, suffixes=("_20", "_97"), validate="one_to_one").groupby(["generator_id", "panel"]):
        filename = f"first_hits_{generator}_panel{panel}.npz"
        with np.load(simple / filename, allow_pickle=False) as first20, np.load(nested / filename, allow_pickle=False) as first97:
            for row in group.itertuples(index=False):
                scenario = f"{row.support}_{round(row.J_ref * 1000):03d}"
                first_a = first20[f"{row.config_id_20}__FULL__CONT__ALT_FIRST__{scenario}"]
                first_b = first97[f"{row.config_id_97}__FULL__CONT__ALT_FIRST__{scenario}"]
                event_a, event_b = [fc.event_metrics(first, 126, row.H) for first in (first_a, first_b)]
                hold_a = first20[f"{row.config_id_20}__FULL__CONT__HOLD_FIRST"] > 0
                hold_b = first97[f"{row.config_id_97}__FULL__CONT__HOLD_FIRST"] > 0
                comparison = [*keys, "config_id_20", "config_id_97"]
                values = {key: getattr(row, key) for key in comparison}
                for contrast, field in (("NESTED_LOSS_H0", "loss"), ("NESTED_RECALL", "hit")):
                    result.append(dict(values, **paired(event_b[field].mean(1), event_a[field].mean(1)),
                                       p=97, d=8, wave="f-nested", contrast=contrast, extension="nested", stage="DEV",
                                       fpr=float(hold_b.mean()), fpr_ref=float(hold_a.mean()),
                                       risk_status="FPR_ALERT" if max(abs(hold_b.mean() - .05), abs(hold_a.mean() - .05),
                                                                      abs(hold_b.mean() - hold_a.mean())) > .02
                                       else "COMMON_NOMINAL_ALPHA_ONLY"))
    return result


def collect(local, out, waves=WAVES):
    """Aggregate terminal waves without exporting traces, donor rows or first-hit arrays."""
    out.mkdir(parents=True, exist_ok=True)
    financial = out / "financial"
    financial.mkdir(exist_ok=True)
    tables = {"G": defaultdict(list), "F": defaultdict(list)}
    settings, sources = {}, {}
    for wave in waves:
        stage = local / "stages" / wave
        if not (stage / "STATUS.json").is_file():
            continue
        status = json.loads((stage / "STATUS.json").read_text())
        if status["state"] not in ("COMPLETE", "PARTIAL"):
            continue
        settings[wave] = status
        kind = wave[0].upper()
        for name in (G_TABLES if kind == "G" else F_TABLES):
            if (stage / f"{name}.csv").is_file():
                frame = open_table(stage / f"{name}.csv")
                if name == "resources":
                    frame = frame.drop(columns=["reason"], errors="ignore")
                frame["wave"] = wave
                frame = frame.drop(columns=["traceback", "error"], errors="ignore")
                if name == "paired":
                    active = ~frame.recipe.isin(BASELINES) | (frame.contrast == "HOLD_FPR")
                    if wave in ("f-policy", "f-causal"):
                        active |= frame.reference.str.startswith("PCA_TOP_").fillna(False)
                    frame = frame.loc[active, [key for key in PAIRED_COLUMNS if key in frame]]
                tables[kind][name].extend(frame.to_dict("records"))
        manifest = stage / "generator_manifest.json"
        if manifest.is_file():
            for source in json.loads(manifest.read_text()):
                sources[(source["generator_id"], source["geometry"], source["p"], source["panel"])] = source
    if "f-nested" in settings and "f-dev" in settings:
        tables["F"]["paired"].extend(dimensional_pairs(local))
    if (local / "profile.csv").is_file():
        tables["G"]["resources"].extend(open_table(local / "profile.csv").assign(role="PROFILE", wave="profile").to_dict("records"))
    for names in tables.values():
        for name in ("fits", "resources"):
            for row in names[name]:
                row["host"] = "L4"
    export_tables(out, tables["G"])
    export_tables(financial, tables["F"])
    if sources:
        write_json(financial / "generator_manifest.json", list(sources.values()))
    choices = {name: json.loads((local / f"{name}.json").read_text()) for name in PRIMARY_CHOICES if (local / f"{name}.json").is_file()}
    write_json(out / "decisions.json", choices)
    statuses = {wave: status["state"] for wave, status in settings.items()}
    complete = all(statuses.get(wave) == "COMPLETE" for wave in ("g-final", "f-dev", "f-final"))
    final = dict(host="L4", branch=BRANCH, base_commit=BASE_COMMIT, campaign="JEPA_GAUSSIAN_FAST_V3_1",
                 scientific_status=LABEL, state="COMPLETE" if complete else "PARTIAL", waves=settings,
                 started_at="2026-12-18T05:36:14Z", nominal_deadline="2026-12-18T11:36:14Z",
                 report_path="REPORT.md", historic_F1="F1_HISTORICAL_STATE_NOT_AVAILABLE_OR_NOT_AUTHORIZED",
                 historic_F2="F2_SBOOT_REAL_LOCAL_ONLY_NOT_RUN", wake_smoke="RECEIVED_RC_0_SETSID")
    write_json(out / "STATUS.json", final)
    write_json(financial / "STATUS.json", dict(final, state="COMPLETE" if statuses.get("f-final") == "COMPLETE" else "PARTIAL",
                                               waves={wave: status for wave, status in settings.items() if wave.startswith("f-")}))


def md_table(headers, rows):
    return "\n".join(["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |",
                      *["| " + " | ".join(map(str, row)) + " |" for row in rows]])


def fmt(value, digits=2):
    return f"{value:.{digits}f}" if pd.notna(value) else "—"


def pct(value, digits=2):
    return fmt(100 * value, digits) + " %" if pd.notna(value) else "—"


def independent_ci(frame, cells):
    """Combine independent cells while bounding the SE across reused paths within cells."""
    if frame.empty:
        return "—"
    groups = frame.groupby(cells)
    delta = groups.delta.mean().mean()
    if frame.se.isna().any():
        return f"{delta:+.3f} (IC non estimé)"
    upper = groups.se.mean().to_numpy()
    radius = 1.96 * math.sqrt(float(upper @ upper)) / len(upper)
    return f"{delta:+.3f} [{delta-radius:+.3f}, {delta+radius:+.3f}]"


def fpr_label(frame):
    values = set(frame.risk_status)
    for label in ("FPR_ALERT", "RISK_INCONCLUSIVE", "COMMON_NOMINAL_ALPHA_ONLY"):
        if label in values:
            return label
    return "—"


def gaussian_text(out, choice):
    file = out / "detection.csv"
    if not file.is_file():
        return "## Banc gaussien\n\nRésultats absents."
    frame = open_table(file)
    preferred = next(wave for wave in ("g-final", "g-promote", "g-repair", "g-dev") if wave in set(frame.wave))
    selected = frame[frame.wave.eq(preferred)]
    pairs = open_table(out / "paired.csv").query("contrast == 'HOLD_FPR'")
    reference = choice.get("reference", "PCA_TOP")
    rows = []
    for recipe, group in selected.groupby("recipe", sort=True):
        means = group.groupby("family")[["rmst", "power", "I_Z_exact", "local_proxy"]].mean()
        alerts = pairs[(pairs.wave == preferred) & pairs.recipe.eq(recipe) & pairs.reference.eq(reference)]
        per_panel = group.groupby("panel").fpr.mean()
        entries = [f"{fmt(means.loc[family, 'rmst'], 1)} j / {pct(means.loc[family, 'power'], 1)}" for family in G_FAMILIES]
        rows.append([recipe, fmt(means.rmst.mean()), *entries,
                     f"{pct(per_panel.min())} à {pct(per_panel.max())}", pct(means.I_Z_exact.mean() / .25),
                     pct(means.local_proxy.mean() / .25), fpr_label(alerts)])
    sizes = selected[["n_cal", "n_hold", "n_alt"]].iloc[0].astype(int).tolist()
    text = ["## Banc gaussien", f"Vague `{preferred}`, d8, p239, J=.25 et rupture au jour 1. CAL/HOLD/ALT par panneau et famille ALT donnent {sizes[0]}/{sizes[1]}/{sizes[2]} chemins. Le témoin DEV est `{reference}`. Les méthodes aléatoires sont moyennées sur quatre tirages par panneau.",
            md_table(("Méthode", "RMST global (j)", *G_FAMILIES, "FPR, plage des panneaux", "KL exacte retenue", "Proxy local / J", "Risque apparié"), rows),
            "Les cellules des quatre familles combinent RMST jour inclus et rappel à H250. La KL exacte est calculable pour les cartes linéaires. La sensibilité locale des cartes non linéaires est un proxy de moyenne. Les rapports du proxy fini figurent dans les CSV lorsque calculés."]
    if "g-sig" in set(frame.wave):
        sig = frame[frame.wave.eq("g-sig") & frame.recipe.isin(["RMLP_GATE", "RMLP_GATE_SIG"])].groupby("recipe")[["rmst", "power", "fpr"]].mean()
        text.extend(["### Ablation SIGReg",
                     md_table(("Recette", "RMST global (j)", "Rappel", "FPR"),
                              [[recipe, fmt(row.rmst), pct(row.power), pct(row.fpr)] for recipe, row in sig.iterrows()]),
                     "L’adaptation conserve enseignant EMA et cible masquée. Elle remplace la pénalité variance-covariance par un écart de fonctions caractéristiques sur 64 projections. La quadrature symétrique utilise 17 nœuds entre 0 et 5 et un facteur commun de 32 observations pour les trois vues. Le coefficient .5 a été contrôlé sur trois mini-lots d’initialisation. Le code est écrit à partir de la statistique publiée. [Balestriero et LeCun, §4–5](https://arxiv.org/html/2511.08544v1)"])
    return "\n\n".join(text)


def financial_text(out, choice):
    file = out / "financial" / "events_metrics.csv"
    if not file.is_file():
        return "## Générateurs financiers synthétiques\n\nRésultats absents."
    frame = open_table(file)
    available = "f-final" if "f-final" in set(frame.wave) else "f-dev"
    frame = frame[frame.H.eq(125)]
    primary = frame[frame.wave.eq(available)]
    all_pairs = open_table(out / "financial" / "paired.csv")
    text = ["## Générateurs financiers synthétiques",
            "Primaire FULL continu à p20,d8. Le premier hit est mesuré pendant T375 avec rupture au jour 126. À H125, `loss_H0` vaut le lag à partir de zéro aux hits post-rupture et 125 aux préalarmes ou censures. Le bras VOL multiplie la variance par 1,5 et mesure les alertes de nuisance. J est un proxy de translation construit avec REF, sans interprétation KL ou Sharpe dans ces générateurs."]
    sizes = primary[["n_cal", "n_hold", "n_base"]].iloc[0].astype(int).tolist()
    text.append(f"Vague `{available}`, {sizes[0]}/{sizes[1]}/{sizes[2]} CAL/HOLD/bases ALT par générateur et panneau. Les deux signes partagent leur base. Les risques et intervalles F2 sont conditionnels aux banques synthétiques d’évaluation.")
    for generator, values in primary.groupby("generator_id"):
        reference = choice.get("reference", {}).get(generator, "PCA_TOP")
        given = values[~values.recipe.isin(BASELINES) | values.recipe.eq(reference)]
        paired_rows = all_pairs[all_pairs.wave.eq(available) & all_pairs.generator_id.eq(generator) & all_pairs.reference.eq(reference)]
        text.append(f"### {generator}")
        text.append(f"Témoin iso-d choisi sur DEV selon la perte moyenne des quatre cellules faibles et les deux panneaux `{reference}`.")
        summary = []
        for recipe, group in given.groupby("recipe"):
            supported = group[group.support.isin(["DIFFUSE", "TAIL"])]
            trans = supported[supported.J_ref.isin([.002, .008])]
            strong = supported[supported.J_ref.eq(.125)]
            vol = group[group.support.eq("VOL")]
            paired_weak = paired_rows[paired_rows.recipe.eq(recipe) & paired_rows.H.eq(125)
                                      & paired_rows.J_ref.isin([.002, .008]) & paired_rows.support.isin(["DIFFUSE", "TAIL"])]
            risk = paired_rows[paired_rows.recipe.eq(recipe) & paired_rows.contrast.eq("HOLD_FPR")]
            fpr = group.groupby("panel").fpr.mean()
            summary.append([recipe, fmt(trans.loss_H0.mean()), pct(trans.recall.mean()), pct(trans.prealarm.mean()),
                            pct(strong.recall.mean()), pct(vol.nuisance_alert.mean()), f"{pct(fpr.min())} à {pct(fpr.max())}",
                            independent_ci(paired_weak[paired_weak.contrast.eq("LOSS_H0")], ["panel", "support", "J_ref"]), fpr_label(risk)])
        text.append(md_table(("Méthode", "Perte faible (j)", "Rappel faible", "Préalarme faible", "Rappel J=.125", "VOL", "FPR par panneau (plage)",
                              "Δ perte faible appariée (j), IC descriptif", "Risque apparié"), summary))
        detail = given.groupby(["support", "J_ref", "recipe"], dropna=False)[["loss_H0", "recall", "nuisance_alert"]].mean()
        order = sorted(given.recipe.unique())
        cells = []
        for support, J in [(support, J) for support in ("DIFFUSE", "TAIL") for J in (.002, .008, .125)]:
            cells.append([support, f"{J:.3f}", *[fmt(detail.loc[(support, J, recipe), "loss_H0"], 1) + " j / " + pct(detail.loc[(support, J, recipe), "recall"], 1) for recipe in order]])
        cells.append(["VOL", "×1,5 variance", *[pct(given[given.recipe.eq(recipe) & given.support.eq("VOL")].nuisance_alert.mean()) for recipe in order]])
        text.append(md_table(("Support", "J_ref", *order), cells))
        if "HEAD" in set(given.support):
            secondary = []
            for support, J in (("HEAD", .008), ("HEAD", .125), ("FACTOR", .125)):
                secondary.append([support, f"{J:.3f}", *[fmt(detail.loc[(support, J, recipe), "loss_H0"], 1) + " j / "
                                                            + pct(detail.loc[(support, J, recipe), "recall"], 1) for recipe in order]])
            text.append(md_table(("Support secondaire", "J_ref", *order), secondary))
    text.append("Dans l’intervalle apparié de perte, la moyenne des erreurs-types au sein d’une cellule borne l’erreur-type de la moyenne des ajustements partageant les chemins. La combinaison quadratique porte sur les cellules support × intensité × panneau, conditionnellement aux paramètres et banques. La marge de risque ±1 pp en FINAL est descriptive et peut rester non résolue.")
    extra = frame[frame.wave.isin(["f-policy", "f-causal", "f-nested"])]
    if not extra.empty:
        text.append("### Politiques, capteur et dimension")
        grouped = extra.groupby(["generator_id", "wave", "recipe", "policy", "sensor"])
        texts = []
        for key, group in grouped:
            if key[1] == "f-nested" and key[2] in BASELINES and key[2] != "PCA_TOP":
                continue
            weak = group[group.J_ref.isin([.002, .008])]
            vol = group[group.support.eq("VOL")]
            texts.append([*key, fmt(weak.loss_H0.mean()), pct(weak.recall.mean()), pct(vol.nuisance_alert.mean()), pct(group.fpr.mean())])
        text.append(md_table(("Générateur", "Vague", "Carte", "Politique", "Capteur", "Perte faible (j)", "Rappel faible", "VOL", "FPR"), texts))
        dimension = all_pairs[all_pairs.contrast.eq("NESTED_LOSS_H0") & all_pairs.J_ref.isin([.002, .008])]
        if not dimension.empty:
            groups = dimension[~dimension.recipe.isin(BASELINES) | dimension.recipe.eq("PCA_TOP")].groupby(["generator_id", "recipe"])
            text.append(md_table(("Générateur", "Carte", "Δ p97−p20 apparié (j)"),
                                 [[*key, independent_ci(group, ["panel", "support", "J_ref"])] for key, group in groups]))
        text.append("L’extension emboîtée préserve les vingt rendements et leurs translations et ajoute des nuisances indépendantes. Les politiques partagent la carte ajustée sur le nul. Les variantes EWMA utilisent la variance passée et un bornage TRAIN, le signe utilise un centre théorique nul. L’expérience ne fournit aucune garantie d’indépendance multivariée des signes.")
    return "\n\n".join(text)


def figures(out, destination, choice):
    """Plot the primary FINAL exposure from CSV without using per-path records."""
    from matplotlib.figure import Figure

    detection = out / "detection.csv"
    if detection.is_file():
        g = open_table(detection)
        final = g[g.wave.eq("g-final")]
        if not final.empty:
            destination.mkdir(parents=True, exist_ok=True)
            figure = Figure(figsize=(8, 4), layout="constrained")
            axis = figure.subplots()
            recipes = list(final.groupby("recipe", sort=True))
            for offset, (recipe, rows) in zip(np.linspace(-.27, .27, len(recipes)), recipes, strict=True):
                rmst = rows.groupby("family").rmst.mean()
                axis.scatter(np.arange(len(G_FAMILIES)) + offset, [rmst[family] for family in G_FAMILIES], label=recipe)
            axis.set(xticks=np.arange(len(G_FAMILIES)), xticklabels=G_FAMILIES, ylabel="RMST à H250 (jours)", xlabel="Famille gaussienne")
            axis.legend(frameon=False, ncol=2, fontsize=8)
            for suffix in ("png", "pdf"):
                figure.savefig(destination / f"gaussian_rmst.{suffix}", dpi=180, metadata={"Creator": "JEPA Fast"})
    path = out / "financial" / "events_metrics.csv"
    if not path.is_file():
        return
    events = open_table(path)
    values = events[events.wave.eq("f-final") & events.H.eq(125) & events.J_ref.isin([.002, .008])
                    & events.support.isin(["DIFFUSE", "TAIL"])]
    if values.empty:
        return
    destination.mkdir(parents=True, exist_ok=True)
    figure = Figure(figsize=(10.8, 4.1), layout="constrained")
    for axis, (generator, table) in zip(figure.subplots(1, 2, sharey=True), values.groupby("generator_id")):
        comparator = choice.get("reference", {}).get(generator, "PCA_TOP")
        averages = table.groupby("recipe")[["fpr", "loss_H0"]].mean()
        for recipe, row in averages.iterrows():
            marker = "D" if recipe == comparator else "o"
            axis.scatter(100 * row.fpr, row.loss_H0, marker=marker, label=recipe)
        axis.axvspan(4, 6, color=".95", zorder=-1)
        axis.axvline(5, color=".5", linewidth=.8)
        axis.set(xlabel="Fausses alarmes sur 375 jours (%)", title=generator)
        axis.legend(frameon=False, loc="best", fontsize=7)
    figure.axes[0].set_ylabel("Perte faible à H125 (jours)")
    for suffix in ("png", "pdf"):
        figure.savefig(destination / f"financial_risk_loss.{suffix}", dpi=180, metadata={"Creator": "JEPA Fast"})


def main_report(out, choices):
    status = json.loads((out / "STATUS.json").read_text())
    waves = status["waves"]
    notes = ["# Rapport JEPA Fast v3.1 sur L4", f"`{LABEL}` · état `{status['state']}`",
             "[Tables comparatives G et F](COMPARAISON_GLOBALE.md) · [métadonnées et effectifs](STATUS.json) · [décisions DEV](decisions.json)",
             "## Banc gaussien", "Population épinglée p239, J=.25 nat/jour, rupture au jour 1 et H250. Le rapport comparatif présente le délai RMST jour inclus, la puissance, les écarts de risque appariés et la rétention analytique de KL pour les cartes linéaires. Les cartes non linéaires ont des proxies de moyenne distincts."]
    if "g-final" in waves:
        g = open_table(out / "detection.csv")
        g = g[g.wave.eq("g-final")]
        reference = choices.get("g-promotion-selection", {}).get("reference", "PCA_TOP")
        means = g.groupby("recipe").rmst.mean()
        learned = means[~means.index.isin(BASELINES)]
        if reference in means and len(learned):
            gains = [f"{name} {value:.2f} j" for name, value in learned.items()]
            notes.append(f"Le témoin choisi sur DEV `{reference}` atteint {means[reference]:.2f} j en FINAL. Les recettes présélectionnées donnent " + ", ".join(gains) + ".")
            if (learned > means[reference]).all():
                notes.append("Aucune recette promue ne réduit le RMST moyen face au témoin à couverture élargie. Les rappels à H250, le proxy local et la KL linéaire figurent séparément dans les agrégats.")
                risk_g = open_table(out / "paired.csv").query("wave == 'g-final' and contrast == 'HOLD_FPR'")
                comparable = risk_g[risk_g.recipe.eq("RMLP_GATE_SIG") & risk_g.reference.eq(reference)]
                if len(comparable) == 2 and comparable.risk_status.eq("COMMON_NOMINAL_ALPHA_ONLY").all():
                    notes.append("Pour RMLP_GATE_SIG, les deux intervalles appariés de différence FPR tiennent dans ±1 pp, une marge descriptive.")
    notes.extend(["## Finance simulée", "Comparaison primaire FULL à p20,d8 avec seuil CAL par rang, risque HOLD sur 375 jours et traduction de J=.002/.008/.125 dans les rendements. Le temps de premier hit produit trois horizons post-rupture. Le critère principal moyenne les pertes à H125 sur DIFFUSE et TAIL aux deux intensités faibles."])
    if "f-final" in waves:
        f = open_table(out / "financial" / "paired.csv")
        f = f[f.wave.eq("f-final")]
        references = choices.get("f-selection", {}).get("reference", {})
        rows = []
        panel_signs = []
        for generator, comparator in references.items():
            weak = f[f.generator_id.eq(generator) & f.reference.eq(comparator) & f.contrast.eq("LOSS_H0") & f.H.eq(125)
                     & f.J_ref.isin([.002, .008]) & f.support.isin(["DIFFUSE", "TAIL"])]
            risk = f[f.generator_id.eq(generator) & f.reference.eq(comparator) & f.contrast.eq("HOLD_FPR")]
            for recipe, table in weak[~weak.recipe.isin(BASELINES)].groupby("recipe"):
                per_panel = table.groupby("panel").delta.mean()
                panel_signs.extend(per_panel.tolist())
                rows.append([generator, recipe, comparator, independent_ci(table, ["panel", "support", "J_ref"]),
                             ", ".join(f"{delta:+.2f}" for delta in per_panel), fpr_label(risk[risk.recipe.eq(recipe)])])
        if rows:
            notes.append(md_table(("Générateur", "Recette", "Témoin DEV", "Δ perte faible (j), IC descriptif", "Δ par panneau (j)", "Risque"), rows))
            if panel_signs and min(panel_signs) > 0:
                notes.append("La perte faible augmente pour chaque recette et chaque panneau face au témoin gelé. Les rappels faibles à H125 restent proches de 1 à 3 %. Plusieurs comparaisons présentent un écart de FPR excessif ou insuffisamment précis. Une répétition EXTRA de calibration seule est écartée, les écarts de perte observés ne justifiant pas cette prolongation.")
    if {"f-policy", "f-causal", "f-nested"}.issubset(waves):
        notes.append("## Ablations DEV")
        events = open_table(out / "financial" / "events_metrics.csv")
        vol = events[events.H.eq(125) & events.support.eq("VOL") & events.recipe.eq("RMLP_GATE_SIG")]
        tab = []
        for generator, values in vol.groupby("generator_id"):
            policy = values[values.wave.eq("f-policy")].groupby("policy")[["nuisance_alert", "fpr"]].mean()
            sensor = values[values.wave.eq("f-causal")].groupby("sensor")[["nuisance_alert", "fpr"]].mean()
            for kind, a, b in ((policy, "FULL", "INFO"), (sensor, "CONT", "EWMA_CONT")):
                tab.append([generator, f"{a} → {b}", *[f"{pct(kind.loc[a, metric])} → {pct(kind.loc[b, metric])}"
                                                       for metric in ("nuisance_alert", "fpr")]])
        notes.append(md_table(("Générateur", "RMLP_GATE_SIG", "Alertes VOL", "FPR HOLD"), tab))
        notes.append("INFO change le choix des axes à carte fixe. L’EWMA réduit les alertes VOL pour les trois cartes et les deux générateurs dans ces cohortes. La perte faible RMLP_GATE_SIG après EWMA évolue en sens opposés entre les deux générateurs. Le capteur signé a ses propres seuils et conserve le centre théorique nul. Le tableau comparatif sépare les politiques et capteurs.")
        notes.append("L’extension p97 emboîtée préserve les vingt rendements et leur translation. La dégradation appariée de perte faible pour la carte dense est plus faible que celle de PCA_TOP en F1 et plus forte en F2. L’effet relatif change de sens entre générateurs.")
    notes.extend(["## Périmètre historique", "Les travaux PCA Native restent clos. Le résumé documentaire fourni dans `09_NOTE_INTEGRATION.md` rapporte sous F historique et à H125/J=.02 TAIL des rappels INFO/FULL de 2,00/2,125 % sur F1 et 1,50/3,375 % sur F2, avec des risques HOLD différents. Ce sont des repères historiques sans nouvelle estimation, et aucune référence native valide n’est disponible pour H60.",
                  "La campagne emploie `F1_SYNTH_PARAM` et `F2_SBOOT_SYNTH`. L’état paramétrique historique F1 est indisponible ou sans autorisation d’export. `F2_SBOOT_REAL_LOCAL_ONLY_NOT_RUN`. Les analogues synthétiques partagent un mécanisme GJR-Student et ne constituent pas deux validations sur marchés indépendants. La performance sur les générateurs historiques et sur les marchés reste ouverte.",
                  "## Exécution et vérifications", "Python 3.12.9 dans `.venv/bin/python`, NumPy 2.4.4, SciPy 1.17.1, PyTorch 2.6.0+cu124 et NVIDIA L4. Le bus systemd utilisateur était absent. Le worker livré a été soumis dans une session détachée via `setsid`, avec le même fichier d’environnement privé, le reçu atomique, `.exit` puis `codex queue --resume`. Le microjob a effectivement réveillé le fil. La publication sur la branche dédiée s’effectue avec les hooks de confidentialité.",
                  "Les smokes ciblés contrôlent régressions OLS, rang, parité CPU/CUDA du scan, absence de fuite des valeurs masquées, causalité des états, séparation des cohortes, emboîtement et injection en espace brut. Le défaut d’extraction impaire T_QUERY en BF16 est conservé dans `g-dev` et sa reprise FP32 dans `g-repair`."])
    if "g-promote" in waves and "f-final" in waves:
        resource = open_table(out / "resources.csv")
        profile = resource[resource.role.eq("PROFILE") & (resource.batch.eq(128) | resource.recipe.eq("FULL_SCAN"))]
        if not profile.empty:
            notes.append(md_table(("Microprofil", "Appareil", "Débit par seconde"),
                                  [[row.recipe, row.device, fmt(row.paths_per_s if row.recipe == "FULL_SCAN" else row.updates_per_s, 1)] for row in profile.itertuples()]))
        f_resources = open_table(out / "financial" / "resources.csv")
        samples_g = resource[resource.wave.eq("g-promote") & resource.recipe.eq("T_MEAN")].gpu_util_mid_pct.dropna()
        samples_f = f_resources[f_resources.wave.eq("f-final") & f_resources.recipe.eq("T_MEAN")].gpu_util_mid_pct.dropna()
        if len(samples_g) and len(samples_f):
            notes.append(f"Les relevés ponctuels d’utilisation GPU pendant T_MEAN donnent {samples_g.min():.0f}–{samples_g.max():.0f} % en G et {samples_f.min():.0f}–{samples_f.max():.0f} % en F. Ces mesures ponctuelles ne donnent pas la moyenne sur les vagues.")
        notes.append("Les expérimentations optionnelles d4/d16, p97 naturel, p239 financier, F0_MATCHED et modèles temporels ne sont pas incluses. Le signal de nuisance motive surtout une qualification séparée du capteur causal sur des cohortes nouvelles. Les écarts de localisation ne motivent pas une qualification confirmatoire de l’encodeur.")
    missing = [wave for wave in WAVES if wave not in waves]
    stage_lines = [[wave, item["state"], fmt(item.get("wall_s"), 1), "/".join(map(str, item["settings"]["cohort_sizes"]))] for wave, item in waves.items()]
    stage_lines += [[wave, "Non exécuté", "—", "—"] for wave in missing]
    notes.append(md_table(("Vague", "État", "Temps (s)", "CAL/HOLD/ALT bases"), stage_lines))
    notes.append("Les CSV publics contiennent les agrégats synthétiques et les comparaisons appariées des recettes, du risque et des ablations. Les comparaisons de délai entre deux témoins et les vecteurs de premiers hits restent dans les sorties locales de vague. Les signes d’une même base y sont rangés dans l’ordre − puis +.")
    notes.append("## Reproduction")
    notes.append("La consolidation à partir des sorties locales se régénère directement avec `experiments.jepa_fast.report`. Les commandes de calcul ci-dessous utilisent le code corrigé pour la précision. Elles ne reproduisent pas l’extraction BF16 défectueuse archivée sous `g-dev`. En G FINAL et en F, les cartes ont été ajustées ou évaluées avec la correction.")
    setup = ["PY=\"$PWD/.venv/bin/python\"", "export MPLBACKEND=Agg OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_CBWR=COMPATIBLE PYTHONHASHSEED=42",
             '"$PY" -m experiments.jepa_fast.smoke']
    for wave, item in waves.items():
        settings = item["settings"]
        specs = settings["specs"]
        recipes = " ".join(dict.fromkeys(spec["recipe"] for spec in specs))
        seeds = " ".join(map(str, sorted({spec["seed"] for spec in specs})))
        switches = (" --reduced" if settings["reduced"] else "") + (" --finite-g-proxy" if settings["finite_g_proxy"] else "")
        if settings.get("extra_supports"):
            switches += " --extra-supports"
        setup.append(f'"$PY" -m experiments.jepa_fast.run_grid {wave} --recipes {recipes} --seeds {seeds} --steps {specs[0]["steps"]}{switches}')
        if wave == "g-sig":
            setup.append('"$PY" -m experiments.jepa_fast.decide G logs/jepa_fast/l4/stages/g-repair logs/jepa_fast/l4/g-screen-selection.json --additional-dev logs/jepa_fast/l4/stages/g-sig')
        if wave == "g-promote":
            setup.append('"$PY" -m experiments.jepa_fast.decide G logs/jepa_fast/l4/stages/g-promote logs/jepa_fast/l4/g-promotion-selection.json')
        if wave == "f-dev":
            setup.append('"$PY" -m experiments.jepa_fast.decide F logs/jepa_fast/l4/stages/f-dev logs/jepa_fast/l4/f-selection.json')
    setup.append('"$PY" -m experiments.jepa_fast.report')
    notes.append("```bash\n" + "\n".join(setup) + "\n```")
    return "\n\n".join(notes) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Consolidate the synthetic L4 campaign into local publishable aggregates")
    parser.add_argument("--local", type=Path, default=Path("logs/jepa_fast/l4"))
    parser.add_argument("--out", type=Path, default=Path("results/jepa_fast/l4"))
    parser.add_argument("--figures", type=Path, default=Path("figures/jepa_fast/l4"))
    args = parser.parse_args()
    collect(args.local, args.out)
    choices = json.loads((args.out / "decisions.json").read_text())
    gc = choices.get("g-promotion-selection", choices.get("g-screen-selection", {}))
    fchoice = choices.get("f-selection", {})
    gtext = gaussian_text(args.out, gc)
    ftext = financial_text(args.out, fchoice)
    common = f"# Comparaison JEPA Fast v3.1 sur L4\n\n`{LABEL}`\n\n{gtext}\n\n{ftext}\n"
    (args.out / "COMPARAISON_GLOBALE.md").write_text(common)
    (args.out / "financial" / "REPORT.md").write_text(f"# Comparaison financière simulée\n\n`{LABEL}`\n\n{ftext}\n")
    (args.out / "REPORT.md").write_text(main_report(args.out, choices))
    figures(args.out, args.figures, fchoice)


if __name__ == "__main__":
    main()
