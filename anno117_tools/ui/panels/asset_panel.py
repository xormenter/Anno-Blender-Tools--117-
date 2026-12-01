"""ANNO_PT_asset, ANNO_PT_asset_settings, ANNO_PT_condition_state: asset header, setup and viewport state."""

from __future__ import annotations

import logging
from typing import Any

import bpy

from ...bridge import kinds
from ...bridge.animation.preview_driver import plan_of
from ...bridge.animation.sequence_rows import asset_sequences
from ...bridge.error_log import report_error
from ...bridge.feedback.feedback_nodes import sequence_label
from ...bridge.mapping.condition_state import (
    bit_setters,
    bit_users,
    condition_labels,
    effective_conditions,
    known_states,
    sequences_showing,
    unsigned,
)
from ...core.game_data.condition_catalog import ConditionCatalog
from .catalog_access import catalogs
from .catalog_widgets import draw_catalogs
from .panel_helpers import active_element_object, draw_operator, find_asset_root, panel_services

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 50


def _names(conditions: Any, mask: int) -> str:
    return " + ".join(name for _bit, name in conditions.bits(mask)) or "base"


def sequence_title(catalog: Any, sequence: Any) -> str:
    """``"Building / Work (6)"``; the id alone without a catalog."""
    return sequence_label(catalog, sequence.sequence_id)


MAX_SEQUENCE_BUTTONS = 6
MAX_HELP_ROWS = 4


def sequence_choice_label(catalog: Any, sequence: Any, conditions: Any = None) -> str:
    """``"Building / Work (6)  → Common01"``: the title and, when it sets any, the bits."""
    names = conditions if conditions is not None else ConditionCatalog.fallback()
    mask = sequence.state_mask()
    title = sequence_title(catalog, sequence)
    return f"{title}   → {_names(names, mask)}" if mask else title


def _bit_grid(layout: Any, conditions: Any, user: int, bits: list[int], columns: int, locked: dict[int, str]) -> None:
    grid = layout.grid_flow(row_major=True, columns=columns, even_columns=True, align=True)
    for bit in bits:
        if bit in locked:  # on through the sequence: the user cannot switch it off here
            draw_operator(
                grid,
                "anno.condition_info",
                text=conditions.name(bit),
                icon="LINKED",
                depress=True,
                tip=f"On through the sequence {locked[bit]}",
            )
            continue
        draw_operator(
            grid,
            "anno.toggle_active_condition_bit",
            text=conditions.name(bit),
            depress=bool((user >> bit) & 1),
            bit=bit,
        )


def _bit_title(conditions: Any, labels: dict[int, str], bit: int) -> str:
    label = labels.get(bit)
    return f"{label} ({conditions.name(bit)})" if label else str(conditions.name(bit))


def _draw_bit_help(layout: Any, root: Any, conditions: Any, catalog: Any, bits: list[int]) -> None:
    """Per used bit: its label button, the sequences that set it and how many parts use it (each with Select)."""
    labels = condition_labels(root)
    for bit in bits:
        box = layout.box()
        row = box.row(align=True)
        row.label(text=_bit_title(conditions, labels, bit))
        draw_operator(row, "anno.set_condition_label", text="", icon="GREASEPENCIL", bit=bit)
        setters = bit_setters(root, bit)
        users = bit_users(root, bit)
        for sequence in setters[:MAX_HELP_ROWS]:
            row = box.row(align=True)
            row.label(text=f"set by {sequence_title(catalog, sequence)}", icon="ACTION")
            draw_operator(row, "anno.select_sequence", text="Select", uid=sequence.uid)
        if len(setters) > MAX_HELP_ROWS:
            box.label(text=f"set by {len(setters) - MAX_HELP_ROWS} more sequences")
        if not setters:
            box.label(text="set by: nothing", icon="DOT")
        row = box.row(align=True)
        row.label(text=f"used by {len(users)} part{'s' if len(users) != 1 else ''}", icon="OBJECT_DATA")
        if users:
            draw_operator(row, "anno.select_bit_users", text="Select", bit=bit)


