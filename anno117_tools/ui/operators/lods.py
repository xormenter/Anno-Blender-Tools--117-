"""anno.load_lods, anno.set_active_lod: LOD meshes of the active model."""

import logging

import bpy
from bpy.props import IntProperty

from ...bridge import kinds
from ...bridge.mapping.lod_tools import load_lods, set_active_lod
from ..menus.menu_item import MenuItem
from .context_helpers import asset_of, build_context

log = logging.getLogger(__name__)

_MODEL_KINDS = (kinds.MODEL, kinds.CLOTH)


def _model_poll(cls: type[bpy.types.Operator], context: bpy.types.Context) -> bool:
    obj = context.active_object
    if obj is None or obj.anno.kind not in _MODEL_KINDS or len(obj.anno.model.lods) == 0:
        cls.poll_message_set("Select an Anno model with LODs")
        return False
    return True


class ANNO_OT_load_lods(bpy.types.Operator):
    bl_idname = "anno.load_lods"
    bl_label = "Load LODs"
    bl_description = "Load the meshes of all LOD levels of the active model"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        return _model_poll(cls, context)

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            obj = context.active_object
            ctx = build_context(context, asset_of(obj))
            added = load_lods(obj, ctx)
            self.report({"INFO"}, f"Loaded {added} LOD mesh(es)")
            return {"FINISHED"}
        except Exception:
            log.exception("load_lods failed")
            self.report({"ERROR"}, "Could not load the LODs (see log)")
            return {"CANCELLED"}


class ANNO_OT_set_active_lod(bpy.types.Operator):
    bl_idname = "anno.set_active_lod"
    bl_label = "Show LOD"
    bl_description = "Show the given LOD level of the active model"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    lod: IntProperty(name="LOD", default=0, min=0)

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        return _model_poll(cls, context)

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            if not set_active_lod(context.active_object, self.lod):
                self.report({"WARNING"}, f"LOD {self.lod} is not loaded; use Load LODs first")
                return {"CANCELLED"}
            return {"FINISHED"}
        except Exception:
            log.exception("set_active_lod failed")
            self.report({"ERROR"}, "Could not switch the LOD (see log)")
            return {"CANCELLED"}


MENU_ITEMS = (MenuItem("OBJECT_CONTEXT", "anno.load_lods", "Load LODs", "MOD_DECIM", 40, _MODEL_KINDS),)
BPY_CLASSES = (ANNO_OT_load_lods, ANNO_OT_set_active_lod)
REGISTER_PRIORITY = 30
