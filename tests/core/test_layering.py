"""vendor may only be imported from three geometry modules (import-linter cannot express this cheaply)."""

from __future__ import annotations

import re
from pathlib import Path

PKG = Path(__file__).resolve().parents[2] / "anno117_tools"
ALLOWED = {
    "core/geometry/animation_writer.py",
    "core/geometry/rdm_mesh_reader.py",
    "core/geometry/rdm_mesh_writer.py",
    "core/geometry/vertex_format.py",
}
PATTERN = re.compile(r"^\s*(?:from\s+\S*vendor\S*\s+import|import\s+\S*vendor\b)", re.MULTILINE)


def test_vendor_imports_are_restricted() -> None:
    offenders = []
    for file in PKG.rglob("*.py"):
        rel = file.relative_to(PKG).as_posix()
        if rel.startswith("vendor/") or rel in ALLOWED:
            continue
        if PATTERN.search(file.read_text(encoding="utf-8")):
            offenders.append(rel)
    assert offenders == []
