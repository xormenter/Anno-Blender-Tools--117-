"""Byte-exact reader and writer of the ``.rdp`` tag dialect (design note 17 §2.1).

``<Tag>value</>`` closes with an anonymous ``</>``; a tag followed by another tag opens a container; blobs are
``CDATA[`` + uint32 LE length + raw bytes + ``]``. Closed nodes are followed by CRLF; the few files with other
whitespace keep it in ``RdpNode.head`` / ``tail``.
"""

from __future__ import annotations

import re
import struct

from ..errors import ReadError
from .rdp_node import RdpNode

_OPEN = re.compile(rb"<([A-Za-z0-9_]+)>")
_WS = re.compile(rb"[ \t\r\n]*")
_CLOSE = b"</>"
_CDATA = b"CDATA["
_ENCODING = "latin-1"


def read_rdp(data: bytes) -> tuple[RdpNode, ...]:
    """The top-level nodes of an ``.rdp`` file. Raises ReadError on anything outside the dialect."""
    nodes, pos = _read_children(data, 0, top=True)
    if pos != len(data):
        raise ReadError(f"rdp: unexpected bytes at offset {pos}")
    return nodes


def write_rdp(nodes: tuple[RdpNode, ...]) -> bytes:
    """The bytes of ``nodes``; ``write_rdp(read_rdp(b)) == b`` for every game file."""
    out = bytearray()
    for node in nodes:
        _write(node, out)
    return bytes(out)


def _whitespace(data: bytes, pos: int) -> tuple[str, int]:
    match = _WS.match(data, pos)
    end = match.end() if match is not None else pos
    return data[pos:end].decode(_ENCODING), end


def _read_children(data: bytes, pos: int, top: bool) -> tuple[tuple[RdpNode, ...], int]:
    children: list[RdpNode] = []
    while pos < len(data):
        if data.startswith(_CLOSE, pos):
            if top:
                raise ReadError(f"rdp: unbalanced </> at offset {pos}")
            return tuple(children), pos
        node, pos = _read_node(data, pos)
        children.append(node)
    if not top:
        raise ReadError("rdp: unclosed container at end of file")
    return tuple(children), pos


def _read_node(data: bytes, pos: int) -> tuple[RdpNode, int]:
    match = _OPEN.match(data, pos)
    if match is None:
        raise ReadError(f"rdp: expected a tag at offset {pos}")
    tag = match.group(1).decode("ascii")
    pos = match.end()
    if data.startswith(_CDATA, pos):
        start = pos + len(_CDATA) + 4
        if start > len(data):
            raise ReadError(f"rdp: truncated blob {tag}")
        (length,) = struct.unpack_from("<I", data, pos + len(_CDATA))
        end = start + length
        if not data.startswith(b"]" + _CLOSE, end):
            raise ReadError(f"rdp: blob {tag} does not end at offset {end}")
        tail, after = _whitespace(data, end + 1 + len(_CLOSE))
        return RdpNode(tag, data=data[start:end], tail=tail), after
    head, inner = _whitespace(data, pos)
    if data.startswith(b"<", inner) and not data.startswith(_CLOSE, inner):
        children, close = _read_children(data, inner, top=False)
        tail, after = _whitespace(data, close + len(_CLOSE))
        return RdpNode(tag, children=children, head=head, tail=tail), after
    end = data.find(b"<", pos)
    if end < 0 or not data.startswith(_CLOSE, end):
        raise ReadError(f"rdp: value of {tag} is not closed")
    tail, after = _whitespace(data, end + len(_CLOSE))
    return RdpNode(tag, text=data[pos:end].decode(_ENCODING), tail=tail), after


def _write(node: RdpNode, out: bytearray) -> None:
    out += f"<{node.tag}>".encode("ascii")
    if node.data is not None:
        out += _CDATA + struct.pack("<I", len(node.data)) + node.data + b"]"
    elif node.text is not None:
        out += node.text.encode(_ENCODING)
    else:
        out += node.head.encode(_ENCODING)
        for child in node.children:
            _write(child, out)
    out += _CLOSE + node.tail.encode(_ENCODING)
