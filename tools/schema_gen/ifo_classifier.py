"""Classifier for .ifo info files (08 §1, R3 §7, decisions H1-H4).

The scanned node is the ``<Info>`` element (the CLI unwraps it); its children are the top-level tags.
Every structured child becomes a spec ``IFO_<Tag>`` (an uncontained list in IFO_FILE); nested structures
become ``IFO_<Parent>_<Tag>``; ``<Map>`` cells are ``IFO_HeightmapCell``. Leaves stay scalar fields.
"""

from __future__ import annotations

from anno117_tools.core.tagtree.tag_node import TagNode

VECTOR_FAMILIES: tuple[frozenset[str], ...] = (
    frozenset({"x", "y", "z", "w"}),
    frozenset({"xf", "yf", "zf", "wf"}),
    frozenset({"r", "g", "b", "a"}),
    frozenset({"x", "y", "z", "w", "Direction", "xf", "yf", "zf", "wf"}),
)
VECTOR_TAGS: frozenset[str] = frozenset(
    {"Position", "Rotation", "Extents", "Pivot", "StartPos", "StepSize", "Orientation"}
)
_FLOAT_KEYS: frozenset[str] = frozenset({"xf", "yf", "zf", "wf", "x", "y", "z", "w", "X", "Z", "MaxHeight"})
_INT_SPEC_KEYS: frozenset[tuple[str, str]] = frozenset(
    {("IFO_MeshHeightmap_Heightmap", "Width"), ("IFO_MeshHeightmap_Heightmap", "Height")}
)
_FLOAT_SPEC_KEYS: frozenset[tuple[str, str]] = frozenset({("IFO_HeightmapCell", "Height")})
_INT_KEYS: frozenset[str] = frozenset({"Flags", "UsedVisibleFlags", "DisableFeedbackArea", "HeightAdaptaion"})
_EMPTY_MARKERS: frozenset[str] = frozenset({"BBoxCenter", "BBoxXExtents", "BBoxZExtents"})
_NAMES: dict[str, str] = {"Map": "IFO_HeightmapCell"}


def is_vector_node(node: TagNode) -> bool:
    """True when every child is a leaf and the names fit one component family (or a known vector tag)."""
    if not node.children:
        return False
    names = {child.name.rstrip() for child in node.children}
    if any(child.children for child in node.children) or len(names) != len(node.children):
        return False
    if node.name in VECTOR_TAGS:  # odd nodes of these tags (mixed x/xf, Direction) stay raw in the codec
        return any(names & family for family in VECTOR_FAMILIES)
    return any(names <= family for family in VECTOR_FAMILIES)


def is_container_node(node: TagNode) -> bool:
    """True when the node only holds ``<i>`` items."""
    return bool(node.children) and all(child.name.rstrip() == "i" for child in node.children)


class IfoClassifier:
    """Element identity for ifo: every structured, non-vector, non-container child is an element."""

    file_type: str = "IFO"
    root_name: str = "IFO_FILE"

    def spec_name(self, parent: str, tag: str) -> str:
        """Spec name of the structure ``tag`` inside spec ``parent``."""
        if tag in _NAMES:
            return _NAMES[tag]
        return f"IFO_{tag}" if parent == self.root_name else f"{parent}_{tag}"

    def item_spec(self, parent: str, node: TagNode) -> str | None:
        """Spec name of a structured child, None for leaves, vectors and ``<i>`` containers."""
        if not node.children or is_vector_node(node) or is_container_node(node):
            return None
        return self.spec_name(parent, node.name)

    def container_item_spec(self, parent: str, container: str, node: TagNode) -> str | None:
        """Spec of an ``<i>`` item (also an empty one) inside the container ``container``."""
        if node.name.rstrip() != "i" or node.data is not None or (node.text and not node.children):
            return None
        return self.spec_name(parent, container)

    def config_type(self, node: TagNode) -> str | None:
        """ifo has no ConfigType."""
        return None

    def keep_raw(self, parent: str, tag: str) -> bool:
        """The feedback-area bit grid and the always-empty BBox* markers stay raw."""
        if tag in _EMPTY_MARKERS:  # written <BBoxCenter /> (no content): an all-absent vector would vanish on export
            return True
        return tag == "Data" and parent in ("IFO_FeedbackArea_XZ", "IFO_FeedbackArea_AQ")

    def kind_override(self, parent: str, key: str) -> str | None:
        """FLOAT for coordinates and heights, INT for flags and grid sizes."""
        if (parent, key) in _INT_SPEC_KEYS or key in _INT_KEYS:
            return "INT"
        if (parent, key) in _FLOAT_SPEC_KEYS or key in _FLOAT_KEYS:
            return "FLOAT"
        return None

    def is_path_tag(self, parent: str, key: str) -> bool:
        """ifo has no paths."""
        return False

    def path_role(self, parent: str, key: str, extension: str) -> str:
        """Unused (no path tags)."""
        return "other"

    def keep_order(self, spec: str) -> bool:
        """Blocker points have xf/zf in varying order (H2)."""
        return spec.endswith("_Position")
