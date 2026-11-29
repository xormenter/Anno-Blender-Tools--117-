"""KindPreset: a one-shot combination of the viewport filter. Plain data: importable without bpy."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class KindPreset:
    """Group keys that end up visible / selectable; ``None`` means every group."""

    key: str
    label: str
    icon: str
    visible: tuple[str, ...] | None
    selectable: tuple[str, ...] | None


KIND_PRESETS: tuple[KindPreset, ...] = (
    KindPreset("ALL", "All", "RESTRICT_VIEW_OFF", None, None),
    KindPreset("IN_GAME", "In-game view", "SHADING_RENDERED", ("MODELS", "DECALS"), None),
    KindPreset("FEEDBACK_ONLY", "Feedback only", "EMPTY_AXIS", None, ("FEEDBACK",)),
    KindPreset("LIGHTS_FX", "Lights & FX", "LIGHT", None, ("LIGHTS", "PARTICLES")),
)
