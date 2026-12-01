"""The PARTICLE cfg fields that change how its ``.rdp`` plays (design note 17 §3.3).

``TimeScale`` speeds the recording up, ``Color`` and ``Alpha`` tint every sprite, and ``SubImageSize`` names the
flipbook layout outright (columns, rows, cells), which beats guessing it from the texture.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..domain.element import Element, Value
from .flipbook_grid import Grid

RGBA = tuple[float, float, float, float]


def _number(value: Value, default: float) -> float:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else default


def _components(value: Value) -> tuple[float, ...]:
    if not isinstance(value, tuple):
        return ()
    return tuple(float(c) if c is not None else 0.0 for c in value)


@dataclass(frozen=True, slots=True)
class EmitterSettings:
    time_scale: float = 1.0
    tint: RGBA = (1.0, 1.0, 1.0, 1.0)
    grid: Grid | None = None

    @staticmethod
    def of(element: Element) -> EmitterSettings:
        speed = _number(element.value("TimeScale"), 1.0)
        color = _components(element.value("Color"))
        rgb = color[:3] if len(color) >= 3 else (1.0, 1.0, 1.0)
        alpha = _number(element.value("Alpha"), 1.0)
        size = _components(element.value("SubImageSize"))
        grid = (int(size[0]), int(size[1])) if len(size) >= 2 and size[0] >= 1 and size[1] >= 1 else None
        return EmitterSettings(
            time_scale=speed if speed > 0.0 else 1.0,
            tint=(rgb[0], rgb[1], rgb[2], alpha),
            grid=grid if grid != (1, 1) else None,
        )
