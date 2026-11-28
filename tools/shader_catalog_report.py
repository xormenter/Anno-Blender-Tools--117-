"""Print the shader catalog of a game folder: per shader effect, descriptions, parameter count, unresolved refs.

Usage: python tools/shader_catalog_report.py --game "D:\\Anno-Modding\\Anno 117"
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Iterator
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from anno117_tools.core.domain.data_path import DataPath
from anno117_tools.core.errors import MissingFileError
from anno117_tools.core.materials.shader_catalog import ShaderCatalog
from anno117_tools.core.vfs.file_source import FileStat


class _DiskSource:
    """Minimal read-only FileSource over a folder (the real DirectorySource is T03)."""

    name = "disk"

    def __init__(self, root: Path) -> None:
        self.root = root

    def exists(self, path: DataPath) -> bool:
        return (self.root / path.text).is_file()

    def read(self, path: DataPath) -> bytes:
        try:
            return (self.root / path.text).read_bytes()
        except OSError as exc:
            raise MissingFileError("missing", path=path.text) from exc

    def stat(self, path: DataPath) -> FileStat:
        st = (self.root / path.text).stat()
        return FileStat(st.st_size, st.st_mtime_ns)

    def iter_files(self, prefix: DataPath | None = None, suffix: str = "") -> Iterator[DataPath]:
        base = self.root / (prefix.text if prefix else "")
        for p in sorted(base.rglob("*")):
            if p.is_file() and p.name.lower().endswith(suffix.lower()):
                yield DataPath.of(p.relative_to(self.root).as_posix())

    def real_path(self, path: DataPath) -> Path | None:
        return self.root / path.text


def main() -> int:
    """Entry point."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--game", required=True, type=Path, help="game folder containing data/shaders")
    args = ap.parse_args()
    cat = ShaderCatalog.build(_DiskSource(args.game))
    out = sys.stdout.write
    total = 0
    for sid in cat.shader_ids():
        s = cat.shader(sid)
        if s is None:
            continue
        descs = ", ".join(f"{d.name}[{len(o)} opts]" for d, o in s.descriptions)
        n = len(s.all_params())
        total += n
        out(f"{sid:3d} {s.effect:28s} params={n:4d} sections={len(s.headings()):3d} descriptions: {descs}\n")
    unresolved = cat.unresolved_refs()
    out(f"shaders={len(cat.shader_ids())} total_params={total} unresolved_refs={len(unresolved)}\n")
    for sid, name in unresolved:
        out(f"  UNRESOLVED shader {sid}: MaterialRef {name}\n")
    return 1 if unresolved else 0


if __name__ == "__main__":
    raise SystemExit(main())
