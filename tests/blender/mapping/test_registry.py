"""MapperRegistry lookup, fallbacks and discovery."""

from __future__ import annotations

import pytest
from mapping_helpers import FakeMapper

from anno117_tools.bridge import kinds
from anno117_tools.bridge.mapping.mapper_registry import MapperRegistry
from anno117_tools.core.errors import SchemaError

MODEL = FakeMapper(kinds.MODEL, ("MODEL", "MODEL2"))
PART = FakeMapper(kinds.PART, ("*PART*",))
GROUP = FakeMapper(kinds.DUMMY_GROUP, ("*GROUP*",))


def test_get_registered_and_fallbacks() -> None:
    reg = MapperRegistry([MODEL, PART, GROUP])
    assert reg.get("MODEL") is MODEL and reg.get("MODEL2") is MODEL
    assert reg.get("COLLISION") is PART
    assert reg.get("IFO_FILE") is GROUP and reg.get("FC_FILE") is GROUP
    assert reg.for_kind(kinds.MODEL) == [MODEL]
    assert reg.for_kind(kinds.PART) == [PART]


def test_explicit_fallbacks() -> None:
    reg = MapperRegistry([MODEL], fallback_part=PART, fallback_group=GROUP)
    assert reg.get("X") is PART and reg.get("IFO_FILE") is GROUP


def test_missing_fallbacks_raise() -> None:
    reg = MapperRegistry([MODEL])
    with pytest.raises(SchemaError):
        reg.get("COLLISION")
    with pytest.raises(SchemaError):
        reg.get("FC_FILE")


def test_duplicate_spec_raises() -> None:
    with pytest.raises(SchemaError):
        MapperRegistry([MODEL, FakeMapper(kinds.CLOTH, ("MODEL2",))])


def test_discover_without_mapper_modules_is_empty_or_valid() -> None:
    reg = MapperRegistry.discover()
    assert isinstance(reg, MapperRegistry)
