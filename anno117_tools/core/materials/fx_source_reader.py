"""Reads ``.fx`` effect sources: ``MaterialRef`` lines with option lists, and (best effort) ``#include`` expansion."""

from __future__ import annotations

import logging
import posixpath
import re
from dataclasses import dataclass

from ..domain.data_path import DataPath
from ..errors import MissingFileError
from ..vfs.file_source import FileSource

log = logging.getLogger(__name__)

_COMMENTS = re.compile(r'"(?:[^"\\\n]|\\.)*"|//[^\n]*|/\*.*?\*/', re.S)
_MATERIAL_REF = re.compile(r"\bMaterialRef\s+(\w+)\s*(?:\[([^\]]*)\])?\s*;")
_INCLUDE = re.compile(r'^[ \t]*#include[ \t]+"([^"]+)"[^\n]*$', re.M)


@dataclass(frozen=True, slots=True)
class FxMaterialRef:
    """One ``MaterialRef Name[OPT, ...]`` line."""

    name: str
    options: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class FxEffect:
    """What the catalog needs from an effect: its material references (duplicates merged) and its includes."""

    material_refs: tuple[FxMaterialRef, ...]
    includes: tuple[str, ...]


def _strip_comments(text: str) -> str:
    return _COMMENTS.sub(lambda m: m.group() if m.group().startswith('"') else " ", text)


def read_effect(text: str) -> FxEffect:
    """Extract the ``MaterialRef`` lines (preprocessor blocks are ignored: all branches count) and includes."""
    clean = _strip_comments(text)
    refs: dict[str, list[str]] = {}
    for m in _MATERIAL_REF.finditer(clean):
        opts = refs.setdefault(m.group(1), [])
        raw = m.group(2) or ""
        for line in raw.splitlines():
            if line.lstrip().startswith("#"):
                continue
            for item in line.split(","):
                item = item.strip()
                if item and item not in opts:
                    opts.append(item)
    includes = tuple(m.group(1) for m in _INCLUDE.finditer(clean))
    return FxEffect(tuple(FxMaterialRef(n, tuple(o)) for n, o in refs.items()), includes)


def resolve_includes(text: str, fs: FileSource, base: DataPath, *, max_depth: int = 8) -> str:
    """Inline ``#include "x"`` directives (relative to ``base``, the folder of ``text``), best effort.

    Missing files and include cycles are logged and left as a comment line. For the dev tool only.
    """
    return _expand(text, fs, base, max_depth, ())


def _expand(text: str, fs: FileSource, base: DataPath, depth: int, stack: tuple[str, ...]) -> str:
    def repl(m: re.Match[str]) -> str:
        rel = m.group(1)
        path = DataPath.of(posixpath.normpath(posixpath.join(base.text, rel)))
        if depth <= 0 or path.key in stack:
            log.warning("include skipped (depth or cycle): %s", path)
            return f"// include skipped: {rel}"
        try:
            sub = fs.read(path).decode("latin-1")
        except MissingFileError:
            log.warning("include not found: %s", path)
            return f"// include not found: {rel}"
        return _expand(sub, fs, path.parent, depth - 1, (*stack, path.key))

    return _INCLUDE.sub(repl, text)
