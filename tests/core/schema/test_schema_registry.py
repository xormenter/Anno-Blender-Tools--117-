from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from anno117_tools.core.domain.asset_document import FileType
from anno117_tools.core.errors import SchemaError
from anno117_tools.core.schema.element_spec import RAW_SPEC_NAME, ElementSpec
from anno117_tools.core.schema.field_spec import FieldKind, FieldSpec, VectorStyle
from anno117_tools.core.schema.list_spec import ListSpec
from anno117_tools.core.schema.schema_registry import SchemaRegistry
from tools.dev_paths import FIXTURES_DIR

FIXTURE = FIXTURES_DIR / "schema" / "test_graphics.json"


def _write(path: Path, doc: Any) -> Path:
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path


def _el(
    name: str,
    fields: tuple[FieldSpec, ...] = (),
    lists: tuple[ListSpec, ...] = (),
    *,
    tag: str = "",
    config_type: str | None = None,
    order: tuple[str, ...] | None = None,
) -> ElementSpec:
    keys = tuple(f.key for f in fields) + tuple(item.key for item in lists)
    return ElementSpec(
        name=name,
        tag=tag,
        config_type=config_type,
        fields=fields,
        lists=lists,
        order=keys if order is None else order,
    )


def _registry(
    *specs: ElementSpec, roots: dict[FileType, str] | None = None, enums: dict[str, Any] | None = None
) -> SchemaRegistry:
    root_map = {FileType.CFG: specs[0].name} if roots is None else roots
    return SchemaRegistry({s.name: s for s in specs}, root_map, enums or {})


def test_fixture_registry_is_consistent() -> None:
    registry = SchemaRegistry.load_files([FIXTURE])
    assert registry.validate() == []
    assert registry.has_spec("MODEL")
    assert registry.has_spec(RAW_SPEC_NAME)
    assert not registry.has_spec("NOPE")
    aabb = registry.spec("MODEL").field("AABBMin")
    assert aabb is not None and aabb.vector_style is VectorStyle.NESTED


def test_spec_unknown_raises() -> None:
    registry = SchemaRegistry.load_files([FIXTURE])
    with pytest.raises(SchemaError, match="unknown element spec"):
        registry.spec("NOPE")


def test_raw_spec_is_built_in() -> None:
    raw = SchemaRegistry({}, {}, {}).spec(RAW_SPEC_NAME)
    assert raw.tag == "" and raw.fields == () and raw.lists == () and raw.order == ()


def test_spec_for_config_type() -> None:
    registry = SchemaRegistry.load_files([FIXTURE])
    assert registry.spec_for_config_type("MODEL") is registry.spec("MODEL")
    assert registry.spec_for_config_type("MODEL", ["FILE", "MODEL"]) is registry.spec("MODEL")
    assert registry.spec_for_config_type("MODEL", ["FILE"]) is None
    assert registry.spec_for_config_type("NOPE") is None


def test_root_spec_and_enum() -> None:
    registry = SchemaRegistry.load_files([FIXTURE])
    assert registry.root_spec(FileType.CFG).name == "CFG_FILE"
    with pytest.raises(SchemaError, match="no root"):
        registry.root_spec(FileType.IFO)
    with pytest.raises(SchemaError, match="unknown enum"):
        registry.enum("Missing")


def test_enum_lookup(tmp_path: Path) -> None:
    enums = _write(tmp_path / "enums.json", {"schema_version": 1, "enums": {"Shape": [[0, "Round", ""]]}})
    registry = SchemaRegistry.load_files([FIXTURE], enums_path=enums)
    assert registry.enum("Shape") == ((0, "Round", ""),)


def test_specs_lists_all_including_raw() -> None:
    registry = SchemaRegistry.load_files([FIXTURE])
    names = {spec.name for spec in registry.specs()}
    assert {"CFG_FILE", "MODEL", RAW_SPEC_NAME} <= names


def test_overlay_next_to_base_is_applied(tmp_path: Path) -> None:
    base = json.loads(FIXTURE.read_text(encoding="utf-8"))
    base_path = _write(tmp_path / "graphics.json", base)
    _write(
        tmp_path / "graphics_overlay.json",
        {"schema_version": 1, "elements": {"MODEL": {"entries": [{"field": "Extra", "kind": "INT", "after": "Name"}]}}},
    )
    registry = SchemaRegistry.load_files([base_path])
    assert registry.spec("MODEL").order[2] == "Extra"
    assert registry.validate() == []


def test_load_default_is_consistent_without_data_files() -> None:
    registry = SchemaRegistry.load_default()
    assert registry.validate() == []
    assert registry.has_spec(RAW_SPEC_NAME)


def test_duplicate_element_across_files_is_error(tmp_path: Path) -> None:
    doc = json.loads(FIXTURE.read_text(encoding="utf-8"))
    first = _write(tmp_path / "a.json", doc)
    other = dict(doc, file_type="IFO", root="CFG_FILE")
    second = _write(tmp_path / "b.json", other)
    with pytest.raises(SchemaError, match="defined twice"):
        SchemaRegistry.load_files([first, second])


