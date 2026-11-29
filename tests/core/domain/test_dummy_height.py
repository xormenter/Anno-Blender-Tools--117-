"""Height-adaptation mode choice for dummies."""

from __future__ import annotations

from anno117_tools.core.domain.dummy_height import (
    HEIGHT_MODE_ADAPT,
    HEIGHT_MODE_FIXED,
    mode_for_surface,
    surface_adapts,
)


def test_mode_for_surface() -> None:
    assert mode_for_surface(True) == HEIGHT_MODE_ADAPT
    assert mode_for_surface(False) == HEIGHT_MODE_FIXED
    assert mode_for_surface(None) == HEIGHT_MODE_ADAPT  # bare terrain


def test_material_flag_wins_over_part_flag() -> None:
    assert surface_adapts(1, 0) is True
    assert surface_adapts(0, 1) is False
    assert surface_adapts(None, 1) is True
    assert surface_adapts(None, None) is False
