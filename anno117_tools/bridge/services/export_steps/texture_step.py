"""Texture export step: pack, encode (worker processes) and hand the dds bytes to the export service."""

from __future__ import annotations

import logging
import shutil
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from ....core.domain.data_path import DataPath
from ....core.errors import ExportBlockedError
from ....core.textures.bc_encoder import EncoderBackend, available_backends
from ....core.textures.encode_worker import run_jobs
from ....core.textures.texture_export_plan import TextureJob
from ....core.validation.issue import Severity
from ...textures.texture_export import pack_channels, rgba_hash
from . import PlannedFile

if TYPE_CHECKING:
    import bpy

    from ...mapping.extract_context import ExtractContext

log = logging.getLogger(__name__)

_PACK_SLOTS = {"normal": ("glow", "gloss"), "metal": ("ao",)}


def target_stem(data_path: DataPath) -> str:
    """``a/b/name.psd`` -> ``a/b/name`` (the dds is ``<stem>_0.dds``, G5)."""
    suffix = data_path.suffix
    return data_path.text[: -len(suffix)] if suffix else data_path.text


def _slots(image: bpy.types.Image, role: str) -> dict[str, bpy.types.Image | None]:
    """Main image plus optional pack images named by the ID properties ``anno_pack_<slot>`` (G6)."""
    import bpy as _bpy

    slots: dict[str, bpy.types.Image | None] = {role if role in _PACK_SLOTS else "main": image}
    for name in _PACK_SLOTS.get(role, ()):
        ref = image.get(f"anno_pack_{name}")
        slots[name] = _bpy.data.images.get(str(ref)) if ref else None
    return slots


def _backend(ctx: ExtractContext) -> str:
    texconv = str(ctx.settings.texconv_path) if ctx.settings.texconv_path else None
    available = available_backends(texconv)
    if EncoderBackend.ETCPAK not in available and EncoderBackend.TEXCONV in available:
        return EncoderBackend.TEXCONV.value
    return EncoderBackend.ETCPAK.value  # a missing backend fails per job -> texture.encode_failed


def _remember(image: bpy.types.Image, digest: str) -> Callable[[], None]:
    def written() -> None:
        image.anno.source_hash = digest

    return written


def _block(ctx: ExtractContext, name: str, path: str, reason: object) -> ExportBlockedError:
    message = f"Cannot encode {name}: {reason}"
    ctx.add_issue(Severity.ERROR, "texture.encode_failed", message, path=path)
    return ExportBlockedError(message, path=path)


def plan_textures(ctx: ExtractContext) -> list[PlannedFile]:
    """Encode every new or edited image of ``ctx.image_exports`` to ``<path>_0.dds``.

    Images whose ``anno.source_hash`` equals the current pixel hash are skipped. Any failure adds the
    ERROR issue ``texture.encode_failed`` and blocks the export.
    """
    pending: list[tuple[bpy.types.Image, DataPath, str]] = []
    jobs: list[TextureJob] = []
    seen: set[str] = set()
    temp = Path(tempfile.mkdtemp(prefix="anno_tex_"))
    try:
        for index, export in enumerate(ctx.image_exports):
            if export.data_path.key in seen:
                continue
            seen.add(export.data_path.key)
            name = export.image.name
            out_path = DataPath.of(f"{target_stem(export.data_path)}_0.dds")
            try:
                rgba = pack_channels(_slots(export.image, export.role), export.role)  # pixels read once
                digest = rgba_hash(rgba)  # of the packed result: a changed glow/gloss/ao slot counts too
                if str(export.image.anno.source_hash) == digest:
                    log.debug("texture %s unchanged", export.data_path)
                    continue
            except Exception as exc:
                log.exception("texture %s cannot be read", name)
                raise _block(ctx, name, export.data_path.text, exc) from exc
            jobs.append(TextureJob(export.role, temp / str(index) / "t", rgba=rgba, backend=_backend(ctx)))
            pending.append((export.image, out_path, digest))
        if not jobs:
            return []
        results = run_jobs(jobs, max(1, ctx.settings.worker_count))
        planned: list[PlannedFile] = []
        for (image, path, digest), result in zip(pending, results, strict=True):
            if result.path is None:
                raise _block(ctx, image.name, path.text, result.error)
            planned.append(PlannedFile(path, result.path.read_bytes(), _remember(image, digest)))
        return planned
    finally:
        shutil.rmtree(temp, ignore_errors=True)
