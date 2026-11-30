"""A named feedback spline: control points plus the polyline the game samples along."""

from __future__ import annotations

import itertools
import math
from collections.abc import Sequence
from dataclasses import dataclass

Vec3 = tuple[float, float, float]

_SUBDIVISIONS = 24  # dense samples per control segment before arc-length resampling
_EPS = 1e-12


def _lerp(a: Vec3, b: Vec3, w: float) -> Vec3:
    return (a[0] + (b[0] - a[0]) * w, a[1] + (b[1] - a[1]) * w, a[2] + (b[2] - a[2]) * w)


def _catmull_rom(p0: Vec3, p1: Vec3, p2: Vec3, p3: Vec3, t: float) -> Vec3:
    """Uniform Catmull-Rom between ``p1`` and ``p2`` (matches the game's data best, see tests)."""
    t2 = t * t
    t3 = t2 * t
    out = [0.0, 0.0, 0.0]
    for i in range(3):
        out[i] = 0.5 * (
            2.0 * p1[i]
            + (p2[i] - p0[i]) * t
            + (2.0 * p0[i] - 5.0 * p1[i] + 4.0 * p2[i] - p3[i]) * t2
            + (3.0 * p1[i] - p0[i] - 3.0 * p2[i] + p3[i]) * t3
        )
    return (out[0], out[1], out[2])


def _dense_curve(points: Sequence[Vec3], closed: bool) -> list[Vec3]:
    n = len(points)
    segments = n if closed else n - 1
    dense: list[Vec3] = []
    for s in range(segments):
        if closed:
            p0, p1, p2, p3 = (points[(s + k) % n] for k in (-1, 0, 1, 2))
        else:
            p1, p2 = points[s], points[s + 1]
            p0 = points[s - 1] if s > 0 else _lerp(p2, p1, 2.0)  # mirror the end tangent
            p3 = points[s + 2] if s + 2 < n else _lerp(p1, p2, 2.0)
        dense.extend(_catmull_rom(p0, p1, p2, p3, k / _SUBDIVISIONS) for k in range(_SUBDIVISIONS))
    dense.append(points[0] if closed else points[-1])
    return dense


def _resample(dense: Sequence[Vec3], segment_length: float) -> tuple[Vec3, ...]:
    cumulative = [0.0]
    for a, b in itertools.pairwise(dense):
        cumulative.append(cumulative[-1] + math.dist(a, b))
    total = cumulative[-1]
    if total < _EPS:
        return (dense[0], dense[-1])
    count = max(1, round(total / segment_length))
    out: list[Vec3] = [dense[0]]
    j = 0
    for k in range(1, count):
        target = total * k / count
        while cumulative[j + 1] < target:
            j += 1
        span = cumulative[j + 1] - cumulative[j]
        out.append(_lerp(dense[j], dense[j + 1], (target - cumulative[j]) / span if span > _EPS else 0.0))
    out.append(dense[-1])
    return tuple(out)


@dataclass(frozen=True, slots=True)
class FeedbackSpline:
    """``approximation_points`` is the polyline actors follow; ``control_points`` is what the artist edits."""

    name: str
    segment_length: float
    control_points: tuple[Vec3, ...]
    approximation_points: tuple[Vec3, ...]

    def length(self) -> float:
        """Polyline length along the approximation points."""
        pts = self.approximation_points
        return sum(math.dist(a, b) for a, b in itertools.pairwise(pts))

    def point_at(self, distance: float) -> Vec3:
        """Point ``distance`` along the polyline, clamped to the first/last point."""
        pts = self.approximation_points
        if not pts:
            return (0.0, 0.0, 0.0)
        if distance <= 0.0:
            return pts[0]
        walked = 0.0
        for a, b in itertools.pairwise(pts):
            step = math.dist(a, b)
            if walked + step >= distance and step > _EPS:
                return _lerp(a, b, (distance - walked) / step)
            walked += step
        return pts[-1]

    def reversed(self) -> FeedbackSpline:
        return FeedbackSpline(
            self.name,
            self.segment_length,
            self.control_points[::-1],
            self.approximation_points[::-1],
        )

    @staticmethod
    def from_control_points(
        name: str, points: Sequence[Vec3], segment_length: float = 0.25, *, closed: bool = False
    ) -> FeedbackSpline:
        """Resample a uniform Catmull-Rom curve through ``points`` at ~``segment_length`` arc-length spacing.

        Open: first/last approximation point are the first/last control point. ``closed`` (the game's loops) wraps
        around and ends back on the first point."""
        control = tuple(points)
        if len(control) < 2 or segment_length <= 0.0:
            return FeedbackSpline(name, segment_length, control, control)
        approx = _resample(_dense_curve(control, closed), segment_length)
        return FeedbackSpline(name, segment_length, control, approx)
