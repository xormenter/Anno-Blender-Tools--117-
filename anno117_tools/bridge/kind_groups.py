"""KindGroup: a user-facing group of object kinds for the viewport filter. Plain data: importable without bpy."""

from __future__ import annotations

from dataclasses import dataclass

from . import kinds


@dataclass(frozen=True, slots=True)
class KindGroup:
    """``key`` is stable (operator argument); ``kinds`` are the ``Object.anno.kind`` values it covers."""

    key: str
    label: str
    icon: str
    kinds: frozenset[str]


KIND_GROUPS: tuple[KindGroup, ...] = (
    KindGroup("MODELS", "Models", "MESH_DATA", frozenset({kinds.MODEL, kinds.CLOTH, kinds.FILE})),
    KindGroup("DECALS", "Decals", "TEXTURE", frozenset({kinds.DECAL})),
    KindGroup("FEEDBACK", "Feedback dummies", "EMPTY_AXIS", frozenset(kinds.FEEDBACK_KINDS)),
    KindGroup("IFO", "Info shapes (.ifo)", "MESH_CUBE", frozenset(kinds.INFO_KINDS)),
    KindGroup("LIGHTS", "Lights", "LIGHT", frozenset({kinds.LIGHT})),
    KindGroup("PARTICLES", "Particles", "PARTICLES", frozenset({kinds.PARTICLE})),
)
GROUP_KEYS = tuple(g.key for g in KIND_GROUPS)