def test_two_schema_files_for_one_file_type_is_error(tmp_path: Path) -> None:
    doc = json.loads(FIXTURE.read_text(encoding="utf-8"))
    first = _write(tmp_path / "a.json", doc)
    second = _write(tmp_path / "b.json", dict(doc, elements={}))
    with pytest.raises(SchemaError, match="two schema files"):
        SchemaRegistry.load_files([first, second])


def test_file_redefining_raw_is_error(tmp_path: Path) -> None:
    doc = {"schema_version": 1, "file_type": "CFG", "root": "CFG_FILE", "elements": {RAW_SPEC_NAME: {"tag": "x"}}}
    with pytest.raises(SchemaError, match="built in"):
        SchemaRegistry.load_files([_write(tmp_path / "a.json", doc)])


def _ok_specs() -> ElementSpec:
    return _el("A", (FieldSpec("F", FieldKind.INT),))


@pytest.mark.parametrize(
    ("registry", "expected"),
    [
        (
            _registry(
                _el("A", lists=(ListSpec("L", True, "Config", ("MISSING",)),)),
            ),
            "unknown item spec",
        ),
        (
            _registry(_el("A", (FieldSpec("F", FieldKind.INT), FieldSpec("F", FieldKind.INT)))),
            "duplicate field key",
        ),
        (
            _registry(
                _el("A", lists=(ListSpec("L", True, "C", (RAW_SPEC_NAME,)), ListSpec("L", True, "C", (RAW_SPEC_NAME,))))
            ),
            "duplicate list key",
        ),
        (
            _registry(
                _el(
                    "A",
                    (FieldSpec("X", FieldKind.INT),),
                    (ListSpec("X", True, "C", (RAW_SPEC_NAME,)),),
                )
            ),
            "both a field and a list",
        ),
        (
            _registry(_el("A", (FieldSpec("F", FieldKind.INT),), order=())),
            "order misses",
        ),
        (
            _registry(_el("A", (FieldSpec("F", FieldKind.INT),), order=("F", "Z"))),
            "order names unknown entry",
        ),
        (
            _registry(_el("A", (FieldSpec("F", FieldKind.INT),), order=("F", "F"))),
            "order repeats",
        ),
        (
            _registry(_el("A", (FieldSpec("V", FieldKind.VECTOR, vector_style=VectorStyle.FLAT),))),
            "VECTOR without components",
        ),
        (
            _registry(_el("A", (FieldSpec("V", FieldKind.VECTOR, components=("x",)),))),
            "VECTOR without a style",
        ),
        (
            _registry(_el("A", (FieldSpec("R", FieldKind.REF),))),
            "REF without ref_list",
        ),
        (
            _registry(_el("A", (FieldSpec("N", FieldKind.NAME_REF),))),
            "NAME_REF without ref_list",
        ),
        (
            _registry(_el("A", (FieldSpec("E", FieldKind.INT, enum="NOPE"),))),
            "unknown enum",
        ),
        (
            _registry(_el("A", tag="Config", config_type=None)),
            "no config_type",
        ),
        (
            _registry(
                _el("A", tag="Config", config_type="T"),
                _el("B", tag="Config", config_type="T"),
            ),
            "share config_type",
        ),
        (
            _registry(_ok_specs(), roots={FileType.CFG: "GONE"}),
            "names no element spec",
        ),
    ],
    ids=[
        "unknown_item_spec",
        "duplicate_field_key",
        "duplicate_list_key",
        "field_and_list_same_key",
        "order_misses_key",
        "order_unknown_key",
        "order_repeats_key",
        "vector_without_components",
        "vector_without_style",
        "ref_without_ref_list",
        "name_ref_without_ref_list",
        "unknown_enum",
        "config_without_config_type",
        "duplicate_config_type",
        "root_without_spec",
    ],
)
def test_validate_reports_each_problem(registry: SchemaRegistry, expected: str) -> None:
    problems = registry.validate()
    assert problems, "expected at least one problem"
    assert any(expected in problem for problem in problems), problems


def test_validate_accepts_known_enum_and_raw_item() -> None:
    registry = _registry(
        _el(
            "A",
            (FieldSpec("E", FieldKind.INT, enum="Shape"),),
            (ListSpec("L", True, "Config", (RAW_SPEC_NAME,)),),
            tag="Config",
            config_type="A",
        ),
        enums={"Shape": ((0, "Round", ""),)},
    )
    assert registry.validate() == []


def test_default_registry_is_consistent() -> None:
    registry = SchemaRegistry.load_default()
    assert registry.validate() == []
    roots = {ft: registry.root_spec(ft).name for ft in (FileType.CFG, FileType.IFO, FileType.FC)}
    assert roots == {FileType.CFG: "CFG_FILE", FileType.IFO: "IFO_FILE", FileType.FC: "FC_FILE"}
