"""RdpNode: one tag of an ``.rdp`` particle file (design note 17 §2.1)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RdpNode:
    """``<tag>text</>``, ``<tag>CDATA[len bytes]</>`` or ``<tag>children</>``; at most one of the three is set."""

    tag: str
    text: str | None = None
    data: bytes | None = None
    children: tuple[RdpNode, ...] = ()
    head: str = ""  # whitespace between a container's open tag and its first child
    tail: str = "\r\n"  # whitespace after the closing ``</>``

    def child(self, tag: str) -> RdpNode | None:
        return next((c for c in self.children if c.tag == tag), None)
