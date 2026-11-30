from __future__ import annotations

import itertools
import math
import os
import re
from pathlib import Path

import pytest

from anno117_tools.core.feedback.spline import FeedbackSpline, Vec3

LINE: tuple[Vec3, ...] = ((0.0, 0.0, 0.0), (4.0, 0.0, 0.0), (8.0, 0.0, 0.0))


def test_straight_line_length_and_endpoints() -> None:
    s = FeedbackSpline.from_control_points("l", LINE, 0.25)
    assert s.approximation_points[0] == LINE[0]
    assert s.approximation_points[-1] == LINE[-1]
    assert s.length() == pytest.approx(8.0, abs=1e-6)
    assert all(abs(p[1]) < 1e-9 and abs(p[2]) < 1e-9 for p in s.approximation_points)


def test_resample_spacing_is_even() -> None:
    s = FeedbackSpline.from_control_points("l", LINE, 0.25)
    pts = s.approximation_points
    steps = [math.dist(a, b) for a, b in itertools.pairwise(pts)]
    assert max(steps) - min(steps) < 1e-6
    assert steps[0] == pytest.approx(0.25, abs=0.01)


def test_reversed() -> None:
    s = FeedbackSpline.from_control_points("c", ((0.0, 0.0, 0.0), (1.0, 0.0, 1.0), (3.0, 0.0, 0.0)))
    r = s.reversed()
    assert r.approximation_points == s.approximation_points[::-1]
    assert r.control_points == s.control_points[::-1]
    assert r.length() == pytest.approx(s.length())


def test_point_at_clamps_and_interpolates() -> None:
    s = FeedbackSpline.from_control_points("l", LINE)
    assert s.point_at(-5.0) == LINE[0]
    assert s.point_at(100.0) == LINE[-1]
    assert s.point_at(2.0)[0] == pytest.approx(2.0, abs=1e-6)


def test_closed_ends_on_start() -> None:
    sq: tuple[Vec3, ...] = ((0.0, 0.0, 0.0), (2.0, 0.0, 0.0), (2.0, 0.0, 2.0), (0.0, 0.0, 2.0))
    s = FeedbackSpline.from_control_points("sq", sq, closed=True)
    assert s.approximation_points[0] == s.approximation_points[-1] == sq[0]


def test_degenerate_inputs() -> None:
    assert FeedbackSpline.from_control_points("e", ()).length() == 0.0
    assert FeedbackSpline.from_control_points("e", ()).point_at(1.0) == (0.0, 0.0, 0.0)


_NUM = r"<x>(.*?)</x>\s*<y>(.*?)</y>\s*<z>(.*?)</z>"
_SPLINE = re.compile(
    r"<Name>(.*?)</Name>\s*<SegmentLength>(.*?)</SegmentLength>\s*<ControlPoints>(.*?)</ControlPoints>\s*"
    r"<ApproximationPoints>(.*?)</ApproximationPoints>",
    re.S,
)


def _points(text: str) -> list[Vec3]:
    return [(float(x), float(y), float(z)) for x, y, z in re.findall(_NUM, text)]


def _dist_to_polyline(p: Vec3, poly: tuple[Vec3, ...]) -> float:
    best = math.inf
    for a, b in itertools.pairwise(poly):
        ab = [b[i] - a[i] for i in range(3)]
        denom = sum(v * v for v in ab)
        t = 0.0 if denom == 0 else max(0.0, min(1.0, sum((p[i] - a[i]) * ab[i] for i in range(3)) / denom))
        foot = (a[0] + t * ab[0], a[1] + t * ab[1], a[2] + t * ab[2])
        best = min(best, math.dist(p, foot))
    return best


@pytest.mark.corpus
def test_game_splines_match_closed_catmull_rom() -> None:
    root = Path(os.environ["ANNO117_GAME_DIR"]) / "data" / "base" / "graphics"
    files = [
        root / "celtic/buildings/public/bardic_hall/bardic_hall_01.fc",
        root / "library/wildlife/sealife/fish/fish_group.fc",
    ]
    checked = 0
    for path in files:
        text = path.read_bytes().decode("latin-1")
        for m in _SPLINE.finditer(text):
            ctrl, approx = _points(m[3]), _points(m[4])
            if len(ctrl) < 3 or not approx:
                continue
            mine = FeedbackSpline.from_control_points(m[1], ctrl, float(m[2]), closed=True)
            dev = max(_dist_to_polyline(p, mine.approximation_points) for p in approx)
            assert dev < 0.2, (path.name, m[1], dev)
            checked += 1
    assert checked >= 2
