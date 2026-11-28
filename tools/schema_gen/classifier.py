"""Classifier protocol: the file-type specific decisions of the schema generator.

The scanner (scanner.py) is generic; a classifier tells it which nodes are elements in their own right,
which children to leave raw, and how to correct field kinds. T16 adds ifo/fc classifiers.
"""

from __future__ import annotations

from typing import Protocol

from anno117_tools.core.tagtree.tag_node import TagNode


class Classifier(Protocol):
    """File-type specific rules used by scan_tree() and emit_schema()."""

    file_type: str  # "CFG", "IFO", "FC"
    root_name: str  # spec name of the file root, e.g. "CFG_FILE"

    def item_spec(self, parent: str, node: TagNode) -> str | None:
        """Spec name when ``node`` is an element by itself (cfg: a Config with a ConfigType), else None."""
        ...

    def config_type(self, node: TagNode) -> str | None:
        """ConfigType text of an element node, or None for non-Config elements."""
        ...

    def keep_raw(self, parent: str, tag: str) -> bool:
        """True when the child ``tag`` of spec ``parent`` must never be modelled."""
        ...

    def kind_override(self, parent: str, key: str) -> str | None:
        """Forced FieldKind name for a scalar field, or None to keep the guessed kind."""
        ...

    def is_path_tag(self, parent: str, key: str) -> bool:
        """True when a leaf tag may carry a file path (checked against the values too)."""
        ...

    def path_role(self, parent: str, key: str, extension: str) -> str:
        """path_role for a PATH field whose most common extension is ``extension`` (lower case, no dot)."""
        ...

    def keep_order(self, spec: str) -> bool:
        """True when the entry order of ``spec`` varies per element (stored per element)."""
        ...
