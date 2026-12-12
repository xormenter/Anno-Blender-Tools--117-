"""anno.edit_subfile / anno.edit_subfile_copy: turn a linked sub-file into an editable asset (PLAN 04 §5)."""

from __future__ import annotations

import logging
from typing import ClassVar

import bpy
from bpy.props import BoolProperty, StringProperty

from ...bridge import kinds
from ...bridge.animation.preview_driver import start_sequence
from ...bridge.error_log import report_error
from ...bridge.jobs.job import Job
from ...bridge.jobs.job_runner import start_job
from ...bridge.library.library_linker import file_data_path, show_placeholder
from ...bridge.mapping.condition_state import REALIZED_KEY, apply_state, asset_root
from ...bridge.mapping.light_color import refresh_light
from ...bridge.services.import_service import ImportService
from ...bridge.services.project_service import ProjectService
from ...core.domain.data_path import DataPath
from ...core.infra.text_escape import escape_text
from ..menus.menu_item import MenuItem
from .context_helpers import active_asset, select_only

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 30
_CHILD_KINDS = tuple(k for k in kinds.ALL_KINDS if k not in (kinds.NONE, kinds.ASSET))


def _active_file(context: bpy.types.Context) -> bpy.types.Object | None:
    obj = context.active_object
    return obj if obj is not None and obj.anno.kind == kinds.FILE and file_data_path(obj) is not None else None


def valid_new_path(text: str) -> DataPath | None:
    """The DataPath for a typed copy target: a ``.cfg`` path below a folder; None when unusable."""
    cleaned = text.strip().replace("\\", "/").strip("/")
    if not cleaned.lower().endswith(".cfg") or "/" not in cleaned or ".." in cleaned.split("/"):
        return None
    return DataPath.of(cleaned)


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
            report_error(f"could not finish editing sub-file {source}", logger=log)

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
            report_error("edit sub-file failed", logger=log)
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
        obj = _active_file(context)
        source = None if obj is None else file_data_path(obj)
        if source is not None and not getattr(self, "new_path", ""):
            self.new_path = source.text  # type: ignore[attr-defined]
        return context.window_manager.invoke_props_dialog(self)  # type: ignore[no-any-return]

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            obj = _active_file(context)
            source = None if obj is None else file_data_path(obj)
            if obj is None or source is None:
                self.report({"ERROR"}, "Select a FILE object")
                return {"CANCELLED"}
            target = valid_new_path(str(getattr(self, "new_path", "")))
            if target is None:
                self.report({"ERROR"}, "Enter a data path like data/mymod/graphics/name.cfg")
                return {"CANCELLED"}
            if target == source:
                self.report({"ERROR"}, "Choose a different path, or use Edit this Sub-file")
                return {"CANCELLED"}
            return _import_editable(self, context, source, target, obj)
        except Exception:
            report_error("edit sub-file as copy failed", logger=log)
            self.report({"ERROR"}, "Could not copy the sub-file (see log)")
            return {"CANCELLED"}


_MAX_REALIZE_DEPTH = 42


def _instanced_files(top: bpy.types.Object) -> list[bpy.types.Object]:
    """FILE objects below ``top`` that still show a linked collection instance."""
    found: list[bpy.types.Object] = []
    stack = list(top.children)
    while stack:
        obj = stack.pop(0)
        if obj.anno.kind == kinds.FILE and obj.instance_type == "COLLECTION" and file_data_path(obj) is not None:
            found.append(obj)
        stack.extend(obj.children)
    return found


def _local_lights(objects: list[bpy.types.Object]) -> None:
    """Light data of a linked collection is read-only: give each light its own copy so its colour can be previewed."""
    for obj in objects:
        if obj.type == "LIGHT" and obj.data is not None and obj.data.library is not None:
            obj.data = obj.data.copy()


def _lock(objects: list[bpy.types.Object]) -> None:
    """Realized content is preview of another file: lock it so it is not moved by accident (the FILE stays free)."""
    for obj in objects:
        obj.lock_location = (True, True, True)
        obj.lock_rotation = (True, True, True)
        obj.lock_rotation_w = True
        obj.lock_scale = (True, True, True)


def _realize_one(context: bpy.types.Context, file_obj: bpy.types.Object) -> list[bpy.types.Object]:
    """Blender's Make Instances Real on one FILE object; returns the new objects (parented under ``file_obj``)."""
    before = set(bpy.data.objects)
    with context.temp_override(
        active_object=file_obj, object=file_obj, selected_objects=[file_obj], selected_editable_objects=[file_obj]
    ):
        bpy.ops.object.duplicates_make_real(use_base_parent=True, use_hierarchy=True)
    created = [o for o in bpy.data.objects if o not in before]
    show_placeholder(file_obj)
    file_obj.instance_collection = None
    _local_lights(created)
    _lock(created)
    for root in created:
        if root.anno.kind == kinds.ASSET:  # the sub-asset keeps its own asset space and condition state
            root[REALIZED_KEY] = True
            outer = asset_root(file_obj)
            if outer is not None:
                root.anno.asset.sequence_conditions = outer.anno.asset.sequence_conditions
                root.anno.asset.active_conditions = outer.anno.asset.active_conditions
            apply_state(root)
    for obj in created:
        refresh_light(obj)
    outer = asset_root(file_obj)
    if outer is not None and outer.anno.asset.active_sequence_uid:  # the new sub-asset joins the preview
        start_sequence(outer, str(outer.anno.asset.active_sequence_uid), ProjectService(context).file_system())
    return created


