"""Description and construction of RDM vertex layouts (``P4h_N4b_G4b_B4b_T2h`` ...)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from ...vendor.annotoolbox_formats import rdmlayout
from ...vendor.annotoolbox_formats.rdmread import LETTERS, SVertexElement
from ..errors import UnsupportedError

_USAGE_WORDS: dict[str, tuple[str, str]] = {
    "P": ("positions", "position"),
    "N": ("normals", "normal"),
    "G": ("tangents", "tangent"),
    "B": ("bitangents", "bitangent"),
    "T": ("UV sets", "UV set"),
    "C": ("colour sets", "colour set"),
    "W": ("weights", "weight"),
    "I": ("bone indices", "bone index"),
}
_KIND_WORDS: dict[str, str] = {"h": "half", "f": "float", "b": "byte", "c": "cloth byte", "s": "short"}

# The 12 formats of R1 section 1 (vanilla 117 files).
KNOWN_FORMATS: tuple[str, ...] = (
    "P4h",
    "P4h_N4b_G4b_B4b_T2h",
    "P4h_N4b_G4b_B4b_T2h_C4b",
    "P4h_N4b_G4b_B4b_T2h_C4b_C4b",
    "P4h_N4b_G4b_B4b_T2h_I4b",
    "P4h_N4b_G4b_B4b_T2h_I4b_W4b",
    "P4h_N4b_T2h_C4b",
    "P3f_N3f_G3f_B3f_T2f_C4c",
    "P3f_N3f_G3f_B3f_T2f_T2f_C4c",
    "P3f_N4b_G4b_B4b_T2f_T2f_C4b",
    "P3f_N4b_G4b_B4b_T2f_T2f_C4h",
    "P3f_N4b_G4b_B4b_T2h_I4b_W4b",
)


@dataclass(frozen=True, slots=True)
class VertexElement:
    """One element of a vertex: usage letter, component count, kind letter, byte offset and byte size."""

    usage: str
    count: int
    kind: str
    offset: int
    size: int

    @property
    def code(self) -> str:
        """The element's name, e.g. ``N4b``."""
        return f"{self.usage}{self.count}{self.kind}"


@dataclass(frozen=True, slots=True)
class VertexFormat:
    """A vertex layout: its name, elements (with offsets) and stride in bytes."""

    name: str
    elements: tuple[VertexElement, ...]
    stride: int

    @staticmethod
    def parse(name: str) -> VertexFormat:
        """Parse a layout name; anything that is not a valid layout raises ``UnsupportedError``."""
        try:
            vendor = rdmlayout.parse(name)
        except (rdmlayout.CLayoutError, KeyError) as exc:
            raise UnsupportedError(f"unsupported vertex format {name!r}: {exc}") from exc
        return VertexFormat.from_vendor(vendor)

    @staticmethod
    def from_vendor(elements: Iterable[SVertexElement]) -> VertexFormat:
        """Build from vendored ``SVertexElement`` records (as read from a file)."""
        out: list[VertexElement] = []
        offset = 0
        for e in elements:
            if e.usage >= len(LETTERS):
                raise UnsupportedError(f"unknown vertex element usage {e.usage}")
            code = e.code
            if code[-1] == "?":
                raise UnsupportedError(f"unknown vertex element type {e.type}")
            out.append(VertexElement(code[0], e.count if e.type != 5 else 4, code[-1], offset, e.size))
            offset += e.size
        name = "_".join(x.code for x in out)
        return VertexFormat(name, tuple(out), offset)

    def describe(self) -> str:
        """Human text, e.g. ``positions half, normals byte, 1 UV set, 4 weights/vertex``."""
        parts: list[str] = []
        for usage in LETTERS:
            els = [e for e in self.elements if e.usage == usage]
            if not els:
                continue
            plural, single = _USAGE_WORDS[usage]
            kind = _KIND_WORDS.get(els[0].kind, els[0].kind)
            if usage in "TC":
                parts.append(f"{len(els)} {single if len(els) == 1 else plural}")
            elif usage in "WI":
                parts.append(f"{els[0].count} {plural}/vertex")
            else:
                parts.append(f"{plural} {kind}")
        return ", ".join(parts)

    def has(self, usage: str) -> bool:
        """Whether any element has this usage letter."""
        return self.count(usage) > 0

    def count(self, usage: str) -> int:
        """Number of elements with this usage letter (UV sets, colour sets)."""
        return sum(1 for e in self.elements if e.usage == usage)

    def to_vendor(self) -> tuple[SVertexElement, ...]:
        """The vendored element records for the writer."""
        return rdmlayout.parse(self.name)
