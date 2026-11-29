"""Height-adaptation modes of fc dummies: which value means "follows the terrain" and which "stays fixed".

Only 0 and 1 are used by the tools; every other value (e.g. 3 "Keep on ground") is left alone. The meaning of 0 and 1
is inferred from the vanilla data (mode 1 dominates next to terrain-adapting graphics), not confirmed by the game.
"""

from __future__ import annotations

HEIGHT_MODE_FIXED = 0
HEIGHT_MODE_ADAPT = 1
HEIGHT_MODE_FIXABLE = frozenset({HEIGHT_MODE_FIXED, HEIGHT_MODE_ADAPT})
HEIGHT_MODE_FIELD = "HeightAdaptationMode"


def mode_for_surface(adapts: bool | None) -> int:
    """The mode of a dummy standing on a surface that adapts (True), does not (False) or is the terrain (None)."""
    return HEIGHT_MODE_FIXED if adapts is False else HEIGHT_MODE_ADAPT


def surface_adapts(material_flag: int | None, part_flag: int | None) -> bool:
    """Whether a hit surface follows the terrain: the material flag wins over the part flag; neither means no."""
    flag = material_flag if material_flag is not None else part_flag
    return bool(flag)
