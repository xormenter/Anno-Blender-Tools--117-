"""ANNO_PT_feedback: edit the feedback configs of an asset (actors, loops, steps), see 16 §8.3."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, ClassVar

import bpy

from ...bridge.error_log import report_error
from ...bridge.feedback.feedback_edit_state import (
    DUMMY_KEYS,
    SEQUENCE_KEYS,
    TIME_KEYS,
    active_config,
    active_loop,
    active_step,
    config_nodes,
    edit_props,
    element_name,
    loop_views,
)
from ...bridge.feedback.feedback_field_edit import int_list
from ...bridge.feedback.feedback_model import loop_keys
from ...bridge.feedback.feedback_nodes import (
    BRANCH_ITEM,
    STEP,
    child_nodes,
    config_guids,
    find_feedback_group,
    guid_label,
    node_int,
    sequence_label,
    step_type_name,
    sub_nodes,
)
from ...bridge.feedback.feedback_services import unit_resolver
from ...bridge.feedback.sub_node import SubNode
from ...bridge.properties.field_access import find_field
from ...core.feedback import feedback_templates as tpl
from ...core.feedback import step as step_kinds
from .catalog_access import catalogs
from .catalog_widgets import draw_catalogs
from .field_drawer import draw_element
from .panel_helpers import draw_operator, panel_services

if TYPE_CHECKING:
    from bpy.types import Context, Object, UILayout

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 50

_LIST_ROWS = 5
_RECHECK_SECONDS = 1.0  # how stale the drawn unit info may be after a ModOps patch file of the mod changed
_SCALARS: dict[int, tuple[tuple[str, str], ...]] = {
    0: (
        ("SpeedFactorF", "Speed"),
        ("WalkFromCurrentPosition", "From current position"),
        ("UseTargetDummyDirection", "Face target direction"),
    ),
    1: (("MinPlayCount", "Min plays"), ("MaxPlayCount", "Max plays"), ("ResetStartTime", "Reset start time")),
    4: (("SpeedFactorF", "Speed"), ("MoveToSplineStart", "Move to start"), ("FollowBackwards", "Backwards")),
    6: (("ShowObject", "Show"), ("FadingMode", "Fading mode")),
    7: (("BarrierId", "Barrier"),),
    9: (("m_MinScaleFactor", "Min scale"), ("m_MaxScaleFactor", "Max scale")),
    10: (("TurnAngleF", "Angle"),),
    11: (
        ("RandomRadiusF", "Radius"),
        ("TargetDirectionF", "Direction"),
        ("UseTargetDirection", "Use direction"),
        ("SpeedFactor", "Speed"),
    ),
    12: (("MinPlayCount", "Min plays"), ("MaxPlayCount", "Max plays"), ("SequenceEventID", "Event")),
}


def ref_label(node: SubNode, key: str) -> str:
    """Name of the dummy a name reference field points to (``(none)`` without one)."""
    item = find_field(node.data.fields, key)
    if item is None:
        return "(none)"
    if item.ref_object is not None:
        return element_name(item.ref_object)
    name = str(item.ref_unresolved_name) or str(item.string_value)
    return f"{name} (missing)" if name else "(none)"


def prop_field(layout: UILayout, node: SubNode, key: str, text: str) -> None:
    """A plain int / float / bool field of ``node`` as a property row; nothing when the field is absent."""
    item = find_field(node.data.fields, key)
    if item is None:
        return
    kind = str(item.kind)
    if kind == "FLOAT":
        layout.prop(item, "float_value", text=text)
    elif kind in ("INT", "BOOL"):
        layout.prop(item, "string_value" if item.int_as_text else "int_value", text=text, toggle=kind == "BOOL")


def dummy_field(layout: UILayout, node: SubNode, key: str, text: str, *, groups: bool = False) -> None:
    """``text  [dummy] [eyedropper]``: pick a dummy (or dummy group) by name or in the viewport."""
    row = layout.row(align=True)
    row.label(text=text)
    draw_operator(
        row,
        "anno.feedback_set_dummy",
        text=ref_label(node, key),
        icon="EMPTY_AXIS",
        sub_index=node.index,
        key=key,
        use_groups=groups,
    )
    if not groups:
        draw_operator(row, "anno.feedback_pick_dummy", text="", icon="EYEDROPPER", sub_index=node.index, key=key)


def sequence_field(layout: UILayout, node: SubNode, key: str, sequences: Any) -> None:
    """``Sequence  [name]``: the unit's own sequences, labelled by the sequence catalog."""
    value = node_int(node, key)
    row = layout.row(align=True)
    row.label(text="Sequence")
    draw_operator(
        row,
        "anno.feedback_set_sequence",
        text="(none)" if value is None else sequence_label(sequences, value),
        icon="ACTION",
        sub_index=node.index,
        key=key,
    )


def _times(layout: UILayout, group: Object, kind: int) -> None:
    keys = TIME_KEYS.get(kind, ())
    edit = edit_props(group)
    row = layout.row(align=True)
    if len(keys) == 2:
        row.prop(edit, "time_a", text="Min")
        row.prop(edit, "time_b", text="Max")
    elif keys:
        row.prop(edit, "time_a", text="Offset")


