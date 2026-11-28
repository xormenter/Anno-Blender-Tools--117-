"""Formatting of freshly built tag trees: the whitespace the game writes for each file type."""

from __future__ import annotations

from enum import Enum

from .tag_node import CRLF, TagNode


class TagStyle(str, Enum):
    """Formatting style of a file type."""

    CFG = "CFG"
    FC = "FC"
    IFO = "IFO"


IFO_INDENT = b"  "


def apply_style(root: TagNode, style: TagStyle) -> None:
    """Set head/tail/trail/short/empty of every node (except ``verbatim`` nodes) to the style of ``style``.

    CFG and FC: no indentation, every close (and every leaf) ends with CRLF, open tags of nodes with children are
    followed directly by the first child. IFO: two-space indentation, CRLF line ends, never ``</>``, no line
    break after the last close tag (as vanilla).
    """
    if style is TagStyle.IFO:
        _style_ifo(root)
    else:
        _style_flat(root)


def _style_flat(root: TagNode) -> None:
    root.head = b""
    root.trail = b""
    for node in root.iter():
        if node is root or node.verbatim is not None:
            continue
        node.head = b""
        node.tail = CRLF
        node.trail = b""
        node.short = False
        node.closed = True
        node.empty = False


def _style_ifo(root: TagNode) -> None:
    root.head = b""
    root.trail = b""
    work: list[tuple[TagNode, int]] = [(root, 0)]  # (owner, depth of its children)
    while work:
        owner, level = work.pop()
        kids = owner.children
        last = len(kids) - 1
        for index, node in enumerate(kids):
            if node.verbatim is not None:
                continue
            node.trail = b""
            node.short = False
            node.closed = True
            node.head = CRLF + IFO_INDENT * (level + 1) if node.children and not node.empty else b""
            if node.empty:
                node.name = node.name.rstrip() + " "
            # the tail carries the line break and the indent of the tag written next
            if index < last:
                node.tail = CRLF + IFO_INDENT * level
            elif level == 0:
                node.tail = b""  # vanilla ifo files end right after the last close tag
            else:
                node.tail = CRLF + IFO_INDENT * (level - 1)
            if node.children:
                work.append((node, level + 1))