def draw_visible_in(layout: Any, obj: Any, catalog: Any) -> None:
    """``Visible in: Work, Idle`` for a part with a VISIBILITY_TRANSFORM."""
    if not any(s.spec == "VISIBILITY_TRANSFORM" for s in obj.anno.element.sub_elements):
        return
    shown = sequences_showing(obj)
    root = find_asset_root(obj)
    total = len(asset_sequences(root)) if root is not None else 0
    names = [sequence_title(catalog, s) for s in shown[:MAX_HELP_ROWS]]
    if len(shown) > MAX_HELP_ROWS:
        names.append(f"+{len(shown) - MAX_HELP_ROWS}")
    text = ", ".join(names) if names else "no sequence"
    layout.label(text=f"Visible in: {text}" + (" (all)" if total and len(shown) == total else ""), icon="HIDE_OFF")


def _linked_subfiles(root: Any) -> int:
    return sum(
        1
        for o in root.children_recursive
        if str(o.anno.kind) == kinds.FILE and o.instance_type == "COLLECTION" and o.instance_collection is not None
    )


def _draw_sequences(layout: Any, root: Any, conditions: Any, catalog: Any, context: Any) -> dict[int, str]:
    """The Sequence row: None plus every sequence; returns bit -> sequence title of the bits on through it."""
    sequences = asset_sequences(root)
    if not sequences:
        return {}
    active_uid = str(root.anno.asset.active_sequence_uid)
    layout.label(text="Sequence", icon="ACTION")
    active = next((s for s in sequences if s.uid == active_uid), None)
    column = layout.column(align=True)
    if len(sequences) > MAX_SEQUENCE_BUTTONS:  # workers have dozens: one search field instead of a long list
        text = sequence_choice_label(catalog, active, conditions) if active is not None else "None (static)"
        draw_operator(column, "anno.choose_sequence", text=f"{text}", icon="VIEWZOOM")
        column.label(text=f"{len(sequences)} sequences, click to search")
    else:
        draw_operator(column, "anno.show_sequence", text="None (static)", depress=active is None, uid="")
        for sequence in sequences:
            draw_operator(
                column,
                "anno.show_sequence",
                text=sequence_choice_label(catalog, sequence, conditions),
                icon="PLAY",
                depress=sequence is active,
                uid=sequence.uid,
            )
    if active is None:
        return {}
    plan = plan_of(root)
    row = layout.row(align=True)
    screen = getattr(context, "screen", None)
    playing = screen is not None and screen.is_animation_playing
    draw_operator(
        row, "screen.animation_play", text="Pause" if playing else "Play", icon="PAUSE" if playing else "PLAY"
    )
    draw_operator(row, "anno.show_sequence", text="Stop", icon="SNAP_FACE", uid="")
    draw_operator(row, "anno.sequence_on_all_assets", text="All assets", icon="WORLD", sequence_id=active.sequence_id)
    if plan is not None:
        loop = "loops" if plan.looped else "once"
        clips = len(plan.clips)
        layout.label(text=f"{plan.cycle:.1f} s, {loop}, {clips} clip{'s' if clips != 1 else ''}", icon="TIME")
    title = sequence_title(catalog, active)
    mask = unsigned(root.anno.asset.sequence_conditions)
    return {bit: title for bit in range(32) if (mask >> bit) & 1}


