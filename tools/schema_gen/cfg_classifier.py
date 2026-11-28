"""Classifier for .cfg graphics files (R6, decisions C2-C6)."""

from __future__ import annotations

from anno117_tools.core.tagtree.tag_node import TagNode

_INT_KEYS: frozenset[str] = frozenset({"RenderPropertyFlags", "SequenceID", "BoneHash"})
_INT_SPEC_KEYS: frozenset[tuple[str, str]] = frozenset({("RENDERFLAG_TRANSFORM", "Flags")})
# Structured children that the task leaves raw although the generic rule would model them.
_RAW_CHILDREN: frozenset[tuple[str, str]] = frozenset({("COLOR_TRANSFORM", "State")})
_ROLE_BY_EXT: dict[str, str] = {
    "rdm": "rdm",
    "fbx": "rdm",
    "cfg": "cfg",
    "psd": "texture",
    "png": "texture",
    "tga": "texture",
    "dds": "texture",
    "rdp": "rdp",
}


class CfgClassifier:
    """Element identity: a Config node with a ConfigType child; spec = the ConfigType text."""

    file_type: str = "CFG"
    root_name: str = "CFG_FILE"

    def item_spec(self, parent: str, node: TagNode) -> str | None:
        """ConfigType text of a Config node, else None."""
        return self.config_type(node)

    def config_type(self, node: TagNode) -> str | None:
        """ConfigType text of a Config node with a non-empty ConfigType leaf, else None."""
        if node.name != "Config":
            return None
        child = node.find("ConfigType")
        if child is None or child.children or not child.text:
            return None
        return child.text

    def keep_raw(self, parent: str, tag: str) -> bool:
        """COLOR_TRANSFORM.State stays raw in v1."""
        return (parent, tag) in _RAW_CHILDREN

    def kind_override(self, parent: str, key: str) -> str | None:
        """INT for flag/hash/condition fields that would otherwise print in exponent form (C5)."""
        if key in _INT_KEYS or key.endswith("Conditions") or (parent, key) in _INT_SPEC_KEYS:
            return "INT"
        return None

    def is_path_tag(self, parent: str, key: str) -> bool:
        """FileName, *FileName, *Tex, *Map."""
        return key.endswith(("FileName", "Tex", "Map"))

    def path_role(self, parent: str, key: str, extension: str) -> str:
        """Role by extension; rdm files of ANIMATION elements are animations."""
        role = _ROLE_BY_EXT.get(extension, "other")
        if parent == "ANIMATION" and role == "rdm":
            return "anim"
        return role

    def keep_order(self, spec: str) -> bool:
        """MATERIAL has no fixed field order (R6 §1)."""
        return spec == "MATERIAL"
