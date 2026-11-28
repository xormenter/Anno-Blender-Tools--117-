from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

from anno117_tools.core.domain.data_path import DataPath
from anno117_tools.core.vfs.directory_source import DirectorySource
from anno117_tools.core.vfs.file_index import FileIndex


def _make_tree(root: Path) -> None:
    (root / "data" / "base" / "graphics").mkdir(parents=True)
    (root / "data" / "base" / "graphics" / "a.cfg").write_bytes(b"a")
    (root / "data" / "base" / "graphics" / "b.CFG").write_bytes(b"b")
    (root / "data" / "base" / "b.txt").write_bytes(b"t")
    (root / "shared").mkdir()


def test_index_contains_count_and_suffix(tmp_path: Path) -> None:
    _make_tree(tmp_path / "game")
    index = FileIndex.load_or_build(DirectorySource(tmp_path / "game", "game"), tmp_path / "cache" / "index.json")
    assert index.count == 3
    assert "data/base/GRAPHICS/a.cfg" in index
    assert DataPath.of("data/base/b.txt") in index
    assert "data/missing.cfg" not in index
    assert 42 not in index
    assert [p.text for p in index.paths(".cfg")] == ["data/base/graphics/a.cfg", "data/base/graphics/b.CFG"]


def test_index_reload_uses_cache(tmp_path: Path) -> None:
    _make_tree(tmp_path / "game")
    cache_file = tmp_path / "cache" / "index.json"
    source = DirectorySource(tmp_path / "game", "game")
    FileIndex.load_or_build(source, cache_file)
    # Tamper with the cached list: a reload with unchanged folders must return the cached content.
    payload = cache_file.read_text(encoding="utf-8").replace("data/base/b.txt", "data/base/cached_only.txt")
    cache_file.write_text(payload, encoding="utf-8")
    reloaded = FileIndex.load_or_build(source, cache_file)
    assert "data/base/cached_only.txt" in reloaded
    assert "data/base/b.txt" not in reloaded


def test_index_rebuilds_when_data_folder_changes(tmp_path: Path) -> None:
    _make_tree(tmp_path / "game")
    cache_file = tmp_path / "cache" / "index.json"
    source = DirectorySource(tmp_path / "game", "game")
    FileIndex.load_or_build(source, cache_file)
    new_folder = tmp_path / "game" / "data" / "dlc01"
    new_folder.mkdir()
    (new_folder / "new.cfg").write_bytes(b"n")
    later = time.time() + 5
    os.utime(tmp_path / "game" / "data", (later, later))
    rebuilt = FileIndex.load_or_build(source, cache_file)
    assert "data/dlc01/new.cfg" in rebuilt


def test_index_ignores_corrupt_cache(tmp_path: Path) -> None:
    _make_tree(tmp_path / "game")
    cache_file = tmp_path / "cache" / "index.json"
    cache_file.parent.mkdir(parents=True)
    cache_file.write_text("{not json", encoding="utf-8")
    index = FileIndex.load_or_build(DirectorySource(tmp_path / "game", "game"), cache_file)
    assert index.count == 3
    assert "data/base/b.txt" in FileIndex.load_or_build(DirectorySource(tmp_path / "game", "game"), cache_file)


def test_index_malformed_cache_payload_is_rebuilt(tmp_path: Path) -> None:
    _make_tree(tmp_path / "game")
    cache_file = tmp_path / "index.json"
    cache_file.write_text('["not", "a", "dict"]', encoding="utf-8")
    assert FileIndex.load_or_build(DirectorySource(tmp_path / "game", "game"), cache_file).count == 3
    cache_file.write_text('{"fingerprint": {}, "paths": [1, 2]}', encoding="utf-8")
    assert FileIndex.load_or_build(DirectorySource(tmp_path / "game", "game"), cache_file).count == 3


def test_index_direct_construction_drops_duplicates() -> None:
    index = FileIndex([DataPath.of("data/A.cfg"), DataPath.of("data/a.cfg"), DataPath.of("data/b.cfg")])
    assert index.count == 2
    assert index.paths() == [DataPath.of("data/A.cfg"), DataPath.of("data/b.cfg")]


@pytest.mark.corpus
def test_index_on_game_folder_finds_cfgs(tmp_path: Path) -> None:
    game_dir = os.environ["ANNO117_GAME_DIR"]
    cache_file = tmp_path / "index.json"
    source = DirectorySource(Path(game_dir), "game")
    first = FileIndex.load_or_build(source, cache_file)
    assert len(first.paths(".cfg")) > 19000
    second = FileIndex.load_or_build(source, cache_file)
    assert second.count == first.count
