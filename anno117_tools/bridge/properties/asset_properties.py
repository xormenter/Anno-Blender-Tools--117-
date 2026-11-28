"""AnnoAssetProperties: asset-level data of an ASSET root object (01 §7)."""

from __future__ import annotations

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, PointerProperty, StringProperty

from ...core.domain.asset_document import FloatStyle
from .element_data import AnnoElementData

_FLOAT_STYLE_ITEMS = tuple((style.value, style.value, "") for style in FloatStyle)


class AnnoAssetProperties(bpy.types.PropertyGroup):
    __annotations__ = {
        "data_path": StringProperty(name="Data Path", default=""),
        "cfg_root": PointerProperty(name="CFG Root", type=AnnoElementData),
        "float_style": EnumProperty(name="Float Style", items=_FLOAT_STYLE_ITEMS, default=FloatStyle.SHORTEST.value),
        "info_float_style": EnumProperty(
            name="Info Float Style", items=_FLOAT_STYLE_ITEMS, default=FloatStyle.SHORTEST.value
        ),
        "fc_float_style": EnumProperty(
            name="FC Float Style", items=_FLOAT_STYLE_ITEMS, default=FloatStyle.SHORTEST.value
        ),
        "preamble": StringProperty(name="Preamble", default=""),
        "export_cfg": BoolProperty(name="Export CFG", default=True),
        "export_ifo": BoolProperty(name="Export IFO", default=True),
        "export_fc": BoolProperty(name="Export FC", default=True),
        "schema_version": IntProperty(name="Schema Version", default=0),
        "coord_version": IntProperty(name="Coordinate Version", default=0),
        "source_hash": StringProperty(name="Source Hash", default=""),
    }


BPY_CLASSES = (AnnoAssetProperties,)
REGISTER_PRIORITY = 7