def draw_condition_state(layout: Any, root: Any, conditions: Any, catalog: Any = None, context: Any = None) -> None:
    """The asset's viewport state: the previewed sequence, the states its elements use, then single bits."""
    user = unsigned(root.anno.asset.active_conditions)
    active = effective_conditions(root)
    previewing = bool(root.anno.asset.active_sequence_uid)
    header, body = layout.panel(f"anno_condition_state_{root.name}", default_closed=active == 0 and not previewing)
    header.label(text=f"State: {_names(conditions, active)}", icon="MODIFIER")
    if body is None:
        return
    locked = _draw_sequences(body, root, conditions, catalog, context)
    sequences, transformers, _named = known_states(root)
    states = [m for m in transformers if m not in sequences]
    body.separator(factor=0.5)
    column = body.column(align=True)
    draw_operator(column, "anno.reset_condition_view", text="Base (nothing hidden)", depress=active == 0)
    for mask in states:
        draw_operator(
            column,
            "anno.set_active_conditions",
            text=_names(conditions, mask),
            icon="OBJECT_ORIGIN",
            depress=mask == user,
            value=str(mask),
        )
    if not states and not sequences:
        body.label(text="No element of this asset depends on a condition", icon="INFO")
    used = active
    for mask in (*sequences, *transformers):
        used |= mask
    used_bits = [bit for bit, _name in conditions.items() if (used >> bit) & 1]
    if used_bits:
        body.label(text="Bits:")
        _bit_grid(body, conditions, user, used_bits, 2, locked)
    if used_bits:
        help_header, help_body = body.panel(f"anno_condition_help_{root.name}", default_closed=True)
        help_header.label(text="Set by / used by")
        if help_body is not None:
            _draw_bit_help(help_body, root, conditions, catalog, used_bits)
    other, rest = body.panel(f"anno_condition_all_bits_{root.name}", default_closed=True)
    other.label(text="All other bits")
    if rest is not None:
        _bit_grid(rest, conditions, user, [b for b, _n in conditions.items() if not (used >> b) & 1], 2, locked)
    linked = _linked_subfiles(root) if active or previewing else 0
    if linked:
        body.label(text=f"{linked} linked sub-file(s) stay static; Make Real to preview them", icon="INFO")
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
        """Root name, Select (from a child) / Validate / Export buttons; the MAIN element is the Element panel's."""
        layout = self.layout
        active = active_element_object(context)
        root = find_asset_root(active)
        if root is None:
            return
        try:
            row = layout.row(align=True)
            row.label(text=root.name, icon="OUTLINER_OB_EMPTY")
            if active is not root:
                draw_operator(row, "anno.select_asset_root", text="Select asset root", icon="RESTRICT_SELECT_OFF")
            row = layout.row(align=True)
            draw_operator(row, "anno.validate_asset", text="Validate", icon="CHECKMARK")
            draw_operator(row, "anno.export_asset", text="Export", icon="EXPORT")
        except Exception:
            report_error("asset panel failed to draw", once=True, logger=log)
            layout.label(text="Asset panel failed, see the log", icon="ERROR")


class ANNO_PT_asset_settings(bpy.types.Panel):
    bl_idname = "ANNO_PT_asset_settings"
    bl_label = "Asset Setup"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Anno Asset"
    bl_order = 0

    @classmethod
    def poll(cls, context: Any) -> bool:
        """Shown when the active object belongs to an asset."""
        return find_asset_root(active_element_object(context)) is not None

    def draw(self, context: Any) -> None:
        """Data path, float style, export toggles, Export As and Make all instances real."""
        layout = self.layout
        root = find_asset_root(active_element_object(context))
        if root is None:
            return
        try:
            asset = root.anno.asset
            layout.prop(asset, "data_path", text="Data path")
            layout.prop(asset, "float_style")
            row = layout.row(align=True)
            row.prop(asset, "export_cfg", toggle=True, text="CFG")
            row.prop(asset, "export_ifo", toggle=True, text="IFO")
            row.prop(asset, "export_fc", toggle=True, text="FC")
            draw_operator(layout, "anno.export_asset_as", text="Export As", icon="FILE_FOLDER")
            draw_operator(
                layout, "anno.make_all_real", text="Make all instances real", icon="OUTLINER_OB_GROUP_INSTANCE"
            )
        except Exception:
            report_error("asset settings panel failed to draw", once=True, logger=log)
            layout.label(text="Asset settings failed, see the log", icon="ERROR")


class ANNO_PT_condition_state(bpy.types.Panel):
    bl_idname = "ANNO_PT_condition_state"
    bl_label = "Condition State"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Anno Preview"
    bl_order = 1

    @classmethod
    def poll(cls, context: Any) -> bool:
        """Shown when the active object belongs to an asset."""
        return find_asset_root(active_element_object(context)) is not None

    def draw(self, context: Any) -> None:
        """Sequence playback, condition states and bits of the asset."""
        layout = self.layout
        root = find_asset_root(active_element_object(context))
        if root is None:
            return
        try:
            draw_catalogs(layout, context, "conditions", "sequences")
            draw_condition_state(layout, root, panel_services(context).conditions, catalogs(context).sequences, context)
        except Exception:
            report_error("condition state panel failed to draw", once=True, logger=log)
            layout.label(text="Condition state panel failed, see the log", icon="ERROR")


BPY_CLASSES = (ANNO_PT_asset, ANNO_PT_asset_settings, ANNO_PT_condition_state)
