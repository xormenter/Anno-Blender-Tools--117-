"""One rectangle of the feedback lanes drawn in the Timeline."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class LaneBlock:
    """A step of one actor on lane ``row``, from ``frame_start`` to ``frame_end`` (scene frames)."""

    row: int
    frame_start: float
    frame_end: float
    step_kind: int
    step_key: int
    config_key: int
    actor: int
    label: str
