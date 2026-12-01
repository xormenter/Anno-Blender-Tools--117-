from __future__ import annotations

import shutil
from pathlib import Path

from anno117_tools.core.game_data.condition_catalog import RENDER_CONDITION_LUA, ConditionCatalog
from tools.dev_paths import FIXTURES_DIR

FIXTURES = FIXTURES_DIR / "game_data"


def test_build_reads_lua_and_fills_bits_30_and_31(tmp_path: Path) -> None:
    target = tmp_path / RENDER_CONDITION_LUA
    target.parent.mkdir(parents=True)
    shutil.copyfile(FIXTURES / "render_condition.lua", target)
    catalog = ConditionCatalog.build(tmp_path)
    assert catalog.items() == [
        (0, "ColorTransform"),
        (5, "Common01"),
        (26, "Irrigated"),
        (30, "Common12"),
        (31, "EnableShipWave"),
    ]
    assert catalog.name(26) == "Irrigated"


def test_build_without_lua_uses_fallback(tmp_path: Path) -> None:
    catalog = ConditionCatalog.build(tmp_path)
    assert len(catalog.items()) == 32
    assert catalog.name(31) == "EnableShipWave"


def test_fallback_has_all_32_bits() -> None:
    catalog = ConditionCatalog.fallback()
    assert [bit for bit, _ in catalog.items()] == list(range(32))
    assert catalog.name(0) == "ColorTransform"
    assert catalog.name(16) == "SkyDay"
    assert catalog.name(29) == "Electricity"


def test_unknown_bit_is_labelled_by_number() -> None:
    catalog = ConditionCatalog({0: "ColorTransform"})
    assert catalog.name(7) == "bit 7"


def test_bits_of_positive_mask() -> None:
    catalog = ConditionCatalog.fallback()
    assert catalog.bits(0b1010_0000) == [(5, "Common01"), (7, "Common03")]


def test_bits_of_negative_value_use_unsigned_view() -> None:
    catalog = ConditionCatalog.fallback()
    bits = catalog.bits(-2147483648)
    assert bits == [(31, "EnableShipWave")]
    assert len(catalog.bits(-1)) == 32


def test_bits_of_zero_is_empty() -> None:
    assert ConditionCatalog.fallback().bits(0) == []
