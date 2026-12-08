"""InfoFeedbackAreaMapper: the ifo FeedbackArea (two 0/1 bitmaps, XZ and AQ) as a mesh of quads.

Each ``<XZ>`` / ``<AQ>`` layer has ``AABBMin{X,Z}`` and ``Data`` with ``Line`` rows of ``0``/``1`` characters. A set
cell becomes one quad of ``CELL_SIZE`` (assumed 0.25 m: the XZ layer of a real building then matches its footprint);
column = Anno x, row = Anno z. The face attribute ``_anno_layer`` is 0 for XZ and 1 for AQ. Editing = adding or
deleting faces; the grid size and AABBMin stay as stored. The ``Data`` bytes stay a raw fragment of the layer element
and only the digits of the ``Line`` rows are rewritten, so the formatting is kept.
"""

from __future__ import annotations

import math
import re
from typing import TYPE_CHECKING

import bpy
import numpy as np

from ...core.domain.element import Element, RawFragment
from ...core.validation.issue import Severity
from .. import kinds
from .info_colors import color_for
from .part_mapper import asset_root_of
from .transform_locks import lock_transform

if TYPE_CHECKING:
    from .build_context import BuildContext
    from .extract_context import ExtractContext

CELL_SIZE = 0.25
LAYERS: tuple[str, ...] = ("XZ", "AQ")
_LINE = re.compile(rb"(<Line>)([01]*)(</Line>)")


def _data_index(layer: Element) -> int | None:
    for i, frag in enumerate(layer.raw):
        if b"<Data>" in frag.data and _LINE.search(frag.data):
            return i
    return None


def _origin(layer: Element) -> tuple[float, float]:
    items = layer.items("AABBMin")
    if not items:
        return (0.0, 0.0)
    x, z = items[0].value("X"), items[0].value("Z")
    return (float(x) if isinstance(x, (int, float)) else 0.0, float(z) if isinstance(z, (int, float)) else 0.0)


def _rows(layer: Element) -> list[bytes] | None:
    index = _data_index(layer)
    if index is None:
        return None
    return [m.group(2) for m in _LINE.finditer(layer.raw[index].data)]


class InfoFeedbackAreaMapper:
    """Quads for the set cells of both layers; everything else is kept on the stored element."""

    kind: str = kinds.IFO_POLYGON
    spec_names: tuple[str, ...] = ("IFO_FeedbackArea",)
    native_fields: frozenset[str] = frozenset({"XZ", "AQ"})
    object_lists: tuple[str, ...] = ()

    def build(self, element: Element, parent: bpy.types.Object, ctx: BuildContext) -> bpy.types.Object:
        verts: list[tuple[float, float, float]] = []
        faces: list[tuple[int, int, int, int]] = []
        layer_of_face: list[int] = []
        for li, key in enumerate(LAYERS):
            items = element.items(key)
            rows = _rows(items[0]) if items else None
            if not items or rows is None:
                continue
            ox, oz = _origin(items[0])
            for r, row in enumerate(rows):
                for c, ch in enumerate(row):
                    if ch != 0x31:
                        continue
                    x0, y0 = ox + c * CELL_SIZE, oz + r * CELL_SIZE
                    b = len(verts)
                    verts += [(x0, y0, 0.0), (x0 + CELL_SIZE, y0, 0.0), (x0 + CELL_SIZE, y0 + CELL_SIZE, 0.0)]
                    verts.append((x0, y0 + CELL_SIZE, 0.0))
                    faces.append((b, b + 1, b + 2, b + 3))
                    layer_of_face.append(li)
        mesh = bpy.data.meshes.new(ctx.unique_name("FeedbackArea"))
        mesh.from_pydata(verts, [], faces)
        mesh.update()
        ctx.track(mesh)
        attr = mesh.attributes.new("_anno_layer", "INT", "FACE")
        if layer_of_face:
            attr.data.foreach_set("value", np.array(layer_of_face, dtype=np.int32))
        obj = bpy.data.objects.new(ctx.unique_name("FeedbackArea"), mesh)
        obj.display_type = "WIRE"
        obj.color = color_for(element.spec)
        ctx.link(obj)
        obj.parent = parent
        lock_transform(obj)
        obj.anno.kind = self.kind
        ctx.store(element, obj.anno.element)
        obj.matrix_world = asset_root_of(parent).matrix_world
        return obj

    def extract(self, obj: bpy.types.Object, ctx: ExtractContext) -> Element:
        element = ctx.load(obj.anno.element)
        mesh = obj.data
        rel = asset_root_of(obj).matrix_world.inverted() @ obj.matrix_world
        attr = mesh.attributes.get("_anno_layer")
        cells: list[list[tuple[float, float]]] = [[], []]
        for poly in mesh.polygons:
            layer = int(attr.data[poly.index].value) if attr is not None else 0
            if layer not in (0, 1):
                continue
            center = rel @ poly.center
            cells[layer].append((center.x, center.y))
        for li, key in enumerate(LAYERS):
            items = element.items(key)
            if not items:
                continue
            layer_el = items[0]
            rows = _rows(layer_el)
            index = _data_index(layer_el)
            if rows is None or index is None:
                continue
            ox, oz = _origin(layer_el)
            wanted: set[tuple[int, int]] = set()
            dropped = 0
            for cx, cy in cells[li]:
                col = math.floor((cx - ox) / CELL_SIZE)
                row = math.floor((cy - oz) / CELL_SIZE)
                if 0 <= row < len(rows) and 0 <= col < len(rows[row]):
                    wanted.add((row, col))
                else:
                    dropped += 1
            if dropped:
                ctx.add_issue(
                    Severity.WARNING,
                    "ifo.feedback_area_outside",
                    f"{obj.name}: {dropped} {key} cells outside the stored grid are not exported",
                    uid=element.uid,
                )
            stored = {(r, c) for r, row in enumerate(rows) for c, ch in enumerate(row) if ch == 0x31}
            if wanted == stored:
                continue
            counter = iter(range(len(rows)))

            def repl(m: re.Match[bytes], wanted: set[tuple[int, int]] = wanted, counter: object = counter) -> bytes:
                r = next(counter)  # type: ignore[call-overload]
                digits = bytes(0x31 if (r, c) in wanted else 0x30 for c in range(len(m.group(2))))
                return m.group(1) + digits + m.group(3)

            data = _LINE.sub(repl, layer_el.raw[index].data)
            raw = (*layer_el.raw[:index], RawFragment(data), *layer_el.raw[index + 1 :])
            new_layer = Element(
                spec=layer_el.spec,
                uid=layer_el.uid,
                fields=layer_el.fields,
                lists=layer_el.lists,
                raw=raw,
                order=layer_el.order,
                text=layer_el.text,
            )
            element = element.with_items(key, (new_layer, *items[1:]))
        return element


MAPPERS: tuple[InfoFeedbackAreaMapper, ...] = (InfoFeedbackAreaMapper(),)
