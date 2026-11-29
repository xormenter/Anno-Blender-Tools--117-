"""anno.edit_subfile / anno.edit_subfile_copy: turn a linked sub-file into an editable asset (PLAN 04 §5)."""

from __future__ import annotations

import logging
from typing import ClassVar

import bpy
from bpy.props import StringProperty

from ...bridge import kinds
from ...bridge.jobs.job import Job
from ...bridge.jobs.job_runner import start_job
from ...bridge.library.library_linker import file_data_path
from ...bridge.services.import_service import ImportService
from ...core.domain.data_path import DataPath
from ...core.infra.text_escape import escape_text
from ..menus.menu_item import MenuItem
from .context_helpers import select_only

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 30


def _active_file(context: bpy.types.Context) -> bpy.types.Object | None:
    obj = context.active_object
    return obj if obj is not None and obj.anno.kind == kinds.FILE and file_data_path(obj) is not None else None


def valid_new_path(text: str) -> DataPath | None:
    """The DataPath for a typed copy target: a ``.cfg`` path below a folder; None when unusable."""
    cleaned = text.strip().replace("\\", "/").strip("/")
    if not cleaned.lower().endswith(".cfg") or "/" not in cleaned or ".." in cleaned.split("/"):
        return None
    return DataPath.of(cleaned)


def generated_copy_path(source: DataPath) -> DataPath:
    """``<source folder>/<stem>_copy[N].cfg``, not used by any asset root in the file."""
    used = {str(o.anno.asset.data_path).lower() for o in bpy.data.objects if o.anno.kind == kinds.ASSET}
    folder, _, name = source.text.rpartition("/")
    stem = name[: -len(".cfg")] if name.lower().endswith(".cfg") else name
    n = 1
    while True:
        text = f"{folder}/{stem}_copy{'' if n == 1 else n}.cfg"
        if text.lower() not in used:
            return DataPath.of(text)
        n += 1


def retarget_file(obj: bpy.types.Object, new_path: DataPath) -> bool:
    """Point the ``FileName`` field of a FILE object to ``new_path`` (drops its text override)."""
    for item in obj.anno.element.fields:
        if item.name == "FileName":
            item.string_value = escape_text(new_path.text)
            item.text_override = ""
            return True
    return False


def _import_editable(
    operator: bpy.types.Operator,
    context: bpy.types.Context,
    source: DataPath,
    new_path: DataPath | None,
    file_obj: bpy.types.Object,
) -> set[str]:
    """Import ``source`` as an ASSET root; with ``new_path`` the asset is moved there and the FILE re-pointed."""

    def done(job: Job) -> None:
        root = job.result
        if job.error is not None or job.cancelled or root is None:
            return
        try:
            if new_path is not None:
                root.anno.asset.data_path = new_path.text
                root.name = new_path.stem
                retarget_file(file_obj, new_path)
            select_only(bpy.context, root)
        except Exception:
            log.exception("could not finish editing sub-file %s", source)

    job = ImportService(context).import_job(source)
    start_job(context, job, done)
    if job.done and job.error is not None:
        operator.report({"ERROR"}, f"Import of {source.text} failed: {job.error}")
        return {"CANCELLED"}
    return {"FINISHED"}


class ANNO_OT_edit_subfile(bpy.types.Operator):
    """Import this sub-file as an editable asset at the same data path"""

    bl_idname = "anno.edit_subfile"
    bl_label = "Edit this Sub-file"
    bl_options: ClassVar[set[str]] = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        return _active_file(context) is not None

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            obj = _active_file(context)
            source = None if obj is None else file_data_path(obj)
            if obj is None or source is None:
                self.report({"ERROR"}, "Select a FILE object")
                return {"CANCELLED"}
            return _import_editable(self, context, source, None, obj)
        except Exception:
            log.exception("edit sub-file failed")
            self.report({"ERROR"}, "Could not edit the sub-file (see log)")
            return {"CANCELLED"}


class ANNO_OT_edit_subfile_copy(bpy.types.Operator):
    """Import this sub-file as an editable copy at a new data path and point this FILE to it"""

    bl_idname = "anno.edit_subfile_copy"
    bl_label = "Edit as a Copy"
    bl_options: ClassVar[set[str]] = {"REGISTER", "UNDO"}

    __annotations__ = {"new_path": StringProperty(name="New Data Path", description="e.g. data/mymod/graphics/x.cfg")}

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        return _active_file(context) is not None

    def invoke(self, context: bpy.types.Context, event: bpy.types.Event) -> set[str]:
        return self.execute(context)  # no dialog: the path is generated unless ``new_path`` was passed

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            obj = _active_file(context)
            source = None if obj is None else file_data_path(obj)
            if obj is None or source is None:
                self.report({"ERROR"}, "Select a FILE object")
                return {"CANCELLED"}
            typed = str(getattr(self, "new_path", "")).strip()
            target = valid_new_path(typed) if typed else generated_copy_path(source)
            if target is None:
                self.report({"ERROR"}, "Enter a data path like data/mymod/graphics/name.cfg")
                return {"CANCELLED"}
            if target == source:
                self.report({"ERROR"}, "Choose a different path, or use Edit this Sub-file")
                return {"CANCELLED"}
            return _import_editable(self, context, source, target, obj)
        except Exception:
            log.exception("edit sub-file as copy failed")
            self.report({"ERROR"}, "Could not copy the sub-file (see log)")
            return {"CANCELLED"}


BPY_CLASSES = (ANNO_OT_edit_subfile, ANNO_OT_edit_subfile_copy)

MENU_ITEMS = (
    MenuItem("OBJECT_CONTEXT", "anno.edit_subfile", "Edit this Sub-file", icon="GREASEPENCIL", order=60),
    MenuItem("OBJECT_CONTEXT", "anno.edit_subfile_copy", "Edit as a Copy", icon="DUPLICATE", order=61),
)
