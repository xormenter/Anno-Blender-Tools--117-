"""One piece of an actor's simulated timeline."""

from __future__ import annotations

from dataclasses import dataclass

Vec3 = tuple[float, float, float]


@dataclass(frozen=True, slots=True)
class Segment:
    """From ``start`` to ``end`` seconds the actor moves linearly from ``origin`` to ``target`` (file space) and turns
    linearly from ``yaw_from`` to ``yaw_to`` (radians), plays ``sequence_id`` (-1 = keep the last clip) starting at
    clip time 0 at ``start``, and is shown when ``visible``. ``path`` replaces the straight line when not empty
    (FollowSpline: points spaced evenly in time). ``step_key``/``step_kind`` link back to the step."""

    start: float
    end: float
    step_key: int
    step_kind: int
    sequence_id: int
    origin: Vec3
    target: Vec3
    yaw_from: float
    yaw_to: float
    visible: bool = True
    scale: float = 1.0
    path: tuple[Vec3, ...] = ()
    label: str = ""  # short lane text, e.g. "Walk→seller_02"
