"""Cheap scan of a cfg for the files it references (no full decode)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..domain.data_path import DataPath

_TAG_PATH = re.compile(r">\s*([^<>\r\n]+?\.(cfg|rdm|fbx|dds|psd|png|tga))\s*<", re.IGNORECASE)
_MESH_SUFFIXES = frozenset({".rdm", ".fbx"})
_CFG_SUFFIX = ".cfg"


@dataclass(frozen=True, slots=True)
class Dependencies:
    """Distinct referenced paths in first-seen order."""

    sub_cfgs: tuple[str, ...] = ()
    rdms: tuple[str, ...] = ()
    textures: tuple[str, ...] = ()


def scan_dependencies(cfg_bytes: bytes) -> Dependencies:
    """Collect sub-cfg, mesh (rdm/fbx as written) and texture paths from tag texts."""
    cfgs: dict[str, None] = {}
    rdms: dict[str, None] = {}
    textures: dict[str, None] = {}
    for match in _TAG_PATH.finditer(cfg_bytes.decode("latin-1")):
        path = DataPath.of(match.group(1))
        suffix = path.suffix
        key = path.key
        if suffix == _CFG_SUFFIX:
            cfgs.setdefault(key, None)
        elif suffix in _MESH_SUFFIXES:
            rdms.setdefault(key, None)
        else:
            textures.setdefault(key, None)
    return Dependencies(tuple(cfgs), tuple(rdms), tuple(textures))
