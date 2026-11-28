"""Blender tests for bridge/properties: field helpers, round trip through a saved .blend, settings, install."""

from __future__ import annotations

from pathlib import Path

import bpy
import pytest

from anno117_tools.bridge.properties import property_installer
from anno117_tools.bridge.properties.field_access import (
    find_field,
    get_scalar,
    get_vector,
    set_scalar,
    set_vector,
)
from anno117_tools.bridge.services.settings_provider import get_settings
from anno117_tools.core.schema.field_spec import FieldKind

_INT32_OVERFLOW = 4_000_000_000


def _make_model(name: str) -> bpy.types.Object:
    obj = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(obj)
    obj.anno.kind = "MODEL"
    obj.anno.list_key = "Models"
    obj.anno.order = 3
    return obj


def _fill_fields(obj: bpy.types.Object, other: bpy.types.Object) -> None:
    fields = obj.anno.element.fields
    set_scalar(fields, "Name", FieldKind.STRING, "roof\\tile")
    set_scalar(fields, "ModelID", FieldKind.INT, 7)
    set_scalar(fields, "Big", FieldKind.INT, _INT32_OVERFLOW)
    set_scalar(fields, "Flag", FieldKind.BOOL, 1)
    set_scalar(fields, "Scale", FieldKind.FLOAT, 0.5)
    set_scalar(fields, "Path", FieldKind.PATH, "data/a.rdm")
    set_scalar(fields, "Common", FieldKind.HEADING, "Common [ModelCommon]")
    set_vector(fields, "Position", (1.0, None, -2.5))
    ref = find_field(fields, "Target")
    assert ref is None
    item = fields.add()
    item.name = "Target"
    item.kind = FieldKind.REF.value
    item.ref_object = other
    item.ref_unresolved = True
    item.ref_unresolved_index = 42
    item.ref_unresolved_name = ""
    obj.anno.element.raw.add().data = "<Unknown>1</Unknown>"


def _assert_fields(obj: bpy.types.Object, other: bpy.types.Object) -> None:
    fields = obj.anno.element.fields
    assert get_scalar(fields, "Name") == "roof\\tile"
    assert get_scalar(fields, "ModelID") == 7
    assert get_scalar(fields, "Big") == _INT32_OVERFLOW
    assert get_scalar(fields, "Flag") == 1
    assert get_scalar(fields, "Scale") == pytest.approx(0.5)
    assert get_scalar(fields, "Path") == "data/a.rdm"
    assert get_scalar(fields, "Common") == "Common [ModelCommon]"
    assert get_vector(fields, "Position") == (1.0, None, -2.5)
    target = find_field(fields, "Target")
    assert target is not None
    assert target.ref_object == other
    assert target.ref_unresolved is True
    assert target.ref_unresolved_index == 42
    assert obj.anno.element.raw[0].data == "<Unknown>1</Unknown>"


def test_kind_and_defaults() -> None:
    obj = _make_model("T_defaults")
    assert obj.anno.kind == "MODEL"
    assert obj.anno.transform_index == -1
    assert obj.anno.asset.export_cfg is True
    assert obj.anno.asset.float_style == "SHORTEST"
    assert bpy.context.scene.anno_project.active_issue == -1


def test_scalar_and_vector_helpers() -> None:
    obj = _make_model("T_helpers")
    fields = obj.anno.element.fields
    set_scalar(fields, "A", FieldKind.INT, 2**31 - 1)
    assert fields["A"].int_as_text is False
    set_scalar(fields, "A", FieldKind.INT, 2**31)
    assert fields["A"].int_as_text is True
    assert get_scalar(fields, "A") == 2**31
    assert get_scalar(fields, "Missing", default=5) == 5
    item = set_vector(fields, "V", (None, 1.0, None))
    assert item.vector_mask == 0b010
    assert item.vector_len == 3
    assert get_vector(fields, "V") == (None, 1.0, None)
    assert get_vector(fields, "Missing") is None


def test_text_override_cleared_on_set() -> None:
    obj = _make_model("T_override")
    fields = obj.anno.element.fields
    item = set_scalar(fields, "F", FieldKind.FLOAT, 1.0)
    item.text_override = '["1.000000"]'
    set_scalar(fields, "F", FieldKind.FLOAT, 2.0)
    assert fields["F"].text_override == ""
    assert get_scalar(fields, "F") == pytest.approx(2.0)


