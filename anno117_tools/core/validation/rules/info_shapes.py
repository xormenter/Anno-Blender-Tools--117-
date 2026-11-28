"""Shape checks of the ifo: polygons, boxes, heightmap, bounding box (08 section 4, H1)."""

from __future__ import annotations

from collections.abc import Iterable

from ...domain.element import Element
from ..issue import Issue, Severity
from ..validation_target import ValidationTarget
from ._walk import walk

POLYGON_SPECS: frozenset[str] = frozenset(
    {
        "IFO_BuildBlocker",
        "IFO_FeedbackBlocker",
        "IFO_PriorityFeedbackBlocker",
        "IFO_QuayArea",
        "IFO_UnevenBlocker",
        "IFO_WaterBlocker",
    }
)
BOX_SPECS: frozenset[str] = frozenset({"IFO_BoundingBox", "IFO_MeshBoundingBox", "IFO_HitBox", "IFO_IntersectBox"})
GRID: float = 0.5
GRID_TOLERANCE: float = 1e-4

Point = tuple[float, float]


class InfoShapesRule:
    """``ifo.*`` codes."""

    code_prefix = "ifo"

    def check(self, target: ValidationTarget) -> Iterable[Issue]:
        """Yield shape issues of the asset's ifo document (nothing when there is none)."""
        document = target.asset.info
        if document is None:
            return
        path = str(target.asset.data_path)
        root = document.root
        if not root.items("BoundingBox"):
            yield Issue(
                Severity.WARNING, "ifo.no_bounding_box", "The ifo has no BoundingBox.", element_uid=root.uid, path=path
            )
        for element in walk(root):
            if element.spec in POLYGON_SPECS:
                yield from self._polygon(element, path)
            elif element.spec in BOX_SPECS:
                yield from self._box(element, target, path)
            elif element.spec == "IFO_MeshHeightmap_Heightmap":
                yield from self._heightmap(element, path)

    def _polygon(self, element: Element, path: str) -> Iterable[Issue]:
        points: list[Point] = []
        for item in element.items("Position"):
            xf = item.value("xf", 0.0)
            zf = item.value("zf", 0.0)
            points.append(
                (float(xf) if isinstance(xf, (int, float)) else 0.0, float(zf) if isinstance(zf, (int, float)) else 0.0)
            )
        name = element.spec.removeprefix("IFO_")
        if not points:
            yield Issue(
                Severity.ERROR, "ifo.polygon_points", f"{name} has no points.", element_uid=element.uid, path=path
            )
            return
        if len(points) < 3:
            yield Issue(
                Severity.WARNING,
                "ifo.polygon_points",
                f"{name} has only {len(points)} point(s); vanilla has such cases but a polygon needs 3.",
                element_uid=element.uid,
                path=path,
            )
        elif _self_intersects(points):
            yield Issue(
                Severity.WARNING,
                "ifo.polygon_self_intersect",
                f"{name} intersects itself.",
                element_uid=element.uid,
                path=path,
            )
        if any(_off_grid(c) for point in points for c in point):
            yield Issue(
                Severity.INFO,
                "ifo.off_grid",
                f"{name} has vertices off the 0.5 grid (0.25 occurs in vanilla data).",
                element_uid=element.uid,
                path=path,
                fix_id="ifo.snap_to_grid",
            )

    def _box(self, element: Element, target: ValidationTarget, path: str) -> Iterable[Issue]:
        extents = element.value("Extents")
        if not isinstance(extents, tuple):
            return
        names: tuple[str, ...] = ()
        spec = target.registry.spec(element.spec) if target.registry.has_spec(element.spec) else None
        field_spec = spec.field("Extents") if spec is not None else None
        if field_spec is not None:
            names = field_spec.components
        wanted = ("xf", "yf", "zf") if "xf" in names else ("x", "y", "z")
        values = (
            [extents[i] for i, comp in enumerate(names) if comp in wanted and i < len(extents)]
            if names
            else list(extents)
        )
        if any(v is not None and v < 0 for v in values):
            yield Issue(
                Severity.ERROR,
                "ifo.box_negative_extent",
                f"{element.spec.removeprefix('IFO_')} has a negative extent.",
                element_uid=element.uid,
                path=path,
                fix_id="ifo.abs_extents",
            )

    def _heightmap(self, element: Element, path: str) -> Iterable[Issue]:
        width = element.value("Width")
        height = element.value("Height")
        if not isinstance(width, int) or not isinstance(height, int):
            return
        cells = len(element.items("Map"))
        if cells != width * height:
            yield Issue(
                Severity.ERROR,
                "ifo.heightmap_size",
                f"Heightmap has {cells} cells but Width x Height is {width} x {height}.",
                element_uid=element.uid,
                path=path,
            )


def _off_grid(value: float) -> bool:
    return abs(value / GRID - round(value / GRID)) * GRID > GRID_TOLERANCE


def _cross(o: Point, a: Point, b: Point) -> float:
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _on_segment(a: Point, b: Point, p: Point) -> bool:
    return min(a[0], b[0]) <= p[0] <= max(a[0], b[0]) and min(a[1], b[1]) <= p[1] <= max(a[1], b[1])


def _segments_intersect(a: Point, b: Point, c: Point, d: Point) -> bool:
    d1, d2, d3, d4 = _cross(c, d, a), _cross(c, d, b), _cross(a, b, c), _cross(a, b, d)
    if ((d1 > 0 > d2) or (d1 < 0 < d2)) and ((d3 > 0 > d4) or (d3 < 0 < d4)):
        return True
    return (
        (d1 == 0 and _on_segment(c, d, a))
        or (d2 == 0 and _on_segment(c, d, b))
        or (d3 == 0 and _on_segment(a, b, c))
        or (d4 == 0 and _on_segment(a, b, d))
    )


def _self_intersects(points: list[Point]) -> bool:
    """True when two non-adjacent edges of the closed polygon touch or cross (O(n^2))."""
    count = len(points)
    for i in range(count):
        a, b = points[i], points[(i + 1) % count]
        for j in range(i + 1, count):
            if j == i + 1 or (i == 0 and j == count - 1):
                continue
            if _segments_intersect(a, b, points[j], points[(j + 1) % count]):
                return True
    return False


RULES: tuple[InfoShapesRule, ...] = (InfoShapesRule(),)
