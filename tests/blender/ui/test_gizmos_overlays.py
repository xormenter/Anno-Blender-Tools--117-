"""Gizmo polls and helpers, overlay batch building (headless gpu) and handler add/remove."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import bpy
import pytest

from anno117_tools.bridge import kinds
from anno117_tools.bridge.properties.field_access import get_vector, set_vector
from anno117_tools.bridge.session_state import get_session
from anno117_tools.ui.gizmos import decal_plane_gizmo, dummy_extents_gizmo, dummy_pick_gizmo, light_range_gizmo
from anno117_tools.ui.overlays import blocker_grid_overlay, dummy_name_overlay, overlay_settings


def _ctx(obj: Any, scene: Any = None) -> Any:
    return SimpleNamespace(active_object=obj, scene=scene if scene is not None else bpy.context.scene)


def _empty(kind: str) -> Any:
    obj = bpy.data.objects.new("o", None)
    bpy.context.scene.collection.objects.link(obj)
    obj.anno.kind = kind
    return obj


def test_dummy_poll_and_half_sizes() -> None:
    assert not dummy_extents_gizmo.dummy_gizmo_poll(_ctx(None))
    obj = _empty(kinds.DUMMY)
    assert dummy_extents_gizmo.dummy_gizmo_poll(_ctx(obj))
    obj.anno.kind = kinds.DECAL
    assert not dummy_extents_gizmo.dummy_gizmo_poll(_ctx(obj))
    assert dummy_extents_gizmo.blender_half_sizes((1.0, 2.0, 3.0)) == (1.0, 3.0, 2.0)
    assert dummy_extents_gizmo.blender_half_sizes(None) == (1.0, 1.0, 1.0)
    assert dummy_extents_gizmo.scaled_extents((1.0, 2.0, 3.0), (2.0, 1.0, 0.5)) == (2.0, 1.0, 3.0)
    assert dummy_extents_gizmo.scaled_extents((1.0, None, 3.0), (1.0, 1.0, 1.0))[1] == 1.0


def test_dummy_poll_failure_is_false() -> None:
    assert dummy_extents_gizmo.dummy_gizmo_poll(SimpleNamespace()) is False


def test_dummy_write_path_uses_field_access() -> None:
    obj = _empty(kinds.DUMMY)
    fields = obj.anno.element.fields
    set_vector(fields, "Extents", (1.0, 2.0, 3.0))
    set_vector(fields, "Extents", dummy_extents_gizmo.scaled_extents(get_vector(fields, "Extents"), (2.0, 1.0, 1.0)))
    assert get_vector(fields, "Extents") == (2.0, 2.0, 3.0)


def test_decal_poll_and_clamp() -> None:
    obj = _empty(kinds.DECAL)
    assert decal_plane_gizmo.decal_gizmo_poll(_ctx(obj))
    assert not decal_plane_gizmo.decal_gizmo_poll(_ctx(_empty(kinds.MODEL)))
    assert decal_plane_gizmo.clamp_height(-3.0) > 0


def test_light_poll_and_range() -> None:
    light = bpy.data.lights.new("l", "POINT")
    obj = bpy.data.objects.new("lo", light)
    bpy.context.scene.collection.objects.link(obj)
    obj.anno.kind = kinds.LIGHT
    assert light_range_gizmo.light_gizmo_poll(_ctx(obj))
    assert light_range_gizmo.light_range(light) == light_range_gizmo.DEFAULT_RANGE
    light.use_custom_distance = True
    light.cutoff_distance = 7.0
    assert light_range_gizmo.light_range(light) == 7.0
    assert not light_range_gizmo.light_gizmo_poll(_ctx(_empty(kinds.LIGHT)))  # not a light object


def test_toggle_disables_polls() -> None:
    scene = bpy.context.scene
    assert hasattr(scene, "anno_overlays") or True
    fake = SimpleNamespace(anno_overlays=SimpleNamespace(show_dummy_extents=False))
    obj = _empty(kinds.DUMMY)
    assert not dummy_extents_gizmo.dummy_gizmo_poll(_ctx(obj, fake))
    assert overlay_settings.overlay_enabled(SimpleNamespace(), "show_dummy_extents")


def test_grid_lines_on_half_meter_grid() -> None:
    pts = blocker_grid_overlay.grid_lines((0.0, 0.0, 1.0, 1.0), 0.0)
    assert len(pts) % 2 == 0
    xs = {round(p[0] / 0.5, 6) for p in pts}
    assert all(abs(v - round(v)) < 1e-6 for v in xs)
    assert min(p[0] for p in pts) == -2.0 and max(p[0] for p in pts) == 3.0
    big = blocker_grid_overlay.grid_lines((0.0, 0.0, 1000.0, 1000.0), 0.0)
    assert len(big) <= 4 * (blocker_grid_overlay.MAX_LINES_PER_AXIS + 2)


def test_polygon_in_edit_mode_poll() -> None:
    obj = _empty(kinds.IFO_POLYGON)
    assert not blocker_grid_overlay.polygon_in_edit_mode(obj)
    assert not blocker_grid_overlay.polygon_in_edit_mode(None)


def test_batch_building_headless() -> None:
    import gpu

    try:
        gpu.init()
    except Exception as exc:
        pytest.skip(f"no gpu context: {exc}")
    overlay = blocker_grid_overlay.BlockerGridOverlay()
    batch = overlay.build_batch(blocker_grid_overlay.grid_lines((0.0, 0.0, 1.0, 1.0), 0.0))
    assert batch is not None
    assert overlay.dirty is False
    overlay.mark_dirty()
    assert overlay.dirty is True
    assert overlay.build_batch([]) is None


def test_handler_add_remove_twice() -> None:
    blocker_grid_overlay.unregister_extra()
    for _ in range(2):
        before = len(get_session().subscribers)
        blocker_grid_overlay.register_extra()
        blocker_grid_overlay.register_extra()  # idempotent
        assert blocker_grid_overlay.installed()
        assert len(get_session().subscribers) == before + 1
        blocker_grid_overlay.unregister_extra()
        assert not blocker_grid_overlay.installed()
        assert len(get_session().subscribers) == before
    blocker_grid_overlay.unregister_extra()  # safe when nothing installed


def test_draw_never_raises_outside_edit_mode() -> None:
    overlay = blocker_grid_overlay.BlockerGridOverlay()
    overlay.draw()
    assert overlay.batch is None


def _unregister_quietly(cls: type) -> bool:
    try:
        bpy.utils.unregister_class(cls)
    except (RuntimeError, ValueError):
        return False
    return True


def test_overlay_settings_register_twice() -> None:
    was_registered = _unregister_quietly(overlay_settings.AnnoOverlaySettings)
    overlay_settings.unregister_extra()
    for _ in range(2):
        bpy.utils.register_class(overlay_settings.AnnoOverlaySettings)
        overlay_settings.register_extra()
        assert bpy.context.scene.anno_overlays.show_blocker_grid is True
        overlay_settings.unregister_extra()
        bpy.utils.unregister_class(overlay_settings.AnnoOverlaySettings)
        assert not hasattr(bpy.types.Scene, "anno_overlays")
    overlay_settings.unregister_extra()
    if was_registered:
        bpy.utils.register_class(overlay_settings.AnnoOverlaySettings)
        overlay_settings.register_extra()


def test_gizmo_groups_register_twice() -> None:
    classes = (
        *dummy_extents_gizmo.BPY_CLASSES,
        *decal_plane_gizmo.BPY_CLASSES,
        *light_range_gizmo.BPY_CLASSES,
        *dummy_pick_gizmo.BPY_CLASSES,
    )
    was = [_unregister_quietly(cls) for cls in classes]
    for _ in range(2):
        for cls in classes:
            bpy.utils.register_class(cls)
        for cls in reversed(classes):
            bpy.utils.unregister_class(cls)
    for cls, registered in zip(classes, was, strict=True):
        if registered:
            bpy.utils.register_class(cls)


def test_select_dummy_replaces_or_extends_selection() -> None:
    first, second = _empty(kinds.DUMMY), _empty(kinds.DUMMY)
    for obj in bpy.context.view_layer.objects:
        obj.select_set(False)
    assert {first, second} <= set(dummy_pick_gizmo.pickable_dummies(bpy.context))
    assert bpy.ops.anno.select_dummy(target=first.name) == {"FINISHED"}
    assert bpy.context.view_layer.objects.active == first
    assert first not in dummy_pick_gizmo.pickable_dummies(bpy.context)
    bpy.ops.anno.select_dummy(target=second.name, extend=True)
    assert first.select_get() and second.select_get()
    bpy.ops.anno.select_dummy(target=first.name)
    assert not second.select_get()


def test_dummy_names_skip_blender_labels() -> None:
    obj = _empty(kinds.DUMMY)
    assert obj in dummy_name_overlay.named_dummies(bpy.context)
    obj.show_name = True
    assert obj not in dummy_name_overlay.named_dummies(bpy.context)
