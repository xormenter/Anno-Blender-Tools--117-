"""ANNO_PT_asset: asset settings, export buttons and the MAIN fields."""

from __future__ import annotations

import logging
from typing import Any

import bpy

from ...bridge.mapping.condition_state import known_states, unsigned
from .field_drawer import draw_element, draw_sub_elements
from .panel_helpers import active_element_object, draw_operator, find_asset_root, panel_services

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 50


def _names(conditions: Any, mask: int) -> str:
    return " + ".join(name for _bit, name in conditions.bits(mask)) or "base"


def _bit_grid(layout: Any, conditions: Any, active: int, bits: list[int], columns: int) -> None:
    grid = layout.grid_flow(row_major=True, columns=columns, even_columns=True, align=True)
    for bit in bits:
        draw_operator(
            grid,
            "anno.toggle_active_condition_bit",
            text=conditions.name(bit),
            depress=bool((active >> bit) & 1),
            bit=bit,
        )


def draw_condition_state(layout: Any, root: Any, conditions: Any) -> None:
    """The asset's viewport condition state: the states its elements use, then single bits."""
    active = unsigned(root.anno.asset.active_conditions)
    header, body = layout.panel(f"anno_condition_state_{root.name}", default_closed=active == 0)
    header.label(text=f"Condition state: {_names(conditions, active)}", icon="MODIFIER")
    if body is None:
        return
    sequences, transformers = known_states(root)
    states = sorted({*sequences, *transformers})
    column = body.column(align=True)
    draw_operator(column, "anno.reset_condition_view", text="Base (nothing hidden)", depress=active == 0)
    for mask in states:
        icon = "ACTION" if mask in sequences else "OBJECT_ORIGIN"
        draw_operator(
            column,
            "anno.set_active_conditions",
            text=_names(conditions, mask),
            icon=icon,
            depress=mask == active,
            value=str(mask),
        )
    if not states:
        body.label(text="No element of this asset depends on a condition", icon="INFO")
    used = 0
    for mask in (*states, active):
        used |= mask
    used_bits = [bit for bit, _name in conditions.items() if (used >> bit) & 1]
    if used_bits:
        body.label(text="Combine bits:")
        _bit_grid(body, conditions, active, used_bits, 2)
    other, rest = body.panel(f"anno_condition_all_bits_{root.name}", default_closed=True)
    other.label(text="All other bits")
    if rest is not None:
        _bit_grid(rest, conditions, active, [b for b, _n in conditions.items() if not (used >> b) & 1], 2)
    draw_operator(body, "anno.apply_condition_state", text="Re-apply state", icon="FILE_REFRESH")


class ANNO_PT_asset(bpy.types.Panel):
    bl_idname = "ANNO_PT_asset"
    bl_label = "Asset"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Anno"
    bl_order = 1

    @classmethod
    def poll(cls, context: Any) -> bool:
        """Shown when the active object belongs to an asset."""
        return find_asset_root(active_element_object(context)) is not None

    def draw(self, context: Any) -> None:
        """Data path, float style, export toggles, Validate / Export buttons and the MAIN element."""
        layout = self.layout
        root = find_asset_root(active_element_object(context))
        if root is None:
            return
        try:
            asset = root.anno.asset
            layout.label(text=root.name, icon="OUTLINER_OB_EMPTY")
            layout.prop(asset, "data_path", text="Data path")
            layout.prop(asset, "float_style")
            row = layout.row(align=True)
            row.prop(asset, "export_cfg", toggle=True, text="CFG")
            row.prop(asset, "export_ifo", toggle=True, text="IFO")
            row.prop(asset, "export_fc", toggle=True, text="FC")
            row = layout.row(align=True)
            draw_operator(row, "anno.validate_asset", text="Validate", icon="CHECKMARK")
            draw_operator(row, "anno.export_asset", text="Export", icon="EXPORT")
            draw_operator(row, "anno.export_asset_as", text="Export As", icon="FILE_FOLDER")
            draw_operator(layout, "anno.make_all_real", text="Make all instances real", icon="OUTLINER_OB_GROUP_INSTANCE")
            services = panel_services(context)
            draw_condition_state(layout, root, services.conditions)
            data = root.anno.element
            if data.spec:
                spec = services.registry.spec(str(data.spec))
                draw_element(
                    layout, data, spec, hidden=frozenset(), registry=services.registry, conditions=services.conditions
                )
                draw_sub_elements(layout, data, services.registry, conditions=services.conditions)
        except Exception:
            log.exception("asset panel failed to draw")
            layout.label(text="Asset panel failed, see the log", icon="ERROR")


BPY_CLASSES = (ANNO_PT_asset,)
