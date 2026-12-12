"""Pickers of the Feedback panel: dummy / group / spline / sequence search popups, the dummy eyedropper, GUID search."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty

from ...bridge import kinds
from ...bridge.error_log import report_error
from ...bridge.feedback import feedback_field_edit as field_edit
from ...bridge.feedback.actor_sequences import actor_sequence_ids
from ...bridge.feedback.feedback_edit_state import (
    active_config,
    dummy_group_objects,
    dummy_objects,
    element_name,
    feedback_objects,
)
from ...bridge.feedback.feedback_nodes import sequence_label, sub_nodes
from ...bridge.feedback.feedback_services import mod_records
from ...bridge.session_state import get_session
from ...core.game_data.asset_index import AssetIndex
from ...core.game_data.asset_record import AssetRecord
from ...core.game_data.sequence_catalog import SequenceId
from ..panels.catalog_access import catalogs
from .feedback_edit import feedback_group, resimulate

log = logging.getLogger(__name__)

_NONE = ("", "None", "Clear the field")
_NO_ACTORS = ("0", "No actor assets found", "")
_PICK_RADIUS = 40.0
_MAX_GUIDS = 4000
# The templates vanilla .fc files use as feedback actors; everything else with variations (buildings, props) is noise.
_ACTOR_TEMPLATES = frozenset({"Inhabitant", "LandAnimal", "Bird", "Fish"})


def _keep(slot: str, items: list[tuple[str, str, str]]) -> list[tuple[str, str, str]]:
    """Keep the returned item list referenced (Blender reads the strings later; a dropped list crashes it)."""
    get_session().pick_items[slot] = items
    return items


def _dummy_items(self: Any, context: Any) -> list[tuple[str, str, str]]:
    items = [_NONE]
    try:
        group = feedback_group(context)
        if group is not None:
            found = dummy_group_objects(group) if self.use_groups else dummy_objects(group)
            items += [(str(o.name), element_name(o), "") for o in found]
    except Exception:
        report_error("dummy items failed", once=True, logger=log)
    return _keep("dummy", items)


def _sequence_items(self: Any, context: Any) -> list[tuple[str, str, str]]:
    items = [("0", "none (0)", "")]
    try:
        catalog = catalogs(context).sequences
        group = feedback_group(context)
        config = active_config(group, sub_nodes(group.anno.element.sub_elements))
        ids = None if config is None else actor_sequence_ids(context, group, config.index)
        if ids is None and catalog is not None:
            ids = [SequenceId.compose(action, 0, 0).value for action, _name in catalog.actions()]
        items += [(str(i), sequence_label(catalog, i), "") for i in ids or []]
    except Exception:
        report_error("sequence items failed", once=True, logger=log)
    return _keep("sequence", items)


def _spline_items(self: Any, context: Any) -> list[tuple[str, str, str]]:
    items = [_NONE]
    try:
        group = feedback_group(context)
        if group is not None:
            items += [(str(o.name), str(o.name), "") for o in feedback_objects(group, kinds.FEEDBACK_SPLINE)]
    except Exception:
        report_error("spline items failed", once=True, logger=log)
    return _keep("spline", items)


def _build_guid_items(index: AssetIndex, records: Mapping[int, AssetRecord]) -> list[tuple[str, str, str]]:
    matches = index.search("", limit=_MAX_GUIDS, with_variations=True, templates=_ACTOR_TEMPLATES)
    found = {g: (n, t) for g, n, t in matches}
    for guid in records:  # the patches may add variations or remove them
        resolved = index.resolve(guid, records)
        if resolved is not None and resolved.variations and resolved.template in _ACTOR_TEMPLATES:
            found[guid] = (resolved.name, resolved.template)
        else:
            found.pop(guid, None)
    return [(str(g), f"{n}  ({g})", t) for g, (n, t) in sorted(found.items())]


def _guid_items(self: Any, context: Any) -> list[tuple[str, str, str]]:
    """Blender calls this over and over while the popup is open, so the list is built once per index and overlay."""
    items: list[tuple[str, str, str]] = []
    try:
        index = catalogs(context).assets
        if index is not None:
            records = mod_records(context, index)
            cached = get_session().pick_guid_source
            if cached is not None and cached[0] is index and cached[1] is records:
                return get_session().pick_items["guid"]
            items = _build_guid_items(index, records)
            result = _keep("guid", items or [_NO_ACTORS])
            get_session().pick_guid_source = (index, records)
            return result
    except Exception:
        report_error("guid items failed", once=True, logger=log)
    get_session().pick_guid_source = None
    return _keep("guid", [_NO_ACTORS])


class _PickOperator(bpy.types.Operator):
    """Base: a search popup over an enum that writes one field of a sub-element of the feedback group."""

    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    sub_index: IntProperty(name="Sub-element", default=-1)  # type: ignore[valid-type]
    key: StringProperty(name="Field", default="")  # type: ignore[valid-type]

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        return feedback_group(context) is not None

    def invoke(self, context: bpy.types.Context, _event: Any) -> set[str]:
        context.window_manager.invoke_search_popup(self)
        return {"RUNNING_MODAL"}

    def apply(self, group: Any) -> None:
        raise NotImplementedError

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            group = feedback_group(context)
            self.apply(group)
            resimulate(group)
            return {"FINISHED"}
        except Exception:
            log.exception("%s failed", self.bl_idname)
            self.report({"ERROR"}, f"{self.bl_label} failed (see log)")
            return {"CANCELLED"}


class ANNO_OT_feedback_set_dummy(_PickOperator):
    bl_idname = "anno.feedback_set_dummy"
    bl_label = "Pick Dummy"
    bl_description = "Search the dummies of this asset"
    bl_property = "target"

    target: EnumProperty(name="Dummy", items=_dummy_items)  # type: ignore[valid-type]
    use_groups: BoolProperty(name="Dummy Groups", default=False)  # type: ignore[valid-type]

    def apply(self, group: Any) -> None:
        field_edit.set_ref(group, self.sub_index, self.key, bpy.data.objects.get(str(self.target)))


class ANNO_OT_feedback_set_spline(_PickOperator):
    bl_idname = "anno.feedback_set_spline"
    bl_label = "Pick Spline"
    bl_description = "Search the splines of this asset"
    bl_property = "spline"

    spline: EnumProperty(name="Spline", items=_spline_items)  # type: ignore[valid-type]

    def apply(self, group: Any) -> None:
        field_edit.set_value(group, self.sub_index, self.key or "SplineName", str(self.spline))


class ANNO_OT_feedback_set_sequence(_PickOperator):
    bl_idname = "anno.feedback_set_sequence"
    bl_label = "Pick Sequence"
    bl_description = "Search the sequences this unit has"
    bl_property = "sequence"

    sequence: EnumProperty(name="Sequence", items=_sequence_items)  # type: ignore[valid-type]
    append: BoolProperty(name="Append", default=False, description="Add to the id list instead of replacing")  # type: ignore[valid-type]

    def apply(self, group: Any) -> None:
        value = int(self.sequence)
        if self.append:
            current = field_edit.int_list(group, self.sub_index, self.key)
            field_edit.set_int_list(group, self.sub_index, self.key, [*current, value])
        elif not field_edit.set_value(group, self.sub_index, self.key, value):
            field_edit.set_int_list(group, self.sub_index, self.key, [value])


class ANNO_OT_feedback_clear_sequences(_PickOperator):
    bl_idname = "anno.feedback_clear_sequences"
    bl_label = "Clear Sequences"
    bl_description = "Empty the sequence list of the step"

    def invoke(self, context: bpy.types.Context, event: Any) -> set[str]:
        return set(context.window_manager.invoke_confirm(self, event, message="Empty the sequence list of the step?"))

    def apply(self, group: Any) -> None:
        field_edit.set_int_list(group, self.sub_index, self.key, [])


class ANNO_OT_feedback_guid_search(bpy.types.Operator):
    bl_idname = "anno.feedback_guid_search"
    bl_label = "Add Actor GUID"
    bl_description = "Search the inhabitants and animals and add one to the picked config"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012
    bl_property = "guid"

    guid: EnumProperty(name="Asset", items=_guid_items)  # type: ignore[valid-type]

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        return feedback_group(context) is not None

    def invoke(self, context: bpy.types.Context, _event: Any) -> set[str]:
        context.window_manager.invoke_search_popup(self)
        return {"RUNNING_MODAL"}

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            group = feedback_group(context)
            config = active_config(group, sub_nodes(group.anno.element.sub_elements))
            if config is None or int(self.guid) <= 0:
                return {"CANCELLED"}
            field_edit.add_guid(group, config.index, int(self.guid))
            resimulate(group)
            return {"FINISHED"}
        except Exception:
            log.exception("GUID search failed")
            self.report({"ERROR"}, "Adding the GUID failed (see log)")
            return {"CANCELLED"}


def nearest_dummy(context: Any, event: Any, objects: list[Any]) -> Any | None:
    """The dummy among ``objects`` whose screen position is closest to the mouse (within the pick radius)."""
    from bpy_extras import view3d_utils

    for area in context.window.screen.areas:
        if area.type != "VIEW_3D" or not (
            area.x <= event.mouse_x < area.x + area.width and area.y <= event.mouse_y < area.y + area.height
        ):
            continue
        region = next((r for r in area.regions if r.type == "WINDOW"), None)
        if region is None:
            return None
        rv3d = area.spaces.active.region_3d
        mouse = (event.mouse_x - region.x, event.mouse_y - region.y)
        best, best_distance = None, _PICK_RADIUS
        for obj in objects:
            point = view3d_utils.location_3d_to_region_2d(region, rv3d, obj.matrix_world.translation)
            if point is None:
                continue
            distance = ((point[0] - mouse[0]) ** 2 + (point[1] - mouse[1]) ** 2) ** 0.5
            if distance < best_distance:
                best, best_distance = obj, distance
        return best
    return None


class ANNO_OT_feedback_pick_dummy(bpy.types.Operator):
    bl_idname = "anno.feedback_pick_dummy"
    bl_label = "Pick Dummy in Viewport"
    bl_description = "Click a dummy in the 3D viewport to use it for this field"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    sub_index: IntProperty(name="Sub-element", default=-1)  # type: ignore[valid-type]
    key: StringProperty(name="Field", default="")  # type: ignore[valid-type]
    target: StringProperty(name="Object", default="", description="Name of the dummy object to use")  # type: ignore[valid-type]

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        return feedback_group(context) is not None

    def invoke(self, context: bpy.types.Context, _event: Any) -> set[str]:
        context.window.cursor_modal_set("EYEDROPPER")
        context.workspace.status_text_set("Click a dummy in the viewport, Esc or right click to cancel")
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def _finish(self, context: bpy.types.Context) -> None:
        context.window.cursor_modal_restore()
        context.workspace.status_text_set(None)

    def modal(self, context: bpy.types.Context, event: Any) -> set[str]:
        try:
            if event.type in {"ESC", "RIGHTMOUSE"}:
                self._finish(context)
                return {"CANCELLED"}
            if event.type == "LEFTMOUSE" and event.value == "PRESS":
                self._finish(context)
                found = nearest_dummy(context, event, dummy_objects(feedback_group(context)))
                if found is None:
                    self.report({"WARNING"}, "No dummy under the mouse")
                    return {"CANCELLED"}
                self.target = str(found.name)
                return self.execute(context)
        except Exception:
            log.exception("dummy eyedropper failed")
            self._finish(context)
            return {"CANCELLED"}
        return {"RUNNING_MODAL"}

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            group = feedback_group(context)
            target = bpy.data.objects.get(self.target)
            if target is None or not field_edit.set_ref(group, self.sub_index, self.key, target):
                self.report({"WARNING"}, "Dummy or field not found")
                return {"CANCELLED"}
            resimulate(group)
            return {"FINISHED"}
        except Exception:
            log.exception("%s failed", self.bl_idname)
            self.report({"ERROR"}, f"{self.bl_label} failed (see log)")
            return {"CANCELLED"}


BPY_CLASSES = (
    ANNO_OT_feedback_set_dummy,
    ANNO_OT_feedback_set_spline,
    ANNO_OT_feedback_set_sequence,
    ANNO_OT_feedback_clear_sequences,
    ANNO_OT_feedback_guid_search,
    ANNO_OT_feedback_pick_dummy,
)
