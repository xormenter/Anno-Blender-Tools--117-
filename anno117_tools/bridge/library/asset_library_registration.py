"""Registers the cache folder as the Blender asset library "Anno 117 Game" and writes its catalog file."""

from __future__ import annotations

import logging
from collections.abc import Iterable
from pathlib import Path

import bpy

from ...core.library.catalogs import write_catalog_file

log = logging.getLogger(__name__)

LIBRARY_NAME = "Anno 117 Game"
CATALOG_FILE = "blender_assets.cats.txt"


def register_asset_library(cache_root: Path, name: str = LIBRARY_NAME) -> bool:
    """Make ``cache_root`` the directory of the user asset library ``name`` (import method LINK).

    Idempotent: an existing library of that name is re-pointed, never duplicated.
    Returns True when the preferences changed.
    """
    libraries = bpy.context.preferences.filepaths.asset_libraries
    directory = str(cache_root)
    changed = False
    library = next((lib for lib in libraries if lib.name == name), None)
    if library is None:
        library = libraries.new(name=name, directory=directory)
        changed = True
    elif Path(library.path) != cache_root:
        library.path = directory
        changed = True
    if library.import_method != "LINK":
        library.import_method = "LINK"
        changed = True
    if not library.use_relative_path:
        library.use_relative_path = True
        changed = True
    if changed:
        log.info("asset library %r registered at %s", name, directory)
    return changed


def unregister_asset_library(name: str = LIBRARY_NAME) -> bool:
    """Remove the user asset library ``name``. Returns True when it existed."""
    libraries = bpy.context.preferences.filepaths.asset_libraries
    library = next((lib for lib in libraries if lib.name == name), None)
    if library is None:
        return False
    libraries.remove(library)
    return True


def write_library_catalogs(cache_root: Path, catalog_paths: Iterable[str]) -> Path:
    """Write ``blender_assets.cats.txt`` in ``cache_root`` for the given catalog paths (and their ancestors)."""
    target = cache_root / CATALOG_FILE
    write_catalog_file(target, (p for p in catalog_paths if p))
    return target
