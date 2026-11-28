"""bounds_step: MAIN bounds are kept while valid and recomputed when a model moves or changes."""

from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace
from typing import Any

from anno117_tools.bridge.services.export_steps.bounds_step import compute_bounds, compute_main_bounds
from anno117_tools.core.domain.asset_document import AssetDocument, FileType, FloatStyle, ModelAsset
from anno117_tools.core.domain.data_path import DataPath
from anno117_tools.core.domain.element import ChildList, Element, FieldValue


def _orientation(pos: tuple[float, float, float], scale: float = 1.0) -> Element:
    return Element(
        spec="ORIENTATION_TRANSFORM",
        uid="o",
        fields=(
            FieldValue("ConfigType", "ORIENTATION_TRANSFORM"),
            FieldValue("Conditions", 0),
            FieldValue("Position", pos),
            FieldValue("Rotation", (0.0, 0.0, 0.0, 1.0)),
            FieldValue("Scale", scale),
        ),
    )


def _model(pos: tuple[float, float, float], scale: float = 1.0) -> Element:
    return Element(
        spec="MODEL",
        uid="m",
        fields=(FieldValue("AABBMin", (-1.0, 0.0, -1.0)), FieldValue("AABBMax", (1.0, 2.0, 1.0))),
        lists=(ChildList("Transformer", (_orientation(pos, scale),)),),
    )


def _asset(main: Element) -> ModelAsset:
    cfg = Element(spec="CFG_FILE", uid="c", lists=(ChildList("Config", (main,)),))
    return ModelAsset(DataPath.of("data/a.cfg"), AssetDocument(FileType.CFG, cfg, FloatStyle.SHORTEST), None, None)


def _main(model: Element, **fields: Any) -> Element:
    base = {
        "MeshCenter": (0.0, 1.0, 0.0),
        "MeshExtent": (1.0, 1.0, 1.0),
        "MeshRadius": 3**0.5,
        "Center": (0.0, 1.0, 0.0),
        "Extent": (1.0, 1.0, 1.0),
        "Radius": 3**0.5,
    }
    base.update(fields)
    vals = tuple(FieldValue(k, v, text=("0.1234567",) if k == "Radius" else None) for k, v in base.items())
    return Element(spec="MAIN", uid="main", fields=vals, lists=(ChildList("Models", (model,)),))


def _ctx(exports: int = 0) -> Any:
    return SimpleNamespace(mesh_exports=[object()] * exports)


def _main_of(asset: ModelAsset) -> Element:
    return asset.graphics.root.items("Config")[0]


def test_unchanged_asset_keeps_stored_values_identically() -> None:
    main = _main(_model((0.0, 0.0, 0.0)), Radius=1.7320508)
    asset = _asset(main)
    assert compute_bounds(asset, _ctx()) is asset


def test_moving_model_updates_bounds_and_drops_text() -> None:
    asset = _asset(_main(_model((10.0, 0.0, 0.0))))
    out = _main_of(compute_bounds(asset, _ctx()))
    assert out.value("MeshCenter") == (10.0, 1.0, 0.0)
    assert out.value("Center") == (10.0, 1.0, 0.0)
    radius = out.field("Radius")
    assert radius is not None and radius.text is None and abs(float(radius.value) - 3**0.5) < 1e-5


def test_scale_is_included() -> None:
    bounds = compute_main_bounds(_main(_model((0.0, 0.0, 0.0), scale=2.0)))
    assert bounds is not None and bounds.mesh_extent == (2.0, 2.0, 2.0)


def test_larger_stored_center_extent_is_kept_when_meshes_unchanged() -> None:
    main = _main(_model((0.0, 0.0, 0.0)), Center=(0.0, 1.0, 0.0), Extent=(3.0, 3.0, 3.0), Radius=5.0)
    asset = _asset(main)
    assert compute_bounds(asset, _ctx()) is asset


def test_mesh_export_forces_nothing_but_recomputes_changed_values() -> None:
    main = _main(_model((0.0, 0.0, 0.0)), MeshExtent=(5.0, 5.0, 5.0), MeshRadius=1.0)
    out = _main_of(compute_bounds(_asset(main), _ctx(1)))
    assert out.value("MeshExtent") == (1.0, 1.0, 1.0)


def test_no_models_or_aabb_is_unchanged() -> None:
    main = replace(_main(_model((0.0, 0.0, 0.0))), lists=())
    asset = _asset(main)
    assert compute_bounds(asset, _ctx()) is asset
