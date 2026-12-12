"""BuildContext: state of one Element -> Blender build (docs/architecture.md)."""

from __future__ import annotations

import logging
from collections.abc import Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Protocol

import bpy

from ...core.domain.data_path import DataPath
from ...core.validation.issue import Issue, Severity
from ..error_log import report_error
from . import children as _children
from .element_store import store_element
from .unique_namer import UniqueNamer

if TYPE_CHECKING:
    from ...core.domain.element import Element
    from ...core.infra.settings import Settings
    from ...core.schema.schema_registry import SchemaRegistry
    from ...core.vfs.layered_file_system import LayeredFileSystem
    from .mapper_registry import MapperRegistry

log = logging.getLogger(__name__)

_ID_COLLECTIONS = {
    "OBJECT": "objects",
    "MESH": "meshes",
    "MATERIAL": "materials",
    "IMAGE": "images",
    "COLLECTION": "collections",
    "ARMATURE": "armatures",
    "LIGHT": "lights",
    "NODETREE": "node_groups",
    "CURVE": "curves",
}


def _pointer(datablock: bpy.types.ID) -> int | None:
    """Memory address of a datablock, None if it was already removed from the file."""
    try:
        return int(datablock.as_pointer())
    except ReferenceError:
        return None


class SubFileProvider(Protocol):
    """Gives FILE objects the content of a sub-file; None until the library exists."""

    def instance_collection(self, data_path: DataPath) -> bpy.types.Collection | None: ...


@dataclass(slots=True)
class PendingRef:
    """A reference field waiting for its target object. Located by path, so it survives collection growth."""

    id_data: bpy.types.ID
    id_pointer: int
    path: str
    target_uid: str


class BuildContext:
    """Carries registries, caches and created datablocks of one build."""

    def __init__(
        self,
        *,
        registry: SchemaRegistry,
        mappers: MapperRegistry,
        fs: LayeredFileSystem,
        settings: Settings,
        collection: bpy.types.Collection,
        sub_files: SubFileProvider | None = None,
        prefetched: dict[DataPath, object] | None = None,
    ) -> None:
        self.registry = registry
        self.mappers = mappers
        self.fs = fs
        self.settings = settings
        self.collection = collection
        self.sub_files = sub_files
        self.prefetched: dict[DataPath, object] = prefetched if prefetched is not None else {}
        self.issues: list[Issue] = []
        self.created: list[bpy.types.ID] = []
        self.meshes: dict[DataPath, bpy.types.Mesh] = {}
        self.materials: dict[str, bpy.types.Material] = {}
        self.images: dict[DataPath, bpy.types.Image] = {}
        self.objects_by_uid: dict[str, bpy.types.Object] = {}
        self._namer = UniqueNamer(lambda name: name in bpy.data.objects)
        self._pending: list[PendingRef] = []
        self._created_ptrs: set[int] = set()

    def unique_name(self, base: str) -> str:
        """A readable object name unused in this build and in the .blend."""
        return self._namer.make(base)

    def track(self, datablock: bpy.types.ID) -> None:
        """Record a datablock created by this build (so cancel can remove it)."""
        ptr = datablock.as_pointer()
        if ptr not in self._created_ptrs:
            self._created_ptrs.add(ptr)
            self.created.append(datablock)

    def link(self, obj: bpy.types.Object) -> None:
        """Link ``obj`` into the build collection (once) and record it as created."""
        if obj.name not in self.collection.objects:
            self.collection.objects.link(obj)
        self.track(obj)

    def store(self, element: Element, data: Any, skip_lists: Iterable[str] = ()) -> None:
        """``store_element(element, data, self, skip_lists)``."""
        store_element(element, data, self, skip_lists)

    def build_children(
        self, element: Element, parent_obj: bpy.types.Object, list_keys: Iterable[str]
    ) -> list[bpy.types.Object]:
        """Build the child objects of ``element``'s lists (see ``children.build_children``)."""
        return _children.build_children(self, element, parent_obj, list_keys)

    def defer_ref(self, item: Any, target_uid: str, path: str | None = None) -> None:
        """Remember that ``item.ref_object`` must point to the object of ``target_uid`` (see resolve_refs).

        ``path`` is the data path of ``item`` from its ID when the caller knows it; ``path_from_id`` is linear in
        the collection size, so computing it per item is quadratic on large files.
        """
        owner = item.id_data
        self._pending.append(PendingRef(owner, owner.as_pointer(), path or item.path_from_id(), target_uid))

    def resolve_refs(self) -> None:
        """Set ``ref_object`` of all deferred references; a missing target is marked unresolved with an issue."""
        pending, self._pending = self._pending, []
        for ref in pending:
            try:
                item = ref.id_data.path_resolve(ref.path)
            except Exception:
                report_error(f"cannot resolve pending reference path {ref.path}", logger=log)
                continue
            target = self.objects_by_uid.get(ref.target_uid)
            if target is not None:
                item.ref_object = target
                item.ref_unresolved = False
            else:
                item.ref_object = None
                item.ref_unresolved = True
                self.add_issue(
                    Severity.WARNING,
                    "ref.dangling_build",
                    f"Reference target {ref.target_uid} was not built",
                    uid=ref.target_uid,
                )

    def add_issue(
        self,
        severity: Severity,
        code: str,
        message: str,
        uid: str | None = None,
        path: str | None = None,
    ) -> None:
        """Record an issue for the validation panel."""
        self.issues.append(Issue(severity, code, message, element_uid=uid, path=path))

    def created_mark(self) -> int:
        """Position in ``created``; pass to ``rollback_to`` to undo everything created after it."""
        return len(self.created)

    def rollback_to(self, mark: int) -> None:
        """Delete datablocks created after ``mark`` and forget the objects and references that used them."""
        doomed = [d for d in self.created[mark:] if _pointer(d) is not None]
        del self.created[mark:]
        pointers = {_pointer(d) for d in doomed}
        self._created_ptrs -= {p for p in pointers if p is not None}
        self.objects_by_uid = {u: o for u, o in self.objects_by_uid.items() if _pointer(o) not in pointers}
        self._pending = [ref for ref in self._pending if ref.id_pointer not in pointers]
        self.meshes = {k: v for k, v in self.meshes.items() if _pointer(v) not in pointers}
        self.materials = {k: v for k, v in self.materials.items() if _pointer(v) not in pointers}
        self.images = {k: v for k, v in self.images.items() if _pointer(v) not in pointers}
        for datablock in reversed(doomed):
            self._remove(datablock)

    def remove_created(self) -> None:
        """Cancel: delete everything this build created."""
        self.rollback_to(0)
        self._pending.clear()

    @staticmethod
    def _remove(datablock: bpy.types.ID) -> None:
        try:
            name = _ID_COLLECTIONS.get(datablock.id_type)
            if name is None:
                log.warning("do not know how to remove datablock type %s", datablock.id_type)
                return
            getattr(bpy.data, name).remove(datablock)
        except (ReferenceError, RuntimeError):
            log.exception("cannot remove created datablock")
