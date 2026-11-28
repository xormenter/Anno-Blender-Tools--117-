"""Choose the rdm vertex format a mesh needs (05 section 4, R5 G10, R1 format table)."""

from __future__ import annotations

from ..errors import UnsupportedError
from .vertex_format import VertexFormat

_BASE = "P4h_N4b_G4b_B4b_T2h"
_UV2 = "P3f_N4b_G4b_B4b_T2f_T2f_C4b"


def _compatible(name: str, skinned: bool, bones_per_vertex: int, color_sets: int, uv_sets: int) -> bool:
    try:
        fmt = VertexFormat.parse(name)
    except UnsupportedError:
        return False
    if not fmt.has("N"):
        return False
    if skinned:
        if not fmt.has("I") or (bones_per_vertex > 1 and not fmt.has("W")):
            return False
    elif fmt.has("I") or fmt.has("W"):
        return False
    return fmt.count("C") >= min(color_sets, 2) and fmt.count("T") >= max(1, min(uv_sets, 2))


def derive_vertex_format(
    material_shader_id: int | None,
    skinned: bool,
    bones_per_vertex: int,
    color_sets: int,
    uv_sets: int,
    current: str | None,
) -> str:
    """The format name for a mesh; ``current`` wins while it still supplies everything the mesh has.

    Static: ``P4h_N4b_G4b_B4b_T2h`` plus one ``_C4b`` per colour set (at most two); two UV sets need
    ``P3f_N4b_G4b_B4b_T2f_T2f_C4b``. Skinned: ``..._T2h_I4b`` for one bone per vertex, ``..._I4b_W4b`` for more.
    Cloth (``P3f_N3f_G3f_B3f_T2f_C4c``) and decal (``P4h_N4b_T2h_C4b``) formats are kept through ``current``.
    ``material_shader_id`` is accepted for shader specific overrides; no shader forces a format yet.
    """
    del material_shader_id  # reserved: the shader schema may name a required format later
    if current and _compatible(current, skinned, bones_per_vertex, color_sets, uv_sets):
        return current
    if skinned:
        return f"{_BASE}_I4b" if bones_per_vertex <= 1 else f"{_BASE}_I4b_W4b"
    if uv_sets >= 2:
        return _UV2
    return _BASE + "_C4b" * max(0, min(color_sets, 2))
