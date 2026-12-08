"""Feedback and sequences panels: pure helpers and drawing with a recording stub layout."""

from __future__ import annotations

import struct
from types import SimpleNamespace
from typing import Any

import bpy

from anno117_tools.bridge.feedback import feedback_editor as editor
from anno117_tools.bridge.feedback import feedback_nodes as fp
from anno117_tools.bridge.feedback.feedback_edit_state import edit_props
from anno117_tools.bridge.properties.field_access import set_scalar
from anno117_tools.bridge.properties.list_selection import track_targets
from anno117_tools.bridge.validation.fixes.feedback_fixes import FIXES, next_free_name
from anno117_tools.core.game_data.asset_index import AssetIndex
from anno117_tools.core.game_data.asset_record import AssetRecord
from anno117_tools.core.infra.text_escape import escape
from anno117_tools.core.schema.field_spec import FieldKind
from anno117_tools.core.validation.issue import Issue, Severity
from anno117_tools.ui.lists.track_list import track_summary
from anno117_tools.ui.panels.catalog_access import catalogs
from anno117_tools.ui.panels.feedback_panel import ANNO_PT_feedback, draw_feedback
from anno117_tools.ui.panels.sequences_panel import (
    ANNO_PT_sequences,
    draw_picked_tracks,
    draw_sequences,
    element_summary,
    sequence_summary,
)


class Stub:
    def __init__(self, calls: list[tuple[str, dict[str, Any]]] | None = None) -> None:
        self.calls = calls if calls is not None else []

    def __getattr__(self, name: str) -> Any:
        def method(*args: Any, **kwargs: Any) -> Any:
            self.calls.append((name, kwargs))
            if name == "panel":
                return Stub(self.calls), Stub(self.calls)
            if name in ("row", "column", "box", "split", "grid_flow"):
                return Stub(self.calls)
            return SimpleNamespace()

        return method

    def texts(self) -> list[str]:
        return [str(kw.get("text", "")) for _, kw in self.calls]


def add_sub(obj: Any, spec: str, list_key: str, parent: int, ints: dict[str, int] | None = None, **texts: str) -> Any:
    sub = obj.anno.element.sub_elements.add()
    sub.spec, sub.list_key, sub.parent = spec, list_key, parent
    sub.uid = f"{spec}{len(obj.anno.element.sub_elements)}"
    for key, value in (ints or {}).items():
        set_scalar(sub.fields, key, FieldKind.INT, value)
    for key, text in texts.items():
        set_scalar(sub.fields, key, FieldKind.STRING, text)
    return sub


def add_blob(sub: Any, key: str, data: bytes) -> None:
    item = sub.fields.add()
    item.name, item.kind, item.string_value = key, "BINARY", escape(data)


def feedback_object() -> Any:
    obj = bpy.data.objects.new("fb", None)
    obj.anno.kind = "FEEDBACK_GROUP"
    add_sub(obj, "FC_FeedbackConfig", "FeedbackConfigs", -1)  # 0
    avl = add_sub(obj, "FC_AssetVariationList", "AssetVariationList", 0)  # 1
    body = struct.pack("<ii", 52026, -1) + struct.pack("<ii", 99, 2)
    add_blob(avl, "GuidVariationList", struct.pack("<i", len(body)) + body)
    add_sub(obj, "FC_SequenceDefinition", "SequenceDefinitions", 0)  # 2
    add_sub(obj, "FC_Loop", "Loop0", 2)  # 3
    add_sub(obj, "FC_ElementContainer", "ElementContainer", 3)  # 4
    add_sub(obj, "FC_Step", "Elements", 4, {"elementType": 0}, StartDummy="a", TargetDummy="b")  # 5
    add_sub(obj, "FC_Step", "Elements", 4, {"elementType": 11}, CenterDummy="c")  # 6
    add_sub(obj, "FC_Step", "Elements", 4, {"elementType": 77})  # 7
    return obj


