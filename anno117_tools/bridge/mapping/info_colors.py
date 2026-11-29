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
# Feedback unit dummies are IFO_Dummy boxes named "<Kind>Dummy_<n>"; soft tones so they stay readable on dark grey.
DUMMY_COLORS: dict[str, Color] = {
    "FireDummy": (0.90, 0.38, 0.30, 1.0),
    "RiotDummy": (0.31, 0.56, 0.84, 1.0),
    "DiseaseDummy": (0.44, 0.75, 0.45, 1.0),
}


def color_for(spec: str, name: str = "") -> Color:
    """Display colour of an ifo element spec (grey for unknown specs); a fire/riot/disease dummy name wins."""
    for prefix, color in DUMMY_COLORS.items():
        if spec == "IFO_Dummy" and name.startswith(prefix):
            return color
    return COLORS.get(spec, DEFAULT_COLOR)
