from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from anno117_tools.core.domain.data_path import DataPath
from anno117_tools.core.errors import MissingFileError
from anno117_tools.core.vfs.file_source import FileStat
from tools.dev_paths import FIXTURES_DIR

FIXTURES = FIXTURES_DIR / "materials"


class DictSource:
    """Tiny in-memory FileSource stub."""

    name = "dict"

    def __init__(self, files: dict[str, bytes]) -> None:
        self.files = {DataPath.of(k).key: (DataPath.of(k), v) for k, v in files.items()}

    def exists(self, path: DataPath) -> bool:
        return path.key in self.files

    def read(self, path: DataPath) -> bytes:
        if path.key not in self.files:
            raise MissingFileError("missing", path=path.text)
        return self.files[path.key][1]

    def stat(self, path: DataPath) -> FileStat:
        return FileStat(len(self.read(path)), 0)

    def iter_files(self, prefix: DataPath | None = None, suffix: str = "") -> Iterator[DataPath]:
        for key, (path, _) in sorted(self.files.items()):
            if prefix is not None and not key.startswith(prefix.key + "/"):
                continue
            if suffix and not key.endswith(suffix.lower()):
                continue
            yield path

    def real_path(self, path: DataPath) -> Path | None:
        return None


class DiskSource(DictSource):
    """Reads a real folder (corpus tests only)."""

    name = "disk"

    def __init__(self, root: Path) -> None:
        super().__init__({})
        self.root = root

    def exists(self, path: DataPath) -> bool:
        return (self.root / path.text).is_file()

    def read(self, path: DataPath) -> bytes:
        try:
            return (self.root / path.text).read_bytes()
        except OSError as exc:
            raise MissingFileError("missing", path=path.text) from exc

    def iter_files(self, prefix: DataPath | None = None, suffix: str = "") -> Iterator[DataPath]:
        base = self.root / (prefix.text if prefix else "")
        for p in sorted(base.rglob("*")):
            if p.is_file() and p.name.lower().endswith(suffix.lower()):
                yield DataPath.of(p.relative_to(self.root).as_posix())


def fixture_text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")
