"""Tag-tree writer for cfg/ifo/fc files (port of anno-toolbox isd2070.serialize)."""

from __future__ import annotations

import struct

from .tag_node import TagNode

_CLOSE_SHORT = b"</>"


def write_tree(root: TagNode) -> bytes:
    """Serialize a tree from ``read_tree`` or ``apply_style`` to bytes.

    A node with ``verbatim`` set is written as exactly those bytes (its tail included in them).
    Text on the nameless root (bytes before the first tag) is written first.
    """
    out = bytearray()
    if root.text is not None or root.trail or root.head:
        out += root.head
        if root.text is not None:
            out += root.text.encode("latin-1")
        out += root.trail
    # iterative, so a very deep tree cannot hit the recursion limit
    stack: list[tuple[TagNode, bool]] = [(child, False) for child in reversed(root.children)]
    while stack:
        node, closing = stack.pop()
        if closing:
            out += _CLOSE_SHORT if node.short else b"</" + node.name.encode("latin-1") + b">"
            out += node.tail
            continue
        if node.verbatim is not None:
            out += node.verbatim
            continue
        name = node.name.encode("latin-1")
        if node.empty:
            out += b"<" + name + b"/>" + node.tail
            continue
        out += b"<" + name + b">" + node.head
        if node.data is not None:
            out += b"CDATA[" + struct.pack("<I", len(node.data)) + node.data + b"]" + node.trail
        elif node.text is not None:
            out += node.text.encode("latin-1") + node.trail
        else:
            out += node.trail
        if node.closed:
            stack.append((node, True))
        for child in reversed(node.children):
            stack.append((child, False))
    return bytes(out)
