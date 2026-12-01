"""anno.make_model: selected mesh objects become MODEL parts of the active asset."""

import logging

import bpy

from ...bridge import kinds
from ...bridge.mapping.new_elements import new_model
from ..menus.menu_item import MenuItem
from .context_helpers import build_context, next_order, schema_registry, select_only, target_asset

log = logging.getLogger(__name__)


def _candidates(context: bpy.types.Context) -> list[bpy.types.Object]:
    return [o for o in context.selected_objects if o.type == "MESH" and o.anno.kind == kinds.NONE]


class ANNO_OT_make_model(bpy.types.Operator):
    bl_idname = "anno.make_model"
    bl_label = "Make Anno Model"
    bl_description = "Turn the selected mesh objects into MODEL parts of the active asset"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        if not _candidates(context):
            cls.poll_message_set("Select a mesh object that is not an Anno part yet")
            return False
        if target_asset(context) is None:
            cls.poll_message_set("Select an Anno asset or create one first")
            return False
        return True

    def execute(self, context: bpy.types.Context) -> set[str]:
        converted: list[bpy.types.Object] = []
        try:
            root = target_asset(context)
            assert root is not None
            registry = schema_registry()
            ctx = build_context(context, root)
            for obj in _candidates(context):
                world = obj.matrix_world.copy()
                order = next_order(root, "Models")
                element = new_model(registry, obj.name)
                obj.parent = root
                obj.matrix_world = world
                obj.anno.kind = kinds.MODEL
                obj.anno.list_key = "Models"
                obj.anno.order = order
                obj.anno.transform_index = 0
                ctx.store(element, obj.anno.element, skip_lists=("Materials",))
                converted.append(obj)
            if converted:
                select_only(context, converted[-1])
            self.report({"INFO"}, f"Made {len(converted)} model(s) in {root.name}")
            return {"FINISHED"}
        except Exception:
            log.exception("make_model failed")
            for obj in converted:
                obj.anno.kind = kinds.NONE
            self.report({"ERROR"}, "Could not make a model (see log)")
            return {"CANCELLED"}


MENU_ITEMS = (
    MenuItem("ADD", "anno.make_model", "Make Model from Selected Mesh", "MESH_DATA", 10),
    MenuItem("OBJECT_CONTEXT", "anno.make_model", "Make Anno Model", "MESH_DATA", 30, (kinds.NONE,), True),
)
BPY_CLASSES = (ANNO_OT_make_model,)
REGISTER_PRIORITY = 30
