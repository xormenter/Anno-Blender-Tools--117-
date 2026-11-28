from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from ..domain.element import Value


class FieldKind(str, Enum):
    INT = "INT"
    FLOAT = "FLOAT"
    BOOL = "BOOL"
    STRING = "STRING"
    PATH = "PATH"
    VECTOR = "VECTOR"
    BINARY = "BINARY"
    REF = "REF"
    NAME_REF = "NAME_REF"
    HEADING = "HEADING"


class VectorStyle(str, Enum):
    NONE = "NONE"
    FLAT = "FLAT"  # <Position.x>1</Position.x><Position.y>…
    NESTED = "NESTED"  # <AABBMin><x>1</x><y>…</y></AABBMin>


@dataclass(frozen=True, slots=True)
class FieldSpec:
    key: str  # exact on-disk tag (base tag for FLAT vectors)
    kind: FieldKind
    components: tuple[str, ...] = ()  # VECTOR: ("x", "y", "z"), ("r", "g", "b"), ("xf", "zf")…
    vector_style: VectorStyle = VectorStyle.NONE
    optional: bool = True
    default: Value = None
    enum: str | None = None  # name in enums.json
    ref_list: str | None = None  # REF: list key in MAIN ("Models"); NAME_REF: target spec name ("FC_DUMMY")
    ref_id_field: str | None = None  # NAME_REF: sibling INT field that carries the target's Id
    path_role: str | None = None  # PATH: "rdm" | "cfg" | "texture" | "rdp" | "anim" | "other"
    bool_words: bool = False  # BOOL written as True/False
    help: str = ""
    min: float | None = None
    max: float | None = None
