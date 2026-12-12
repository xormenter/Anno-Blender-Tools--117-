"""Panels and the field drawer, driven by a recording stub layout (a real UILayout does not exist headless)."""

from __future__ import annotations

from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import bpy
import pytest

from anno117_tools.bridge import kinds
from anno117_tools.bridge.properties.field_access import set_scalar, set_vector
from anno117_tools.core.infra.text_escape import escape_text
from anno117_tools.core.schema.field_spec import FieldKind
from anno117_tools.core.schema.schema_registry import SchemaRegistry
from anno117_tools.ui.panels import panel_helpers
from anno117_tools.ui.panels.animation_hint_panel import ANNO_PT_animation_hint
from anno117_tools.ui.panels.animations_panel import ANNO_PT_animations
from anno117_tools.ui.panels.asset_panel import ANNO_PT_asset
from anno117_tools.ui.panels.asset_setup_panel import ANNO_PT_asset_setup
from anno117_tools.ui.panels.display_panel import ANNO_PT_display
from anno117_tools.ui.panels.element_panel import ANNO_PT_element, kind_title, transformer_indices
from anno117_tools.ui.panels.feedback_panel import ANNO_PT_feedback
from anno117_tools.ui.panels.field_drawer import (
    draw_element,
    draw_field_item,
    draw_raw,
    draw_sub_elements,
    raw_preview_lines,
)
from anno117_tools.ui.panels.library_panel import ANNO_PT_library
from anno117_tools.ui.panels.material_panel import ANNO_PT_material, define_enabled, group_fields
from anno117_tools.ui.panels.particle_panel import ANNO_PT_particle
from anno117_tools.ui.panels.project_panel import ANNO_PT_project
from anno117_tools.ui.panels.sequences_panel import ANNO_PT_sequences
from anno117_tools.ui.panels.simulation_panel import ANNO_PT_simulation
from anno117_tools.ui.panels.state_panel import ANNO_PT_state
from anno117_tools.ui.panels.tracks_panel import ANNO_PT_tracks
from anno117_tools.ui.panels.validation_panel import ANNO_PT_validation


class StubLayout:
    """Records every call; container methods return new stubs sharing the call log."""

    def __init__(self, calls: list[tuple[str, tuple[Any, ...], dict[str, Any]]] | None = None) -> None:
        self.calls = calls if calls is not None else []
        self.enabled = True

    def __getattr__(self, name: str) -> Any:
        def method(*args: Any, **kwargs: Any) -> Any:
            self.calls.append((name, args, kwargs))
            if name == "panel":
                return StubLayout(self.calls), StubLayout(self.calls)
            if name in ("row", "column", "box", "split", "grid_flow"):
                return StubLayout(self.calls)
            if name == "operator":
                return SimpleNamespace()
            return None

        return method

    def names(self, method: str) -> list[tuple[Any, ...]]:
        return [args for name, args, _ in self.calls if name == method]

    def texts(self) -> list[str]:
        return [str(kw.get("text", "")) for _, _, kw in self.calls]


def _panel() -> SimpleNamespace:
    return SimpleNamespace(layout=StubLayout())


def _ctx(obj: Any = None, mat: Any = None) -> SimpleNamespace:
    return SimpleNamespace(
        active_object=obj,
        material=mat,
        scene=bpy.context.scene,
        preferences=bpy.context.preferences,
    )


def _obj(name: str, kind: str, spec: str, parent: Any = None) -> Any:
    obj = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(obj)
    obj.anno.kind = kind
    obj.anno.element.spec = spec
    obj.parent = parent
    return obj


@pytest.fixture
def scene_objects() -> Iterator[dict[str, Any]]:
    root = _obj("T30Asset", kinds.ASSET, "MAIN")
    objs = {"ASSET": root}
    for kind, spec in ((kinds.MODEL, "MODEL"), (kinds.FILE, "FILE"), (kinds.PART, "COLLISION"), (kinds.LIGHT, "LIGHT")):
        objs[kind] = _obj(f"obj_{kind}", kind, spec, root)
    model = objs[kinds.MODEL]
    fields = model.anno.element.fields
    set_scalar(fields, "Name", FieldKind.STRING, "hello")
    set_scalar(fields, "VisibleFlags", FieldKind.INT, 4_000_000_000)
    set_scalar(fields, "AdaptTerrainHeight", FieldKind.BOOL, 1)
    sub = model.anno.element.sub_elements.add()
    sub.spec, sub.list_key, sub.parent, sub.uid = "ORIENTATION_TRANSFORM", "Transformer", -1, "t0"
    set_vector(sub.fields, "Position", [1.0, None, 3.0])
    raw = model.anno.element.raw.add()
    raw.data = escape_text("<A>1</A>\r\n<B>2</B>")
    lod = model.anno.model.lods.add()
    lod.lod = 1
    yield objs
    for obj in objs.values():
        bpy.data.objects.remove(obj)


