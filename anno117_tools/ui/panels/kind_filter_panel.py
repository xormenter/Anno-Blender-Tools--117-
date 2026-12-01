"""ANNO_PT_kind_filter: popover in the 3D viewport header to show / select only some Anno kinds.

Stateless: every button shows what Blender's eye and ``hide_select`` flags say right now (a partly set group is
drawn pressed with its count) and writes straight back to them.
"""

from __future__ import annotations

import logging
from typing import Any

import bpy

from ...bridge import kind_filter
from ...bridge.error_log import report_error
from ...bridge.kind_groups import KIND_GROUPS
from ...bridge.kind_presets import KIND_PRESETS

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 55
_EYE = {kind_filter.ALL: "HIDE_OFF", kind_filter.MIXED: "HIDE_OFF", kind_filter.NONE: "HIDE_ON"}
_SELECT = {
    kind_filter.ALL: "RESTRICT_SELECT_OFF",
    kind_filter.MIXED: "RESTRICT_SELECT_OFF",
    kind_filter.NONE: "RESTRICT_SELECT_ON",
}


def _toggle(row: Any, group_key: str, axis: str, state: str, icons: dict[str, str]) -> None:
    sub = row.row(align=True)
    sub.active = state != kind_filter.EMPTY
    op = sub.operator(
        "anno.kind_filter_toggle",
        text="",
        icon=icons.get(state, "BLANK1"),
        depress=state == kind_filter.MIXED,
    )
    op.group = group_key
    op.axis = axis


class ANNO_PT_kind_filter(bpy.types.Panel):
    bl_idname = "ANNO_PT_kind_filter"
    bl_label = "Anno Kinds"
    bl_space_type = "VIEW_3D"
    bl_region_type = "HEADER"

    def draw(self, context: Any) -> None:
        """One row per kind group: label with count, eye and select toggles; presets on top."""
        layout = self.layout
        try:
            presets = layout.grid_flow(row_major=True, columns=2, even_columns=True, align=True)
            for preset in KIND_PRESETS:
                presets.operator("anno.kind_filter_preset", text=preset.label, icon=preset.icon).preset = preset.key
            layout.separator()
            header = layout.row()
            header.label(text="")
            header.label(text="", icon="HIDE_OFF")
            header.label(text="", icon="RESTRICT_SELECT_OFF")
            layer = context.view_layer
            for group in KIND_GROUPS:
                row = layout.row(align=True)
                total = len(kind_filter.group_objects(layer, group))
                row.label(text=f"{group.label} ({total})", icon=group.icon)
                _toggle(row, group.key, "VISIBLE", kind_filter.visibility_state(layer, group), _EYE)
                _toggle(row, group.key, "SELECTABLE", kind_filter.selectable_state(layer, group), _SELECT)
        except Exception:
            report_error("kind filter popover failed to draw", once=True, logger=log)
            self.layout.label(text="Kind filter failed, see the log", icon="ERROR")


def _header_button(self: bpy.types.Header, context: Any) -> None:
    self.layout.popover(ANNO_PT_kind_filter.bl_idname, text="", icon="FILTER")


def register_extra() -> None:
    """Add the popover button to the 3D viewport header."""
    bpy.types.VIEW3D_HT_header.append(_header_button)


def unregister_extra() -> None:
    """Remove the header button again."""
    bpy.types.VIEW3D_HT_header.remove(_header_button)


BPY_CLASSES = (ANNO_PT_kind_filter,)
