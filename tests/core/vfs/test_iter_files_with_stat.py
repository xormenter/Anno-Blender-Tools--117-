from __future__ import annotations

from pathlib import Path

from anno117_tools.core.domain.data_path import DataPath
from anno117_tools.core.vfs.directory_source import DirectorySource
from anno117_tools.core.vfs.layered_file_system import LayeredFileSystem
from anno117_tools.core.vfs.memory_source import MemorySource


def test_iter_files_with_stat_matches_stat(tmp_path: Path) -> None:
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "x.cfg").write_bytes(b"123")
    (tmp_path / "y.txt").write_bytes(b"1")
    fs = LayeredFileSystem([MemorySource({"a/x.cfg": b"zz", "m.cfg": b"q"}), DirectorySource(tmp_path, "d")])
    got = {p.key: s for p, s in fs.iter_files_with_stat(None, ".cfg")}
    assert set(got) == {"a/x.cfg", "m.cfg"}
    for key, info in got.items():
        assert info == fs.stat(DataPath.of(key))
