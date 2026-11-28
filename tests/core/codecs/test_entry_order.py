from __future__ import annotations

from pathlib import Path

import pytest

from anno117_tools.core.codecs.entry_order import present_entries, resolve_entry_order
from anno117_tools.core.domain.element import ChildList, Element, FieldValue, RawFragment
from anno117_tools.core.schema.element_spec import ElementSpec
from anno117_tools.core.schema.schema_registry import SchemaRegistry

SCHEMA = Path(__file__).parents[2] / "fixtures" / "schema" / "test_graphics.json"


@pytest.fixture(scope="module")
def registry() -> SchemaRegistry:
    return SchemaRegistry.load_files([SCHEMA])


def _f(*keys: str) -> tuple[FieldValue, ...]:
    return tuple(FieldValue(key, "x") for key in keys)


def _raw(count: int) -> tuple[RawFragment, ...]:
    return tuple(RawFragment(b"<U>1</U>\r\n") for _ in range(count))


def test_from_scratch_uses_schema_order(registry: SchemaRegistry) -> None:
    spec = registry.spec("MODEL")
    element = Element("MODEL", "u", fields=_f("FileName", "ConfigType", "Name"))
    assert resolve_entry_order(element, spec) == ["ConfigType", "Name", "FileName"]


def test_stored_order_is_kept(registry: SchemaRegistry) -> None:
    spec = registry.spec("MODEL")
    element = Element(
        "MODEL", "u", fields=_f("ConfigType", "Name", "FileName"), order=("FileName", "ConfigType", "Name")
    )
    assert resolve_entry_order(element, spec) == ["FileName", "ConfigType", "Name"]


def test_new_field_in_the_middle(registry: SchemaRegistry) -> None:
    spec = registry.spec("MODEL")
    element = Element("MODEL", "u", fields=_f("ConfigType", "FileName", "Name"), order=("ConfigType", "FileName"))
    assert resolve_entry_order(element, spec) == ["ConfigType", "Name", "FileName"]


def test_new_field_without_preceding_entry_goes_first(registry: SchemaRegistry) -> None:
    spec = registry.spec("MODEL")
    element = Element("MODEL", "u", fields=_f("ConfigType", "Name"), order=("Name",))
    assert resolve_entry_order(element, spec) == ["ConfigType", "Name"]


def test_removed_field_is_dropped(registry: SchemaRegistry) -> None:
    spec = registry.spec("MODEL")
    element = Element("MODEL", "u", fields=_f("ConfigType"), order=("ConfigType", "Name", "FileName"))
    assert resolve_entry_order(element, spec) == ["ConfigType"]


def test_raw_at_start_and_end(registry: SchemaRegistry) -> None:
    spec = registry.spec("MODEL")
    element = Element(
        "MODEL", "u", fields=_f("ConfigType", "Name"), raw=_raw(2), order=("~0", "ConfigType", "Name", "~1")
    )
    assert resolve_entry_order(element, spec) == ["~0", "ConfigType", "Name", "~1"]


def test_unreferenced_raw_is_appended(registry: SchemaRegistry) -> None:
    spec = registry.spec("MODEL")
    element = Element("MODEL", "u", fields=_f("ConfigType"), raw=_raw(2), order=("~1", "ConfigType"))
    assert resolve_entry_order(element, spec) == ["~1", "ConfigType", "~0"]


def test_material_keep_order_with_added_param(registry: SchemaRegistry) -> None:
    spec = registry.spec("MATERIAL")
    assert spec.keep_order
    order = ("ConfigType", "cModelDiffTex", "Name", "ShaderID")
    element = Element(
        "MATERIAL", "u", fields=_f("ConfigType", "Name", "ShaderID", "cModelDiffTex", "DIFFUSE_ENABLED"), order=order
    )
    assert resolve_entry_order(element, spec) == ["ConfigType", "cModelDiffTex", "DIFFUSE_ENABLED", "Name", "ShaderID"]


def test_lists_empty_kept_only_when_in_order(registry: SchemaRegistry) -> None:
    spec: ElementSpec = registry.spec("MODEL")
    lists = (ChildList("Materials", ()), ChildList("Transformer", ()))
    element = Element("MODEL", "u", fields=_f("ConfigType"), lists=lists, order=("ConfigType", "Materials"))
    assert present_entries(element) == ["ConfigType", "Materials"]
    assert resolve_entry_order(element, spec) == ["ConfigType", "Materials"]
    new = Element(
        "MODEL",
        "u",
        lists=(ChildList("Transformer", (Element("ORIENTATION_TRANSFORM", "t"),)), *lists[:1]),
        order=("Materials",),
    )
    assert resolve_entry_order(new, spec) == ["Transformer", "Materials"]


def test_duplicate_ids_in_order_are_written_once(registry: SchemaRegistry) -> None:
    spec = registry.spec("MODEL")
    element = Element("MODEL", "u", fields=_f("ConfigType"), order=("ConfigType", "ConfigType"))
    assert resolve_entry_order(element, spec) == ["ConfigType"]
