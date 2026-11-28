"""Display colour per ifo element spec (08 section 2)."""

from __future__ import annotations

Color = tuple[float, float, float, float]

DEFAULT_COLOR: Color = (0.8, 0.8, 0.8, 1.0)
COLORS: dict[str, Color] = {
    "IFO_BuildBlocker": (1.0, 0.1, 0.1, 1.0),
    "IFO_WaterBlocker": (0.1, 0.3, 1.0, 1.0),
    "IFO_FeedbackBlocker": (1.0, 0.6, 0.1, 1.0),
    "IFO_PriorityFeedbackBlocker": (1.0, 0.8, 0.0, 1.0),
    "IFO_UnevenBlocker": (0.6, 0.35, 0.1, 1.0),
    "IFO_QuayArea": (0.1, 0.8, 0.2, 1.0),
    "IFO_InvisibleQuayArea": (0.4, 0.8, 0.5, 1.0),
    "IFO_PathBlocker": (0.7, 0.2, 0.8, 1.0),
    "IFO_FeedbackArea": (0.2, 0.9, 0.9, 1.0),
    "IFO_MeshHeightmap": (0.7, 0.7, 0.3, 1.0),
    "IFO_BoundingBox": (1.0, 1.0, 1.0, 1.0),
    "IFO_MeshBoundingBox": (0.8, 0.8, 1.0, 1.0),
    "IFO_IntersectBox": (1.0, 0.4, 0.8, 1.0),
    "IFO_HitBox": (1.0, 0.2, 0.5, 1.0),
    "IFO_Dummy": (0.5, 0.5, 0.5, 1.0),
}


def color_for(spec: str) -> Color:
    """Display colour of an ifo element spec (grey for unknown specs)."""
    return COLORS.get(spec, DEFAULT_COLOR)
