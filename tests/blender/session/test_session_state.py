"""SessionState: one key, teardown, and the uid-keyed feedback state surviving renames."""

from __future__ import annotations

from collections.abc import Iterator

import bpy
import pytest

from anno117_tools.bridge import kinds
from anno117_tools.bridge.feedback import actor_builder, actor_driver, feedback_services
from anno117_tools.bridge.feedback.object_uid import find_by_uid, get_uid
from anno117_tools.bridge.handlers.duplicate_handler import DuplicateWatcher
from anno117_tools.bridge.session_state import KEY, SessionState, get_session
from anno117_tools.core.feedback.actor_timeline import ActorTimeline
from anno117_tools.core.feedback.segment import Segment
from anno117_tools.core.feedback.sim_result import SimResult

RESULT = SimResult(
    timelines=(
        ActorTimeline(1, 0, 100, "", (Segment(0.0, 2.0, 0, 0, -1, (0.0, 0.0, 0.0), (1.0, 0.0, 1.0), 0.0, 0.0),)),
    ),
    window=2.0,
    longest=(1, 0),
)


class _Worker:
    def __init__(self) -> None:
        self.cancelled = self.joined = False

    @property
    def active(self) -> bool:
        return not self.cancelled

    def cancel(self) -> None:
        self.cancelled = True

    def join(self, timeout: float) -> bool:
        self.joined = True
        return True


@pytest.fixture
def root(monkeypatch: pytest.MonkeyPatch) -> Iterator[bpy.types.Object]:
    obj = bpy.data.objects.new("uid_root", None)
    bpy.context.scene.collection.objects.link(obj)
    obj.anno.kind = kinds.ASSET
    monkeypatch.setattr(actor_driver, "simulate", lambda *_a, **_k: RESULT)
    yield obj
    actor_driver.clear(bpy.context, obj)
    bpy.data.objects.remove(obj)


def test_one_key_in_the_driver_namespace(root: bpy.types.Object) -> None:
    actor_driver.show(bpy.context, root, True)
    assert get_session() is get_session()
    assert [k for k in bpy.app.driver_namespace if k.startswith(("anno117", "anno_"))] == [KEY]


def test_teardown_removes_handlers_keymaps_timers_and_workers() -> None:
    state = SessionState()
    state.set_draw_handler("t", bpy.types.SpaceView3D, lambda: None, "POST_VIEW")
    removed: list[object] = []

    class _Items:
        def remove(self, item: object) -> None:
            removed.append(item)

    state.keymaps["t"] = (type("K", (), {"keymap_items": _Items()})(), "item")

    def tick() -> float:
        return 60.0

    bpy.app.timers.register(tick, first_interval=60.0)
    state.timers["t"] = [tick]
    worker = _Worker()
    state.workers["t"] = worker
    state.teardown()
    state.teardown()
    assert not state.draw_handles and not state.keymaps and not state.timers and not state.workers
    assert removed == ["item"] and worker.cancelled and worker.joined
    assert not bpy.app.timers.is_registered(tick)


def test_error_buffer_keeps_the_last_fifty() -> None:
    state = SessionState()
    for i in range(60):
        state.add_error(str(i), "")
    assert len(state.errors) == 50 and state.errors[0].context == "10"


def test_feedback_state_survives_a_rename(root: bpy.types.Object) -> None:
    actor_driver.show(bpy.context, root, True)
    get_session().feedback_results[get_uid(root)] = RESULT
    state = actor_driver.state_of(root)
    collection = actor_builder.collection_of(root)
    root.name = "renamed_root"
    assert actor_driver.state_of(root) is state and state["shown"]
    assert find_by_uid(get_uid(root)) == root
    assert feedback_services.cached_result(root) is RESULT
    assert actor_builder.collection_of(root) == collection
    actor_driver.apply(root, RESULT)  # must reuse, not leave the old collection behind
    owned = [c for c in bpy.data.collections if c.get(actor_builder.OWNER_KEY) == get_uid(root)]
    assert owned == [collection]


def test_duplicate_gets_its_own_uid(root: bpy.types.Object) -> None:
    watcher = DuplicateWatcher()
    watcher.check(force=True)
    uid = get_uid(root)
    assert uid
    copy = root.copy()
    bpy.context.scene.collection.objects.link(copy)
    try:
        watcher.check()
        assert get_uid(root) == uid and get_uid(copy) not in ("", uid)
        assert find_by_uid(uid) == root
    finally:
        bpy.data.objects.remove(copy)


def test_resources_survive_a_file_load(tmp_path: object) -> None:
    state = get_session()
    state.add_error("before load", "")
    handles = dict(state.draw_handles)
    path = f"{bpy.app.tempdir}session_load.blend"
    bpy.ops.wm.save_as_mainfile(filepath=path, copy=True)
    bpy.ops.wm.open_mainfile(filepath=path)
    fresh = get_session()
    assert fresh.draw_handles == handles
    assert any(e.context == "before load" for e in fresh.errors)
    fresh.errors.clear()