@pytest.fixture
def registry() -> SchemaRegistry:
    return SchemaRegistry.load_default()


def test_asset_root_and_active_lookup(scene_objects: dict[str, Any]) -> None:
    model = scene_objects[kinds.MODEL]
    assert panel_helpers.find_asset_root(model) is scene_objects["ASSET"]
    assert panel_helpers.find_asset_root(None) is None
    assert panel_helpers.active_element_object(_ctx(model)) is model
    assert panel_helpers.active_element_object(_ctx(None)) is None
    plain = bpy.data.objects.new("plain", None)
    assert panel_helpers.active_element_object(_ctx(plain)) is None
    assert panel_helpers.find_asset_root(plain) is None
    bpy.data.objects.remove(plain)


def test_enum_label_and_operator_guard(registry: SchemaRegistry) -> None:
    assert panel_helpers.enum_label(registry, "no_such_enum", 3) == "3"
    assert not panel_helpers.has_operator("anno.does_not_exist")
    layout = StubLayout()
    assert not panel_helpers.draw_operator(layout, "anno.does_not_exist", text="x")
    assert layout.calls == []


def test_condition_bits_row() -> None:
    fields = bpy.data.objects.new("c", None).anno.element.fields
    item = set_scalar(fields, "Conditions", FieldKind.INT, 0b1001)
    layout = StubLayout()
    panel_helpers.draw_condition_bits(layout, item, panel_helpers.ConditionCatalog.fallback())
    joined = " ".join(layout.texts())
    assert "ColorTransform" in joined and "Selected" in joined


def test_raw_preview_lines() -> None:
    assert raw_preview_lines(escape_text("<A/>\r\n<B/>\r\n")) == ["<A/>", "<B/>"]
    assert raw_preview_lines("\\q") == ["\\q"]


def test_draw_element_all_kinds(scene_objects: dict[str, Any], registry: SchemaRegistry) -> None:
    for obj in scene_objects.values():
        layout = StubLayout()
        data = obj.anno.element
        draw_element(layout, data, registry.spec(str(data.spec)), hidden=frozenset(), registry=registry)
    model = scene_objects[kinds.MODEL]
    layout = StubLayout()
    draw_element(layout, model.anno.element, registry.spec("MODEL"), hidden=frozenset({"Name"}), registry=registry)
    props = [args[1] for args in layout.names("prop")]
    assert all(args[0].name != "Name" for args in layout.names("prop"))
    assert "int_value" in props


def test_draw_element_survives_a_broken_field(scene_objects: dict[str, Any], registry: SchemaRegistry) -> None:
    model = scene_objects[kinds.MODEL]
    item = model.anno.element.fields[0]
    item.kind = "VECTOR"
    item.vector_len = 3
    layout = StubLayout()
    draw_element(layout, model.anno.element, registry.spec("MODEL"), hidden=frozenset(), registry=registry)
    assert layout.calls


def test_draw_field_item_kinds(registry: SchemaRegistry) -> None:
    fields = bpy.data.objects.new("f", None).anno.element.fields
    flt = set_scalar(fields, "F", FieldKind.FLOAT, 1.5)
    vec = set_vector(fields, "V", [1.0, None])
    txt = set_scalar(fields, "T", FieldKind.STRING, "x")
    big = set_scalar(fields, "I", FieldKind.INT, 5_000_000_000)
    for item, prop in ((flt, "float_value"), (txt, "string_value"), (big, "string_value")):
        layout = StubLayout()
        draw_field_item(layout, item, None, registry)
        assert prop in [a[1] for a in layout.names("prop")]
    layout = StubLayout()
    draw_field_item(layout, vec, None, registry)
    assert len(layout.names("prop")) == 1  # the absent component is a label


def test_draw_sub_elements_and_raw(scene_objects: dict[str, Any], registry: SchemaRegistry) -> None:
    model = scene_objects[kinds.MODEL]
    layout = StubLayout()
    draw_sub_elements(layout, model.anno.element, registry)
    assert "Transformer: ORIENTATION_TRANSFORM" in layout.texts()
    layout = StubLayout()
    draw_raw(layout, model.anno.element)
    assert len(layout.names("panel")) == 1
    assert "<A>1</A>" in layout.texts()
    empty = StubLayout()
    draw_raw(empty, scene_objects[kinds.FILE].anno.element)
    assert empty.calls == []


