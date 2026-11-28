"""Blender asset catalog file (blender_assets.cats.txt) helpers."""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from pathlib import Path

from ..domain.data_path import DataPath

_NAMESPACE = uuid.UUID("a1170000-0000-4000-8000-000000000117")
_HEADER = (
    "# This is an Asset Catalog Definition file for Blender.\n"
    "#\n"
    "# Empty lines and lines starting with `#` will be ignored.\n"
    "# The first non-ignored line should be the version indicator.\n"
    '# Other lines are of the format "UUID:catalog/path/for/assets:simple catalog name"\n'
    "\n"
    "VERSION 1\n"
    "\n"
)


def catalog_path_for(data_path: DataPath) -> str:
    """Catalog folder of a cfg: its parent folder, lowercase, without the leading `data/`."""
    parent = data_path.parent.key
    if parent == "data":
        return ""
    return parent[5:] if parent.startswith("data/") else parent


def catalog_id_for(catalog_path: str) -> str:
    """Deterministic catalog UUID for a catalog path."""
    return str(uuid.uuid5(_NAMESPACE, catalog_path.lower()))


def write_catalog_file(path: Path, catalog_paths: Iterable[str]) -> None:
    """Write the catalog file with every given path and all its ancestors, sorted and deterministic."""
    all_paths: set[str] = set()
    for catalog in catalog_paths:
        parts = [p for p in catalog.lower().split("/") if p]
        for i in range(1, len(parts) + 1):
            all_paths.add("/".join(parts[:i]))
    lines = [f"{catalog_id_for(p)}:{p}:{p.replace('/', '-')}\n" for p in sorted(all_paths)]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_HEADER + "".join(lines), encoding="utf-8", newline="\n")
