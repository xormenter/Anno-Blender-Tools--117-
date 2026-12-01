"""The update dispatcher: sorting, routing, isolation and timing."""

from __future__ import annotations

from collections.abc import Iterator
from types import SimpleNamespace

import bpy
import pytest

from anno117_tools.bridge.handlers import dispatcher
from anno117_tools.bridge.session_state import get_session


@pytest.fixture
def clean() -> Iterator[None]:
    session = get_session()
    kept = dict(session.subscribers)
    session.subscribers.clear()
    session.shown_once.clear()
    session.timings.clear()
    obj = bpy.data.objects.new("d_obj", None)
    mat = bpy.data.materials.new("d_mat")
    yield
    session.subscribers.clear()
    session.subscribers.update(kept)
    session.errors.clear()
    bpy.data.objects.remove(obj)
    bpy.data.materials.remove(mat)


def _updates() -> list[SimpleNamespace]:
    return [
        SimpleNamespace(id=bpy.data.objects["d_obj"], is_updated_transform=True),
        SimpleNamespace(id=bpy.data.materials["d_mat"], is_updated_transform=False),
    ]


def test_each_subscriber_gets_only_when_its_types_changed(clean: None) -> None:
    seen: dict[str, list[dispatcher.Buckets]] = {"obj": [], "curve": [], "mat": []}
    dispatcher.subscribe("obj", (bpy.types.Object,), seen["obj"].append)
    dispatcher.subscribe("curve", (bpy.types.Curve,), seen["curve"].append)
    dispatcher.subscribe("mat", (bpy.types.Material,), seen["mat"].append)
    dispatcher.dispatch(_updates())
    assert not seen["curve"]
    objects = seen["obj"][0][bpy.types.Object]
    assert [u.id.name for u in objects] == ["d_obj"] and objects[0].is_updated_transform
    assert [u.id.name for u in seen["mat"][0][bpy.types.Material]] == ["d_mat"]


def test_updates_are_iterated_once_and_irrelevant_ones_return_early(clean: None) -> None:
    calls: list[object] = []
    dispatcher.subscribe("a", (bpy.types.Curve,), calls.append)
    dispatcher.subscribe("b", (bpy.types.Curve,), calls.append)
    source = iter(_updates())
    dispatcher.dispatch(source)
    assert not calls and next(source, None) is None


def test_a_failing_subscriber_is_isolated_and_counted_once(clean: None) -> None:
    def boom(_buckets: dispatcher.Buckets) -> None:
        raise RuntimeError("boom")

    calls: list[object] = []
    dispatcher.subscribe("boom", (bpy.types.Object,), boom)
    dispatcher.subscribe("ok", (bpy.types.Object,), calls.append)
    errors = len(get_session().errors)
    dispatcher.dispatch(_updates())
    dispatcher.dispatch(_updates())
    assert len(calls) == 2 and len(get_session().errors) == errors + 1


def test_timing_is_recorded_only_when_enabled(clean: None, monkeypatch: pytest.MonkeyPatch) -> None:
    dispatcher.subscribe("a", (bpy.types.Object,), lambda _b: None)
    dispatcher.dispatch(_updates())
    assert not get_session().timings
    monkeypatch.setattr(dispatcher, "debug_timing", lambda: True)
    dispatcher.dispatch(_updates())
    assert set(get_session().timings) == {"a", dispatcher.TOTAL}
    assert len(dispatcher.timing_lines(get_session().timings)) == 2


def test_only_the_dispatcher_listens_to_depsgraph_updates() -> None:
    ours = [h for h in bpy.app.handlers.depsgraph_update_post if "anno117_tools" in getattr(h, "__module__", "")]
    assert [h.__name__ for h in ours] == ["anno_dispatch_depsgraph"]
