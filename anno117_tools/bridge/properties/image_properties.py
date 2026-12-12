"""AnnoImageProperties: Image.anno, the texture path and role of an image (docs/architecture.md)."""

from __future__ import annotations

import bpy
from bpy.props import StringProperty


class AnnoImageProperties(bpy.types.PropertyGroup):
    __annotations__ = {
        "data_path": StringProperty(name="Data Path", default=""),
        "role": StringProperty(name="Role", default=""),
        "source_hash": StringProperty(name="Source Hash", default=""),
    }


BPY_CLASSES = (AnnoImageProperties,)
REGISTER_PRIORITY = 10
