"""Info generators: bounding boxes and build blocker from the models of an asset (PLAN 08 §3)."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Literal

import bpy
import numpy as np
from mathutils import Matrix, Vector

from ...core.domain.element import ChildList, Element, FieldValue
from ...core.domain.uid import new_uid
from ...core.errors import AnnoError
from ...core.geometry.footprint import convex_hull_xy, simplify_polygon, snap_to_grid
from .. import kinds
from ..mapping.build_context import BuildContext
from ..mapping.children import collect_children
from ..mapping.info_box_mapper import components_of, vector_slots
from .project_service import ProjectService

if TYPE_CHECKING:
    from bpy.types import Object

log = logging.getLogger(__name__)

GRID_STEP = 0.5
SIMPLIFY_TOLERANCE = 0.05
BLOCKER_SPEC = "IFO_BuildBlocker"
BLOCKER_LIST = "BuildBlocker"


def _models(root: Object) -> list[Object]:
    return [o for o in collect_children(root, "Models") if o.anno.kind == kinds.MODEL and o.type == "MESH"]


def _mesh_points(obj: Object, matrix: Matrix, depsgraph: bpy.types.Depsgraph) -> np.ndarray:
    """Evaluated vertices of ``obj`` transformed by ``matrix``, shape ``(N, 3)``."""
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    try:
        n = len(mesh.vertices)
        if n == 0:
            return np.empty((0, 3))
        co = np.empty(n * 3, dtype=np.float32)
        mesh.vertices.foreach_get("co", co)
        m = np.array(matrix, dtype=np.float64)
        return co.reshape(n, 3).astype(np.float64) @ m[:3, :3].T + m[:3, 3]
    finally:
        evaluated.to_mesh_clear()


def _points(root: Object, objects: list[Object], depsgraph: bpy.types.Depsgraph) -> np.ndarray:
    """Vertices of ``objects`` in the local space of ``root``, shape ``(N, 3)``."""
    inv = root.matrix_world.inverted()
    chunks = [_mesh_points(o, inv @ o.matrix_world, depsgraph) for o in objects]
    chunks = [c for c in chunks if len(c)]
    return np.concatenate(chunks) if chunks else np.empty((0, 3))


def _subfile_points(root: Object, depsgraph: bpy.types.Depsgraph) -> np.ndarray:
    """Vertices of the instanced collections of FILE objects (empty if none or no library)."""
    inv = root.matrix_world.inverted()
    chunks: list[np.ndarray] = []
    for file_obj in collect_children(root, "Files"):
        coll = file_obj.instance_collection
        if coll is None:
            continue
        offset = Matrix.Translation(-Vector(coll.instance_offset))
        for sub in coll.all_objects:
            if sub.type == "MESH":
                chunks.append(_mesh_points(sub, inv @ file_obj.matrix_world @ offset @ sub.matrix_world, depsgraph))
    chunks = [c for c in chunks if len(c)]
    return np.concatenate(chunks) if chunks else np.empty((0, 3))


def _context(root: Object) -> BuildContext:
    project = ProjectService(bpy.context)
    collection = root.users_collection[0] if root.users_collection else bpy.context.scene.collection
    return BuildContext(
        registry=project.registry(),
        mappers=project.mappers(),
        fs=project.file_system(),
        settings=project.settings,
        collection=collection,
    )


def _check_root(root: Object) -> None:
    if root.anno.kind != kinds.ASSET:
        raise AnnoError(f"{root.name} is not an Anno asset root")


def _info_group(root: Object, ctx: BuildContext) -> Object:
    for child in root.children:
        if child.anno.kind == kinds.INFO_GROUP:
            return child
    group = ctx.mappers.get("IFO_FILE").build(Element(spec="IFO_FILE", uid=new_uid()), root, ctx)
    root.anno.asset.export_ifo = True
    return group


def _list_of(spec: str) -> str:
    return spec.removeprefix("IFO_")


def _existing(group: Object, spec: str) -> list[Object]:
    return [o for o in collect_children(group, _list_of(spec)) if o.anno.element.spec == spec]


def _register(obj: Object, group: Object, list_key: str) -> None:
    obj.anno.list_key = list_key
    obj.anno.order = len(collect_children(group, list_key))


def _vector(ctx: BuildContext, spec: str, key: str, values: tuple[float, ...]) -> FieldValue:
    """A vector value placing ``values`` into the component slots the mapper reads (xf.. preferred)."""
    comps = components_of(ctx, spec, key)
    probe = Element(spec=spec, uid="", fields=(FieldValue(key, (None,) * len(comps)),))
    slots = vector_slots(probe, key, len(values), comps)
    out: list[float | None] = [None] * len(comps)
    for value, slot in zip(values, slots, strict=True):
        out[slot] = float(np.float32(value))
    return FieldValue(key, tuple(out))


def _box_element(ctx: BuildContext, spec: str, lo: np.ndarray, hi: np.ndarray) -> Element:
    center, half = (lo + hi) / 2, (hi - lo) / 2
    return Element(
        spec=spec,
        uid=new_uid(),
        fields=(
            _vector(ctx, spec, "Position", (center[0], center[2], center[1])),
            _vector(ctx, spec, "Rotation", (0.0, 0.0, 0.0, 1.0)),
            _vector(ctx, spec, "Extents", (half[0], half[2], half[1])),
        ),
    )


def _set_box(box: Object, root: Object, lo: np.ndarray, hi: np.ndarray) -> None:
    center, half = (lo + hi) / 2, (hi - lo) / 2
    local = Matrix.LocRotScale(Vector(center), None, Vector(np.maximum(half, 1e-6)))
    box.matrix_world = root.matrix_world @ local


def generate_bounding_boxes(root: Object, include_subfiles: bool = False) -> list[Object]:
    """Create or update the IFO_BoundingBox (models, plus sub-files if asked) and IFO_MeshBoundingBox (models).

    Returns the box objects. Raises ``AnnoError`` if ``root`` is no asset or has no model geometry.
    """
    _check_root(root)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    model_pts = _points(root, _models(root), depsgraph)
    if len(model_pts) == 0:
        raise AnnoError(f"{root.name} has no model geometry to measure")
    all_pts = model_pts
    if include_subfiles:
        sub = _subfile_points(root, depsgraph)
        if len(sub):
            all_pts = np.concatenate([model_pts, sub])
    ctx = _context(root)
    group = _info_group(root, ctx)
    result: list[Object] = []
    for spec, pts in (("IFO_BoundingBox", all_pts), ("IFO_MeshBoundingBox", model_pts)):
        lo, hi = pts.min(axis=0), pts.max(axis=0)
        found = _existing(group, spec)
        if found:
            box = found[0]
            _set_box(box, root, lo, hi)
        else:
            box = ctx.mappers.get(spec).build(_box_element(ctx, spec, lo, hi), group, ctx)
            _register(box, group, _list_of(spec))
        result.append(box)
    log.info("generated %d bounding boxes for %s", len(result), root.name)
    return result


def footprint_polygon(points: np.ndarray, mode: Literal["hull", "aabb"]) -> list[tuple[float, float]]:
    """Grid-snapped, simplified footprint of ``(N, 3)`` points in the blender XY plane."""
    xy = points[:, :2]
    if mode == "aabb":
        lo, hi = xy.min(axis=0), xy.max(axis=0)
        ring = [(lo[0], lo[1]), (hi[0], lo[1]), (hi[0], hi[1]), (lo[0], hi[1])]
    elif mode == "hull":
        ring = convex_hull_xy(xy)
    else:
        raise AnnoError(f"unknown build blocker mode {mode!r}")
    snapped = snap_to_grid(ring, GRID_STEP)
    return simplify_polygon(snapped, SIMPLIFY_TOLERANCE) if len(snapped) > 3 else snapped


def _blocker_element(coords: list[tuple[float, float]]) -> Element:
    spec = f"{BLOCKER_SPEC}_Position"
    points = tuple(
        Element(
            spec=spec,
            uid=new_uid(),
            fields=(FieldValue("xf", float(x)), FieldValue("zf", float(y))),
            order=("xf", "zf"),
        )
        for x, y in coords
    )
    return Element(spec=BLOCKER_SPEC, uid=new_uid(), lists=(ChildList("Position", points),), order=("Position",))


def generate_build_blocker(root: Object, mode: Literal["hull", "aabb"] = "hull") -> Object:
    """Create or update the first IFO_BuildBlocker from the models' footprint (snapped to the 0.5 grid)."""
    _check_root(root)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    pts = _points(root, _models(root), depsgraph)
    if len(pts) == 0:
        raise AnnoError(f"{root.name} has no model geometry to measure")
    coords = footprint_polygon(pts, mode)
    if len(coords) < 3:
        raise AnnoError("the footprint is degenerate (fewer than 3 points)")
    ctx = _context(root)
    group = _info_group(root, ctx)
    found = _existing(group, BLOCKER_SPEC)
    if found:
        obj = found[0]
        mesh = obj.data
        mesh.clear_geometry()
        mesh.from_pydata([(x, y, 0.0) for x, y in coords], [], [tuple(range(len(coords)))])
        mesh.update()
        obj.matrix_world = root.matrix_world
    else:
        obj = ctx.mappers.get(BLOCKER_SPEC).build(_blocker_element(coords), group, ctx)
        _register(obj, group, BLOCKER_LIST)
    log.info("generated build blocker (%s, %d points) for %s", mode, len(coords), root.name)
    return obj
