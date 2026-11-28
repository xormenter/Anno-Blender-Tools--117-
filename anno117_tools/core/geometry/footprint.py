"""2D footprint helpers for generated build blockers (pure numpy)."""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

Point2 = tuple[float, float]


def _cross(o: npt.NDArray[np.float64], a: npt.NDArray[np.float64], b: npt.NDArray[np.float64]) -> float:
    return float((a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]))


def convex_hull_xy(points: npt.ArrayLike) -> list[Point2]:
    """Convex hull of 2D points (monotone chain), counter-clockwise, without a repeated end point.

    Fewer than three distinct points are returned as they are (sorted, de-duplicated).
    """
    pts = np.asarray(points, dtype=np.float64).reshape(-1, 2)
    if pts.shape[0] == 0:
        return []
    uniq = np.unique(pts, axis=0)  # sorted by x, then y
    if uniq.shape[0] < 3:
        return [(float(p[0]), float(p[1])) for p in uniq]
    lower: list[npt.NDArray[np.float64]] = []
    for p in uniq:
        while len(lower) >= 2 and _cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    upper: list[npt.NDArray[np.float64]] = []
    for p in uniq[::-1]:
        while len(upper) >= 2 and _cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    hull = lower[:-1] + upper[:-1]
    return [(float(p[0]), float(p[1])) for p in hull]


def snap_to_grid(points: npt.ArrayLike, step: float = 0.5) -> list[Point2]:
    """Round every point to the nearest multiple of ``step`` and drop consecutive duplicates (also first/last)."""
    if step <= 0:
        raise ValueError("step must be positive")
    pts = np.asarray(points, dtype=np.float64).reshape(-1, 2)
    snapped = np.round(pts / step) * step
    out: list[Point2] = []
    for p in snapped:
        q = (float(p[0]) + 0.0, float(p[1]) + 0.0)
        if not out or out[-1] != q:
            out.append(q)
    if len(out) > 1 and out[0] == out[-1]:
        out.pop()
    return out


def _point_line_distance(p: npt.NDArray[np.float64], a: npt.NDArray[np.float64], b: npt.NDArray[np.float64]) -> float:
    d = b - a
    length = float(np.hypot(d[0], d[1]))
    if length == 0.0:
        return float(np.hypot(p[0] - a[0], p[1] - a[1]))
    return abs(_cross(a, b, p)) / length


def simplify_polygon(points: npt.ArrayLike, tolerance: float) -> list[Point2]:
    """Remove vertices of a closed polygon that deviate less than ``tolerance`` from the line of their neighbours.

    Vertices are removed greedily (smallest deviation first) while the polygon keeps at least three points.
    """
    pts = [np.asarray(p, dtype=np.float64) for p in np.asarray(points, dtype=np.float64).reshape(-1, 2)]
    while len(pts) > 3:
        n = len(pts)
        devs = [_point_line_distance(pts[i], pts[i - 1], pts[(i + 1) % n]) for i in range(n)]
        i = int(np.argmin(devs))
        if devs[i] >= tolerance:
            break
        del pts[i]
    return [(float(p[0]), float(p[1])) for p in pts]
