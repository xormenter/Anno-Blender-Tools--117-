"""One tag of a cfg/ifo/fc tag tree (not XML, see docs/file-formats.md). Mirrors anno-toolbox isd2070.SNode."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field

CRLF = b"\r\n"


@dataclass(slots=True)
class TagNode:
    name: str  # exact tag text between < and >, e.g. "Common [ModelCommon]", "DistanceScaleStartDistance;"
    text: str | None = None  # latin-1 decoded value, stripped
    data: bytes | None = None  # CDATA[...] binary value
    children: list[TagNode] = field(default_factory=list)
    short: bool = False  # closed by the generic </>
    tail: bytes = CRLF  # bytes after the close tag (or after <Name/>)
    head: bytes = b""  # whitespace right after the open tag
    closed: bool = True  # False: the file ended inside this node
    empty: bool = False  # written <Name/>
    trail: bytes = b""  # whitespace after the text, before the next tag
    verbatim: bytes | None = None  # writer emits exactly these bytes instead of the node (raw fragments)

    def find(self, name: str) -> TagNode | None:
        return next((child for child in self.children if child.name == name), None)

    def findall(self, name: str) -> list[TagNode]:
        return [child for child in self.children if child.name == name]

    def iter(self) -> Iterator[TagNode]:
        yield self
        for child in self.children:
            yield from child.iter()
