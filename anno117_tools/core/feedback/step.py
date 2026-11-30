"""One feedback step (``FC_Step``) as plain data, independent of Blender."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

WALK = 0
IDLE = 1
WAIT = 2
BRANCH = 3
FOLLOW_SPLINE = 4
FADE = 6
BARRIER = 7
RANDOM_SCALE = 9
TURN = 10
RANDOM_WALK = 11
TIMED_SEQUENCE = 12


@dataclass(frozen=True, slots=True)
class BranchArm:
    """One arm of a Branch: ``threshold`` is the cumulative percent as stored (``50, 100`` = 50/50)."""

    threshold: int
    steps: tuple[Step, ...]


@dataclass(frozen=True, slots=True)
class Step:
    """``kind`` is ``elementType``. ``fields`` holds the raw step fields by file name (dummy fields as dummy names,
    times in ms as stored). ``key`` identifies the step for the UI (the ``sub_elements`` index, -1 in tests)."""

    kind: int
    fields: Mapping[str, object] = field(default_factory=dict)
    arms: tuple[BranchArm, ...] = ()
    key: int = -1
