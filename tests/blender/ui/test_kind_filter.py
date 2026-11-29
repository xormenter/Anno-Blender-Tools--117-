"""Viewport kind filter: stateless tri-state over Blender's eye / hide_select, presets, IFO dummy colours."""

from __future__ import annotations

import bpy
import pytest

from anno117_tools.bridge import kind_filter, kinds
from anno117_tools.bridge.kind_groups import KIND_GROUPS
from anno117_tools.bridge.kind_presets import KIND_PRESETS
from anno117_tools.bridge.mapping.info_colors import DEFAULT_COLOR, color_for


def _group(key: str):
    group = kind_filter.group_by_key(key)
    assert group is not None
    return group


@pytest.fixture
def scene_objects() -> dict[str, list[bpy.types.Object]]:
    made: dict[str, list[bpy.types.Object]] = {"MODELS": [], "FEEDBACK": [], "LIGHTS": []}
    for key, kind in (("MODELS", kinds.MODEL), ("FEEDBACK", kinds.DUMMY), ("LIGHTS", kinds.LIGHT)):
        for i in range(2):
            obj = bpy.data.objects.new(f"{kind}_{i}", None)
            bpy.context.scene.collection.objects.link(obj)
            obj.anno.kind = kind
            made[key].append(obj)
    bpy.context.view_layer.update()
    yield made
    for objs in made.values():
        for obj in objs:
            bpy.data.objects.remove(obj)


def test_states_follow_blender_flags(scene_objects: dict[str, list[bpy.types.Object]]) -> None:
    layer = bpy.context.view_layer
    models = _group("MODELS")
    assert kind_filter.visibility_state(layer, models) == kind_filter.ALL
    scene_objects["MODELS"][0].hide_set(True)  # changed outside the filter: the state just follows
    assert kind_filter.visibility_state(layer, models) == kind_filter.MIXED
    scene_objects["MODELS"][1].hide_set(True)
    assert kind_filter.visibility_state(layer, models) == kind_filter.NONE
    assert kind_filter.visibility_state(layer, _group("PARTICLES")) == kind_filter.EMPTY


def test_toggle_operator_mixed_turns_on_then_off(scene_objects: dict[str, list[bpy.types.Object]]) -> None:
    layer = bpy.context.view_layer
    feedback = _group("FEEDBACK")
    scene_objects["FEEDBACK"][0].hide_select = True
    assert kind_filter.selectable_state(layer, feedback) == kind_filter.MIXED
    assert bpy.ops.anno.kind_filter_toggle(group="FEEDBACK", axis="SELECTABLE") == {"FINISHED"}
    assert kind_filter.selectable_state(layer, feedback) == kind_filter.ALL
    assert bpy.ops.anno.kind_filter_toggle(group="FEEDBACK", axis="SELECTABLE") == {"FINISHED"}
    assert kind_filter.selectable_state(layer, feedback) == kind_filter.NONE


def test_hide_viewport_is_left_alone(scene_objects: dict[str, list[bpy.types.Object]]) -> None:
    scene_objects["MODELS"][0].hide_viewport = True  # condition state / sequence preview layer
    assert bpy.ops.anno.kind_filter_toggle(group="MODELS", axis="VISIBLE") == {"FINISHED"}
    assert scene_objects["MODELS"][0].hide_viewport is True
    assert all(o.hide_get() for o in scene_objects["MODELS"])


def test_presets(scene_objects: dict[str, list[bpy.types.Object]]) -> None:
    layer = bpy.context.view_layer
    assert bpy.ops.anno.kind_filter_preset(preset="IN_GAME") == {"FINISHED"}
    assert kind_filter.visibility_state(layer, _group("MODELS")) == kind_filter.ALL
    assert kind_filter.visibility_state(layer, _group("FEEDBACK")) == kind_filter.NONE
    assert kind_filter.visibility_state(layer, _group("LIGHTS")) == kind_filter.NONE
    assert bpy.ops.anno.kind_filter_preset(preset="FEEDBACK_ONLY") == {"FINISHED"}
    assert kind_filter.visibility_state(layer, _group("MODELS")) == kind_filter.ALL
    assert kind_filter.selectable_state(layer, _group("MODELS")) == kind_filter.NONE
    assert kind_filter.selectable_state(layer, _group("FEEDBACK")) == kind_filter.ALL
    assert bpy.ops.anno.kind_filter_preset(preset="ALL") == {"FINISHED"}
    for group in KIND_GROUPS:
        assert kind_filter.visibility_state(layer, group) in (kind_filter.ALL, kind_filter.EMPTY)
        assert kind_filter.selectable_state(layer, group) in (kind_filter.ALL, kind_filter.EMPTY)


def test_preset_and_group_keys_are_consistent() -> None:
    keys = {g.key for g in KIND_GROUPS}
    for preset in KIND_PRESETS:
        assert set(preset.visible or ()) <= keys
        assert set(preset.selectable or ()) <= keys


def test_unknown_group_is_cancelled() -> None:
    assert bpy.ops.anno.kind_filter_toggle(group="NOPE", axis="VISIBLE") == {"CANCELLED"}


def test_ifo_dummy_colours() -> None:
    fire, riot, disease = (color_for("IFO_Dummy", f"{n}Dummy_104") for n in ("Fire", "Riot", "Disease"))
    assert len({fire, riot, disease}) == 3
    assert fire[0] > fire[1] and fire[0] > fire[2]  # reddish
    assert riot[2] > riot[0] and riot[2] > riot[1]  # bluish
    assert disease[1] > disease[0] and disease[1] > disease[2]  # greenish
    assert color_for("IFO_Dummy", "Dummy") == color_for("IFO_Dummy") != DEFAULT_COLOR
    assert color_for("IFO_BuildBlocker", "FireDummy_1") == color_for("IFO_BuildBlocker")
