"""InfoHeightmapMapper: MeshHeightmap as a Width x Height grid mesh (Z = cell height)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import bpy
import numpy as np

from ...core.domain.element import ChildList, Element, FieldValue
from ...core.domain.uid import new_uid
from ...core.validation.issue import Severity
from .. import kinds
from .info_colors import color_for
from .part_mapper import asset_root_of
from .transform_locks import lock_transform

if TYPE_CHECKING:
    from .build_context import BuildContext
    from .extract_context import ExtractContext

TOL = 1e-5
READONLY_PROP = "anno_export_readonly"
_CELL = "IFO_HeightmapCell"
_TRANSFORM = "IFO_HeightmapCell_Transform"


def _pair(element: Element, key: str, default: float) -> tuple[float, float]:
    v = element.value(key)
    if isinstance(v, tuple) and len(v) >= 2:
        return (float(v[0] or 0.0), float(v[1] or 0.0))
    return (default, default)


def _simple_transform(cell: Element) -> tuple[bool, int, tuple[float, float, float]] | None:
    """(has_transform, flags, pivot) of a cell, or None when the cell has content we cannot model."""
    if cell.raw or cell.text is not None or {f.key for f in cell.fields} - {"Height"}:
        return None
    if {c.key for c in cell.lists if c.items} - {"Transform"}:
        return None
    transforms = cell.items("Transform")
    if not transforms:
        return (False, 0, (0.0, 0.0, 0.0))
    t = transforms[0]
    if len(transforms) > 1 or t.raw or t.text is not None or t.lists:
        return None
    if {f.key for f in t.fields} != {"Flags", "Pivot"}:
        return None
    pivot = t.value("Pivot")
    flags = t.value("Flags")
    if not isinstance(pivot, tuple) or len(pivot) != 3 or any(c is None for c in pivot):
        return None
    if not isinstance(flags, int) or t.order not in (("Flags", "Pivot"), ()):
        return None
    return (True, flags, (float(pivot[0] or 0.0), float(pivot[1] or 0.0), float(pivot[2] or 0.0)))


class InfoHeightmapMapper:
    """Grid mesh; heights editable in Z. XY is locked (changes are ignored with a warning)."""

    kind: str = kinds.IFO_HEIGHTMAP
    spec_names: tuple[str, ...] = ("IFO_MeshHeightmap",)
    native_fields: frozenset[str] = frozenset({"Heightmap"})
    object_lists: tuple[str, ...] = ()

    def build(self, element: Element, parent: bpy.types.Object, ctx: BuildContext) -> bpy.types.Object:
        hm_items = element.items("Heightmap")
        hm = hm_items[0] if hm_items else None
        width = int(hm.value("Width", 0)) if hm else 0
        height = int(hm.value("Height", 0)) if hm else 0
        cells = hm.items("Map") if hm else ()
        start = _pair(element, "StartPos", 0.0)
        step = _pair(element, "StepSize", 1.0)
        usable = hm is not None and width > 0 and height > 0 and len(cells) == width * height
        readonly = not usable or len(hm_items) != 1
        info = [_simple_transform(c) for c in cells] if usable else []
        if any(i is None for i in info) or (usable and (hm.raw or hm.text is not None)):  # type: ignore[union-attr]
            readonly = True
        if not usable:
            width = height = 0
            cells = ()
        n = width * height
        co = np.zeros((n, 3), dtype=np.float32)
        has_h = np.zeros(n, dtype=bool)
        has_t = np.zeros(n, dtype=bool)
        flags = np.zeros(n, dtype=np.int32)
        pivot = np.zeros((n, 3), dtype=np.float32)
        for k, cell in enumerate(cells):
            row, col = divmod(k, width)
            co[k, 0] = start[0] + col * step[0]
            co[k, 1] = start[1] + row * step[1]
            h = cell.value("Height")
            if isinstance(h, (int, float)):
                co[k, 2] = float(h)
                has_h[k] = True
            if info and info[k] is not None:
                t = info[k]
                has_t[k], flags[k], pivot[k] = t[0], t[1], t[2]  # type: ignore[index]
        faces = [
            (r * width + c, r * width + c + 1, (r + 1) * width + c + 1, (r + 1) * width + c)
            for r in range(height - 1)
            for c in range(width - 1)
        ]
        mesh = bpy.data.meshes.new(ctx.unique_name("MeshHeightmap"))
        mesh.from_pydata(co.tolist(), [], faces)
        mesh.update()
        ctx.track(mesh)
        for name, kind, prop, data in (
            ("_anno_has_height", "BOOLEAN", "value", has_h),
            ("_anno_has_transform", "BOOLEAN", "value", has_t),
            ("_anno_flags", "INT", "value", flags),
            ("_anno_pivot", "FLOAT_VECTOR", "vector", pivot),
        ):
            attr = mesh.attributes.new(name, kind, "POINT")
            if n:
                attr.data.foreach_set(prop, data.reshape(-1))
        obj = bpy.data.objects.new(ctx.unique_name("MeshHeightmap"), mesh)
        obj.color = color_for(element.spec)
        ctx.link(obj)
        obj.parent = parent
        lock_transform(obj)
        obj.anno.kind = self.kind
        if readonly:
            obj[READONLY_PROP] = True
            ctx.add_issue(
                Severity.WARNING,
                "ifo.heightmap_readonly",
                "Heightmap has content that the mesh cannot represent; its heights are not exported from the mesh",
                uid=element.uid,
            )
            stored = element
        else:
            slim = hm.with_items("Map", ())  # type: ignore[union-attr]
            stored = element.with_items("Heightmap", (slim,))
        ctx.store(stored, obj.anno.element)
        obj.matrix_world = asset_root_of(parent).matrix_world
        return obj

    def extract(self, obj: bpy.types.Object, ctx: ExtractContext) -> Element:
        element = ctx.load(obj.anno.element)
        if obj.get(READONLY_PROP):
            return element
        hm_items = element.items("Heightmap")
        mesh = obj.data
        if not hm_items:
            return element
        hm = hm_items[0]
        width, height = int(hm.value("Width", 0)), int(hm.value("Height", 0))
        n = width * height
        if len(mesh.vertices) != n:
            ctx.add_issue(
                Severity.ERROR, "ifo.heightmap_size", f"{obj.name}: vertex count is not Width x Height", uid=element.uid
            )
            return element
        start = _pair(element, "StartPos", 0.0)
        step = _pair(element, "StepSize", 1.0)
        co = np.zeros(n * 3, dtype=np.float32)
        mesh.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        has_h = np.zeros(n, dtype=bool)
        has_t = np.zeros(n, dtype=bool)
        flags = np.zeros(n, dtype=np.int32)
        pivot = np.zeros(n * 3, dtype=np.float32)
        for name, prop, arr in (
            ("_anno_has_height", "value", has_h),
            ("_anno_has_transform", "value", has_t),
            ("_anno_flags", "value", flags),
            ("_anno_pivot", "vector", pivot),
        ):
            attr = mesh.attributes.get(name)
            if attr is not None:
                attr.data.foreach_get(prop, arr)
        pivot = pivot.reshape(-1, 3)
        rows, cols = np.divmod(np.arange(n), max(width, 1))
        expect_x = start[0] + cols * step[0]
        expect_y = start[1] + rows * step[1]
        if np.any(np.abs(co[:, 0] - expect_x) > 1e-4) or np.any(np.abs(co[:, 1] - expect_y) > 1e-4):
            ctx.add_issue(
                Severity.WARNING,
                "ifo.heightmap_moved",
                f"{obj.name}: XY changes are ignored on export",
                uid=element.uid,
            )
        cells: list[Element] = []
        for k in range(n):
            z = float(co[k, 2])
            fields: list[FieldValue] = []
            lists: list[ChildList] = []
            order: list[str] = []
            if has_h[k] or abs(z) > TOL:
                fields.append(FieldValue("Height", z))
                order.append("Height")
            if has_t[k]:
                t = Element(
                    spec=_TRANSFORM,
                    uid=new_uid(),
                    fields=(
                        FieldValue("Flags", int(flags[k])),
                        FieldValue("Pivot", tuple(float(c) for c in pivot[k])),
                    ),
                    order=("Flags", "Pivot"),
                )
                lists.append(ChildList("Transform", (t,)))
                order.append("Transform")
            cells.append(
                Element(spec=_CELL, uid=new_uid(), fields=tuple(fields), lists=tuple(lists), order=tuple(order))
            )
        return element.with_items("Heightmap", (hm.with_items("Map", tuple(cells)),))


MAPPERS: tuple[InfoHeightmapMapper, ...] = (InfoHeightmapMapper(),)
