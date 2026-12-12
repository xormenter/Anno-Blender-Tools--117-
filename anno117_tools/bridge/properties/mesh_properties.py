"""AnnoMeshProperties: Mesh.anno, source and export bookkeeping of an rdm mesh (docs/architecture.md)."""

from __future__ import annotations

import bpy
from bpy.props import StringProperty


class AnnoMeshProperties(bpy.types.PropertyGroup):
    __annotations__ = {
        "data_path": StringProperty(name="Data Path", default=""),
        "rdm_meta": StringProperty(name="RDM Metadata", default=""),
        "source_hash": StringProperty(name="Source Hash", default=""),
        "export_hash": StringProperty(name="Export Hash", default=""),
        "vertex_format": StringProperty(name="Vertex Format", default=""),
    }


BPY_CLASSES = (AnnoMeshProperties,)
REGISTER_PRIORITY = 10
