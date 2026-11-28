from __future__ import annotations

from pathlib import Path

from anno117_tools.core.domain.asset_document import AssetDocument, FileType, ModelAsset
from anno117_tools.core.domain.data_path import DataPath
from anno117_tools.core.domain.element import ChildList, Element, ElementRef, FieldValue
from anno117_tools.core.schema.schema_registry import SchemaRegistry
from anno117_tools.core.validation.validation_target import ValidationTarget

_REG = SchemaRegistry.load_default()


def el(spec: str, uid: str = "u", fields: tuple[FieldValue, ...] = (), **lists: tuple[Element, ...]) -> Element:
    return Element(spec=spec, uid=uid, fields=fields, lists=tuple(ChildList(k, v) for k, v in lists.items()))


def fv(key: str, value: object) -> FieldValue:
    return FieldValue(key, value)  # type: ignore[arg-type]


def ref(**kw: int | str | None) -> ElementRef:
    return ElementRef(**kw)  # type: ignore[arg-type]


def target(
    main: Element | None = None,
    ifo_root: Element | None = None,
    mod_root: Path | None = Path("mod"),
    game_dir: Path | None = None,
) -> ValidationTarget:
    cfg = el("CFG_FILE", Config=(main,) if main is not None else ())
    info = AssetDocument(FileType.IFO, ifo_root) if ifo_root is not None else None
    asset = ModelAsset(DataPath.of("a/b.cfg"), AssetDocument(FileType.CFG, cfg), info)
    return ValidationTarget(asset, _REG, mod_root, game_dir)


def poly(points: list[tuple[float, float]], spec: str = "IFO_BuildBlocker") -> Element:
    pts = tuple(el(spec + "_Position", f"p{i}", (fv("xf", x), fv("zf", z))) for i, (x, z) in enumerate(points))
    return el(spec, "poly", Position=pts)
