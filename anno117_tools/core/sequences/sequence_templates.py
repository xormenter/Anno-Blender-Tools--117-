"""Schema-correct defaults of new SEQUENCE / Track / TrackElement sub-elements (14 §3.5)."""

from __future__ import annotations

from ..schema.field_spec import FieldKind
from .new_sub import NewSub
from .track_element import ANIMATION, EFFECT, SOUND, STATE

DEFAULT_LENGTH_MS = 1000
_I, _B, _F, _R = FieldKind.INT, FieldKind.BOOL, FieldKind.FLOAT, FieldKind.REF


def _order(fields: tuple[tuple[str, FieldKind, object], ...], *lists: str) -> str:
    return "|".join([*(f[0] for f in fields), *lists])


def new_sequence(sequence_id: int = 0) -> NewSub:
    fields: tuple[tuple[str, FieldKind, object], ...] = (
        ("ConfigType", FieldKind.STRING, "SEQUENCE"),
        ("SequenceID", _I, sequence_id),
        ("Speed", _F, 1.0),
        ("EffectRestartOffset", _B, 0),
        ("Looped", _B, 0),
        ("DisableEffects", _B, 0),
        ("RestartEffects", _B, 0),
    )
    return NewSub("SEQUENCE", "Sequences", fields, _order(fields, "Track"))


def new_track(track_id: int) -> NewSub:
    fields: tuple[tuple[str, FieldKind, object], ...] = (("TrackID", _I, track_id),)
    return NewSub("SEQUENCE_Track", "Track", fields, _order(fields, "TrackElement"))


def new_track_element(kind: int, start_ms: int = 0, length_ms: int = DEFAULT_LENGTH_MS) -> NewSub:
    """A TrackElement of ``kind`` (0 animation, 1 effect, 2 state, 3 sound) with the fields of that type."""
    fields: tuple[tuple[str, FieldKind, object], ...] = (
        ("Type", _I, kind),
        ("StartTime", _I, start_ms),
        ("EndTime", _I, start_ms + length_ms),
    )
    if kind == ANIMATION:
        fields += (("ModelID", _R, None), ("AnimationID", _I, 0))
    elif kind == EFFECT:
        fields += (("ParticleID", _R, None),)
    elif kind == STATE:
        fields += (("Condition", _I, 0),)
    elif kind == SOUND:
        fields += (("GUID", _I, 0),)
    else:
        raise ValueError(f"unknown track element type {kind}")
    return NewSub("SEQUENCE_Track_TrackElement", "TrackElement", fields, _order(fields))
