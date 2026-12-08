"""LOD files of a model: naming, and which levels still show the game's mesh under the mod's own LOD 0."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ...core.domain.data_path import DataPath
from .. import kinds

if TYPE_CHECKING:
    from pathlib import Path

    from bpy.types import Object

_LOD0 = "_lod0"


def mesh_object_of(obj: Object) -> Object:
    """The object holding the mesh and LOD list of a model (the mesh child of a skinned model's armature)."""
    if obj.type != "ARMATURE":
        return obj
    return next((c for c in obj.children if c.type == "MESH" and c.anno.kind == kinds.NONE), obj)


def level_path(obj: Object, level: int) -> str:
    """Where LOD ``level`` belongs: named after the current LOD 0 ("" when the model has no file yet)."""
    mesh_obj = mesh_object_of(obj)
    paths = {int(i.lod): str(i.data_path) for i in mesh_obj.anno.model.lods}
    if not paths:
        return str(mesh_obj.data.anno.data_path)
    lod0 = paths.get(0, "")
    marker = lod0.rfind(_LOD0)
    if level == 0 or marker < 0:
        return paths.get(level, "")
    return f"{lod0[:marker]}_lod{level}{lod0[marker + len(_LOD0) :]}"


def lod_gaps(obj: Object, mod_root: Path, game_dir: Path | None) -> list[str]:
    """Levels that are still the game's file although the mod folder has its own LOD 0.

    A missing level is fine: the game then shows the next higher one.
    """

    def has(root: Path | None, text: str) -> bool:
        return root is not None and bool(text) and root.joinpath(*DataPath.of(text).text.split("/")).is_file()

    levels = sorted(int(i.lod) for i in mesh_object_of(obj).anno.model.lods)
    if not has(mod_root, level_path(obj, 0)):
        return []
    gaps: list[str] = []
    for level in levels:
        path = level_path(obj, level)
        if level == 0 or has(mod_root, path):
            continue
        if has(game_dir, path):
            gaps.append(f"LOD {level} is still the game's mesh")
    return gaps
