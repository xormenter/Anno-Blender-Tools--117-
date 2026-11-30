"""The simulated timeline of one actor."""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass

from .segment import Segment


@dataclass(frozen=True, slots=True)
class ActorTimeline:
    """``segments`` are sorted by ``start``, contiguous and non-overlapping. ``unit_cfg`` is the picked unit cfg data
    path (``""`` unknown -> arrow fallback). ``round_ends`` are the times each loop round ended (for ticks)."""

    config_key: int
    actor: int
    guid: int
    unit_cfg: str
    segments: tuple[Segment, ...]
    round_ends: tuple[float, ...] = ()

    def segment_at(self, seconds: float) -> Segment | None:
        """The segment active at ``seconds``: before the first -> the first, after the last -> the last (held)."""
        if not self.segments:
            return None
        starts = [s.start for s in self.segments]  # small lists; driver caches its own start arrays
        i = bisect_right(starts, seconds) - 1
        return self.segments[max(0, min(i, len(self.segments) - 1))]

    @property
    def end(self) -> float:
        return self.segments[-1].end if self.segments else 0.0
