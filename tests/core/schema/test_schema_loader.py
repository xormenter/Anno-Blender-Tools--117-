from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from anno117_tools.core.errors import SchemaError
from anno117_tools.core.schema.element_spec import ElementSpec
from anno117_tools.core.schema.field_spec import FieldKind, VectorStyle
from anno117_tools.core.schema.schema_loader import (
    load_enums,
    merge_overlay,
    parse_document,
    parse_element,
    read_json,
)
from tools.dev_paths import FIXTURES_DIR

FIXTURE = FIXTURES_DIR / "schema" / "test_graphics.json"


def _write(path: Path, doc: Any) -> Path:
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path


def _doc(elements: dict[str, Any]) -> dict[str, Any]:
    return {"schema_version": 1, "file_type": "CFG", "root": "CFG_FILE", "elements": elements}


def _model_base() -> dict[str, Any]:
    return _doc(
        {
            "MODEL": {
                "tag": "Config",
                "config_type": "MODEL",
                "entries": [
                    {"field": "ConfigType", "kind": "STRING"},
                    {"field": "ModelID", "kind": "INT"},
                    {"field": "Name", "kind": "STRING"},
                    {"list": "Transformer", "container": True, "item_tag": "Config", "item_specs": ["X"]},
                ],
            }
        }
    )


def _keys(doc: dict[str, Any], element: str) -> list[str]:
    return [next(iter(e.values())) for e in doc["elements"][element]["entries"]]


def _merged_model(overlay_model: dict[str, Any]) -> ElementSpec:
    merged = merge_overlay(_model_base(), _doc({"MODEL": overlay_model}), Path("ov.json"))
    _, _, specs = parse_document(merged, Path("base.json"))
    return specs["MODEL"]


def test_read_json_reads_fixture() -> None:
    assert read_json(FIXTURE)["root"] == "CFG_FILE"


def test_read_json_rejects_wrong_version(tmp_path: Path) -> None:
    path = _write(tmp_path / "a.json", {"schema_version": 2, "elements": {}})
    with pytest.raises(SchemaError, match="schema_version"):
        read_json(path)


def test_read_json_rejects_invalid_json(tmp_path: Path) -> None:
    path = tmp_path / "a.json"
    path.write_text("{", encoding="utf-8")
    with pytest.raises(SchemaError, match="invalid JSON"):
        read_json(path)


def test_read_json_rejects_non_object(tmp_path: Path) -> None:
    path = _write(tmp_path / "a.json", [1, 2])
    with pytest.raises(SchemaError, match="JSON object"):
        read_json(path)


def test_read_json_rejects_missing_file(tmp_path: Path) -> None:
    with pytest.raises(SchemaError, match="cannot read"):
        read_json(tmp_path / "missing.json")


def test_parse_document_fixture() -> None:
    file_type, root, specs = parse_document(read_json(FIXTURE), FIXTURE)
    assert file_type.value == "CFG"
    assert root == "CFG_FILE"
    model = specs["MODEL"]
    assert model.order == ("ConfigType", "Name", "FileName", "AABBMin", "Transformer", "Materials")
    aabb = model.field("AABBMin")
    assert aabb is not None
    assert aabb.kind is FieldKind.VECTOR
    assert aabb.vector_style is VectorStyle.NESTED
    assert aabb.components == ("x", "y", "z")
    file_name = model.field("FileName")
    assert file_name is not None and file_name.path_role == "rdm"
    transformer = model.list("Transformer")
    assert transformer is not None and transformer.container
    assert transformer.item_specs == ("ORIENTATION_TRANSFORM", "BONELINK_TRANSFORM")
    assert specs["MATERIAL"].keep_order
    rotation = specs["ORIENTATION_TRANSFORM"].field("Rotation")
    assert rotation is not None and rotation.components == ("x", "y", "z", "w")
    heading = specs["MATERIAL"].field("Common [ModelCommon]")
    assert heading is not None and heading.kind is FieldKind.HEADING
    assert specs["TRACK"].config_type is None
    assert specs["TRACK"].list("TrackElement") is not None


def test_parse_element_reads_all_field_attributes() -> None:
    obj = {
        "tag": "Config",
        "config_type": "X",
        "help": "h",
        "keep_order": True,
        "entries": [
            {
                "field": "F",
                "kind": "INT",
                "optional": False,
                "default": 3,
                "enum": "E",
                "bool_words": True,
                "help": "field help",
                "min": 0,
                "max": 9,
                "ref_id_field": "Id",
                "path_role": "other",
            },
            {"list": "L", "container": True, "item_tag": "Config", "item_specs": ["A"], "ordered": False},
        ],
    }
    spec = parse_element("X", obj, Path("x.json"))
    field = spec.field("F")
    assert field is not None
    assert (field.optional, field.default, field.enum, field.bool_words) == (False, 3, "E", True)
    assert (field.help, field.min, field.max, field.ref_id_field, field.path_role) == (
        "field help",
        0.0,
        9.0,
        "Id",
        "other",
    )
    assert spec.keep_order and spec.help == "h"
    lst = spec.list("L")
    assert lst is not None and lst.ordered is False and lst.container is True
    assert spec.order == ("F", "L")


