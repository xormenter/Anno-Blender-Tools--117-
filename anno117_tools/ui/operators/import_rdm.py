"""anno.import_rdm: import one rdm mesh into the active asset, or as a plain object without one."""

import logging
from pathlib import Path

import bpy
from bpy.props import StringProperty

from ...bridge import kinds
from ...bridge.error_log import report_error
from ...bridge.mapping.model_mesh_flow import get_rdm_mesh
from ...bridge.mapping.new_elements import new_model
from ...core.domain.element import FieldValue
from ..menus.menu_item import MenuItem
from .context_helpers import active_asset, build_context, build_part, resolve_file, schema_registry, select_only

log = logging.getLogger(__name__)


class ANNO_OT_import_rdm(bpy.types.Operator):
    bl_idname = "anno.import_rdm"
    bl_label = "Import RDM Mesh"
    bl_description = "Import one rdm mesh into the active asset (or as a plain mesh object without one)"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    # SKIP_SAVE: Blender would otherwise remember the last path and invoke() would re-import it without a dialog
    filepath: StringProperty(name="File", subtype="FILE_PATH", options={"SKIP_SAVE"})
    filter_glob: StringProperty(default="*.rdm", options={"HIDDEN"})

    def invoke(self, context: bpy.types.Context, event: bpy.types.Event) -> set[str]:
        if self.filepath and Path(bpy.path.abspath(self.filepath)).is_file():
            return self.execute(context)
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            path = Path(bpy.path.abspath(self.filepath))
            if not path.is_file():
                self.report({"ERROR"}, f"File not found: {path.name}")
                return {"CANCELLED"}
            data_path, fs = resolve_file(context, path)
            root = active_asset(context)
            if root is not None:
                element = new_model(schema_registry(), data_path.stem).with_field(
                    FieldValue("FileName", data_path.text)
                )
                obj = build_part(context, element, root, root, "Models", fs=fs)
            else:
                ctx = build_context(context, None, fs)
                mesh = get_rdm_mesh(data_path, data_path.text, ctx)
                if mesh is None:
                    ctx.remove_created()
                    self.report({"ERROR"}, f"Cannot read {path.name}")
                    return {"CANCELLED"}
                obj = bpy.data.objects.new(ctx.unique_name(data_path.stem), mesh)
                context.scene.collection.objects.link(obj)
                obj.anno.kind = kinds.NONE
                obj.location = context.scene.cursor.location
            select_only(context, obj)
            self.report({"INFO"}, f"Imported {path.name}")
            return {"FINISHED"}
        except Exception:
            report_error(f"rdm import of {self.filepath} failed", logger=log)
            self.report({"ERROR"}, "RDM import failed (see log)")
            return {"CANCELLED"}


MENU_ITEMS = (MenuItem("IMPORT", "anno.import_rdm", "Anno Mesh (.rdm)", "IMPORT", 20),)
BPY_CLASSES = (ANNO_OT_import_rdm,)
REGISTER_PRIORITY = 30
