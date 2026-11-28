"""Tag-tree reader for cfg/ifo/fc files (port of anno-toolbox isd2070.parse). No XML parser: see README.md."""

from __future__ import annotations

import re
import struct

from ..errors import ReadError
from .tag_node import CRLF, TagNode

_TAG = re.compile(rb"<(/?)([A-Za-z0-9_ .;\[\]]*)(/?)>")
_SPACE = re.compile(rb"[ \t\r\n]*")
_CDATA = b"CDATA["
_WS = b" \t\r\n"  # only these: control bytes such as 0x0b belong to the value


def read_tree(data: bytes) -> TagNode:
    """Parse cfg/ifo/fc bytes into a tree under a nameless root; ``write_tree`` gives the bytes back exactly.

    Runs in linear time: the buffer is never sliced beyond the pieces that end up in the tree.
    Raises ``ReadError`` when a CDATA block is cut short.
    """
    root = TagNode(name="", tail=b"")
    stack: list[TagNode] = [root]
    i = 0
    n = len(data)
    tag_match = _TAG.match
    tag_search = _TAG.search
    space_match = _SPACE.match
    while i < n:
        if data[i] == 0x3C:  # '<'
            tag = tag_match(data, i)
            if tag is not None:
                i = tag.end()
                if tag.group(1):
                    if len(stack) > 1:
                        node = stack.pop()
                        node.short = not tag.group(2)
                        k = space_match(data, i).end()  # type: ignore[union-attr]
                        if k - i != 2 or data[i:k] != CRLF:
                            node.tail = data[i:k]
                        i = k
                else:
                    node = TagNode(name=tag.group(2).decode("latin-1"), empty=bool(tag.group(3)))
                    stack[-1].children.append(node)
                    k = space_match(data, i).end()  # type: ignore[union-attr]
                    if node.empty:
                        node.tail = data[i:k]
                        i = k
                        continue
                    stack.append(node)
                    if k > i:
                        node.head = data[i:k]
                        i = k
                continue
        if data.startswith(_CDATA, i):
            if i + 10 > n:
                raise ReadError(f"the binary value at byte {i} is cut short")
            (length,) = struct.unpack_from("<I", data, i + 6)
            if i + 11 + length > n:
                raise ReadError(f"the binary value at byte {i} is cut short")
            cur = stack[-1]
            cur.data = data[i + 10 : i + 10 + length]
            i += 11 + length  # the closing ']'
            k = space_match(data, i).end()  # type: ignore[union-attr]
            if k > i:
                cur.trail = data[i:k]
                i = k
            continue
        # plain text up to the next real tag (a stray '<' belongs to the text)
        nxt = tag_search(data, i + 1)
        j = nxt.start() if nxt is not None else n
        cdata_at = data.find(_CDATA, i + 1, j)
        if cdata_at >= 0:
            j = cdata_at
        raw = data[i:j]
        stripped = raw.strip(_WS)
        cur = stack[-1]
        if stripped:
            cur.text = stripped.decode("latin-1")
            cur.trail = raw[len(raw.rstrip(_WS)) :]
            if cur is root:
                cur.head = raw[: len(raw) - len(raw.lstrip(_WS))]
        else:
            cur.trail = raw
        i = j
    for node in stack[1:]:
        node.closed = False
    return root
