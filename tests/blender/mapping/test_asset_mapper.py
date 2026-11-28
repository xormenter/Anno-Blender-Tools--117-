"""AssetMapper: build -> extract round trips on hand-built assets."""

from __future__ import annotations

import bpy
import pytest
from asset_fixtures import extract_ctx, make_asset, real_ctx, update  # noqa: F401
from mathutils import Matrix

from anno117_tools.bridge import kinds
from anno117_tools.bridge.mapping.asset_mapper import AssetMapper
from anno117_tools.bridge.mapping.build_context import BuildContext
from anno117_tools.core.errors import WriteError


@pytest.mark.parametrize("extra", [False, True])
def test_round_trip_equal(real_ctx: BuildContext, extra: bool) -> None:  # noqa: F811
    asset = make_asset(extra_config=extra)
    root = AssetMapper().build_asset(asset, real_ctx)
    real_ctx.resolve_refs()
    update()
    assert root.anno.kind == kinds.ASSET
    assert root.name == "asset"
    assert root.empty_display_type == "PLAIN_AXES"
    out = AssetMapper().extract_asset(root, extract_ctx(real_ctx))
    assert out == asset


def test_scene_tree(real_ctx: BuildContext) -> None:  # noqa: F811
    root = AssetMapper().build_asset(make_asset(), real_ctx)
    found = sorted(c.anno.kind for c in root.children)
    assert found == sorted([kinds.PART] * 3 + [kinds.INFO_GROUP, kinds.FEEDBACK_GROUP])
    assert root.anno.asset.export_ifo
    assert root.anno.asset.export_fc
    assert root.anno.asset.coord_version == 1
    assert root.anno.asset.data_path == "data/base/test/asset.cfg"
    assert len(root.anno.asset.cfg_root.sub_elements) == 0


def test_extra_config_kept_as_sub_elements(real_ctx: BuildContext) -> None:  # noqa: F811
    root = AssetMapper().build_asset(make_asset(extra_config=True), real_ctx)
    assert len(root.anno.asset.cfg_root.sub_elements) == 1


def test_moving_root_keeps_transforms(real_ctx: BuildContext) -> None:  # noqa: F811
    asset = make_asset()
    root = AssetMapper().build_asset(asset, real_ctx)
    root.matrix_world = Matrix.Translation((10, 5, 2)) @ Matrix.Rotation(0.7, 4, "Z")
    update()
    assert AssetMapper().extract_asset(root, extract_ctx(real_ctx)) == asset


def test_group_missing_or_disabled(real_ctx: BuildContext) -> None:  # noqa: F811
    root = AssetMapper().build_asset(make_asset(), real_ctx)
    root.anno.asset.export_fc = False
    info = next(c for c in root.children if c.anno.kind == kinds.INFO_GROUP)
    bpy.data.objects.remove(info)
    out = AssetMapper().extract_asset(root, extract_ctx(real_ctx))
    assert out.info is None
    assert out.feedback is None


def test_failing_group_blocks_export(real_ctx: BuildContext) -> None:  # noqa: F811
    root = AssetMapper().build_asset(make_asset(), real_ctx)
    ctx = extract_ctx(real_ctx)

    class Boom:
        def extract(self, obj: object, c: object) -> None:
            raise RuntimeError("x")

    ctx.mappers.get = lambda spec: Boom()  # type: ignore[method-assign,assignment]
    with pytest.raises(WriteError):
        AssetMapper().extract_asset(root, ctx)
