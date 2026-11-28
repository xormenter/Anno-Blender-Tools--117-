"""Minimal SubFileProvider that links sub-files from already-built cache blends (T38 will generalise it)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING

import bpy

from ...core.domain.data_path import DataPath

if TYPE_CHECKING:
    from bpy.types import Collection

log = logging.getLogger(__name__)


def cache_blend_path(cache_root: Path, data_path: DataPath) -> Path:
    """Where the cache blend of a cfg lives: ``<cache_root>/cfg/<data_path>.blend``."""
    return cache_root.joinpath("cfg", *data_path.text.split("/")).with_name(data_path.name + ".blend")


class CacheSubFileProvider:
    """Returns the asset collection of a sub-file by linking its cache blend (read-only, shared).

    A missing blend or a failing link gives ``None``: the FILE object then stays a placeholder.
    Linking the same blend twice returns the same linked collection (Blender reuses the library).
    """

    def __init__(self, cache_root: Path) -> None:
        self.cache_root = cache_root

    def instance_collection(self, data_path: DataPath) -> Collection | None:
        """The linked collection of ``data_path``'s cache blend, or None when it is not built."""
        blend = cache_blend_path(self.cache_root, data_path)
        if not blend.is_file():
            log.warning("sub-file %s is not built (%s)", data_path, blend)
            return None
        try:
            with bpy.data.libraries.load(str(blend), link=True, assets_only=True) as (src, dst):
                dst.collections = list(src.collections)[:1]
        except Exception:
            log.exception("cannot link sub-file %s from %s", data_path, blend)
            return None
        linked = [c for c in dst.collections if c is not None]
        return linked[0] if linked else None
