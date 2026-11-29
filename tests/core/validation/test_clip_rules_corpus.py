"""anim.joint_mismatch / seq.element_vs_clip on real game files: vanilla animated assets raise no joint warning."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from anno117_tools.core.codecs.asset_reader import read_asset
from anno117_tools.core.domain.data_path import DataPath
from anno117_tools.core.schema.schema_registry import SchemaRegistry
from anno117_tools.core.validation.rules.sequences import ElementVsClipRule, JointMismatchRule
from anno117_tools.core.validation.validation_target import ValidationTarget
from anno117_tools.core.vfs.directory_source import DirectorySource

pytestmark = pytest.mark.corpus

ASSETS = (
    "data/base/graphics/celtic/buildings/production/food/cheese/food_cheese.cfg",
    "data/base/graphics/roman/units/inhabitants/production/worker_muscular_m_01/worker_muscular_m_01.cfg",
    "data/base/graphics/roman/buildings/production/field/grapes/modules/grapes_field_module_01x01_v2.cfg",
)


def test_vanilla_assets_have_no_joint_mismatch() -> None:
    game = os.environ.get("ANNO117_GAME_DIR")
    if not game:
        pytest.skip("ANNO117_GAME_DIR unset")
    registry = SchemaRegistry.load_default()
    source = DirectorySource(Path(game), "game")
    for text in ASSETS if os.environ.get("ANNO117_TESTS", "").lower() == "full" else ASSETS[:2]:
        if not (Path(game) / text).is_file():
            continue
        asset = read_asset(source, DataPath.of(text), registry)
        target = ValidationTarget(asset, registry, None, Path(game))
        assert list(JointMismatchRule().check(target)) == [], text
        for issue in ElementVsClipRule().check(target):  # INFO only: it may legitimately fire, but must be well formed
            assert issue.code == "seq.element_vs_clip" and issue.element_uid