# (panel, tab, parent, order): the sidebar layout of plan 18
LAYOUT = (
    (ANNO_PT_project, "Anno", None, 0),
    (ANNO_PT_asset, "Anno", None, 10),
    (ANNO_PT_asset_setup, "Anno", "ANNO_PT_asset", 0),
    (ANNO_PT_state, "Anno", "ANNO_PT_asset", 10),
    (ANNO_PT_validation, "Anno", "ANNO_PT_asset", 20),
    (ANNO_PT_display, "Anno", "ANNO_PT_asset", 30),
    (ANNO_PT_element, "Anno", None, 20),
    (ANNO_PT_particle, "Anno", "ANNO_PT_element", 0),
    (ANNO_PT_sequences, "Anno Animation", None, 0),
    (ANNO_PT_tracks, "Anno Animation", "ANNO_PT_sequences", 0),
    (ANNO_PT_feedback, "Anno Animation", None, 10),
    (ANNO_PT_simulation, "Anno Animation", "ANNO_PT_feedback", 0),
    (ANNO_PT_animations, "Anno Animation", None, 20),
    (ANNO_PT_animation_hint, "Anno Animation", None, -1),
    (ANNO_PT_library, "Anno Library", None, 0),
)


@pytest.mark.parametrize(("panel", "tab", "parent", "order"), LAYOUT, ids=[p[0].bl_idname for p in LAYOUT])
def test_sidebar_layout(panel: Any, tab: str, parent: str | None, order: int) -> None:
    assert panel.bl_idname == panel.__name__
    assert (panel.bl_category, getattr(panel, "bl_parent_id", None), panel.bl_order) == (tab, parent, order)
    assert hasattr(bpy.types, panel.bl_idname), "registered"


def test_sidebar_has_three_tabs_and_no_viewport_aids_panel() -> None:
    tabs = {
        cls.bl_category
        for cls in bpy.types.Panel.__subclasses__()
        if cls.__name__.startswith("ANNO_PT_") and getattr(cls, "bl_region_type", "") == "UI"
    }
    assert tabs == {"Anno", "Anno Animation", "Anno Library"}
    assert not hasattr(bpy.types, "ANNO_PT_overlays")
    assert hasattr(bpy.types, "ANNO_PT_feedback_lanes") and not hasattr(bpy.types, "ANNO_PT_feedback_timeline")


def test_project_panel() -> None:
    panel = _panel()
    ANNO_PT_project.draw(panel, _ctx())
    assert any("Game folder" in t for t in panel.layout.texts())
    assert "light_preview_mode" not in [a[1] for a in panel.layout.names("prop")]  # moved to Display
    header = _panel()
    ANNO_PT_project.draw_header(header, _ctx())
    assert [kw.get("icon") for name, _a, kw in header.layout.calls if name == "label"] in (["CHECKMARK"], ["ERROR"])


def test_display_panel(scene_objects: dict[str, Any]) -> None:
    assert ANNO_PT_display.poll(_ctx(scene_objects[kinds.MODEL])) and not ANNO_PT_display.poll(_ctx(None))
    panel = _panel()
    ANNO_PT_display.draw(panel, _ctx(scene_objects[kinds.MODEL]))
    props = [a[1] for a in panel.layout.names("prop")]
    assert {"light_preview_mode", "player_color", "night_preview"} <= set(props)


def test_animation_hint_panel(scene_objects: dict[str, Any]) -> None:
    panel = _panel()
    ANNO_PT_animation_hint.draw(panel, _ctx(None))
    assert "Select an Anno asset (or any part of it) to edit its animation" in panel.layout.texts()
    panel = _panel()
    ANNO_PT_animation_hint.draw(panel, _ctx(scene_objects[kinds.MODEL]))
    assert panel.layout.texts() == []


def test_asset_panel(scene_objects: dict[str, Any]) -> None:
    assert ANNO_PT_asset.poll(_ctx(scene_objects[kinds.MODEL]))
    assert not ANNO_PT_asset.poll(_ctx(None))
    assert ANNO_PT_asset.bl_category == "Anno"
    panel = _panel()
    ANNO_PT_asset.draw(panel, _ctx(scene_objects[kinds.MODEL]))
    assert not any("failed" in t for t in panel.layout.texts())
    assert "Select Asset Root" in panel.layout.texts()
    assert "Export" in panel.layout.texts() and "Validate" not in panel.layout.texts()  # Validation owns Validate


def test_asset_panel_draws_no_config(scene_objects: dict[str, Any]) -> None:
    root_panel, child_panel = _panel(), _panel()
    ANNO_PT_asset.draw(root_panel, _ctx(scene_objects["ASSET"]))
    ANNO_PT_asset.draw(child_panel, _ctx(scene_objects[kinds.MODEL]))
    assert "Select Asset Root" not in root_panel.layout.texts()
    for panel in (root_panel, child_panel):
        assert not panel.layout.names("prop") and not panel.layout.names("panel")


