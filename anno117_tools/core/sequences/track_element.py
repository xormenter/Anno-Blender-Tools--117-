"""One TrackElement of a sequence, typed by its ``Type`` (0 animation, 1 effect, 2 state, 3 sound)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

ANIMATION = 0
EFFECT = 1
STATE = 2
SOUND = 3
TYPE_NAMES: dict[int, str] = {ANIMATION: "Animation", EFFECT: "Effect", STATE: "State", SOUND: "Sound"}


def field_int(fields: Mapping[str, object], key: str, default: int = 0) -> int:
    """``fields[key]`` as an int (numbers, bools and numeric text), ``default`` otherwise."""
    value = fields.get(key)
    if isinstance(value, (bool, int, float)):
        return int(value)
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError:
            return default
    return default


@dataclass(frozen=True, slots=True)
class TrackElement:
    """Times in ms as stored. ``target`` is the opaque key of the object ``ModelID`` / ``ParticleID`` points to
    (the caller decides: an object name, a uid), ``""`` when unset or dangling."""

    kind: int
    start_ms: int
    end_ms: int
    target: str = ""
    animation_id: int = -1
    condition: int = 0  # unsigned
    sound_guid: int = 0

    @staticmethod
    def of(fields: Mapping[str, object], target: str = "") -> TrackElement:
        """Build from a field lookup (``name -> value``); unknown types keep their times only."""
        kind = field_int(fields, "Type", -1)
        start, end = field_int(fields, "StartTime"), field_int(fields, "EndTime")
        if kind == ANIMATION:
            return TrackElement(kind, start, end, target, animation_id=field_int(fields, "AnimationID", -1))
        if kind == EFFECT:
            return TrackElement(kind, start, end, target)
        if kind == STATE:
            return TrackElement(kind, start, end, condition=field_int(fields, "Condition") & 0xFFFFFFFF)
        if kind == SOUND:
            return TrackElement(kind, start, end, sound_guid=field_int(fields, "GUID"))
        return TrackElement(kind, start, end)

    @property
    def type_name(self) -> str:
        return TYPE_NAMES.get(self.kind, f"Type {self.kind}")
