"""AnnoMaterialProperties: Material.anno, the MATERIAL element of a material (docs/architecture.md)."""

from __future__ import annotations

import bpy
from bpy.props import BoolProperty, PointerProperty

from .element_data import AnnoElementData


class AnnoMaterialProperties(bpy.types.PropertyGroup):
    __annotations__ = {
        "element": PointerProperty(name="Element", type=AnnoElementData),
        "generated_tree": BoolProperty(name="Generated Node Tree", default=False),
    }


BPY_CLASSES = (AnnoMaterialProperties,)
REGISTER_PRIORITY = 10
