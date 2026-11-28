from __future__ import annotations

from pathlib import Path

import pytest

from anno117_tools.core.domain.data_path import DataPath
from anno117_tools.core.errors import MissingFileError
from anno117_tools.core.vfs.directory_source import DirectorySource
from anno117_tools.core.vfs.layered_file_system import LayeredFileSystem
from anno117_tools.core.vfs.memory_source import MemorySource


def _make_tree(root: Path) -> None:
    (root / "data" / "base" / "Graphics").mkdir(parents=True)
    (root / "data" / "base" / "Graphics" / "Model.cfg").write_bytes(b"<cfg/>")
    (root / "data" / "base" / "Graphics" / "Model.rdm").write_bytes(b"rdm")
    (root / "data" / "base" / "readme.txt").write_bytes(b"hi")


def test_directory_source_reads_case_insensitively(tmp_path: Path) -> None:
    _make_tree(tmp_path)
    source = DirectorySource(tmp_path, "game")
    assert source.exists(DataPath.of("data/base/graphics/model.cfg"))
    assert source.read(DataPath.of("DATA/BASE/GRAPHICS/MODEL.CFG")) == b"<cfg/>"
    assert source.stat(DataPath.of("data/base/readme.txt")).size == 2


def test_directory_source_missing_file_carries_path(tmp_path: Path) -> None:
    source = DirectorySource(tmp_path, "game")
    with pytest.raises(MissingFileError) as info:
        source.read(DataPath.of("data/nope.cfg"))
    assert info.value.path == "data/nope.cfg"
    assert not source.exists(DataPath.of("data/nope.cfg"))


def test_directory_source_rejects_parent_segments(tmp_path: Path) -> None:
    _make_tree(tmp_path)
    source = DirectorySource(tmp_path, "game")
    assert not source.exists(DataPath.of("data/../data/base/readme.txt"))


def test_directory_source_iter_files_filters_prefix_and_suffix(tmp_path: Path) -> None:
    _make_tree(tmp_path)
    source = DirectorySource(tmp_path, "game")
    cfgs = sorted(p.text for p in source.iter_files(suffix=".CFG"))
    assert cfgs == ["data/base/Graphics/Model.cfg"]
    everything = sorted(p.text for p in source.iter_files(DataPath.of("data/base")))
    assert everything == ["data/base/Graphics/Model.cfg", "data/base/Graphics/Model.rdm", "data/base/readme.txt"]
    assert list(source.iter_files(DataPath.of("data/missing"))) == []


def test_directory_source_real_path_is_absolute(tmp_path: Path) -> None:
    _make_tree(tmp_path)
    source = DirectorySource(tmp_path, "game")
    real = source.real_path(DataPath.of("data/base/readme.txt"))
    assert real.is_absolute()
    assert real.read_bytes() == b"hi"
    with pytest.raises(MissingFileError):
        source.real_path(DataPath.of("data/base/none.txt"))


def test_memory_source_read_write_and_iterate() -> None:
    source = MemorySource({"Data/A.cfg": b"a", "data/sub/B.CFG": b"bb"})
    assert source.read(DataPath.of("data/a.cfg")) == b"a"
    assert source.stat(DataPath.of("data/sub/b.cfg")).size == 2
    source.write(DataPath.of("data/c.ifo"), b"ccc")
    assert [p.text for p in source.iter_files(suffix=".cfg")] == ["Data/A.cfg", "data/sub/B.CFG"]
    assert [p.text for p in source.iter_files(DataPath.of("data/sub"))] == ["data/sub/B.CFG"]
    assert source.real_path(DataPath.of("data/a.cfg")) is None
    with pytest.raises(MissingFileError) as info:
        source.read(DataPath.of("data/zzz.cfg"))
    assert info.value.path == "data/zzz.cfg"
    with pytest.raises(MissingFileError):
        source.stat(DataPath.of("data/zzz.cfg"))
    with pytest.raises(MissingFileError):
        source.real_path(DataPath.of("data/zzz.cfg"))


def test_layered_first_source_wins(tmp_path: Path) -> None:
    _make_tree(tmp_path)
    game = DirectorySource(tmp_path, "game")
    mod = MemorySource({"data/base/graphics/model.cfg": b"mod", "data/new.cfg": b"new"}, name="mod")
    layered = LayeredFileSystem([mod, game])
    assert layered.read(DataPath.of("data/base/Graphics/Model.cfg")) == b"mod"
    assert layered.read(DataPath.of("data/base/readme.txt")) == b"hi"
    source = layered.which(DataPath.of("data/base/graphics/model.cfg"))
    assert source is mod
    assert layered.which(DataPath.of("data/absent.cfg")) is None
    assert layered.sources == (mod, game)
    assert layered.name == "layered"
    paths = [p.key for p in layered.iter_files(suffix=".cfg")]
    assert sorted(paths) == ["data/base/graphics/model.cfg", "data/new.cfg"]
    assert layered.real_path(DataPath.of("data/base/readme.txt")) is not None
    assert layered.real_path(DataPath.of("data/new.cfg")) is None


def test_layered_missing_file_raises_with_path(tmp_path: Path) -> None:
    layered = LayeredFileSystem([DirectorySource(tmp_path, "game")])
    with pytest.raises(MissingFileError) as info:
        layered.read(DataPath.of("data/x.cfg"))
    assert info.value.path == "data/x.cfg"
    with pytest.raises(MissingFileError):
        layered.stat(DataPath.of("data/x.cfg"))
    with pytest.raises(MissingFileError):
        layered.real_path(DataPath.of("data/x.cfg"))
    assert not layered.exists(DataPath.of("data/x.cfg"))