def draw_step_editor(layout: UILayout, group: Object, step: SubNode, context: Context) -> None:
    """The typed editor of the picked step or branch arm; unknown step types fall back to the generic fields."""
    if step.spec == BRANCH_ITEM:
        layout.label(text="Branch arm")
        layout.prop(edit_props(group), "arm_percent", text="Share")
        draw_operator(layout, "anno.feedback_arm_add", text="Add Arm", icon="ADD")
        return
    kind = node_int(step, "elementType")
    layout.label(text=f"Active step: {step_type_name(kind)}")
    if kind is None or kind not in tpl.STEP_KINDS:
        registry = panel_services(context).registry
        draw_element(
            layout, step.data, registry.spec(step.spec), hidden=frozenset(), registry=registry, sub_index=step.index
        )
        return
    sequences = catalogs(context).sequences
    for key, label in DUMMY_KEYS.get(kind, ()):
        dummy_field(layout, step, key, label)
    if kind in SEQUENCE_KEYS:
        sequence_field(layout, step, SEQUENCE_KEYS[kind], sequences)
    if kind == step_kinds.TIMED_SEQUENCE:
        for value in int_list(group, step.index, "m_SequenceIds"):
            layout.label(text=sequence_label(sequences, value), icon="ACTION")
        row = layout.row(align=True)
        draw_operator(
            row,
            "anno.feedback_set_sequence",
            text="Add Sequence",
            icon="ADD",
            sub_index=step.index,
            key="m_SequenceIds",
            append=True,
        )
        draw_operator(
            row, "anno.feedback_clear_sequences", text="", icon="X", sub_index=step.index, key="m_SequenceIds"
        )
    if kind == step_kinds.FOLLOW_SPLINE:
        item = find_field(step.data.fields, "SplineName")
        name = str(item.string_value) if item is not None else ""
        row = layout.row(align=True)
        row.label(text="Spline")
        draw_operator(
            row,
            "anno.feedback_set_spline",
            text=name or "(none)",
            icon="CURVE_PATH",
            sub_index=step.index,
            key="SplineName",
        )
    if kind == step_kinds.BRANCH:
        draw_operator(layout, "anno.feedback_arm_add", text="Add Arm", icon="ADD")
    _times(layout, group, kind)
    for key, label in _SCALARS.get(kind, ()):
        prop_field(layout, step, key, label)


def _draw_configs(layout: UILayout, group: Object) -> None:
    row = layout.row()
    row.template_list(
        "ANNO_UL_feedback_configs",
        "",
        group.anno.element,
        "sub_elements",
        edit_props(group),
        "config_index",
        rows=_LIST_ROWS,
    )
    side = row.column(align=True)
    draw_operator(side, "anno.feedback_config_add", text="", icon="ADD")
    draw_operator(side, "anno.feedback_config_duplicate", text="", icon="DUPLICATE")
    draw_operator(side, "anno.feedback_config_remove", text="", icon="REMOVE")
    draw_operator(side, "anno.feedback_config_move", text="", icon="TRIA_UP", delta=-1)
    draw_operator(side, "anno.feedback_config_move", text="", icon="TRIA_DOWN", delta=1)


def _draw_actors(layout: UILayout, nodes: list[SubNode], config: SubNode, context: Context) -> None:
    header, body = layout.panel("anno_fb_actors", default_closed=False)
    header.label(text="Actors")
    if body is None:
        return
    assets = catalogs(context).assets
    resolver = unit_resolver(context, recheck_after=_RECHECK_SECONDS)
    box = body.box()
    for position, (guid, _variation) in enumerate(config_guids(nodes, config)):
        row = box.row(align=True)
        missing = assets is not None and assets.name(guid) is None
        text = f"{guid}  not found" if missing else guid_label(assets, guid)
        template = assets.template(guid) if assets is not None else None
        if template and resolver is not None:
            text = f"{text}  {template} · {len(resolver.unit_cfgs(guid))} cfgs"
        row.label(text=text, icon="ERROR" if missing else "OBJECT_DATA")
        draw_operator(row, "anno.feedback_guid_remove", text="", icon="X", position=position)
    draw_operator(box, "anno.feedback_guid_search", text="Add GUID", icon="VIEWZOOM")
    row = body.row(align=True)
    prop_field(row, config, "ActorCount", "Count")
    prop_field(row, config, "MaxActorCount", "Max")
    prop_field(row, config, "CreateChance", "Create chance %")
    dummy_field(body, config, "MultiplyActorByDummyCount", "One per dummy of", groups=True)


