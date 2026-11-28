"""One game file as a tree of elements, and one asset (cfg + optional ifo and fc)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .data_path import DataPath
from .element import Element


class FileType(str, Enum):
    CFG = "CFG"
    IFO = "IFO"
    FC = "FC"


class FloatStyle(str, Enum):
    SHORTEST = "SHORTEST"  # shortest float32 round-trip text, C++ to_chars style
    FIXED6 = "FIXED6"  # "%.6f"


@dataclass(frozen=True, slots=True)
class AssetDocument:
    file_type: FileType
    root: Element  # spec CFG_FILE / IFO_FILE / FC_FILE
    float_style: FloatStyle = FloatStyle.SHORTEST
    preamble: bytes = b""  # bytes before the first tag (e.g. a BOM), written back unchanged
    short_close: bool = False  # ifo only: the file closes tags with the generic </> (legacy files)


@dataclass(frozen=True, slots=True)
class ModelAsset:
    data_path: DataPath  # of the .cfg, relative to the game or mod root
    graphics: AssetDocument
    info: AssetDocument | None = None
    feedback: AssetDocument | None = None
