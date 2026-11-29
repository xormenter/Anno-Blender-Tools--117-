"""A SEQUENCE config: id, speed, loop flag and its tracks of TrackElements."""

from __future__ import annotations

from collections.abc import Mapping
from collections.abc import Sequence as Seq
from dataclasses import dataclass

from .track_element import ANIMATION, STATE, TrackElement, field_int


def _float(fields: Mapping[str, object], key: str, default: float) -> float:
    value = fields.get(key)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            return default
    return default


@dataclass(frozen=True, slots=True)
class Sequence:
    """``uid`` identifies the SEQUENCE sub-element (stable under reordering); ``tracks`` keep file order."""

    uid: str
    sequence_id: int
    speed: float
    looped: bool
    tracks: tuple[tuple[TrackElement, ...], ...]

    @staticmethod
    def of(uid: str, fields: Mapping[str, object], tracks: Seq[Seq[TrackElement]]) -> Sequence:
        speed = _float(fields, "Speed", 1.0)
        return Sequence(
            uid,
            field_int(fields, "SequenceID", -1),
            speed if speed > 0 else 1.0,
            bool(field_int(fields, "Looped", 1)),
            tuple(tuple(track) for track in tracks),
        )

    def elements(self) -> tuple[TrackElement, ...]:
        return tuple(element for track in self.tracks for element in track)

    def state_mask(self) -> int:
        """Every bit any state element of the sequence sets."""
        mask = 0
        for element in self.elements():
            if element.kind == STATE:
                mask |= element.condition
        return mask

    def animated_targets(self) -> tuple[str, ...]:
        """The models the sequence plays clips on, in first-use order."""
        seen: dict[str, None] = {}
        for element in self.elements():
            if element.kind == ANIMATION and element.target:
                seen.setdefault(element.target, None)
        return tuple(seen)
