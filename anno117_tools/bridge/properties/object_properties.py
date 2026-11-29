"""AnnoObjectProperties: Object.anno, the Blender-side state of one scene object (01 §7, §9)."""

from __future__ import annotations

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, PointerProperty, StringProperty

from ..kinds import ALL_KINDS, NONE
from .asset_properties import AnnoAssetProperties
from .element_data import AnnoElementData
from .model_properties import AnnoModelProperties

_KIND_ITEMS = tuple((kind, kind, "") for kind in ALL_KINDS)


class AnnoObjectProperties(bpy.types.PropertyGroup):
    __annotations__ = {
        "kind": EnumProperty(name="Kind", items=_KIND_ITEMS, default=NONE),
        "list_key": StringProperty(name="List Key", default=""),
        "order": IntProperty(name="Order", default=0),
        "element": PointerProperty(name="Element", type=AnnoElementData),
        "transform_index": IntProperty(name="Transform Index", default=-1),
        "condition_hidden": BoolProperty(name="Hidden By Condition State", default=False),
        "prompted_conditions": IntProperty(name="Prompted Condition State", default=0),
        "prompted_conditions_set": BoolProperty(name="Prompted Condition State Set", default=False),
        "model": PointerProperty(name="Model", type=AnnoModelProperties),
        "asset": PointerProperty(name="Asset", type=AnnoAssetProperties),
    }


BPY_CLASSES = (AnnoObjectProperties,)
REGISTER_PRIORITY = 10
