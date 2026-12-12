"""AnnoAssetProperties: asset-level data of an ASSET root object (docs/architecture.md)."""

from __future__ import annotations

import logging
from typing import Any

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, PointerProperty, StringProperty

from ...core.domain.asset_document import FloatStyle
from .element_data import AnnoElementData
from .list_selection import on_active_track, on_animation_model

log = logging.getLogger(__name__)


def _on_active_conditions(self: bpy.types.PropertyGroup, _context: Any) -> None:
    """The active condition state changed: re-place and show/hide the asset's elements."""
    try:
        from ..mapping.condition_state import apply_state

        owner = self.id_data
        if isinstance(owner, bpy.types.Object):
            apply_state(owner)
    except Exception:
        log.exception("applying the condition state failed")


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
        "active_conditions": IntProperty(
            name="Active Conditions",
            description="Condition bits on in the viewport state of this asset (signed 32 bit mask)",
            default=0,
            update=_on_active_conditions,
        ),
        "active_sequence_uid": StringProperty(
            name="Active Sequence",
            description="Uid of the SEQUENCE previewed in the viewport (empty: none; viewport only)",
            default="",
        ),
        "active_sequence_index": IntProperty(
            name="Sequence List Index",
            description="Index into the sub-elements of the SEQUENCE picked in the Sequences list (UI only)",
            default=-1,
        ),
        "active_track_index": IntProperty(
            name="Track List Index",
            description="Index into the sub-elements of the track picked in the Tracks list (UI only)",
            default=-1,
            update=on_active_track,
        ),
        "animation_model": PointerProperty(
            name="Model",
            description="Skinned model whose animation clips the Animations panel lists (UI only)",
            type=bpy.types.Object,
            poll=lambda _self, obj: obj.type == "ARMATURE",
            update=on_animation_model,
        ),
        "sequence_conditions": IntProperty(
            name="Sequence Conditions",
            description="Condition bits the previewed sequence has on at the current frame (signed 32 bit mask)",
            default=0,
        ),
        "condition_labels": StringProperty(
            name="Condition Labels",
            description="The asset's own names for Common condition bits, as JSON {bit: label} (Blender only)",
            default="",
        ),
        "source_hash": StringProperty(name="Source Hash", default=""),
    }


BPY_CLASSES = (AnnoAssetProperties,)
REGISTER_PRIORITY = 7