def test_helpers_summary_and_names() -> None:
    obj = feedback_object()
    nodes = fp.sub_nodes(obj.anno.element.sub_elements)
    config = nodes[0]
    steps = fp.config_steps(nodes, config)
    assert fp.config_guids(nodes, config) == [(52026, -1), (99, 2)]
    assert len(steps) == 3
    assert fp.walked_dummies(steps) == {"a", "b", "c"}
    assert fp.config_summary(nodes, config) == "2 GUIDs · 3 steps · walks 3 dummies"
    assert fp.step_type_name(fp.node_int(steps[0], "elementType")) == "Walk"
    assert fp.step_type_name(77) == "Type 77"
    assert fp.step_dummy_targets(steps[0]) == [("StartDummy", "a"), ("TargetDummy", "b")]


def test_labels() -> None:
    index = AssetIndex({5: AssetRecord(5, "Worker", "Template")})
    assert fp.guid_label(index, 5) == "Worker (GUID 5)"
    assert fp.guid_label(index, 6) == "unknown (GUID 6)"
    assert fp.guid_label(None, 6) == "GUID 6"
    assert fp.sequence_label(None, -1) == "-1"


def test_find_feedback_group_via_asset() -> None:
    root = bpy.data.objects.new("asset", None)
    root.anno.kind = "ASSET"
    group = feedback_object()
    group.parent = root
    other = bpy.data.objects.new("part", None)
    other.anno.kind = "MODEL"
    other.parent = root
    assert fp.find_feedback_group(other) is group
    assert fp.find_feedback_group(group) is group
    assert fp.find_feedback_group(None) is None


def test_draw_feedback_shows_editor() -> None:
    group = feedback_object()
    layout = Stub()
    draw_feedback(layout, group, bpy.context)  # type: ignore[arg-type]
    names = [name for name, _ in layout.calls]
    assert "template_list" in names
    assert any(kw.get("text") == "Actors" for _, kw in layout.calls)


def test_panel_poll_and_draw_survive_errors() -> None:
    group = feedback_object()
    assert ANNO_PT_feedback.poll(SimpleNamespace(active_object=group))
    assert not ANNO_PT_feedback.poll(SimpleNamespace(active_object=None))
    assert not ANNO_PT_feedback.poll(SimpleNamespace())
    panel = SimpleNamespace(layout=Stub())
    ANNO_PT_feedback.draw(panel, SimpleNamespace())  # type: ignore[arg-type]
    assert "Feedback panel failed, see the log" in panel.layout.texts()


def test_catalogs_without_game_dir() -> None:
    cats = catalogs(bpy.context)
    assert cats.conditions is not None


def test_sequences_panel() -> None:
    root = bpy.data.objects.new("asset2", None)
    root.anno.kind = "ASSET"
    target = bpy.data.objects.new("wheel", None)
    add_sub(root, "SEQUENCE", "Sequences", -1, {"SequenceID": 5})  # 0
    add_sub(root, "SEQUENCE_Track", "Track", 0, {"TrackID": 3})  # 1
    elem = add_sub(root, "SEQUENCE_Track_TrackElement", "TrackElement", 1, {"Type": 2, "StartTime": 0, "EndTime": 900})
    ref = elem.fields.add()
    ref.name, ref.kind, ref.ref_object = "ModelID", "REF", target
    nodes = fp.sub_nodes(root.anno.element.sub_elements)
    assert sequence_summary(nodes, nodes[0], None) == "5 · 1 tracks"
    assert element_summary(nodes[2]) == "State  0-900  -> wheel"
    layout = Stub()
    draw_sequences(layout, root, bpy.context)
    assert "Track 3" not in layout.texts()  # tracks are the Tracks sub-panel's
    layout = Stub()
    draw_picked_tracks(layout, root, bpy.context)
    assert "Track 3" in layout.texts()
    assert "State  0-900  -> wheel" in layout.texts()
    assert ANNO_PT_sequences.poll(SimpleNamespace(active_object=root))
    assert not ANNO_PT_sequences.poll(SimpleNamespace(active_object=None))


