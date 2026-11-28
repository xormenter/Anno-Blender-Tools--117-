"""UIList of the LOD meshes of a MODEL object."""

from __future__ import annotations

from typing import Any

import bpy

REGISTER_PRIORITY = 50


class ANNO_UL_lods(bpy.types.UIList):
    bl_idname = "ANNO_UL_lods"

    def draw_item(
        self,
        context: Any,
        layout: Any,
        data: Any,
        item: Any,
        icon: int,
        active_data: Any,
        active_propname: str,
        index: int,
    ) -> None:
        """Draw ``LOD n  <mesh>  <path>``."""
        row = layout.row(align=True)
        row.label(text=f"LOD {item.lod}")
        row.label(text=item.mesh.name if item.mesh is not None else "(no mesh)", icon="MESH_DATA")
        row.label(text=str(item.data_path))


BPY_CLASSES = (ANNO_UL_lods,)
