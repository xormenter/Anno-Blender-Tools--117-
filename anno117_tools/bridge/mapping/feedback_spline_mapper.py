"""FeedbackSplineMapper: each entry of an fc ``SplineData`` becomes a POLY Curve object under the Feedback group.

``SplineData`` has no schema spec; it is a raw blob of the FC_FILE element. On import the blob is replaced by an empty
``<SplineData></SplineData>`` (its trailing whitespace kept, so the element order is untouched) and one curve per
spline is built. On export the node is rebuilt from the curves and put back where the blob was. A spline whose
control points, closed flag, segment length and name did not change is written back verbatim; an edited one is
resampled at ``anno_spline_segment_length`` and keeps its unknown tags (Id, mapping, ...).

Curve custom props: ``anno_spline_segment_length`` (editable, default 0.25), ``anno_spline_entry`` (base64 of the
zlib-compressed original entry text; binary content cannot live in a Blender string), ``anno_spline_name`` and
``anno_spline_obj_name`` (the spline name and the object name at build, to tell a rename from a uniquified name).
Control points are POLY points through the file's control points; ``use_cyclic_u`` is the spline's closed flag.
"""

from __future__ import annotations

import base64
import dataclasses
import logging
import math
import zlib
from typing import TYPE_CHECKING

import bpy
import numpy as np
from mathutils import Vector

from ...core.domain.asset_document import FloatStyle
from ...core.domain.element import Element, RawFragment
from ...core.errors import WriteError
from ...core.feedback import spline_data_codec as codec
from ...core.feedback.spline import FeedbackSpline, Vec3
from ...core.geometry.coordinate_system import positions_to_anno, positions_to_blender
from ...core.infra.text_escape import escape_text, unescape_text
from ...core.validation.issue import Severity
from .. import kinds
from .part_mapper import asset_root_of

if TYPE_CHECKING:
    from .build_context import BuildContext
    from .extract_context import ExtractContext

log = logging.getLogger(__name__)

SEGMENT_PROP = "anno_spline_segment_length"
ENTRY_PROP = "anno_spline_entry"
NAME_PROP = "anno_spline_name"
OBJ_NAME_PROP = "anno_spline_obj_name"
DEFAULT_SEGMENT_LENGTH = 0.25
_OPEN, _CLOSE = b"<SplineData>", b"</SplineData>"
_POS_TOL = 1e-4
_LEN_TOL = 1e-6


def _find_fragment(element: Element) -> int:
    for index, fragment in enumerate(element.raw):
        if fragment.data.lstrip().startswith(_OPEN):
            return index
    return -1


def _tail_of(data: bytes) -> bytes:
    end = data.rfind(_CLOSE)
    return data[end + len(_CLOSE) :] if end >= 0 else b""


def _pack(entry: bytes) -> str:
    return base64.b64encode(zlib.compress(entry)).decode("ascii")


def _unpack(text: str) -> bytes:
    return zlib.decompress(base64.b64decode(text)) if text else b""


def _to_blender(points: tuple[Vec3, ...]) -> list[tuple[float, float, float]]:
    """File-space points to Blender object-space points of a curve whose matrix_world is the asset root's."""
    if not points:
        return []
    blender = positions_to_blender(np.array(points, dtype=np.float64))
    return [(float(p[0]), float(p[1]), float(p[2])) for p in blender]


def build_splines(element: Element, fb_obj: bpy.types.Object, ctx: BuildContext) -> Element:
    """Build one curve per spline of ``element``'s raw SplineData; return ``element`` with that blob emptied."""
    index = _find_fragment(element)
    if index < 0:
        return element
    data = element.raw[index].data
    start = data.find(_OPEN)
    node = data[start : data.rfind(_CLOSE) + len(_CLOSE)]
    entries = codec.entry_texts(node)
    splines = codec.decode(node)
    closed = codec.guess_closed(node)
    for order, (entry, spline, flag) in enumerate(zip(entries, splines, closed, strict=True)):
        mark = ctx.created_mark()
        try:
            _build_curve(spline, flag, entry, order, fb_obj, ctx)
        except Exception:
            log.exception("building spline %s (uid %s) failed", spline.name, element.uid)
            ctx.rollback_to(mark)
            ctx.add_issue(
                Severity.ERROR, "build.failed", f"Could not build spline {spline.name}; it is dropped", uid=element.uid
            )
    emptied = data[:start] + _OPEN + _CLOSE + _tail_of(data)
    raw = list(element.raw)
    raw[index] = RawFragment(emptied)
    return dataclasses.replace(element, raw=tuple(raw))


def _build_curve(
    spline: FeedbackSpline,
    closed: bool,
    entry: bytes,
    order: int,
    fb_obj: bpy.types.Object,
    ctx: BuildContext,
) -> bpy.types.Object:
    name = ctx.unique_name(escape_text(spline.name) or "Spline")
    curve = bpy.data.curves.new(name, "CURVE")
    ctx.track(curve)
    curve.dimensions = "3D"
    points = _to_blender(spline.control_points)
    if points:
        blender_spline = curve.splines.new("POLY")
        blender_spline.points.add(len(points) - 1)
        for point, (x, y, z) in zip(blender_spline.points, points, strict=True):
            point.co = (x, y, z, 1.0)
        blender_spline.use_cyclic_u = closed and len(points) > 2
    obj = bpy.data.objects.new(name, curve)
    ctx.link(obj)
    obj.parent = fb_obj
    obj.anno.kind = kinds.FEEDBACK_SPLINE
    obj.anno.list_key = ""
    obj.anno.order = order
    obj.matrix_world = asset_root_of(fb_obj).matrix_world
    obj[SEGMENT_PROP] = float(spline.segment_length)
    obj[ENTRY_PROP] = _pack(entry)
    obj[NAME_PROP] = spline.name
    obj[OBJ_NAME_PROP] = obj.name
    return obj


