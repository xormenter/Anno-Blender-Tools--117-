from __future__ import annotations

import math

import numpy as np
import pytest

from anno117_tools.core.geometry.bounds import Aabb, aabb_of_points, aabb_union, main_bounds, transform_aabb


def test_points_and_union() -> None:
    a = aabb_of_points([[0, 0, 0], [1, 2, 3]])
    b = aabb_of_points([[-1, 1, 1], [0, 5, 2]])
    assert aabb_union([a, b]) == Aabb((-1, 0, 0), (1, 5, 3))
    assert aabb_union([]) is None
    with pytest.raises(ValueError):
        aabb_of_points(np.zeros((0, 3)))


def test_center_extent() -> None:
    a = Aabb((0, 0, 0), (2, 4, 6))
    assert a.center == (1, 2, 3)
    assert a.extent == (1, 2, 3)


def test_transform_rotation_and_scale() -> None:
    m = np.array([[0, -2, 0, 5], [2, 0, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]], np.float64)  # 90 deg about z, scale 2
    t = transform_aabb(Aabb((0, 0, 0), (1, 1, 1)), m)
    assert t.min == pytest.approx((3, 0, 0))
    assert t.max == pytest.approx((5, 2, 1))


def test_main_bounds_radius_is_extent_length() -> None:
    mesh = [Aabb((-1, 0, -1), (1, 2, 1))]
    extra = [Aabb((4, 0, 0), (6, 1, 1))]
    b = main_bounds([*mesh, *extra], mesh)
    assert b.mesh_center == (0, 1, 0)
    assert b.mesh_extent == (1, 1, 1)
    assert b.mesh_radius == pytest.approx(math.sqrt(3))
    assert b.center == pytest.approx((2.5, 1, 0))
    assert b.extent == pytest.approx((3.5, 1, 1))
    assert b.radius == pytest.approx(math.sqrt(3.5**2 + 2))


def test_main_bounds_empty() -> None:
    b = main_bounds([], [])
    assert b.radius == 0.0 and b.mesh_center == (0.0, 0.0, 0.0)
    only_mesh = main_bounds([], [Aabb((0, 0, 0), (2, 2, 2))])
    assert only_mesh.center == only_mesh.mesh_center
