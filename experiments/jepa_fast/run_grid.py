import argparse
import json
import resource
import time
from collections import defaultdict
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import torch

from jepadrift.pipelines import save_fair_csv

from . import benchmark as bm, financial_run as fr
from .attention import RECIPES as ATTENTION
from .dense import RECIPES as DENSE
from .train import SIG_RECIPE, FitSpec, checkpoint_path, cohort_rows
from .trials import LABEL, SCENARIOS, SECONDARY, build_arms, f_trials, g_trials, generator_diagnostics

WAVES = ("g-dev", "g-repair", "g-sig", "g-promote", "g-final", "f-dev", "f-policy", "f-causal", "f-nested", "f-final")
ALLOCATION = {("G", "DEV"): (512, 512, 128), ("G", "FINAL"): (4000, 8000, 512),
              ("F", "DEV"): (400, 800, 150), ("F", "FINAL"): (1600, 2400, 480)}
REDUCED = {("G", "FINAL"): (2000, 4000, 256), ("F", "DEV"): (256, 512, 96), ("F", "FINAL"): (800, 1600, 256)}


def write_json(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    tmp.replace(path)


def export_tables(out, tables):
    for label, rows in tables.items():
        if not rows:
            continue
        path = out / f"{label}.csv"
        temp = out / f".{label}.tmp"
        save_fair_csv(pd.DataFrame(rows).assign(scientific_status=LABEL), temp)
        temp.replace(path)


def configurations(args, kind, recipes):
    generators = ("G",) if kind == "G" else fr.GENERATORS
    steps = args.steps if args.steps else (3200 if args.wave in ("g-promote", "g-final") else 800)
    seeds = args.seeds if args.seeds else [102 if args.wave in ("g-promote", "g-final") else 101]
    p = bm.N if kind == "G" else (97 if args.wave == "f-nested" else 20)
    variant = "nested" if args.wave == "f-nested" else "native"
    return [FitSpec(generator, panel, recipe, p, 1000 if kind == "G" else 4096, seed, steps=steps, geometry=variant)
            for generator in generators for panel in args.panels for recipe in recipes for seed in seeds]


def run(args):
    """Execute a bounded wave and atomically export aggregate tables by panel."""
    from .grid_jobs import run_fits

    kind = args.wave[0].upper()
    stage = "FINAL" if args.wave.endswith("final") else "DEV"
    counts = REDUCED.get((kind, stage), ALLOCATION[kind, stage]) if args.reduced else ALLOCATION[kind, stage]
    if args.smoke:
        counts = (24, 24, 16)
    recipes = tuple(args.recipes) if args.recipes else DENSE + ATTENTION[:2]
    if not recipes or (args.wave != "g-dev" and not args.recipes) or len(set(recipes)) != len(recipes):
        raise ValueError("a unique explicit recipe list is required after G DEV")
    specs = configurations(args, kind, recipes)
    device = "cuda" if torch.cuda.is_available() and not args.cpu else "cpu"
    torch.set_num_threads(1)
    out = args.root / "stages" / args.wave
    out.mkdir(parents=True, exist_ok=True)
    status_path = out / "STATUS.json"
    settings = dict(wave=args.wave, specs=[asdict(spec) for spec in specs], cohort_sizes=list(counts),
                    evaluation_device=device, reduced=args.reduced, witness=list(args.witness), finite_g_proxy=args.finite_g_proxy)
    if args.extra_supports:
        settings["extra_supports"] = True
    if status_path.exists():
        prior = json.loads(status_path.read_text())
        if prior["settings"] != settings:
            raise ValueError("local stage settings differ; use a different local root for this variant")
        if prior["state"] == "COMPLETE":
            print(f"{args.wave} already complete", flush=True)
            return 0
    status = dict(settings=settings, state="RUNNING", panels_completed=[], failures=[], scientific_status=LABEL,
                  started_at=datetime.now(timezone.utc).isoformat())
    write_json(status_path, status)
    start = time.perf_counter()
    tables = defaultdict(list)
    rows = run_fits(specs, args.root, cpu_workers=args.cpu_workers, gpu_workers=args.gpu_workers,
                    gpu=device == "cuda", dense_device=args.dense_device, bf16=not args.fp32)
    if len(rows) != len(specs):
        raise RuntimeError(f"scheduler produced {len(rows)} rows for {len(specs)} specs")
    indexed = {}
    for spec, result in zip(specs, rows, strict=True):
        local_path = checkpoint_path(args.root, spec)
        row = dict(asdict(spec), **{key: value for key, value in result.items() if key not in asdict(spec)})
        row.update(stage=stage, wave=args.wave, config_id=spec.key, generator_id=spec.generator,
                   checkpoint_path=str(local_path.relative_to(args.root)) if local_path.is_file() else None)
        indexed[spec.key] = row
        tables["fits"].append(row)
        if row["status"] != "COMPLETE":
            status["failures"].append(dict(config_id=spec.key, reason=row.get("reason")))
        else:
            tables["resources"].append(dict(row, role="FIT"))
    export_tables(out, tables)
    by_panel = defaultdict(list)
    for spec in specs:
        by_panel[(spec.generator, spec.panel)].append(spec)
    manifest = []
    for (generator, panel), group in by_panel.items():
        if args.deadline and time.time() >= args.deadline:
            status["failures"].append(dict(generator_id=generator, panel=panel, reason="wave deadline before panel"))
            break
        panel_start = time.perf_counter()
        spec = group[0]
        path = out / f"first_hits_{generator}_panel{panel}.npz"
        train = cohort_rows(spec, "TRAIN", spec.n_train)
        ablation = args.wave in ("f-policy", "f-causal")
        frozen = build_arms(group, train, indexed, args.root, device, stage, tables, diagnose=stage == "DEV" and not ablation,
                            orientation=args.wave == "f-policy")
        if len(frozen) != sum(indexed[s.key]["status"] == "COMPLETE" for s in group) + 10:
            status["failures"].append(dict(generator_id=generator, panel=panel, reason="an arm failed full-rank whitening"))
        if not any(not entry.arm.recipe.startswith(("PCA_", "RANDOM_")) for entry in frozen):
            status["failures"].append(dict(generator_id=generator, panel=panel, reason="no fitted model in the comparison"))
        if kind == "G":
            g_trials(frozen, spec, stage, counts, tables, path, finite_proxy=args.finite_g_proxy)
        else:
            source = fr.Source(generator, spec.p, panel, spec.geometry)
            policies = ("FULL", "INFO", "PREFIX", "FIXED") if args.wave == "f-policy" else ("FULL",)
            if ablation:
                frozen = [entry for entry in frozen if entry.arm.recipe in {*args.witness, *recipes}]
            else:
                tables["diagnostics"].extend(generator_diagnostics(source))
                manifest.append(source.manifest())
            variant = {"f-policy": "POLICY", "f-causal": "CAUSAL", "f-nested": "NESTED"}.get(args.wave, "PRIMARY")
            scenarios = SCENARIOS + SECONDARY if args.extra_supports else SCENARIOS
            f_trials(frozen, spec, stage, counts, tables, path, source, policies, scenarios, variant=variant, train=train)
        elapsed = time.perf_counter() - panel_start
        tables["resources"].append(dict(generator_id=generator, p=spec.p, d=spec.d, panel=panel, stage=stage,
                                        role="EVALUATION", device=device, wall_s=elapsed, wave=args.wave,
                                        host_peak_rss_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
                                        peak_mem=torch.cuda.max_memory_allocated() if device == "cuda" else None))
        export_tables(out, tables)
        if manifest:
            write_json(out / "generator_manifest.json", manifest)
        status["panels_completed"].append([generator, panel])
        write_json(status_path, status)
        print(f"{args.wave} {generator} panel {panel} {len(frozen)} arms {elapsed:.1f}s", flush=True)
    status["wall_s"] = time.perf_counter() - start
    status["state"] = "PARTIAL" if status["failures"] or len(status["panels_completed"]) != len(by_panel) else "COMPLETE"
    write_json(status_path, status)
    return 0 if status["state"] == "COMPLETE" else 1


def main():
    parser = argparse.ArgumentParser(description="One asynchronous JEPA Fast G or financial wave")
    parser.add_argument("wave", choices=WAVES)
    parser.add_argument("--root", type=Path, default=Path("logs/jepa_fast/l4"))
    parser.add_argument("--recipes", nargs="+", choices=DENSE + ATTENTION + (SIG_RECIPE,))
    parser.add_argument("--panels", nargs="+", type=int, default=[0, 1])
    parser.add_argument("--seeds", nargs="+", type=int)
    parser.add_argument("--steps", type=int)
    parser.add_argument("--cpu-workers", type=int, default=5)
    parser.add_argument("--gpu-workers", type=int, default=1)
    parser.add_argument("--dense-device", choices=("cpu", "cuda"), default="cpu")
    parser.add_argument("--cpu", action="store_true")
    parser.add_argument("--fp32", action="store_true")
    parser.add_argument("--reduced", action="store_true")
    parser.add_argument("--witness", nargs="+", default=["PCA_TOP"])
    parser.add_argument("--finite-g-proxy", action="store_true")
    parser.add_argument("--extra-supports", action="store_true")
    parser.add_argument("--deadline", type=float)
    parser.add_argument("--smoke", action="store_true")
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
