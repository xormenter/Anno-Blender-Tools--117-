"""anno.import_asset: import a cfg (and its ifo / fc) as an asset; a dropped rdm goes to anno.import_rdm."""

import logging
from pathlib import Path

import bpy
from bpy.props import BoolProperty, StringProperty

from ...bridge.error_log import report_error
from ...bridge.jobs.job import Job
from ...bridge.jobs.job_runner import start_job
from ...bridge.services.import_service import ImportService
from ..menus.menu_item import MenuItem
from .context_helpers import select_only

log = logging.getLogger(__name__)


def _selected(job: Job) -> None:
    """Completion callback: select the imported ASSET root."""
    root = job.result
    if job.error is None and not job.cancelled and root is not None:
        try:
            select_only(bpy.context, root)
        except Exception:
            report_error("could not select the imported asset", logger=log)


class ANNO_OT_import_asset(bpy.types.Operator):
    bl_idname = "anno.import_asset"
    bl_label = "Import Anno Asset (.cfg)"
    bl_description = "Import an Anno cfg with its ifo and fc files"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    # SKIP_SAVE: Blender would otherwise remember the last path and invoke() would re-import it without a dialog
    filepath: StringProperty(name="File", subtype="FILE_PATH", options={"SKIP_SAVE"})
    filter_glob: StringProperty(default="*.cfg", options={"HIDDEN"})
    confirmed: BoolProperty(default=False, options={"HIDDEN", "SKIP_SAVE"})

    def invoke(self, context: bpy.types.Context, event: bpy.types.Event) -> set[str]:
        try:
            if self.filepath and Path(bpy.path.abspath(self.filepath)).is_file():
                path = Path(bpy.path.abspath(self.filepath))
                if path.suffix.lower() == ".cfg" and ImportService(context).needs_confirmation(path):
                    self.confirmed = True
                    return set(
                        context.window_manager.invoke_confirm(
                            self, event, title="Large asset", message="The files are larger than 20 MB. Import anyway?"
                        )
                    )
                return self.execute(context)
            context.window_manager.fileselect_add(self)
            return {"RUNNING_MODAL"}
        except Exception:
            report_error("import invoke failed", logger=log)
            self.report({"ERROR"}, "Could not start the import (see log)")
            return {"CANCELLED"}

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            path = Path(bpy.path.abspath(self.filepath))
            if not path.is_file():
                self.report({"ERROR"}, f"File not found: {path.name}")
                return {"CANCELLED"}
            if path.suffix.lower() == ".rdm":
                return set(bpy.ops.anno.import_rdm(filepath=str(path)))
            service = ImportService(context)
            if not self.confirmed and service.needs_confirmation(path):
                return set(bpy.ops.anno.import_asset("INVOKE_DEFAULT", filepath=str(path)))
            job = service.import_job(path)
            start_job(context, job, _selected)
            if job.done:
                if job.error is not None:
                    self.report({"ERROR"}, f"Import failed: {job.error}")
                    return {"CANCELLED"}
                self.report({"INFO"}, f"Imported {path.name}")
            if service.project.game_dir is None:
                self.report(
                    {"WARNING"},
                    "No game folder set in the add-on preferences: models are placeholder cubes and "
                    "materials/textures are not resolved.",
                )
            return {"FINISHED"}
        except Exception:
            report_error(f"import of {self.filepath} failed", logger=log)
            self.report({"ERROR"}, "Import failed (see log)")
            return {"CANCELLED"}


MENU_ITEMS = (MenuItem("IMPORT", "anno.import_asset", "Anno Asset (.cfg)", "IMPORT", 10),)
BPY_CLASSES = (ANNO_OT_import_asset,)
REGISTER_PRIORITY = 30
