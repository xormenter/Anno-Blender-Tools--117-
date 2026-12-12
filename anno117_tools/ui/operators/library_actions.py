"""Library browser actions: import editable, add as sub-file, build folder / whole library (PLAN 04 §5, §3, §7).

``anno.library_browse`` is the browser's own navigation (sets the folder, clears the search). It is not in 01 §11.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import ClassVar

import bpy
from bpy.props import StringProperty

from ...bridge import kinds
from ...bridge.error_log import report_error
from ...bridge.jobs.job import Job
from ...bridge.jobs.job_runner import start_job
from ...bridge.library.active_builds import library_workers
from ...bridge.library.library_build_service import LibraryBuildService
from ...bridge.library.library_linker import LibraryLinker
from ...bridge.mapping.new_elements import new_file
from ...bridge.properties.library_ui_properties import refresh_results, session_index
from ...bridge.services.import_service import ImportService
from ...bridge.services.settings_provider import get_settings
from ...core.domain.data_path import DataPath
from ...core.library.library_index import EntryStatus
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
            report_error("library browse failed", logger=log)
            self.report({"ERROR"}, "Could not open the library folder (see log)")
            return {"CANCELLED"}


def _append_cached(context: bpy.types.Context, source: DataPath) -> bpy.types.Object | None:
    """Append the cached collection of a BUILT entry as real (local) data; returns the ASSET root, None on failure."""
    index = session_index(context)
    entry = index.get(source) if index is not None else None
    if entry is None or entry.status is not EntryStatus.BUILT or not Path(entry.blend_path).is_file():
        return None
    with bpy.data.libraries.load(entry.blend_path, link=False) as (data_from, data_to):
        names = [n for n in data_from.collections if n == f"ANNO_{source.stem}"]
        if not names:
            return None
        data_to.collections = names
    collection = data_to.collections[0] if data_to.collections else None
    if collection is None:
        return None
    if collection.asset_data is not None:
        collection.asset_clear()  # the user's file should not list it as an asset
    collection.use_fake_user = False
    collection.anno.data_path = ""
    context.scene.collection.children.link(collection)
    roots = [o for o in collection.all_objects if o.anno.kind == kinds.ASSET and o.parent is None]
    if not roots:
        return None
    for obj in context.selected_objects:
        obj.select_set(False)
    roots[0].select_set(True)
    context.view_layer.objects.active = roots[0]
    return roots[0]


def _import_after_build(job: Job, context: bpy.types.Context, source: DataPath) -> None:
    """Build finished: append the cached copy; fall back to the direct import when that is not possible."""
    refresh_results(bpy.context)
    try:
        if job.error is None and not job.cancelled and _append_cached(bpy.context, source) is not None:
            return
    except Exception:
        report_error(f"appending the cached library entry {source} failed", logger=log)
    if job.cancelled:
        return
    start_job(bpy.context, ImportService(bpy.context).import_job(source))


class ANNO_OT_library_import(bpy.types.Operator):
    """Import the selected library entry as an editable asset (builds the cached library copy first if needed)"""

    bl_idname = "anno.library_import"
    bl_label = "Import Editable"
    bl_options: ClassVar[set[str]] = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        if _selected_entry(context) is None:
            cls.poll_message_set("Select a library entry first")
            return False
        return True

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            source = _selected_entry(context)
            if source is None:
                self.report({"ERROR"}, "Select a library entry first")
                return {"CANCELLED"}
            index = session_index(context)
            entry = index.get(source) if index is not None else None
            if entry is not None and entry.status is EntryStatus.BUILT:
                if _append_cached(context, source) is not None:
                    return {"FINISHED"}
            elif entry is not None:
                service = _build_service(context)
                if service is not None:
                    start_job(
                        context,
                        service.ensure_built([source]),
                        lambda job: _import_after_build(job, context, source),
                    )
                    return {"FINISHED"}
            start_job(context, ImportService(context).import_job(source))
            return {"FINISHED"}
        except Exception:
            report_error("library import failed", logger=log)
            self.report({"ERROR"}, "Could not import the entry (see log)")
            return {"CANCELLED"}


class ANNO_OT_library_add_subfile(bpy.types.Operator):
    """Add the selected library entry as a FILE sub-file of the active asset"""

    bl_idname = "anno.library_add_subfile"
    bl_label = "Add as Sub-file"
    bl_options: ClassVar[set[str]] = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        if _selected_entry(context) is None:
            cls.poll_message_set("Select a library entry first")
            return False
        if target_asset(context) is None:
            cls.poll_message_set("Select or make an asset first")
            return False
        return True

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
            message = f"Added sub-file {obj.name}"
            index = session_index(context)
            service = _build_service(context)
            if index is not None and service is not None:
                linker = LibraryLinker(get_settings(context), index, service)
                if linker.repoint_placeholders(source) == 0 and linker.start_queued_builds(context):
                    message += " (building the library entry; it replaces the placeholder when done)"
            self.report({"INFO"}, message)
            return {"FINISHED"}
        except Exception:
            report_error("add as sub-file failed", logger=log)
            self.report({"ERROR"}, "Could not add the sub-file (see log)")
            return {"CANCELLED"}


class ANNO_OT_library_build_folder(bpy.types.Operator):
    """Eagerly build every entry of the browsed folder into the library"""

    bl_idname = "anno.library_build_folder"
    bl_label = "Build This Folder"
    bl_options: ClassVar[set[str]] = {"REGISTER"}

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        props = getattr(context.scene, "anno_library", None)
        if props is None or not str(props.folder):
            cls.poll_message_set("Open a library folder first (or use Build Entire Library)")
            return False
        return True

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
            report_error("build folder failed", logger=log)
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
            report_error("build all failed", logger=log)
            self.report({"ERROR"}, "Could not start the library build (see log)")
            return {"CANCELLED"}


class ANNO117_OT_cancel_library_build(bpy.types.Operator):
    """Stop the running library builds and preview rendering (finished entries are kept)"""

    bl_idname = "anno117.cancel_library_build"
    bl_label = "Cancel Library Build"
    bl_options: ClassVar[set[str]] = {"INTERNAL"}

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            for worker in library_workers():
                worker.cancel()
            refresh_results(context)
        except Exception:
            report_error("cancelling the library build failed", logger=log)
            self.report({"ERROR"}, "Could not cancel the build (see log)")
            return {"CANCELLED"}
        return {"FINISHED"}


BPY_CLASSES = (
    ANNO117_OT_cancel_library_build,
    ANNO_OT_library_browse,
    ANNO_OT_library_import,
    ANNO_OT_library_add_subfile,
    ANNO_OT_library_build_folder,
    ANNO_OT_library_build_all,
)
