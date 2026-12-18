import json
import multiprocessing
import traceback
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict
from pathlib import Path

import torch

from .train import fit


def _fit_job(spec, root, device, precision):
    if spec.recipe.endswith("_FP32"):
        precision = "FP32"
    try:
        return fit(spec, root, device, precision)
    except Exception as exc:
        oom = device == "cuda" and (isinstance(exc, torch.cuda.OutOfMemoryError) or "out of memory" in str(exc).lower())
        stack = traceback.format_exc()[-6000:]
        path = Path(root) / "failures" / f"{spec.key}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        reason = f"{type(exc).__name__}: {exc}"[:1000]
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"device": device, "precision": precision, "reason": reason, "traceback": stack}) + "\n")
        tmp.replace(path)
        return dict(asdict(spec), config_id=spec.key, status="OOM" if oom else "FAILED", reason=reason,
                    device=device, precision=precision)


def _submit(pool, specs, root, device, precision):
    return {pool.submit(_fit_job, spec, root, device, precision): spec for spec in specs}


def _collect(futures, records):
    for future in as_completed(futures):
        spec = futures[future]
        try:
            records[spec.key] = future.result()
        except Exception as exc:
            records[spec.key] = dict(config_id=spec.key, status="FAILED", reason=f"worker error: {exc}"[:1000])


def run_fits(specs, root, cpu_workers=5, gpu_workers=1, gpu=True, dense_device="cpu", bf16=True):
    """Schedule independent fits in input order with one CPU retry for CUDA OOM."""
    if cpu_workers < 1 or gpu_workers < 1 or dense_device not in ("cpu", "cuda"):
        raise ValueError("invalid CPU/GPU scheduling configuration")
    unique = list({spec.key: spec for spec in specs}.values())
    use_gpu = gpu and torch.cuda.is_available()
    on_gpu = [spec for spec in unique if use_gpu and (spec.recipe.startswith("T_") or
              (dense_device == "cuda" and spec.recipe != "L_ANALYTIC"))]
    on_cpu = [spec for spec in unique if spec not in on_gpu]
    records = {}
    context = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(cpu_workers, mp_context=context) as cpu:
        futures = _submit(cpu, on_cpu, root, "cpu", "FP32")
        if on_gpu:
            with ProcessPoolExecutor(gpu_workers, mp_context=context) as cuda:
                futures.update(_submit(cuda, on_gpu, root, "cuda", "BF16" if bf16 else "FP32"))
                _collect(futures, records)
        else:
            _collect(futures, records)
        retry = [spec for spec in on_gpu if records[spec.key]["status"] == "OOM"]
        _collect(_submit(cpu, retry, root, "cpu", "FP32"), records)
        for spec in retry:
            row = records[spec.key]
            row["reason"] = ("CUDA OOM, CPU retry: " + row.get("reason", ""))[:1000]
    return [records[spec.key] for spec in specs]
