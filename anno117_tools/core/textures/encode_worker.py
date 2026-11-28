"""Encode texture jobs, in process or in a pool of child processes.

etcpak holds the GIL, so parallelism uses ``ProcessPoolExecutor`` with the ``spawn`` start method.
Blender caveat: inside Blender ``sys.executable`` is Blender's bundled python (5.x), so the default
child executable works; the pool only overrides it when ``sys.executable`` is a python binary and
otherwise leaves multiprocessing's default. Pixels travel as arrays or as ``.npy`` paths.
"""

from __future__ import annotations

import logging
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from ..errors import AnnoError
from .bc_encoder import EncoderBackend, encode
from .dds_writer import write_dds
from .mipmaps import build_mips
from .texture_export_plan import TextureJob, format_for_role, role_is_srgb

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class JobResult:
    """Outcome of one job."""

    job: TextureJob
    path: Path | None
    error: str | None = None


def _downscale(rgba: NDArray[Any], quality: int) -> NDArray[Any]:
    a = rgba
    for _ in range(quality):
        if a.shape[0] == 1 and a.shape[1] == 1:
            break
        a = build_mips(a, False)[1]
    return a


def encode_texture_job(job: TextureJob) -> Path:
    """Encode all quality levels of ``job`` to DDS files; returns the path of the first one."""
    if job.rgba is not None:
        rgba = job.rgba
    elif job.source_npy is not None:
        rgba = np.load(job.source_npy)
    else:
        raise AnnoError("texture job has no pixel source", path=str(job.target))
    backend = EncoderBackend(job.backend)
    first: Path | None = None
    for q in job.quality_levels:
        base = _downscale(rgba, q)
        h, w = base.shape[:2]
        fmt = format_for_role(job.role, w, h)
        mips = build_mips(base, role_is_srgb(job.role))
        levels = [encode(m, fmt, backend) for m in mips]
        data = write_dds(levels, w, h, fmt)
        out = job.target_for(q)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)
        first = first or out
    if first is None:
        raise AnnoError("texture job has no quality level", path=str(job.target))
    return first


def _safe(job: TextureJob) -> JobResult:
    try:
        return JobResult(job, encode_texture_job(job))
    except Exception as exc:  # isolation boundary: one texture must not stop the batch
        log.exception("texture encode failed: %s", job.target)
        return JobResult(job, None, f"{type(exc).__name__}: {exc}")


def run_jobs(jobs: list[TextureJob], max_workers: int) -> list[JobResult]:
    """Run jobs, results in the order of ``jobs``. ``max_workers <= 1`` runs in this process."""
    if max_workers <= 1 or len(jobs) <= 1:
        return [_safe(j) for j in jobs]
    import multiprocessing  # lazy: keeps add-on registration fast
    from concurrent.futures import ProcessPoolExecutor

    ctx = multiprocessing.get_context("spawn")
    if Path(sys.executable).name.lower().startswith("python"):
        ctx.set_executable(sys.executable)
    with ProcessPoolExecutor(max_workers=min(max_workers, len(jobs)), mp_context=ctx) as pool:
        return list(pool.map(_safe, jobs))