def test_asset_setup_and_state_panels(scene_objects: dict[str, Any]) -> None:
    root = scene_objects["ASSET"]
    assert ANNO_PT_asset_setup.poll(_ctx(root)) and not ANNO_PT_state.poll(_ctx(None))
    panel = _panel()
    ANNO_PT_asset_setup.draw(panel, _ctx(root))
    assert "data_path" in [a[1] for a in panel.layout.names("prop")]
    panel = _panel()
    ANNO_PT_state.draw(panel, _ctx(root))
    assert not any("failed" in t for t in panel.layout.texts())
    assert not any(t.startswith("State:") for t in panel.layout.texts())  # the summary is the header's
    header = _panel()
    ANNO_PT_state.draw_header_preset(header, _ctx(root))
    assert header.layout.texts() == ["base"]


def test_element_header_names_the_kind(scene_objects: dict[str, Any]) -> None:
    assert kind_title("FEEDBACK_GROUP") == "Feedback Group"
    header = _panel()
    ANNO_PT_element.draw_header_preset(header, _ctx(scene_objects[kinds.MODEL]))
    assert header.layout.texts() == [kind_title(kinds.MODEL)]


def test_draw_sub_elements_dedicated_skip(scene_objects: dict[str, Any], registry: SchemaRegistry) -> None:
    model = scene_objects[kinds.MODEL]
    layout = StubLayout()
    draw_sub_elements(layout, model.anno.element, registry, dedicated=frozenset({"ORIENTATION_TRANSFORM"}))
    assert "Transformer: ORIENTATION_TRANSFORM" not in layout.texts()
    assert "1 orientation_transform → Anno Animation tab" in layout.texts()


def test_select_asset_root_operator(scene_objects: dict[str, Any]) -> None:
    root, model = scene_objects["ASSET"], scene_objects[kinds.MODEL]
    for obj in (root, model):
        if obj.name not in bpy.context.scene.objects:
            bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = model
    model.select_set(True)
    assert bpy.ops.anno.select_asset_root() == {"FINISHED"}
    assert bpy.context.view_layer.objects.active is root
    assert root.select_get() and not model.select_get()


def test_element_panel_every_kind(scene_objects: dict[str, Any]) -> None:
    assert not ANNO_PT_element.poll(_ctx(None))
    for obj in scene_objects.values():
        assert ANNO_PT_element.poll(_ctx(obj))
        panel = _panel()
        ANNO_PT_element.draw(panel, _ctx(obj))
        assert not any("failed" in t for t in panel.layout.texts())
    panel = _panel()
    model = scene_objects[kinds.MODEL]
    model.anno.transform_index = 0
    ANNO_PT_element.draw(panel, _ctx(model))
    assert any("(active)" in t for t in panel.layout.texts())
    assert panel.layout.names("template_list")[0][0] == "ANNO_UL_lods"
    assert transformer_indices(model.anno.element) == [0]


def test_material_panel_and_helpers() -> None:
    mat = bpy.data.materials.new("T30Mat")
    try:
        assert not ANNO_PT_material.poll(_ctx(mat=mat))
        mat.anno.element.spec = "MATERIAL"
        fields = mat.anno.element.fields
        set_scalar(fields, "ShaderID", FieldKind.INT, 1)
        set_scalar(fields, "cDiffuseTex", FieldKind.PATH, "a.psd")
        set_scalar(fields, "UseDiffuse", FieldKind.INT, 0)
        set_scalar(fields, "Other", FieldKind.FLOAT, 1.0)
        assert ANNO_PT_material.poll(_ctx(mat=mat))
        assert not define_enabled(fields, "UseDiffuse")
        assert define_enabled(fields, None) and define_enabled(fields, "Missing")
        assert group_fields(fields, None) == ([], ["cDiffuseTex", "UseDiffuse", "Other"])
        panel = _panel()
        ANNO_PT_material.draw(panel, _ctx(mat=mat))
        assert not any("failed" in t for t in panel.layout.texts())
    finally:
        bpy.data.materials.remove(mat)


def test_overlay_popover_section(scene_objects: dict[str, Any]) -> None:
    from anno117_tools.ui.overlays.overlay_settings import TOGGLE_NAMES
    from anno117_tools.ui.panels.overlay_popover import draw_overlay_section

    panel = _panel()
    draw_overlay_section(panel, _ctx(scene_objects[kinds.MODEL]))
    props = [a[1] for a in panel.layout.names("prop")]
    assert "Anno" in panel.layout.texts()
    assert props == [*TOGGLE_NAMES, "show"]
