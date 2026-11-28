"""InfoPolygonMapper: blocker / quay polygons as flat meshes in the Blender XY plane (Anno XZ)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import bpy

from ...core.domain.element import Element, FieldValue
from ...core.domain.uid import new_uid
from ...core.validation.issue import Severity
from .. import kinds
from .info_colors import color_for
from .part_mapper import asset_root_of

if TYPE_CHECKING:
    from .build_context import BuildContext
    from .extract_context import ExtractContext

TOL = 1e-5
POLYGON_SPECS: tuple[str, ...] = (
    "IFO_BuildBlocker",
    "IFO_WaterBlocker",
    "IFO_FeedbackBlocker",
    "IFO_PriorityFeedbackBlocker",
    "IFO_UnevenBlocker",
    "IFO_QuayArea",
    "IFO_InvisibleQuayArea",
    "IFO_PathBlocker",
)


def _coord(point: Element, key: str) -> float:
    value = point.value(key)
    return float(value) if isinstance(value, (int, float)) else 0.0


class InfoPolygonMapper:
    """One Mesh object per polygon; vertices in file order, one n-gon face from 3 points on."""

    kind: str = kinds.IFO_POLYGON
    spec_names: tuple[str, ...] = POLYGON_SPECS
    native_fields: frozenset[str] = frozenset({"Position"})
    object_lists: tuple[str, ...] = ()

    def build(self, element: Element, parent: bpy.types.Object, ctx: BuildContext) -> bpy.types.Object:
        points = element.items("Position")
        verts = [(_coord(p, "xf"), _coord(p, "zf"), 0.0) for p in points]
        n = len(verts)
        edges = [(0, 1)] if n == 2 else []
        faces = [tuple(range(n))] if n >= 3 else []
        mesh = bpy.data.meshes.new(ctx.unique_name(element.spec))
        mesh.from_pydata(verts, edges, faces)
        mesh.update()
        ctx.track(mesh)
        obj = bpy.data.objects.new(ctx.unique_name(element.spec), mesh)
        obj.display_type = "WIRE"
        obj.color = color_for(element.spec)
        ctx.link(obj)
        obj.parent = parent
        obj.anno.kind = self.kind
        ctx.store(element, obj.anno.element)
        obj.matrix_world = asset_root_of(parent).matrix_world
        return obj

    def extract(self, obj: bpy.types.Object, ctx: ExtractContext) -> Element:
        element = ctx.load(obj.anno.element)
        mesh = obj.data
        rel = asset_root_of(obj).matrix_world.inverted() @ obj.matrix_world
        if len(mesh.polygons) > 0:
            order = list(mesh.polygons[0].vertices)
            if len(mesh.polygons) > 1:
                ctx.add_issue(
                    Severity.WARNING,
                    "ifo.polygon_faces",
                    f"{obj.name}: only the first face is exported",
                    uid=element.uid,
                )
        else:
            order = list(range(len(mesh.vertices)))
        coords: list[tuple[float, float]] = []
        moved_z = False
        for i in order:
            p = rel @ mesh.vertices[i].co
            moved_z = moved_z or abs(p.z) > TOL
            coords.append((float(p.x), float(p.y)))
        if moved_z:
            ctx.add_issue(Severity.WARNING, "ifo.polygon_z", f"{obj.name}: Z is forced to 0 on export", uid=element.uid)
        stored = element.items("Position")
        same = len(stored) == len(coords) and all(
            abs(_coord(s, "xf") - x) <= TOL and abs(_coord(s, "zf") - y) <= TOL
            for s, (x, y) in zip(stored, coords, strict=True)
        )
        if same:
            return element
        omit_x = _omits_zero(stored, "xf")
        omit_z = _omits_zero(stored, "zf")
        spec = f"{element.spec}_Position"
        points: list[Element] = []
        for i, (x, y) in enumerate(coords):
            if i < len(stored) and abs(_coord(stored[i], "xf") - x) <= TOL and abs(_coord(stored[i], "zf") - y) <= TOL:
                points.append(stored[i])
                continue
            fields: list[FieldValue] = []
            if not (omit_x and abs(x) <= TOL):
                fields.append(FieldValue("xf", float(x)))
            if not (omit_z and abs(y) <= TOL):
                fields.append(FieldValue("zf", float(y)))
            points.append(Element(spec=spec, uid=new_uid(), fields=tuple(fields), order=tuple(f.key for f in fields)))
        return element.with_items("Position", tuple(points))


def _omits_zero(points: tuple[Element, ...], key: str) -> bool:
    absent = sum(1 for p in points if p.field(key) is None)
    explicit_zero = sum(1 for p in points if p.field(key) is not None and _coord(p, key) == 0.0)
    return absent > explicit_zero


MAPPERS: tuple[InfoPolygonMapper, ...] = (InfoPolygonMapper(),)
