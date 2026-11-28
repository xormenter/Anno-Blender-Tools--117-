"""Library browser actions: import editable, add as sub-file, build folder / whole library (PLAN 04 §5, §3, §7).

``anno.library_browse`` is the browser's own navigation (sets the folder, clears the search). It is not in 01 §11.
"""

from __future__ import annotations

import logging
from typing import ClassVar

import bpy
from bpy.props import StringProperty

from ...bridge.jobs.job import Job
from ...bridge.jobs.job_runner import start_job
from ...bridge.library.library_build_service import LibraryBuildService
from ...bridge.mapping.new_elements import new_file
from ...bridge.properties.library_ui_properties import refresh_results, session_index
from ...bridge.services.import_service import ImportService
from ...bridge.services.settings_provider import get_settings
from ...core.domain.data_path import DataPath
from .context_helpers import build_part, schema_registry, target_asset

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 30


def _selected_entry(context: bpy.types.Context) -> DataPath | None:
    """The data path of the selected library entry (None when nothing or a folder is selected)."""
    props = getattr(context.scene, "anno_library", None)
    if props is None or not 0 <= int(props.active_index) < len(props.results):
        return None
    item = props.results[int(props.active_index)]
    return None if bool(item.is_folder) else DataPath.of(str(item.data_path))


def _refresh_later(job: Job) -> None:
    refresh_results(bpy.context)


def _build_service(context: bpy.types.Context) -> LibraryBuildService | None:
    index = session_index(context)
    if index is None:
        return None
    return LibraryBuildService(get_settings(context), index)


class ANNO_OT_library_browse(bpy.types.Operator):
    """Show a folder of the library (clears the search)"""

    bl_idname = "anno.library_browse"
    bl_label = "Browse Library Folder"
    bl_options: ClassVar[set[str]] = {"REGISTER"}

    folder: StringProperty(name="Folder", default="")  # type: ignore[valid-type]

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            props = context.scene.anno_library
            props.search_text = ""
            props.folder = self.folder
            return {"FINISHED"}
        except Exception:
            log.exception("library browse failed")
            self.report({"ERROR"}, "Could not open the library folder (see log)")
            return {"CANCELLED"}


class ANNO_OT_library_import(bpy.types.Operator):
    """Import the selected library entry as an editable asset"""

    bl_idname = "anno.library_import"
    bl_label = "Import Editable"
    bl_options: ClassVar[set[str]] = {"REGISTER", "UNDO"}

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            source = _selected_entry(context)
            if source is None:
                self.report({"ERROR"}, "Select a library entry first")
                return {"CANCELLED"}
            job = ImportService(context).import_job(source)
            start_job(context, job)
            return {"FINISHED"}
        except Exception:
            log.exception("library import failed")
            self.report({"ERROR"}, "Could not import the entry (see log)")
            return {"CANCELLED"}


class ANNO_OT_library_add_subfile(bpy.types.Operator):
    """Add the selected library entry as a FILE sub-file of the active asset"""

    bl_idname = "anno.library_add_subfile"
    bl_label = "Add as Sub-file"
    bl_options: ClassVar[set[str]] = {"REGISTER", "UNDO"}

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            source = _selected_entry(context)
            root = target_asset(context)
            if source is None:
                self.report({"ERROR"}, "Select a library entry first")
                return {"CANCELLED"}
            if root is None:
                self.report({"ERROR"}, "Select or make an asset first")
                return {"CANCELLED"}
            element = new_file(schema_registry(), source.text, source.stem)
            obj = build_part(context, element, root, root, "Files")
            self.report({"INFO"}, f"Added sub-file {obj.name}")
            return {"FINISHED"}
        except Exception:
            log.exception("add as sub-file failed")
            self.report({"ERROR"}, "Could not add the sub-file (see log)")
            return {"CANCELLED"}


class ANNO_OT_library_build_folder(bpy.types.Operator):
    """Eagerly build every entry of the browsed folder into the library"""

    bl_idname = "anno.library_build_folder"
    bl_label = "Build This Folder"
    bl_options: ClassVar[set[str]] = {"REGISTER"}

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            folder = str(context.scene.anno_library.folder)
            if not folder:
                self.report({"ERROR"}, "Open a library folder first (or use Build all)")
                return {"CANCELLED"}
            service = _build_service(context)
            if service is None:
                self.report({"ERROR"}, "Library index not set up yet")
                return {"CANCELLED"}
            start_job(context, service.build_folder(DataPath.of(folder)), _refresh_later)
            return {"FINISHED"}
        except Exception:
            log.exception("build folder failed")
            self.report({"ERROR"}, "Could not start the folder build (see log)")
            return {"CANCELLED"}


class ANNO_OT_library_build_all(bpy.types.Operator):
    """Build the whole library in the background (resumable)"""

    bl_idname = "anno.library_build_all"
    bl_label = "Build Entire Library"
    bl_options: ClassVar[set[str]] = {"REGISTER"}

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            service = _build_service(context)
            if service is None:
                self.report({"ERROR"}, "Library index not set up yet")
                return {"CANCELLED"}
            start_job(context, service.build_all(), _refresh_later)
            return {"FINISHED"}
        except Exception:
            log.exception("build all failed")
            self.report({"ERROR"}, "Could not start the library build (see log)")
            return {"CANCELLED"}


BPY_CLASSES = (
    ANNO_OT_library_browse,
    ANNO_OT_library_import,
    ANNO_OT_library_add_subfile,
    ANNO_OT_library_build_folder,
    ANNO_OT_library_build_all,
)
