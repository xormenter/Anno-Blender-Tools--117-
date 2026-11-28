from __future__ import annotations

from anno117_tools.core.domain.element import Element
from anno117_tools.core.validation.issue import Issue, Severity
from anno117_tools.core.validation.rules.info_shapes import RULES

from .helpers import el, fv, poly, target

BB = el("IFO_BoundingBox", "bb", (fv("Extents", (1.0, 1.0, 1.0, 1.0, 1.0, 1.0)),))


def _run(*children: Element, bbox: bool = True) -> list[Issue]:
    root = el("IFO_FILE", "root", BoundingBox=(BB,) if bbox else (), BuildBlocker=tuple(children))
    return list(RULES[0].check(target(ifo_root=root)))


def _codes(issues: list[Issue]) -> list[str]:
    return [i.code for i in issues]


def test_no_info() -> None:
    assert list(RULES[0].check(target())) == []


def test_no_bounding_box() -> None:
    assert _codes(_run(bbox=False)) == ["ifo.no_bounding_box"]


def test_polygon_points() -> None:
    assert _run(poly([]))[0].severity == Severity.ERROR
    two = _run(poly([(0, 0), (1, 0)]))
    assert _codes(two) == ["ifo.polygon_points"] and two[0].severity == Severity.WARNING


def test_valid_square() -> None:
    assert _run(poly([(0, 0), (2, 0), (2, 2), (0, 2)])) == []


def test_self_intersect() -> None:
    assert _codes(_run(poly([(0, 0), (2, 2), (2, 0), (0, 2)]))) == ["ifo.polygon_self_intersect"]


def test_off_grid() -> None:
    issues = _run(poly([(0, 0), (2.25, 0), (2, 2), (0, 2)]))
    assert _codes(issues) == ["ifo.off_grid"] and issues[0].severity == Severity.INFO


def test_negative_extent() -> None:
    bad = el("IFO_HitBox", "h", (fv("Extents", (1.0, -1.0, 1.0)),))
    root = el("IFO_FILE", "root", BoundingBox=(BB,), HitBox=(bad,))
    issues = list(RULES[0].check(target(ifo_root=root)))
    assert _codes(issues) == ["ifo.box_negative_extent"] and issues[0].fix_id == "ifo.abs_extents"


def test_heightmap_size() -> None:
    cells = tuple(el("IFO_HeightmapCell", f"c{i}") for i in range(3))
    hm = el("IFO_MeshHeightmap_Heightmap", "hm", (fv("Width", 2), fv("Height", 2)), Map=cells)
    root = el("IFO_FILE", "root", BoundingBox=(BB,), MeshHeightmap=(el("IFO_MeshHeightmap", "m", Heightmap=(hm,)),))
    assert _codes(list(RULES[0].check(target(ifo_root=root)))) == ["ifo.heightmap_size"]
