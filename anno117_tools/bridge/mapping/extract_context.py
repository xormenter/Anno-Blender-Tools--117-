"""ExtractContext: state of one Blender -> Element extraction (docs/architecture.md)."""

from __future__ import annotations

import dataclasses
import logging
from collections.abc import Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from ...core.domain.element import Element
from ...core.domain.uid import new_uid
from ...core.errors import AnnoError, WriteError
from ...core.validation.issue import Issue, Severity
from . import children as _children
from .element_store import load_element

if TYPE_CHECKING:
    import bpy

    from ...core.domain.data_path import DataPath
    from ...core.geometry.mesh_arrays import MeshArrays
    from ...core.infra.settings import Settings
    from ...core.schema.schema_registry import SchemaRegistry
    from .mapper_registry import MapperRegistry

log = logging.getLogger(__name__)


@dataclass(slots=True)
class MeshExport:
    """A mesh the export service must write as rdm."""

    data_path: DataPath
    arrays: MeshArrays
    vertex_format: str
    mesh: bpy.types.Mesh
    source_rdm_meta: str


@dataclass(slots=True)
class AnimationExport:
    """An animation rdm (already encoded) the export service must write."""

    data_path: DataPath
    data: bytes


@dataclass(slots=True)
class ImageExport:
    """An image the export service must write as dds."""

    data_path: DataPath
    image: bpy.types.Image
    role: str


class ExtractContext:
    """Carries registries, issues and the collected mesh/image exports of one extraction."""

    def __init__(
        self,
        *,
        registry: SchemaRegistry,
        mappers: MapperRegistry,
        settings: Settings,
        depsgraph: Any,
    ) -> None:
        self.registry = registry
        self.mappers = mappers
        self.settings = settings
        self.depsgraph = depsgraph
        self.issues: list[Issue] = []
        self.mesh_exports: list[MeshExport] = []
        self.image_exports: list[ImageExport] = []
        self.animation_exports: list[AnimationExport] = []
        # per mesh datablock (pointer): welded (arrays, vertex_format) of a changed mesh, or None when unchanged
        self.mesh_cache: dict[int, tuple[MeshArrays, str] | None] = {}
        self._uid_by_ptr: dict[int, str] = {}
        self._claimed: set[str] = set()

    def uid_of(self, obj: bpy.types.Object) -> str:
        """The object's element uid if no other object of this extraction claimed it, else a fresh one."""
        ptr = obj.as_pointer()
        known = self._uid_by_ptr.get(ptr)
        if known is not None:
            return known
        uid = str(obj.anno.element.uid)
        if not uid or uid in self._claimed:
            uid = new_uid()
        self._claimed.add(uid)
        self._uid_by_ptr[ptr] = uid
        return uid

    def load(self, data: Any) -> Element:
        """Element stored in ``data`` (see ``element_store.load_element``)."""
        return load_element(data, self)

    def extract_children(self, owner_obj: bpy.types.Object, element: Element, list_keys: Iterable[str]) -> Element:
        """Extract the child objects of each list key into ``element``. No fallback: failures block export.

        A key without child objects yields an empty list when it is in ``element.order``
        (the list existed on import), and no list otherwise.
        """
        for key in list_keys:
            items = tuple(self._extract_one(child) for child in _children.collect_children(owner_obj, key))
            if items or key in element.order:
                element = element.with_items(key, items)
        return element

    def _extract_one(self, child: bpy.types.Object) -> Element:
        uid = self.uid_of(child)
        try:
            mapper = self.mappers.get(str(child.anno.element.spec))
            extracted = mapper.extract(child, self)
        except AnnoError as exc:
            if exc.uid is None:
                exc.uid = uid
            raise
        except Exception as exc:
            log.exception("extracting %s (uid %s) failed", child.name, uid)
            raise WriteError(f"cannot extract {child.name}: {exc}", uid=uid) from exc
        return dataclasses.replace(extracted, uid=uid)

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