def _draw_loops(layout: UILayout, group: Object, nodes: list[SubNode], config: SubNode) -> None:
    header, body = layout.panel("anno_fb_loops", default_closed=False)
    header.label(text="Loops")
    if body is None:
        return
    views = loop_views(nodes, config)
    view = active_loop(group, nodes, config)
    row = body.row(align=True)
    for each in views:
        draw_operator(
            row, "anno.feedback_loop_select", text=f"Loop {each.number}", depress=each is view, number=each.number
        )
    if len(views) < tpl.MAX_LOOPS:
        draw_operator(row, "anno.feedback_loop_add", text="", icon="ADD")
    if view is None:
        return
    draw_operator(row, "anno.feedback_loop_remove", text="", icon="REMOVE")
    keys = [str(k) for k, number in loop_keys(config) if number == view.number]
    body.label(text=f"used for state key {', '.join(keys)}" if keys else "not used by any state key")
    states = child_nodes(nodes, view.loop.index, tpl.DEFAULT_STATE)
    if states:
        dummy_field(body, states[0], "StartDummyGroup", "Start group", groups=True)
        row = body.row(align=True)
        prop_field(row, states[0], "Visible", "Visible")
        prop_field(row, states[0], "ResetToDefaultEveryLoop", "Reset every loop")


def _draw_steps(layout: UILayout, group: Object, nodes: list[SubNode], config: SubNode, context: Context) -> None:
    view = active_loop(group, nodes, config)
    header, body = layout.panel("anno_fb_steps", default_closed=False)
    header.label(text=f"Steps (Loop {view.number})" if view is not None else "Steps")
    if body is None or view is None or view.container is None:
        return
    row = body.row()
    row.template_list(
        "ANNO_UL_feedback_steps",
        "",
        group.anno.element,
        "sub_elements",
        edit_props(group),
        "step_index",
        rows=_LIST_ROWS + 3,
    )
    side = row.column(align=True)
    side.menu("ANNO_MT_feedback_add_step", text="", icon="ADD")
    draw_operator(side, "anno.feedback_step_duplicate", text="", icon="DUPLICATE")
    draw_operator(side, "anno.feedback_step_remove", text="", icon="REMOVE")
    draw_operator(side, "anno.feedback_step_move", text="", icon="TRIA_UP", delta=-1)
    draw_operator(side, "anno.feedback_step_move", text="", icon="TRIA_DOWN", delta=1)
    step = active_step(group, nodes)
    if step is None or step.spec not in (STEP, BRANCH_ITEM):
        return
    box = body.box()
    try:
        draw_step_editor(box, group, step, context)
    except Exception:
        log.exception("feedback step %s failed to draw", step.data.uid)
        box.label(text="Step cannot be drawn", icon="ERROR")


def draw_feedback(layout: UILayout, group: Object, context: Context) -> None:
    """Draw the configs list with the actors, loops and steps of the picked config."""
    row = layout.row(align=True)
    row.operator("anno.dummies_to_ground", icon="SNAP_FACE")
    row.operator("anno.dummies_fix_adaptation", text="Fix Adaptation", icon="MOD_SMOOTH")
    overlays = getattr(context.scene, "anno_overlays", None)
    if overlays is not None:
        layout.prop(overlays, "show_dummy_names", text="Show Dummy Names", icon="FONT_DATA")
    nodes = sub_nodes(group.anno.element.sub_elements)
    if not config_nodes(nodes):
        layout.label(text="No feedback configs", icon="INFO")
        draw_operator(layout, "anno.feedback_config_add", text="Add Config", icon="ADD")
        return
    _draw_configs(layout, group)
    config = active_config(group, nodes)
    if config is None:
        return
    drawers = (
        lambda: _draw_actors(layout, nodes, config, context),
        lambda: _draw_loops(layout, group, nodes, config),
        lambda: _draw_steps(layout, group, nodes, config, context),
    )
    for number, drawer in enumerate(drawers):
        try:
            drawer()
        except Exception:
            log.exception("feedback section %d failed to draw", number)
            layout.label(text="Section cannot be drawn", icon="ERROR")
    header, body = layout.panel("anno_fb_advanced", default_closed=True)
    header.label(text="Advanced")
    if body is None:
        return
    try:
        registry = panel_services(context).registry
        draw_element(body, config.data, registry.spec(config.spec), hidden=frozenset(), registry=registry)
    except Exception:
        log.exception("feedback config %s failed to draw", config.data.uid)
        body.label(text="Config fields cannot be drawn", icon="ERROR")


class ANNO_PT_feedback(bpy.types.Panel):
    bl_idname = "ANNO_PT_feedback"
    bl_label = "Feedback"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Anno Animation"
    bl_order = 10
    bl_options: ClassVar[set[str]] = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context: Any) -> bool:
        """Visible when the active object belongs to an asset with a Feedback group."""
        try:
            return find_feedback_group(getattr(context, "active_object", None)) is not None
        except Exception:
            log.exception("feedback panel poll failed")
            return False

    def draw(self, context: Any) -> None:
        """Draw the editor of the asset's feedback group."""
        layout = self.layout
        try:
            draw_catalogs(layout, context, "assets", "sequences")
            group = find_feedback_group(context.active_object)
            if group is not None:
                draw_feedback(layout, group, context)
        except Exception:
            report_error("feedback panel failed to draw", once=True, logger=log)
            layout.label(text="Feedback panel failed, see the log", icon="ERROR")


BPY_CLASSES = (ANNO_PT_feedback,)
