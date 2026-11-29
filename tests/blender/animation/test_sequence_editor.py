"""Sequence editor (14 §3.5) on a synthetic asset root."""

from __future__ import annotations

from collections.abc import Iterator

import bpy
import pytest

from anno117_tools.bridge import kinds
from anno117_tools.bridge.animation import sequence_editor as ed
from anno117_tools.bridge.animation.sequence_rows import asset_sequences
from anno117_tools.bridge.mapping.element_store import load_element


@pytest.fixture
def root() -> Iterator[bpy.types.Object]:
    obj = bpy.data.objects.new("seq_root", None)
    bpy.context.scene.collection.objects.link(obj)
    obj.anno.kind = kinds.ASSET
    yield obj
    bpy.data.objects.remove(obj)


def _specs(root: bpy.types.Object) -> list[tuple[str, int]]:
    return [(str(s.spec), int(s.parent)) for s in root.anno.element.sub_elements]


def _check_parents(root: bpy.types.Object) -> None:
    subs = root.anno.element.sub_elements
    for i, s in enumerate(subs):
        p = int(s.parent)
        assert p == -1 or 0 <= p < i
        expected = {"SEQUENCE": None, "SEQUENCE_Track": "SEQUENCE", "SEQUENCE_Track_TrackElement": "SEQUENCE_Track"}
        want = expected[str(s.spec)]
        assert (p == -1) == (want is None)
        if want:
            assert str(subs[p].spec) == want


def test_add_and_remove_keep_parents(root: bpy.types.Object) -> None:
    a = ed.add_sequence(root)
    b = ed.add_sequence(root)
    t2 = ed.add_track(root, a)
    ed.add_element(root, t2, 0)
    e = ed.add_element(
        root, next(i for i, s in enumerate(root.anno.element.sub_elements) if s.spec == "SEQUENCE_Track"), 2
    )
    _check_parents(root)
    subs = root.anno.element.sub_elements
    assert [int(s.int_value) for s in subs if s.spec == "SEQUENCE_Track" for s in [s.fields["TrackID"]]] == [0, 1, 0]
    assert subs[e].fields["Condition"].int_value == 0
    b = [i for i, s in enumerate(subs) if s.spec == "SEQUENCE" and int(s.parent) == -1][1]
    ed.remove_sequence(root, a)
    _check_parents(root)
    assert len(asset_sequences(root)) == 1
    assert len(root.anno.element.sub_elements) == 2  # sequence b with its one track
    assert b > a
    assert int(root.anno.asset.active_sequence_index) == 0


def test_remove_track_renumbers(root: bpy.types.Object) -> None:
    s = ed.add_sequence(root)
    ed.add_track(root, s)
    ed.add_track(root, s)
    ed.remove_track(root, 1)
    _check_parents(root)
    ids = [int(x.fields["TrackID"].int_value) for x in root.anno.element.sub_elements if x.spec == "SEQUENCE_Track"]
    assert ids == [0, 1]


def test_duplicate_is_deep(root: bpy.types.Object) -> None:
    s = ed.add_sequence(root, sequence_id=5)
    ed.add_element(root, 1, 0)
    ed.add_element(root, 1, 1)
    ed.add_sequence(root, sequence_id=9)
    new = ed.duplicate_sequence(root, s)
    _check_parents(root)
    subs = root.anno.element.sub_elements
    assert len(subs) == 4 + 2 + 4
    assert subs[new].fields["SequenceID"].int_value == 5
    uids = [str(x.uid) for x in subs]
    assert len(set(uids)) == len(uids)
    assert subs[new].spec == "SEQUENCE" and new != s
    subs[new].fields["SequenceID"].int_value = 6
    assert subs[s].fields["SequenceID"].int_value == 5
    sequences = asset_sequences(root)
    assert sorted(q.sequence_id for q in sequences) == [5, 6, 9]
    assert sorted(len(q.tracks) for q in sequences) == [1, 1, 1]
    element = ed.duplicate_element(root, 2)
    _check_parents(root)
    assert subs[element].fields["Type"].int_value == subs[2].fields["Type"].int_value
    assert str(subs[element].uid) != str(subs[2].uid)


def test_remove_active_sequence_stops_preview(root: bpy.types.Object) -> None:
    a = ed.add_sequence(root)
    ed.add_sequence(root)
    uid = str(root.anno.element.sub_elements[a].uid)
    root.anno.asset.active_sequence_uid = uid
    ed.remove_sequence(root, a)
    assert str(root.anno.asset.active_sequence_uid) == ""
    assert int(root.anno.asset.active_sequence_index) in (
        i for i, s in enumerate(root.anno.element.sub_elements) if s.spec == "SEQUENCE"
    )


def test_edited_asset_round_trips(root: bpy.types.Object) -> None:
    from anno117_tools.core.schema.schema_registry import SchemaRegistry

    ed.add_sequence(root, sequence_id=3)
    ed.add_element(root, 1, 0)
    ed.add_element(root, 1, 3)
    from anno117_tools.bridge.mapping.extract_context import ExtractContext

    ctx = ExtractContext(registry=SchemaRegistry.load_default(), mappers=None, settings=None, depsgraph=None)  # type: ignore[arg-type]
    element = load_element(root.anno.element, ctx)
    assert element.lists[0].key == "Sequences" or element.lists[0].items[0].spec == "SEQUENCE"
    sequence = element.lists[0].items[0]
    assert [f.key for f in sequence.fields][:2] == ["ConfigType", "SequenceID"]
    track = sequence.lists[0].items[0]
    assert [e.spec for e in track.lists[0].items] == ["SEQUENCE_Track_TrackElement"] * 2
    assert [f.key for f in track.lists[0].items[0].fields] == ["Type", "StartTime", "EndTime", "ModelID", "AnimationID"]
