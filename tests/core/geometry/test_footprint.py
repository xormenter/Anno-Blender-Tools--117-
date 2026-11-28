from __future__ import annotations

import pytest

from anno117_tools.core.geometry.footprint import convex_hull_xy, simplify_polygon, snap_to_grid


def test_hull_square_with_interior_point() -> None:
    hull = convex_hull_xy([(0, 0), (4, 0), (4, 4), (0, 4), (2, 2), (2, 0)])
    assert sorted(hull) == [(0.0, 0.0), (0.0, 4.0), (4.0, 0.0), (4.0, 4.0)]
    assert hull[0] == (0.0, 0.0) and hull[1] == (4.0, 0.0)  # counter-clockwise


def test_hull_degenerate() -> None:
    assert convex_hull_xy([]) == []
    assert convex_hull_xy([(1, 1), (1, 1)]) == [(1.0, 1.0)]
    assert len(convex_hull_xy([(0, 0), (1, 1), (2, 2)])) == 2


def test_snap() -> None:
    assert snap_to_grid([(0.1, 0.26), (0.12, 0.3), (3.9, 4.2)]) == [(0.0, 0.5), (4.0, 4.0)]
    assert snap_to_grid([(0.0, 0.0), (1.0, 0.0), (0.1, 0.1)]) == [(0.0, 0.0), (1.0, 0.0)]
    with pytest.raises(ValueError):
        snap_to_grid([(0, 0)], 0)


def test_simplify() -> None:
    square = [(0, 0), (2, 0), (4, 0), (4, 4), (0, 4)]
    assert simplify_polygon(square, 0.1) == [(0.0, 0.0), (4.0, 0.0), (4.0, 4.0), (0.0, 4.0)]
    tri = [(0, 0), (4, 0), (0, 4)]
    assert simplify_polygon(tri, 100.0) == [(0.0, 0.0), (4.0, 0.0), (0.0, 4.0)]
