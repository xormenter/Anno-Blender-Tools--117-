"""Export step: recompute MAIN ``Center/Extent/Radius`` and ``Mesh*`` bounds (E5, R6 §5).

Stored values are kept while they still describe the asset: every group is compared with the freshly computed
bounds (relative tolerance 1e-3) and only replaced when it differs. ``Center/Extent`` also cover files, lights,
decals and particles, approximated by their positions; a stored box that already contains the computed one is kept
as long as the mesh bounds did not change (sub-file content is unknown here).
"""

from __future__ import annotations

import logging
import math
from dataclasses import replace
from typing import TYPE_CHECKING

import numpy as np

from ....core.domain.asset_document import ModelAsset
from ....core.domain.element import Element, FieldValue
from ....core.domain.transform import Transform
from ....core.geometry.bounds import Aabb, MainBounds, aabb_of_points, main_bounds, transform_aabb
from ....core.geometry.quaternion import quat_to_matrix
from ...mapping.bounds_inputs import bounds_inputs_hash
from ...mapping.transform_binding import driving_index, transform_of

if TYPE_CHECKING:
    from ...mapping.extract_context import ExtractContext

log = logging.getLogger(__name__)

REL_TOL = 1e-3
_POINT_LISTS: tuple[str, ...] = ("Files", "Lights", "Decals", "Particles")


def _vec3(value: object) -> tuple[float, float, float] | None:
    if not isinstance(value, tuple) or len(value) < 3:
        return None
    return (
        float(value[0] or 0.0),
        float(value[1] or 0.0),
        float(value[2] or 0.0),
    )


def _matrix(element: Element) -> np.ndarray:
    """4x4 matrix of the driving ORIENTATION_TRANSFORM of ``element`` (identity if none)."""
    index = driving_index(element)
    t = transform_of(element.items("Transformer")[index]) if index >= 0 else Transform()
    m = np.eye(4)
    s = np.diag([t.scale * c for c in t.non_uniform_scale])
    m[:3, :3] = quat_to_matrix(t.rotation) @ s
    m[:3, 3] = t.position
    return m


def _model_box(model: Element) -> Aabb | None:
    lo, hi = _vec3(model.value("AABBMin")), _vec3(model.value("AABBMax"))
    if lo is None or hi is None:
        return None
    return transform_aabb(Aabb(lo, hi), _matrix(model))


def _point_box(part: Element) -> Aabb:
    p = tuple(float(v) for v in _matrix(part)[:3, 3])
    return aabb_of_points([p])


def compute_main_bounds(main: Element) -> MainBounds | None:
    """Bounds computed from the parts of ``main``; ``None`` when no model has an AABB."""
    meshes = [b for m in main.items("Models") if (b := _model_box(m)) is not None]
    if not meshes:
        return None
    points = [_point_box(p) for key in _POINT_LISTS for p in main.items(key)]
    return main_bounds([*meshes, *points], meshes)


def _close(stored: object, new: tuple[float, ...]) -> bool:
    old = _vec3(stored) if len(new) == 3 else None
    if old is None:
        return False
    scale = max(1.0, *(abs(v) for v in new))
    return all(abs(a - b) <= REL_TOL * scale for a, b in zip(old, new, strict=True))


def _radius_close(stored: object, new: float) -> bool:
    return isinstance(stored, (int, float)) and abs(float(stored) - new) <= REL_TOL * max(1.0, abs(new))


def _contains(center: object, extent: object, box: tuple[tuple[float, ...], tuple[float, ...]]) -> bool:
    c, e = _vec3(center), _vec3(extent)
    if c is None or e is None:
        return False
    nc, ne = box
    return all(c[i] - e[i] <= nc[i] - ne[i] + REL_TOL * max(1.0, abs(nc[i])) for i in range(3)) and all(
        c[i] + e[i] >= nc[i] + ne[i] - REL_TOL * max(1.0, abs(nc[i])) for i in range(3)
    )


def _set(main: Element, key: str, value: tuple[float, ...] | float) -> Element:
    if isinstance(value, tuple):
        old = main.value(key)
        n = len(old) if isinstance(old, tuple) else 3
        value = tuple(float(np.float32(v)) for v in value)
        if n > len(value):
            value = (*value, *([None] * (n - len(value))))  # type: ignore[arg-type]
        return main.with_field(FieldValue(key, value))
    return main.with_field(FieldValue(key, float(np.float32(value))))


def update_main(main: Element, bounds: MainBounds, *, mesh_exported: bool) -> Element:
    """Return ``main`` with out-of-date bounds replaced (text overrides of replaced values are dropped)."""
    mesh_ok = (
        _close(main.value("MeshCenter"), bounds.mesh_center)
        and _close(main.value("MeshExtent"), bounds.mesh_extent)
        and _radius_close(main.value("MeshRadius"), bounds.mesh_radius)
    )
    if not mesh_ok:
        main = _set(main, "MeshCenter", bounds.mesh_center)
        main = _set(main, "MeshExtent", bounds.mesh_extent)
        main = _set(main, "MeshRadius", bounds.mesh_radius)
    all_ok = (
        _close(main.value("Center"), bounds.center)
        and _close(main.value("Extent"), bounds.extent)
        and _radius_close(main.value("Radius"), bounds.radius)
    )
    superset = (
        mesh_ok
        and not mesh_exported
        and _contains(main.value("Center"), main.value("Extent"), (bounds.center, bounds.extent))
    )
    if not all_ok and not superset:
        main = _set(main, "Center", bounds.center)
        main = _set(main, "Extent", bounds.extent)
        extent = bounds.extent
        main = _set(main, "Radius", math.sqrt(sum(v * v for v in extent)))
    return main


def compute_bounds(asset: ModelAsset, ctx: ExtractContext, source_hash: str = "") -> ModelAsset:
    """Return the asset with up-to-date MAIN bounds; an asset without models/AABBs is returned unchanged."""
    root = asset.graphics.root
    mains = [m for m in root.items("Config") if m.spec == "MAIN"]
    if not mains:
        return asset
    main = mains[0]
    if source_hash and not ctx.mesh_exports and bounds_inputs_hash(main) == source_hash:
        return asset  # nothing the bounds depend on changed: keep the stored values byte for byte
    bounds = compute_main_bounds(main)
    if bounds is None:
        return asset
    new_main = update_main(main, bounds, mesh_exported=bool(ctx.mesh_exports))
    if new_main is main:
        return asset
    log.info("MAIN bounds of %s updated", asset.data_path)
    configs = tuple(new_main if m is main else m for m in root.items("Config"))
    return replace(asset, graphics=replace(asset.graphics, root=root.with_items("Config", configs)))