def _curve_points(obj: bpy.types.Object) -> tuple[list[Vector], bool]:
    if obj.type != "CURVE" or not obj.data.splines:
        return [], False
    spline = obj.data.splines[0]
    if spline.type == "BEZIER":
        coords = [Vector(p.co) for p in spline.bezier_points]
    else:
        coords = [Vector(p.co[:3]) for p in spline.points]
    return coords, bool(spline.use_cyclic_u)


def _spline_name(obj: bpy.types.Object) -> str:
    stored = str(obj.get(NAME_PROP, ""))
    if stored and obj.name == str(obj.get(OBJ_NAME_PROP, "")):
        return stored
    return unescape_text(obj.name)


def _close(a: tuple[Vec3, ...], b: tuple[Vec3, ...]) -> bool:
    return len(a) == len(b) and all(math.dist(p, q) <= _POS_TOL for p, q in zip(a, b, strict=True))


def _entry_for(obj: bpy.types.Object, ctx: ExtractContext, style: FloatStyle) -> bytes:
    coords, cyclic = _curve_points(obj)
    root = asset_root_of(obj)
    matrix = root.matrix_world.inverted() @ obj.matrix_world
    world = [matrix @ c for c in coords]
    points: tuple[Vec3, ...] = ()
    if world:
        anno = positions_to_anno(np.array([[v.x, v.y, v.z] for v in world], dtype=np.float64))
        points = tuple((float(p[0]), float(p[1]), float(p[2])) for p in anno)
    segment = float(obj.get(SEGMENT_PROP, DEFAULT_SEGMENT_LENGTH))
    if segment <= 0.0:
        segment = DEFAULT_SEGMENT_LENGTH
    name = _spline_name(obj)
    old = _unpack(str(obj.get(ENTRY_PROP, "")))
    old_spline = codec.decode(old)[0] if old else None
    old_tag = codec.decode_closed(old)[0] if old else None
    old_guess = codec.guess_closed(old)[0] if old else None
    if (
        old_spline is not None
        and old_spline.name == name
        and abs(old_spline.segment_length - segment) <= _LEN_TOL
        and old_guess == cyclic
        and _close(old_spline.control_points, points)
    ):
        return old  # untouched: the file's own text, byte for byte
    spline = FeedbackSpline.from_control_points(name, points, segment, closed=cyclic and len(points) > 2)
    template = codec.decode_extras(old)[0] if old else b""
    template = codec.refresh_mapping(template, spline)
    keep_tag_off = old and old_tag is None and old_guess == cyclic
    flag: bool | None = None if keep_tag_off else cyclic
    node = codec.encode((spline,), (flag,), (template,), style)
    return node[len(_OPEN) : -len(_CLOSE)]


def extract_splines(fb_obj: bpy.types.Object, element: Element, ctx: ExtractContext) -> Element:
    """Rebuild SplineData from the FEEDBACK_SPLINE curves below ``fb_obj`` and put it back into ``element``."""
    curves = sorted(
        (c for c in fb_obj.children_recursive if str(c.anno.kind) == kinds.FEEDBACK_SPLINE),
        key=lambda o: (int(o.anno.order), o.name),
    )
    index = _find_fragment(element)
    if index < 0 and not curves:
        return element
    style = FloatStyle(str(asset_root_of(fb_obj).anno.asset.fc_float_style))
    try:
        entries = tuple(_entry_for(obj, ctx, style) for obj in curves)
    except Exception as exc:
        log.exception("extracting splines of %s failed", fb_obj.name)
        raise WriteError(f"cannot extract the splines of {fb_obj.name}: {exc}", uid=element.uid) from exc
    node = codec.wrap_entries(entries)
    raw = list(element.raw)
    if index >= 0:
        data = raw[index].data
        start = data.find(_OPEN)
        raw[index] = RawFragment(data[:start] + node + _tail_of(data))
        return dataclasses.replace(element, raw=tuple(raw))
    raw.append(RawFragment(node + b"\r\n"))
    order = (*element.order, f"~{len(raw) - 1}")
    return dataclasses.replace(element, raw=tuple(raw), order=order)


class FeedbackSplineMapper:
    """Registered for its kind only: splines are built and extracted by the Feedback group mapper through
    :func:`build_splines` / :func:`extract_splines` (``SplineData`` is not an element of its own)."""

    kind: str = kinds.FEEDBACK_SPLINE
    spec_names: tuple[str, ...] = ()
    native_fields: frozenset[str] = frozenset()
    object_lists: tuple[str, ...] = ()

    def build(self, element: Element, parent: bpy.types.Object, ctx: BuildContext) -> bpy.types.Object:
        raise NotImplementedError("splines are built with the Feedback group (build_splines)")

    def extract(self, obj: bpy.types.Object, ctx: ExtractContext) -> Element:
        raise NotImplementedError("splines are extracted with the Feedback group (extract_splines)")


MAPPERS: tuple[FeedbackSplineMapper, ...] = (FeedbackSplineMapper(),)
