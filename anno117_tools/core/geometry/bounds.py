"""Axis-aligned bounding boxes for MODEL ``AABBMin/Max`` and MAIN ``Center/Extent/Radius`` (E5)."""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

Vec3 = tuple[float, float, float]


@dataclass(frozen=True, slots=True)
class Aabb:
    """Box given by its min and max corner."""

    min: Vec3
    max: Vec3

    @property
    def center(self) -> Vec3:
        """Middle of the box."""
        return ((self.min[0] + self.max[0]) / 2, (self.min[1] + self.max[1]) / 2, (self.min[2] + self.max[2]) / 2)

    @property
    def extent(self) -> Vec3:
        """Half size per axis."""
        return ((self.max[0] - self.min[0]) / 2, (self.max[1] - self.min[1]) / 2, (self.max[2] - self.min[2]) / 2)


@dataclass(frozen=True, slots=True)
class MainBounds:
    """MAIN ``Center``/``Extent``/``Radius`` and ``MeshCenter``/``MeshExtent``/``MeshRadius``."""

    center: Vec3
    extent: Vec3
    radius: float
    mesh_center: Vec3
    mesh_extent: Vec3
    mesh_radius: float


def aabb_of_points(points: npt.ArrayLike) -> Aabb:
    """Bounds of an ``(N, 3)`` point array; an empty array raises ``ValueError``."""
    p = np.asarray(points, dtype=np.float64).reshape(-1, 3)
    if p.shape[0] == 0:
        raise ValueError("no points")
    lo, hi = p.min(axis=0), p.max(axis=0)
    return Aabb((float(lo[0]), float(lo[1]), float(lo[2])), (float(hi[0]), float(hi[1]), float(hi[2])))


def aabb_union(boxes: Iterable[Aabb]) -> Aabb | None:
    """Smallest box holding all ``boxes``; ``None`` for no boxes."""
    result: Aabb | None = None
    for b in boxes:
        if result is None:
            result = b
        else:
            result = Aabb(
                (min(result.min[0], b.min[0]), min(result.min[1], b.min[1]), min(result.min[2], b.min[2])),
                (max(result.max[0], b.max[0]), max(result.max[1], b.max[1]), max(result.max[2], b.max[2])),
            )
    return result


def transform_aabb(aabb: Aabb, matrix4: npt.ArrayLike) -> Aabb:
    """Bounds of the 8 corners of ``aabb`` after applying a 4x4 (column-vector) matrix."""
    m = np.asarray(matrix4, dtype=np.float64).reshape(4, 4)
    xs, ys, zs = zip(aabb.min, aabb.max, strict=True)
    corners = np.array([[x, y, z, 1.0] for x in xs for y in ys for z in zs])
    out = corners @ m.T
    return aabb_of_points(out[:, :3])


def _length(v: Vec3) -> float:
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def main_bounds(parts: Iterable[Aabb], mesh_parts: Iterable[Aabb]) -> MainBounds:
    """MAIN bounds: ``Center/Extent`` cover ``parts`` (meshes plus files, lights, decals, particles),
    ``Mesh*`` cover ``mesh_parts`` only; ``Radius = |Extent|`` (E5). Empty inputs give zero bounds."""
    zero = Aabb((0.0, 0.0, 0.0), (0.0, 0.0, 0.0))
    mesh_box = aabb_union(mesh_parts) or zero
    all_box = aabb_union([*parts]) or mesh_box
    return MainBounds(
        all_box.center,
        all_box.extent,
        _length(all_box.extent),
        mesh_box.center,
        mesh_box.extent,
        _length(mesh_box.extent),
    )
