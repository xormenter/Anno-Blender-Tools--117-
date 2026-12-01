"""Feedback actor driver: range save/restore, no animation on the building, handler placement."""

from __future__ import annotations

from collections.abc import Iterator

import bpy
import pytest

from anno117_tools.bridge import kinds
from anno117_tools.bridge.feedback import actor_driver
from anno117_tools.core.feedback.actor_timeline import ActorTimeline
from anno117_tools.core.feedback.segment import Segment
from anno117_tools.core.feedback.sim_result import SimResult


def _segment(
    start: float, end: float, origin: tuple[float, float, float], target: tuple[float, float, float], **kw: object
) -> Segment:
    return Segment(start, end, 0, 0, -1, origin, target, 0.0, 0.0, **kw)  # type: ignore[arg-type]


RESULT = SimResult(
    timelines=(
        ActorTimeline(
            1,
            0,
            100,
            "",
            (
                _segment(0.0, 2.0, (0.0, 0.0, 0.0), (4.0, 1.0, 6.0)),
                _segment(2.0, 4.0, (4.0, 1.0, 6.0), (4.0, 1.0, 6.0), visible=False),
            ),
        ),
    ),
    window=4.0,
    longest=(1, 0),
)


@pytest.fixture
def root(monkeypatch: pytest.MonkeyPatch) -> Iterator[bpy.types.Object]:
    obj = bpy.data.objects.new("fb_root", None)
    bpy.context.scene.collection.objects.link(obj)
    obj.anno.kind = kinds.ASSET
    arm = bpy.data.objects.new("building_arm", bpy.data.armatures.new("building_arm"))
    bpy.context.scene.collection.objects.link(arm)
    arm.parent = obj
    monkeypatch.setattr(actor_driver, "simulate", lambda *_a, **_k: RESULT)
    yield obj
    actor_driver.clear(bpy.context, obj)
    bpy.data.objects.remove(arm)
    bpy.data.objects.remove(obj)


def test_show_hide_restores_preview_range_and_frame_range(root: bpy.types.Object) -> None:
    scene = bpy.context.scene
    scene.use_preview_range = True
    scene.frame_preview_start, scene.frame_preview_end = 5, 77
    scene.use_preview_range = False
    start, end = scene.frame_start, scene.frame_end
    actor_driver.show(bpy.context, root, True)
    assert scene.use_preview_range
    assert scene.frame_preview_start == 1
    assert scene.frame_preview_end > 1 + 4 * 24 - 2
    assert (scene.frame_start, scene.frame_end) == (start, end)
    actor_driver.show(bpy.context, root, False)
    assert not scene.use_preview_range
    scene.use_preview_range = True
    assert (scene.frame_preview_start, scene.frame_preview_end) == (5, 77)
    assert (scene.frame_start, scene.frame_end) == (start, end)


def test_user_range_change_stops_sync_until_fit(root: bpy.types.Object) -> None:
    scene = bpy.context.scene
    actor_driver.show(bpy.context, root, True)
    scene.frame_preview_end = 999
    actor_driver.apply(root, RESULT)
    assert scene.frame_preview_end == 999
    actor_driver.fit_range(bpy.context, root)
    assert scene.frame_preview_end != 999
    actor_driver.show(bpy.context, root, False)


def test_building_armature_untouched(root: bpy.types.Object) -> None:
    actor_driver.show(bpy.context, root, True)
    arm = bpy.data.objects["building_arm"]
    assert arm.animation_data is None
    collection = bpy.data.collections[f"Feedback Preview ({root.name})"]
    assert all(str(o.anno.kind) == kinds.FEEDBACK_ACTOR and o.hide_select for o in collection.objects)
    assert arm.name not in collection.objects
    actor_driver.show(bpy.context, root, False)


def test_handler_places_and_hides(root: bpy.types.Object) -> None:
    scene = bpy.context.scene
    actor_driver.show(bpy.context, root, True)
    holder = actor_driver._state(root.name)["entries"][0]["holder"]
    fps = actor_driver.scene_fps(scene)
    scene.frame_set(round(1 + 1.0 * fps))
    assert tuple(holder.location) == pytest.approx((2.0, 3.0, 0.5), abs=0.1)  # file (2, .5, 3) -> (x, z, y)
    assert not holder.hide_viewport and holder.scale.length > 0.0
    scene.frame_set(round(1 + 3.0 * fps))
    assert holder.scale.length == 0.0 and not holder.hide_viewport  # gone by scale: no depsgraph rebuild
    scene.frame_set(round(1 + 100 * fps))  # outside the window: holds the last state
    assert tuple(holder.location) == pytest.approx((4.0, 6.0, 1.0), abs=1e-4)
    actor_driver.show(bpy.context, root, False)
    assert bpy.data.collections[f"Feedback Preview ({root.name})"].name


def test_actors_follow_the_moved_asset(root: bpy.types.Object) -> None:
    scene = bpy.context.scene
    actor_driver.show(bpy.context, root, True)
    holder = actor_driver._state(root.name)["entries"][0]["holder"]
    assert holder.parent == root
    scene.frame_set(1)
    before = holder.matrix_world.translation.copy()
    root.location = (10.0, -5.0, 2.0)
    scene.frame_set(1)
    bpy.context.view_layer.update()
    assert tuple(holder.matrix_world.translation - before) == pytest.approx((10.0, -5.0, 2.0), abs=1e-4)
    actor_driver.show(bpy.context, root, False)
    root.location = (0.0, 0.0, 0.0)
