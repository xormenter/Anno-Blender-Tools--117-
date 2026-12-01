"""Feedback lanes overlay registration and the click operator's pass-through."""

from __future__ import annotations

from types import SimpleNamespace

import bpy

from anno117_tools.bridge.session_state import get_session
from anno117_tools.ui.operators import feedback_lanes as op
from anno117_tools.ui.overlays import feedback_lanes as overlay


def test_overlay_registers_and_unregisters() -> None:
    overlay.register_extra()
    overlay.register_extra()
    assert overlay._NAME in get_session().draw_handles
    overlay.unregister_extra()
    overlay.unregister_extra()
    assert overlay._NAME not in get_session().draw_handles
    overlay.draw_lanes()  # outside a region: logs, never raises


def test_keymap_registers_and_unregisters() -> None:
    op.register_extra()
    op.unregister_extra()
    assert op._NAME not in get_session().keymaps


def test_click_passes_through_on_empty_area() -> None:
    event = SimpleNamespace(mouse_region_x=5, mouse_region_y=5)
    result = op.ANNO_OT_feedback_lane_click.invoke(SimpleNamespace(), bpy.context, event)  # type: ignore[arg-type]
    assert result == {"PASS_THROUGH"}
