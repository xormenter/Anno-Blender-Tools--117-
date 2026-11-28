"""PartMapper and GenericGroupMapper."""

from __future__ import annotations

from asset_fixtures import extract_ctx, make_asset, real_ctx, update  # noqa: F401

from anno117_tools.bridge import kinds
from anno117_tools.bridge.mapping.asset_mapper import AssetMapper
from anno117_tools.bridge.mapping.build_context import BuildContext
from anno117_tools.bridge.mapping.group_mapper import GenericGroupMapper
from anno117_tools.bridge.mapping.mapper_registry import MapperRegistry
from anno117_tools.bridge.mapping.part_mapper import PartMapper


def test_discovery_finds_fallbacks() -> None:
    reg = MapperRegistry.discover()
    assert isinstance(reg.fallback_part, PartMapper)
    assert isinstance(reg.fallback_group, GenericGroupMapper)
    assert reg.get("COLLISION") is reg.fallback_part
    assert reg.get("FC_FILE") is not reg.fallback_group  # FC_FILE (T25) and IFO_FILE (T24) have own mappers
    assert reg.get("IFO_FILE") is not reg.fallback_group


def test_part_object(real_ctx: BuildContext) -> None:  # noqa: F811
    root = AssetMapper().build_asset(make_asset(), real_ctx)
    col = next(o for o in root.children if o.name == "col")
    assert col.anno.kind == kinds.PART
    assert col.anno.list_key == "Collisions"
    assert col.empty_display_type == "CUBE"
    assert col.empty_display_size == 0.25


def test_unknown_config_type_round_trip(real_ctx: BuildContext) -> None:  # noqa: F811
    asset = make_asset(extra_config=True)
    root = AssetMapper().build_asset(asset, real_ctx)
    update()
    assert AssetMapper().extract_asset(root, extract_ctx(real_ctx)) == asset


def test_groups_lossless(real_ctx: BuildContext) -> None:  # noqa: F811
    asset = make_asset()
    root = AssetMapper().build_asset(asset, real_ctx)
    groups = {c.anno.kind for c in root.children if c.name.startswith(("Info", "Feedback"))}
    assert groups == {kinds.INFO_GROUP, kinds.FEEDBACK_GROUP}
    out = AssetMapper().extract_asset(root, extract_ctx(real_ctx))
    assert out.info == asset.info
    assert out.feedback == asset.feedback
