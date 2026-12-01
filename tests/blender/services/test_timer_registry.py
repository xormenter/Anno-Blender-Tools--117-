"""timer_registry: pending timers are cancelled on unregister."""

from __future__ import annotations

import bpy

from anno117_tools.bridge import timer_registry


def test_cancel_unregisters_pending_timers() -> None:
    def tick() -> float | None:
        return None

    timer_registry.add_timer("test-owner", tick, 60.0)
    assert bpy.app.timers.is_registered(tick)
    timer_registry.unregister_extra()
    assert not bpy.app.timers.is_registered(tick)
