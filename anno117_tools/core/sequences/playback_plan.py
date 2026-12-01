"""What a sequence plays over one cycle (14 §4.2): clip spans per model, condition bits over time, events.

Times are seconds of the preview timeline: stored ms / 1000 / the sequence's ``Speed`` (assumed to scale the whole
timeline, 14 §7 q2). A clip plays at ``1 / Scale`` (toolbox ``clip_time``) and repeats to fill its element, at most
``LoopCount`` times when that is above 0.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from .sequence import Sequence
from .track_element import ANIMATION, EFFECT, SOUND, STATE

ClipInfo = Callable[[str, int], "tuple[float, float, int] | None"]  # (target, id) -> (length s, Scale, LoopCount)
ClipSpan = tuple[str, int, float, float, float, float, float]
_EPS = 1e-9


def _covers(start: float, end: float, t: float, cycle: float) -> bool:
    """[start, end), and an element that runs to the cycle's end also covers the end."""
    return start - _EPS <= t < end - _EPS or (end >= cycle - _EPS and t >= start - _EPS)


@dataclass(frozen=True, slots=True)
class PlaybackPlan:
    """``clips``: (target, animation id, start s, end s, clip length s, timeline s per clip s, repeats);
    ``bits``: (mask, start s, end s); ``effects``: (target, start s, end s); ``markers``: (time s, label)."""

    sequence_uid: str
    cycle: float
    looped: bool
    clips: tuple[ClipSpan, ...]
    bits: tuple[tuple[int, float, float], ...]
    effects: tuple[tuple[str, float, float], ...]
    markers: tuple[tuple[float, str], ...]

    @staticmethod
    def build(sequence: Sequence, clip_info: ClipInfo, bit_name: Callable[[int], str] = str) -> PlaybackPlan:
        """Plan ``sequence``; ``clip_info`` gives a clip's (length s, Scale, LoopCount) or None when unknown."""
        speed = sequence.speed
        elements = sequence.elements()
        cycle = max((e.end_ms for e in elements), default=0) / 1000.0 / speed
        clips: list[ClipSpan] = []
        bits: list[tuple[int, float, float]] = []
        effects: list[tuple[str, float, float]] = []
        markers: dict[tuple[float, str], None] = {}
        for element in elements:
            start = element.start_ms / 1000.0 / speed
            end = max(element.end_ms, element.start_ms) / 1000.0 / speed
            if element.kind == ANIMATION and element.target:
                info = clip_info(element.target, element.animation_id)
                if info is None:
                    continue
                length, scale, loops = info
                playback = max(scale, _EPS) / speed
                repeats = max((end - start) / max(length * playback, _EPS), 1.0)
                if loops > 0:
                    repeats = min(repeats, float(loops))
                clips.append((element.target, element.animation_id, start, end, length, playback, repeats))
            elif element.kind == STATE and element.condition:
                bits.append((element.condition, start, end))
                names = " + ".join(bit_name(b) for b in range(32) if (element.condition >> b) & 1)
                if start > _EPS:
                    markers.setdefault((start, f"{names} on"), None)
                if end < cycle - _EPS:
                    markers.setdefault((end, f"{names} off"), None)
            elif element.kind == EFFECT and element.target:
                effects.append((element.target, start, end))
                markers.setdefault((start, f"effect {element.target}"), None)
            elif element.kind == SOUND:
                markers.setdefault((start, f"sound {element.sound_guid}"), None)
        return PlaybackPlan(
            sequence.uid, cycle, sequence.looped, tuple(clips), tuple(bits), tuple(effects), tuple(sorted(markers))
        )

    def local_time(self, seconds: float) -> float:
        """``seconds`` into the cycle: looped, or held at the end."""
        if self.cycle <= _EPS:
            return 0.0
        if self.looped:
            return seconds % self.cycle
        return min(max(seconds, 0.0), self.cycle)

    def mask_at(self, seconds: float) -> int:
        """The bits the sequence has on at ``seconds``."""
        t = self.local_time(seconds)
        mask = 0
        for bit_mask, start, end in self.bits:
            if _covers(start, end, t, self.cycle):
                mask |= bit_mask
        return mask

    def full_mask(self) -> int:
        """Every bit the sequence sets at some time."""
        mask = 0
        for bit_mask, _start, _end in self.bits:
            mask |= bit_mask
        return mask

    def boundaries(self) -> tuple[float, ...]:
        """Times where the mask may change, sorted."""
        times = {0.0}
        for _mask, start, end in self.bits:
            times.update((start, end))
        return tuple(sorted(t for t in times if t <= self.cycle + _EPS))

    def effect_on(self, target: str, seconds: float) -> bool | None:
        """Whether the effect ``target`` shows at ``seconds`` (None: the sequence does not name it)."""
        spans = [(s, e) for name, s, e in self.effects if name == target]
        if not spans:
            return None
        t = self.local_time(seconds)
        return any(_covers(s, e, t, self.cycle) for s, e in spans)

    def effect_elapsed(self, target: str, seconds: float) -> float | None:
        """Seconds since the span of ``target`` showing at ``seconds`` began (None: not showing then)."""
        t = self.local_time(seconds)
        starts = [s for name, s, e in self.effects if name == target and _covers(s, e, t, self.cycle)]
        return t - max(starts) if starts else None
