"""Operators of the sequence editor (14 §3.5): add / duplicate / remove sequences, tracks and track elements."""

from __future__ import annotations

import logging
from typing import Any

import bpy
from bpy.props import EnumProperty, IntProperty

from ...bridge.animation import sequence_editor as editor
from ...bridge.mapping.condition_state import asset_root
from ...bridge.services.project_service import ProjectService
from ...core.sequences.track_element import TYPE_NAMES

log = logging.getLogger(__name__)

_TYPE_ITEMS = [(str(k), v, "") for k, v in TYPE_NAMES.items()]


def _root(context: bpy.types.Context) -> Any:
    obj = getattr(context, "active_object", None)
    return asset_root(obj) if obj is not None else None


class _SequenceEditOperator(bpy.types.Operator):
    """Base: run ``edit(root, fs)`` on the active asset root and rebuild the preview."""

    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        return _root(context) is not None

    def edit(self, root: Any, fs: Any) -> None:
        raise NotImplementedError

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            self.edit(_root(context), ProjectService(context).file_system())
            return {"FINISHED"}
        except Exception:
            log.exception("%s failed", self.bl_idname)
            self.report({"ERROR"}, f"{self.bl_label} failed (see log)")
            return {"CANCELLED"}


class ANNO_OT_sequence_add(_SequenceEditOperator):
    bl_idname = "anno.sequence_add"
    bl_label = "Add Sequence"
    bl_description = "Add a new sequence with one empty track"

    def edit(self, root: Any, fs: Any) -> None:
        editor.add_sequence(root, fs)


class ANNO_OT_sequence_duplicate(_SequenceEditOperator):
    bl_idname = "anno.sequence_duplicate"
    bl_label = "Duplicate Sequence"
    bl_description = "Copy the picked sequence with its tracks and elements"

    index: IntProperty(name="Sequence", default=-1)

    def edit(self, root: Any, fs: Any) -> None:
        editor.duplicate_sequence(root, self.index, fs)


class ANNO_OT_sequence_remove(_SequenceEditOperator):
    bl_idname = "anno.sequence_remove"
    bl_label = "Remove Sequence"
    bl_description = "Remove the picked sequence with its tracks and elements"

    index: IntProperty(name="Sequence", default=-1)

    def invoke(self, context: bpy.types.Context, event: bpy.types.Event) -> set[str]:
        return set(
            context.window_manager.invoke_confirm(
                self, event, message="Remove the picked sequence with its tracks and elements?"
            )
        )

    def edit(self, root: Any, fs: Any) -> None:
        editor.remove_sequence(root, self.index, fs)


class ANNO_OT_sequence_track_add(_SequenceEditOperator):
    bl_idname = "anno.sequence_track_add"
    bl_label = "Add Track"
    bl_description = "Add an empty track to the sequence"

    index: IntProperty(name="Sequence", default=-1)

    def edit(self, root: Any, fs: Any) -> None:
        editor.add_track(root, self.index, fs)


class ANNO_OT_sequence_track_remove(_SequenceEditOperator):
    bl_idname = "anno.sequence_track_remove"
    bl_label = "Remove Track"
    bl_description = "Remove the track with its elements"

    index: IntProperty(name="Track", default=-1)

    def edit(self, root: Any, fs: Any) -> None:
        editor.remove_track(root, self.index, fs)


class ANNO_OT_sequence_element_add(_SequenceEditOperator):
    bl_idname = "anno.sequence_element_add"
    bl_label = "Add Element"
    bl_description = "Add an animation, effect, state or sound element to the track"

    index: IntProperty(name="Track", default=-1)
    kind: EnumProperty(name="Type", items=_TYPE_ITEMS, default="0")

    def edit(self, root: Any, fs: Any) -> None:
        editor.add_element(root, self.index, int(self.kind), fs)


class ANNO_OT_sequence_element_duplicate(_SequenceEditOperator):
    bl_idname = "anno.sequence_element_duplicate"
    bl_label = "Duplicate Element"
    bl_description = "Copy the track element"

    index: IntProperty(name="Element", default=-1)

    def edit(self, root: Any, fs: Any) -> None:
        editor.duplicate_element(root, self.index, fs)


class ANNO_OT_sequence_element_remove(_SequenceEditOperator):
    bl_idname = "anno.sequence_element_remove"
    bl_label = "Remove Element"
    bl_description = "Remove the track element"

    index: IntProperty(name="Element", default=-1)

    def edit(self, root: Any, fs: Any) -> None:
        editor.remove_element(root, self.index, fs)


class ANNO_OT_sequence_refresh_preview(_SequenceEditOperator):
    bl_idname = "anno.sequence_refresh_preview"
    bl_label = "Refresh Preview"
    bl_description = "Rebuild the running sequence preview after editing fields"

    def edit(self, root: Any, fs: Any) -> None:
        editor.refresh_preview(root, fs)


BPY_CLASSES = (
    ANNO_OT_sequence_add,
    ANNO_OT_sequence_duplicate,
    ANNO_OT_sequence_remove,
    ANNO_OT_sequence_track_add,
    ANNO_OT_sequence_track_remove,
    ANNO_OT_sequence_element_add,
    ANNO_OT_sequence_element_duplicate,
    ANNO_OT_sequence_element_remove,
    ANNO_OT_sequence_refresh_preview,
)
