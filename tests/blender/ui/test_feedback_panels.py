"""Feedback and sequences panels: pure helpers and drawing with a recording stub layout."""

from __future__ import annotations

import struct
from types import SimpleNamespace
from typing import Any

import bpy

from anno117_tools.bridge.properties.field_access import set_scalar
from anno117_tools.bridge.validation.fixes.feedback_fixes import FIXES, next_free_name
from anno117_tools.core.game_data.asset_index import AssetIndex
from anno117_tools.core.infra.text_escape import escape
from anno117_tools.core.schema.field_spec import FieldKind
from anno117_tools.core.validation.issue import Issue, Severity
from anno117_tools.ui.panels import feedback_panel as fp
from anno117_tools.ui.panels.catalog_access import catalogs
from anno117_tools.ui.panels.feedback_panel import ANNO_PT_feedback
from anno117_tools.ui.panels.sequences_panel import (
    ANNO_PT_sequences,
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
    index = AssetIndex({5: ("Worker", "Template")})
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


def test_draw_feedback_lists_everything() -> None:
    group = feedback_object()
    layout = Stub()
    fp.draw_feedback(layout, group, bpy.context)  # type: ignore[arg-type]
    text = "\n".join(layout.texts())
    assert "2 GUIDs · 3 steps · walks 3 dummies" in text
    assert "GUID 52026" in text
    assert "Walk" in text and "Type 77" in text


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
    assert element_summary(nodes[2]) == "Type 2  0-900  -> wheel"
    layout = Stub()
    draw_sequences(layout, root, bpy.context)
    assert "Track 3" in layout.texts()
    assert "Type 2  0-900  -> wheel" in layout.texts()
    assert ANNO_PT_sequences.poll(SimpleNamespace(active_object=root))
    assert not ANNO_PT_sequences.poll(SimpleNamespace(active_object=None))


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
