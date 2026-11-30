"""Feedback preview operators, panel text and the dummy usage lookup."""

from __future__ import annotations

from collections.abc import Iterator

import bpy
import pytest

from anno117_tools.bridge import kinds
from anno117_tools.bridge.feedback import actor_driver
from anno117_tools.bridge.feedback.dummy_usages import dummy_usages
from anno117_tools.bridge.feedback.feedback_nodes import sub_nodes
from anno117_tools.core.feedback.actor_timeline import ActorTimeline
from anno117_tools.core.feedback.segment import Segment
from anno117_tools.core.feedback.sim_result import SimResult
from anno117_tools.ui.panels.feedback_preview_panel import window_text

from .test_feedback_panels import feedback_object

RESULT = SimResult(
    timelines=(ActorTimeline(1, 0, 100, "", (Segment(0.0, 2.0, 0, 0, -1, (0, 0, 0), (1, 0, 1), 0.0, 0.0),)),),
    window=4.0,
    longest=(1, 0),
)


@pytest.fixture
def root(monkeypatch: pytest.MonkeyPatch) -> Iterator[bpy.types.Object]:
    obj = bpy.data.objects.new("fbp_root", None)
    bpy.context.scene.collection.objects.link(obj)
    obj.anno.kind = kinds.ASSET
    monkeypatch.setattr(actor_driver, "simulate", lambda *_a, **_k: RESULT)
    bpy.context.view_layer.objects.active = obj
    yield obj
    actor_driver.clear(bpy.context, obj)
    bpy.data.objects.remove(obj)


def test_toggle_shows_and_restores_range(root: bpy.types.Object) -> None:
    scene = bpy.context.scene
    scene.use_preview_range = False
    assert bpy.ops.anno.feedback_preview_toggle() == {"FINISHED"}
    assert scene.use_preview_range
    assert bpy.ops.anno.feedback_preview_fit_range() == {"FINISHED"}
    assert bpy.ops.anno.feedback_preview_reroll() == {"FINISHED"}
    assert bpy.ops.anno.feedback_preview_toggle() == {"FINISHED"}
    assert not scene.use_preview_range
    assert bpy.ops.anno.feedback_preview_clear() == {"FINISHED"}


def test_window_text() -> None:
    assert window_text(None) == ""
    assert window_text(RESULT) == "Window 4 s (longest round: config 1 · actor 0)"


def test_dummy_usages() -> None:
    obj = feedback_object()
    nodes = sub_nodes(obj.anno.element.sub_elements)
    usages = dummy_usages(nodes, "b")
    assert [(u.config, u.loop, u.step, u.field) for u in usages] == [(0, 0, 0, "TargetDummy")]
    assert usages[0].label == "Config 0 · Loop 0 · step 0 Walk target"
    assert [u.step for u in dummy_usages(nodes, "c")] == [1]
    assert dummy_usages(nodes, "zzz") == []
    bpy.data.objects.remove(obj)