def test_track_list_draws_only_the_picked_track() -> None:
    root = bpy.data.objects.new("asset3", None)
    root.anno.kind = "ASSET"
    wheel = bpy.data.objects.new("wheel3", None)
    smoke = bpy.data.objects.new("smoke3", None)
    for obj in (root, wheel, smoke):
        bpy.context.scene.collection.objects.link(obj)
    add_sub(root, "SEQUENCE", "Sequences", -1, {"SequenceID": 5})  # 0
    add_sub(root, "SEQUENCE_Track", "Track", 0, {"TrackID": 3})  # 1
    first = add_sub(root, "SEQUENCE_Track_TrackElement", "TrackElement", 1, {"Type": 0, "StartTime": 0})  # 2
    set_scalar(first.fields, "EndTime", FieldKind.INT, 2400)
    ref = first.fields.add()
    ref.name, ref.kind, ref.ref_object = "ModelID", "REF", wheel
    add_sub(root, "SEQUENCE_Track", "Track", 0, {"TrackID": 4})  # 3
    second = add_sub(root, "SEQUENCE_Track_TrackElement", "TrackElement", 3, {"Type": 2, "StartTime": 100})  # 4
    ref = second.fields.add()
    ref.name, ref.kind, ref.ref_object = "ParticleID", "REF", smoke
    nodes = fp.sub_nodes(root.anno.element.sub_elements)
    assert track_summary(nodes, nodes[1], 0, ["wheel3"]) == "Track 3 · Animation · 0-2400 ms → wheel3"
    assert element_summary(nodes[4]).endswith("-> smoke3")
    layout = Stub()
    draw_picked_tracks(layout, root, bpy.context)
    texts = layout.texts()
    assert "Track 3" in texts and "Track 4" not in texts  # only the picked (first) track's elements
    assert any(kw.get("rows") == 4 for name, kw in layout.calls if name == "template_list")
    bpy.context.view_layer.update()  # the UI syncs new objects into the view layer before the click
    root.anno.asset.active_track_index = 3  # picking the row selects what the track points to
    assert bpy.context.view_layer.objects.active is smoke and smoke.select_get() and not wheel.select_get()
    layout = Stub()
    draw_picked_tracks(layout, root, bpy.context)
    assert "Track 4" in layout.texts() and "Track 3" not in layout.texts()
    assert any(kw.get("icon") == "PARTICLES" for name, kw in layout.calls if name == "operator")  # jump to effect
    assert [o.name for o in track_targets(root.anno.element.sub_elements, 1)] == ["wheel3"]
    for obj in (root, wheel, smoke):
        bpy.data.objects.remove(obj)


def test_auto_number_fix() -> None:
    assert next_free_name("a", {"a"}) == "a_1"
    assert next_free_name("a_1", {"a", "a_1", "a_2"}) == "a_3"
    group = bpy.data.objects.new("fbg", None)
    group.anno.kind = "FEEDBACK_GROUP"
    dummies = []
    for i in range(2):
        d = bpy.data.objects.new(f"d{i}", None)
        d.anno.kind = "DUMMY"
        d.parent = group
        d.anno.element.uid = f"uid{i}"
        set_scalar(d.anno.element.fields, "Name", FieldKind.STRING, "walk")
        dummies.append(d)
    fix = FIXES["fc.auto_number"]
    fix(bpy.context, Issue(Severity.ERROR, "fc.duplicate_dummy_name", "x", element_uid="uid1"))
    names = [str(d.anno.element.fields["Name"].string_value) for d in dummies]
    assert names == ["walk", "walk_1"]
    fix(bpy.context, Issue(Severity.ERROR, "x", "x", element_uid="missing"))
    fix(bpy.context, Issue(Severity.ERROR, "x", "x"))


def editable_group() -> Any:
    """A linked, active FEEDBACK_GROUP with one new config (one empty loop)."""
    group = bpy.data.objects.new("fbe", None)
    group.anno.kind = "FEEDBACK_GROUP"
    bpy.context.scene.collection.objects.link(group)
    bpy.context.view_layer.objects.active = group
    editor.add_config(group)
    return group


