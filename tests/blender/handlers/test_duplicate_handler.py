"""Duplicate handler: fresh uids and pointer remapping for Shift+D copies."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import bpy
import pytest

from anno117_tools.bridge import kinds
from anno117_tools.bridge.handlers import duplicate_handler
from anno117_tools.bridge.handlers.duplicate_handler import DuplicateWatcher
from anno117_tools.bridge.session_state import get_session


def make_part(name: str, uid: str, kind: str = kinds.MODEL) -> Any:
    obj = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(obj)
    obj.anno.kind = kind
    obj.anno.element.spec = "MODEL"
    obj.anno.element.uid = uid
    return obj


def add_ref(owner: Any, target: Any, sub: bool = False) -> Any:
    data = owner.anno.element
    if sub:
        data = owner.anno.element.sub_elements.add()
        data.spec = "SEQUENCE_TRACK"
        data.uid = f"sub-{owner.name}"
    item = data.fields.add()
    item.name = "Target"
    item.ref_object = target
    return item


@pytest.fixture
def cleanup() -> Iterator[None]:
    before = set(bpy.data.objects.keys())
    yield
    for obj in [o for o in bpy.data.objects if o.name not in before]:
        bpy.data.objects.remove(obj)


def test_assumption_blender_duplicate_copies_uid_and_refs(cleanup: None) -> None:
    """Records what bpy.ops.object.duplicate does by itself (results are in the T32 report)."""
    duplicate_handler.unregister_extra()  # observe Blender alone
    try:
        a, b = make_part("nat_a", "ua"), make_part("nat_b", "ub")
        add_ref(a, b)
        bpy.ops.object.select_all(action="DESELECT")
        for obj in (a, b):
            obj.select_set(True)
        bpy.context.view_layer.objects.active = a
        bpy.ops.object.duplicate()
        a2 = bpy.data.objects["nat_a.001"]
        assert a2.anno.element.uid == "ua"  # Blender copies the uid string: fresh uids are needed
        assert a2.anno.element.fields[0].ref_object is not None
    finally:
        duplicate_handler.register_extra()


def test_watcher_fixes_duplicates_and_remaps(cleanup: None) -> None:
    a, b = make_part("w_a", "ua"), make_part("w_b", "ub")
    add_ref(a, b)
    watcher = DuplicateWatcher()
    watcher.check(force=True)
    a2, b2 = a.copy(), b.copy()
    for obj in (a2, b2):
        bpy.context.scene.collection.objects.link(obj)
    assert watcher.check() == 2
    assert a.anno.element.uid == "ua" and b.anno.element.uid == "ub"
    assert a2.anno.element.uid not in ("ua", "ub", "") and a2.anno.element.uid != b2.anno.element.uid
    assert a2.anno.element.fields[0].ref_object == b2
    assert a.anno.element.fields[0].ref_object == b
    assert watcher.check() == 0


def test_duplicate_model_keeps_track_pointing_at_original(cleanup: None) -> None:
    root = make_part("seq_root", "ur", kinds.ASSET)
    model = make_part("seq_model", "um")
    track = add_ref(root, model, sub=True)
    root_sub_uid = root.anno.element.sub_elements[0].uid
    watcher = DuplicateWatcher()
    watcher.check(force=True)
    model2 = model.copy()
    bpy.context.scene.collection.objects.link(model2)
    assert watcher.check() == 1
    assert model2.anno.element.uid != "um"
    assert track.ref_object == model
    assert root.anno.element.sub_elements[0].uid == root_sub_uid


def test_copies_get_fresh_sub_uids(cleanup: None) -> None:
    a = make_part("s_a", "ua")
    b = make_part("s_b", "ub")
    add_ref(a, b, sub=True)
    watcher = DuplicateWatcher()
    watcher.check(force=True)
    a2 = a.copy()
    bpy.context.scene.collection.objects.link(a2)
    watcher.check()
    assert a2.anno.element.sub_elements[0].uid != a.anno.element.sub_elements[0].uid


def test_unseen_duplicates_use_name_suffix_after_load(cleanup: None) -> None:
    a = make_part("l_a", "ux")
    a2 = make_part("l_a.001", "ux")
    DuplicateWatcher().check(force=True)
    assert a.anno.element.uid == "ux"
    assert a2.anno.element.uid != "ux"


def test_register_extra_is_idempotent() -> None:
    duplicate_handler.register_extra()
    duplicate_handler.register_extra()
    name = duplicate_handler.__name__
    loads = bpy.app.handlers.load_post
    assert name in get_session().subscribers
    assert sum(1 for h in loads if getattr(h, "_anno_duplicate_handler", False)) == 1
    duplicate_handler.unregister_extra()
    assert name not in get_session().subscribers
    assert not any(getattr(h, "_anno_duplicate_handler", False) for h in loads)
    duplicate_handler.register_extra()


def test_same_count_copy_is_detected(cleanup: None) -> None:
    """A copy plus a removal in one step keeps the object count; the unknown copy name still triggers the fix."""
    watcher = DuplicateWatcher()
    a, gone = make_part("cnt_a", "u_cnt"), make_part("cnt_gone", "u_gone")
    watcher.check(force=True)
    bpy.data.objects.remove(gone)
    copy = make_part("cnt_a.001", "u_cnt")
    assert watcher.check(updated_names=[copy.name]) == 1
    assert copy.anno.element.uid != a.anno.element.uid