def _realize(
    operator: bpy.types.Operator, context: bpy.types.Context, queue: list[tuple[bpy.types.Object, int]], recursive: bool
) -> None:
    """Make the instances of ``queue`` real; with ``recursive`` the instances inside the new content follow."""
    while queue:
        file_obj, depth = queue.pop(0)
        if file_obj.anno.kind != kinds.FILE or file_obj.instance_type != "COLLECTION":
            continue
        try:
            created = _realize_one(context, file_obj)
        except Exception:
            report_error(f"could not make {file_obj.name} real", logger=log)
            operator.report({"WARNING"}, f"Could not make {file_obj.name} real (see log)")
            continue
        if recursive and depth < _MAX_REALIZE_DEPTH:
            queue.extend(
                (o, depth + 1) for o in created if o.anno.kind == kinds.FILE and o.instance_type == "COLLECTION"
            )


class ANNO_OT_make_real(bpy.types.Operator):
    """Replace this collection instance by its real content, placed where the instance was"""

    bl_idname = "anno.make_real"
    bl_label = "Make Instance Real"
    bl_options: ClassVar[set[str]] = {"REGISTER", "UNDO"}

    __annotations__ = {"recursive": BoolProperty(name="Nested Instances Too", default=False)}

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        obj = _active_file(context)
        return obj is not None and obj.instance_type == "COLLECTION"

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            obj = _active_file(context)
            if obj is None:
                return {"CANCELLED"}
            _realize(self, context, [(obj, 0)], bool(getattr(self, "recursive", False)))
            return {"FINISHED"}
        except Exception:
            report_error("make real failed", logger=log)
            self.report({"ERROR"}, "Could not make the instance real (see log)")
            return {"CANCELLED"}


class ANNO_OT_make_all_real(bpy.types.Operator):
    """Replace every collection instance of this asset, nested ones included, by real content"""

    bl_idname = "anno.make_all_real"
    bl_label = "Make All Instances Real"
    bl_options: ClassVar[set[str]] = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        root = active_asset(context)
        return root is not None and bool(_instanced_files(root))

    def invoke(self, context: bpy.types.Context, event: bpy.types.Event) -> set[str]:
        return set(
            context.window_manager.invoke_confirm(
                self, event, message="Replace every instance of this asset by real content?"
            )
        )

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            root = active_asset(context)
            if root is None:
                return {"CANCELLED"}
            _realize(self, context, [(f, 0) for f in _instanced_files(root)], True)
            return {"FINISHED"}
        except Exception:
            report_error("make all real failed", logger=log)
            self.report({"ERROR"}, "Could not make the instances real (see log)")
            return {"CANCELLED"}


def _root_of(obj: bpy.types.Object | None) -> bpy.types.Object | None:
    """The nearest ASSET object that is ``obj`` or an ancestor of it (realized roots included)."""
    while obj is not None and obj.anno.kind != kinds.ASSET:
        obj = obj.parent
    return obj


class ANNO_OT_select_asset_root(bpy.types.Operator):
    """Make the asset root the active and only selected object"""

    bl_idname = "anno.select_asset_root"
    bl_label = "Select Asset Root"
    bl_options: ClassVar[set[str]] = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        return _root_of(getattr(context, "active_object", None)) is not None

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            root = _root_of(getattr(context, "active_object", None))
            if root is None:
                return {"CANCELLED"}
            select_only(context, root)
            return {"FINISHED"}
        except Exception:
            report_error("select asset root failed", logger=log)
            self.report({"ERROR"}, "Could not select the asset root (see log)")
            return {"CANCELLED"}


class ANNO_OT_select_parent(bpy.types.Operator):
    """Make the parent object the active and only selected object"""

    bl_idname = "anno.select_parent"
    bl_label = "Select Parent"
    bl_options: ClassVar[set[str]] = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        obj = getattr(context, "active_object", None)
        if obj is None or obj.parent is None or obj.parent.anno.kind == kinds.ASSET:
            cls.poll_message_set("The parent is no part (use Select Asset Root for the asset)")
            return False
        return True

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            obj = context.active_object
            if obj is None or obj.parent is None:
                return {"CANCELLED"}
            select_only(context, obj.parent)
            return {"FINISHED"}
        except Exception:
            report_error("select parent failed", logger=log)
            self.report({"ERROR"}, "Could not select the parent (see log)")
            return {"CANCELLED"}


BPY_CLASSES = (
    ANNO_OT_select_parent,
    ANNO_OT_edit_subfile,
    ANNO_OT_edit_subfile_copy,
    ANNO_OT_make_real,
    ANNO_OT_make_all_real,
    ANNO_OT_select_asset_root,
)

MENU_ITEMS = (
    MenuItem("OBJECT_CONTEXT", "anno.select_asset_root", "Select Asset Root", "RESTRICT_SELECT_OFF", 5, _CHILD_KINDS),
    MenuItem(
        "OBJECT_CONTEXT", "anno.select_parent", "Select Parent", "FILE_PARENT", 6, _CHILD_KINDS, hide_unavailable=True
    ),
    MenuItem("OBJECT_CONTEXT", "anno.edit_subfile", "Edit this Sub-file", "GREASEPENCIL", 60, (kinds.FILE,)),
    MenuItem("OBJECT_CONTEXT", "anno.edit_subfile_copy", "Edit as a Copy", "DUPLICATE", 61, (kinds.FILE,)),
    MenuItem("OBJECT_CONTEXT", "anno.make_real", "Make Instance Real", "OUTLINER_OB_GROUP_INSTANCE", 62, (kinds.FILE,)),
    MenuItem(
        "OBJECT_CONTEXT",
        "anno.make_all_real",
        "Make All Instances Real",
        "OUTLINER_OB_GROUP_INSTANCE",
        63,
        (kinds.ASSET,),
        hide_unavailable=True,
    ),
)