def container_index(group: Any) -> int:
    return next(i for i, s in enumerate(group.anno.element.sub_elements) if s.spec == "FC_ElementContainer")


def test_operator_adds_step_after_selection() -> None:
    group = editable_group()
    container = container_index(group)
    first = editor.add_step(group, None, 1, container=container)
    editor.add_step(group, None, 2, container=container)
    edit_props(group).step_index = first
    assert bpy.ops.anno.feedback_step_add(kind="4") == {"FINISHED"}
    subs = group.anno.element.sub_elements
    new = int(edit_props(group).step_index)
    assert new == first + 1
    assert fp.node_int(fp.sub_nodes(subs)[new], "elementType") == 4
    kinds = [fp.node_int(n, "elementType") for n in fp.sub_nodes(subs) if n.spec == "FC_Step"]
    assert kinds == [1, 4, 2]


def test_arm_percent_property_edits_one_arm() -> None:
    group = editable_group()
    branch = editor.add_step(group, None, 3, container=container_index(group))
    arms = [i for i, s in enumerate(group.anno.element.sub_elements) if s.spec == "FC_BranchItem"]
    props = edit_props(group)
    props.step_index = arms[0]
    assert props.arm_percent == 50
    props.arm_percent = 30
    stored = [
        fp.node_int(n, "pair1") for n in fp.sub_nodes(group.anno.element.sub_elements) if n.spec == "FC_BranchItem"
    ]
    assert stored == [30, 100]
    assert bpy.ops.anno.feedback_arm_add() == {"FINISHED"}
    assert len([s for s in group.anno.element.sub_elements if s.spec == "FC_BranchItem"]) == 3
    assert branch >= 0


def test_eyedropper_execute_sets_dummy_field() -> None:
    group = editable_group()
    dummy = bpy.data.objects.new("seller_01", None)
    dummy.anno.kind = "DUMMY"
    dummy.parent = group
    walk = editor.add_step(group, None, 0, container=container_index(group))
    result = bpy.ops.anno.feedback_pick_dummy(sub_index=walk, key="TargetDummy", target=dummy.name)
    assert result == {"FINISHED"}
    item = group.anno.element.sub_elements[walk].fields["TargetDummy"]
    assert item.ref_object == dummy
    assert bpy.ops.anno.feedback_pick_dummy(sub_index=walk, key="TargetDummy", target="nothing") == {"CANCELLED"}


def test_guid_add_and_remove_roundtrip() -> None:
    from anno117_tools.bridge.feedback import feedback_field_edit as field_edit

    group = editable_group()
    config = next(i for i, s in enumerate(group.anno.element.sub_elements) if s.spec == "FC_FeedbackConfig")
    field_edit.add_guid(group, config, 123)
    field_edit.add_guid(group, config, 456, 2)
    assert field_edit.read_guid_pairs(group, config) == [(123, -1), (456, 2)]
    field_edit.remove_guid(group, config, 0)
    assert field_edit.read_guid_pairs(group, config) == [(456, 2)]


def test_guid_items_are_built_once_per_index_and_overlay(monkeypatch: Any) -> None:
    from anno117_tools.ui.operators import feedback_pick as pick

    unit = AssetRecord(guid=5, name="Worker", template="Inhabitant", variations=("a.cfg",))
    house = AssetRecord(guid=6, name="House", template="Production", variations=("b.cfg",))
    index = AssetIndex({5: unit, 6: house})
    records: dict[int, AssetRecord] = {}
    monkeypatch.setattr(pick, "catalogs", lambda _context: SimpleNamespace(assets=index))
    monkeypatch.setattr(pick, "mod_records", lambda _context, _index: records)
    first = pick._guid_items(None, bpy.context)
    assert [item[0] for item in first] == ["5"]
    assert pick._guid_items(None, bpy.context) is first
    records = {7: AssetRecord(guid=7, name="Dog", template="LandAnimal", variations=("c.cfg",))}
    assert [item[0] for item in pick._guid_items(None, bpy.context)] == ["5", "7"]