def test_set_scalar_rejects_vector_kind() -> None:
    obj = _make_model("T_reject")
    with pytest.raises(ValueError):
        set_scalar(obj.anno.element.fields, "V", FieldKind.VECTOR, 1)


def test_set_vector_nine_components_round_trip() -> None:
    obj = _make_model("T_nine")
    values = tuple(float(i) for i in range(9))
    set_vector(obj.anno.element.fields, "V", values)
    assert get_vector(obj.anno.element.fields, "V") == values


def test_set_vector_rejects_too_many_components() -> None:
    obj = _make_model("T_many")
    with pytest.raises(ValueError):
        set_vector(obj.anno.element.fields, "V", (0.0,) * 17)


def test_round_trip_through_saved_blend(tmp_path: Path) -> None:
    root = bpy.data.objects.new("T_root", None)
    bpy.context.scene.collection.objects.link(root)
    root.anno.kind = "ASSET"
    root.anno.asset.data_path = "data/x.cfg"
    root.anno.asset.float_style = "FIXED6"
    root.anno.asset.preamble = "\\xef\\xbb\\xbf"
    obj = _make_model("T_round")
    other = _make_model("T_other")
    _fill_fields(obj, other)
    obj.anno.transform_index = 2
    obj.anno.element.spec = "MODEL"
    obj.anno.element.uid = "abc123"
    sub = obj.anno.element.sub_elements.add()
    sub.spec = "ORIENTATION_TRANSFORM"
    sub.uid = "def456"
    sub.list_key = "Transformer"
    sub.parent = -1
    sub.order = "Position|~0"
    sub.has_text = True
    sub.text = "hi"
    set_vector(sub.fields, "Position", (0.0, 1.0, 0.0))
    obj.anno.model.lods.add().lod = 1
    obj.anno.model.active_lod = 1
    issue = bpy.context.scene.anno_project.issues.add()
    issue.severity = "WARNING"
    issue.code = "x.y"
    bpy.context.scene.anno_project.active_issue = 0

    blend = tmp_path / "round.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend))
    bpy.ops.wm.open_mainfile(filepath=str(blend))

    loaded = bpy.data.objects["T_round"]
    _assert_fields(loaded, bpy.data.objects["T_other"])
    assert loaded.anno.kind == "MODEL"
    assert loaded.anno.list_key == "Models"
    assert loaded.anno.order == 3
    assert loaded.anno.transform_index == 2
    assert loaded.anno.element.uid == "abc123"
    assert loaded.anno.element.sub_elements[0].spec == "ORIENTATION_TRANSFORM"
    assert loaded.anno.element.sub_elements[0].text == "hi"
    assert get_vector(loaded.anno.element.sub_elements[0].fields, "Position") == (0.0, 1.0, 0.0)
    assert loaded.anno.model.active_lod == 1
    assert len(loaded.anno.model.lods) == 1
    root_loaded = bpy.data.objects["T_root"]
    assert root_loaded.anno.asset.data_path == "data/x.cfg"
    assert root_loaded.anno.asset.float_style == "FIXED6"
    project = bpy.context.scene.anno_project
    assert project.issues[0].severity == "WARNING"
    assert project.issues[0].code == "x.y"
    assert project.active_issue == 0


def test_settings_from_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("ANNO117_GAME_DIR", str(tmp_path / "game"))
    monkeypatch.setenv("ANNO117_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("ANNO117_WORKERS", "5")
    settings = get_settings()
    assert settings.game_dir == tmp_path / "game"
    assert settings.cache_dir == tmp_path / "cache"
    assert settings.worker_count == 5


def test_settings_defaults_without_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("ANNO117_GAME_DIR", "ANNO117_CACHE_DIR", "ANNO117_WORKERS"):
        monkeypatch.delenv(name, raising=False)
    settings = get_settings()
    assert settings.game_dir is None
    assert settings.worker_count >= 1
    assert settings.cache_dir.parts[-2:] in (("anno117_tools", "cache"), (".cache", "anno117_tools"))


def test_settings_bad_worker_value_falls_back(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANNO117_WORKERS", "many")
    assert get_settings().worker_count >= 1


def test_install_uninstall_twice() -> None:
    for _ in range(2):
        property_installer.uninstall()
        assert not hasattr(bpy.types.Object, "anno")
        property_installer.install()
        assert hasattr(bpy.types.Object, "anno")
    # uninstall() when nothing is installed must not raise.
    property_installer.uninstall()
    property_installer.uninstall()
    property_installer.install()
    assert hasattr(bpy.types.Scene, "anno_project")