@pytest.mark.parametrize(
    "obj",
    [
        {"entries": [{"field": "F", "kind": "NOPE"}]},
        {"entries": [{"field": "F", "kind": "INT", "colour": "red"}]},
        {"entries": [{"field": "F", "list": "L", "kind": "INT"}]},
        {"entries": [{"kind": "INT"}]},
        {"entries": [{"field": "V", "kind": "VECTOR", "style": "DIAGONAL"}]},
        {"entries": [{"list": "L", "item_tag": "Config"}]},
        {"entries": [{"list": "L", "container": "yes", "item_tag": "Config", "item_specs": []}]},
        {"entries": [{"field": "F", "kind": "FLOAT", "min": "low"}]},
        {"entries": "nope"},
        {"tag": 5},
        {"unknown": 1},
        "not an object",
    ],
)
def test_parse_element_rejects_bad_input(obj: Any) -> None:
    with pytest.raises(SchemaError, match="element BAD"):
        parse_element("BAD", obj, Path("bad.json"))


def test_parse_document_rejects_bad_file_type_and_root() -> None:
    with pytest.raises(SchemaError, match="file_type"):
        parse_document({"file_type": "XYZ", "root": "R", "elements": {}}, Path("b.json"))
    with pytest.raises(SchemaError, match="root"):
        parse_document({"file_type": "CFG", "elements": {}}, Path("b.json"))


def test_overlay_replaces_element_attribute() -> None:
    spec = _merged_model({"tag": "Config", "help": "new help", "entries": []})
    assert spec.help == "new help"
    assert spec.config_type == "MODEL"


def test_overlay_replaces_entry_attributes_individually() -> None:
    spec = _merged_model({"entries": [{"field": "ModelID", "kind": "REF", "ref_list": "Models"}]})
    model_id = spec.field("ModelID")
    assert model_id is not None
    assert model_id.kind is FieldKind.REF
    assert model_id.ref_list == "Models"
    name = spec.field("Name")
    assert name is not None and name.kind is FieldKind.STRING
    assert spec.order == ("ConfigType", "ModelID", "Name", "Transformer")


def test_overlay_inserts_after_anchor() -> None:
    spec = _merged_model({"entries": [{"field": "Extra", "kind": "INT", "after": "Name"}]})
    assert spec.order == ("ConfigType", "ModelID", "Name", "Extra", "Transformer")


def test_overlay_keeps_overlay_order_for_same_anchor() -> None:
    spec = _merged_model(
        {
            "entries": [
                {"field": "Extra1", "kind": "INT", "after": "Name"},
                {"field": "Extra2", "kind": "INT", "after": "Name"},
            ]
        }
    )
    assert spec.order == ("ConfigType", "ModelID", "Name", "Extra1", "Extra2", "Transformer")


def test_overlay_appends_without_anchor() -> None:
    spec = _merged_model({"entries": [{"list": "Tail", "container": False, "item_tag": "T", "item_specs": ["Y"]}]})
    assert spec.order[-1] == "Tail"


def test_overlay_removes_entry() -> None:
    spec = _merged_model({"entries": [{"field": "ModelID", "remove": True}]})
    assert spec.field("ModelID") is None
    assert spec.order == ("ConfigType", "Name", "Transformer")


def test_overlay_remove_of_unknown_entry_is_error() -> None:
    with pytest.raises(SchemaError, match="unknown entry"):
        _merged_model({"entries": [{"field": "Nope", "remove": True}]})


def test_overlay_unknown_anchor_is_error() -> None:
    with pytest.raises(SchemaError, match="unknown entry"):
        _merged_model({"entries": [{"field": "Extra", "kind": "INT", "after": "Nope"}]})


def test_overlay_adds_element() -> None:
    overlay = _doc(
        {"NEW": {"tag": "Config", "config_type": "NEW", "entries": [{"field": "ConfigType", "kind": "STRING"}]}}
    )
    merged = merge_overlay(_model_base(), overlay, Path("ov.json"))
    _, _, specs = parse_document(merged, Path("base.json"))
    assert specs["NEW"].config_type == "NEW"
    assert "MODEL" in specs


def test_overlay_does_not_mutate_base() -> None:
    base = _model_base()
    merge_overlay(base, _doc({"MODEL": {"entries": [{"field": "ModelID", "remove": True}]}}), Path("ov.json"))
    assert len(base["elements"]["MODEL"]["entries"]) == 4


def test_load_enums_reads_rows(tmp_path: Path) -> None:
    path = _write(
        tmp_path / "enums.json",
        {"schema_version": 1, "enums": {"Shape": [[0, "Round", "a"], [1, "Square", "b"]], "Kw": [["x", "X", ""]]}},
    )
    enums = load_enums(path)
    assert enums["Shape"] == ((0, "Round", "a"), (1, "Square", "b"))
    assert enums["Kw"] == (("x", "X", ""),)


def test_load_enums_missing_file_is_empty(tmp_path: Path) -> None:
    assert load_enums(None) == {}
    assert load_enums(tmp_path / "none.json") == {}


def test_load_enums_rejects_bad_row(tmp_path: Path) -> None:
    path = _write(tmp_path / "enums.json", {"schema_version": 1, "enums": {"Bad": [[0, "only two"]]}})
    with pytest.raises(SchemaError, match="enum Bad"):
        load_enums(path)
