"""Output of one feedback simulation."""

from __future__ import annotations

from dataclasses import dataclass

from .actor_timeline import ActorTimeline


@dataclass(frozen=True, slots=True)
class SimResult:
    """``window`` in seconds; ``longest`` is (config_key, actor) of the longest first round, (-1, -1) when empty."""

    timelines: tuple[ActorTimeline, ...]
    window: float
    longest: tuple[int, int]
