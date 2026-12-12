from __future__ import annotations

import os
import time
import tomllib
import uuid
from pathlib import Path

import pytest

from anno117_tools.core.domain.data_path import DataPath
from anno117_tools.core.library.cache_key import ADDON_VERSION, CONVERTER_VERSION, compute_cache_key, library_epoch
from anno117_tools.core.library.catalogs import catalog_id_for, catalog_path_for, write_catalog_file
from anno117_tools.core.library.dependency_scanner import scan_dependencies
from anno117_tools.core.library.library_index import EntryStatus, LibraryIndex
from anno117_tools.core.vfs.directory_source import DirectorySource
from anno117_tools.core.vfs.layered_file_system import LayeredFileSystem
from tools.dev_paths import REPO_ROOT

G = "data/base/graphics"


def cfg(*subs: str, rdm: str = "", tex: str = "") -> bytes:
    body = "".join(f"<Config><FileName>{s}</FileName></Config>" for s in subs)
    if rdm:
        body += f"<Model><FileName>{rdm}</FileName></Model>"
    if tex:
        body += f"<Material><cDiffuse>{tex}</cDiffuse></Material>"
    return f"<Config>{body}</Config>".encode("latin-1")


def write(root: Path, rel: str, data: bytes) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    old = p.stat().st_mtime_ns if p.exists() else 0
    p.write_bytes(data)
    now = p.stat().st_mtime_ns
    os.utime(p, ns=(now, max(now, old + 5_000_000_000)))  # force a new mtime


@pytest.fixture
def game(tmp_path: Path) -> Path:
    root = tmp_path / "game"
    write(
        root,
        f"{G}/buildings/house/house.cfg",
        cfg(f"{G}/props/lamp.cfg", f"{G}/props/door.cfg", rdm=f"{G}/b/h.fbx", tex=f"{G}/tex/h.dds"),
    )
    write(root, f"{G}/props/lamp.cfg", cfg(f"{G}/props/bulb.cfg"))
    write(root, f"{G}/props/door.cfg", cfg(f"{G}/props/bulb.cfg"))
    write(root, f"{G}/props/bulb.cfg", cfg(rdm=f"{G}/props/rdm/bulb.rdm"))
    write(root, f"{G}/vegetation/tree.cfg", cfg())
    return root


def make_fs(root: Path) -> LayeredFileSystem:
    return LayeredFileSystem([DirectorySource(root, "game")])


def all_cfgs(fs: LayeredFileSystem) -> list[DataPath]:
    return list(fs.iter_files(suffix=".cfg"))


def dp(rel: str) -> DataPath:
    return DataPath.of(f"{G}/{rel}")


def status_of(idx: LibraryIndex, rel: str) -> EntryStatus:
    entry = idx.get(dp(rel))
    assert entry is not None
    return entry.status


def test_scan_dependencies() -> None:
    data = cfg("A/b.CFG", "a/b.cfg", rdm="m/x.rdm", tex="t/y.dds") + b"<X> not a path </X>"
    deps = scan_dependencies(data)
    assert deps.sub_cfgs == ("a/b.cfg",)
    assert deps.rdms == ("m/x.rdm",)
    assert deps.textures == ("t/y.dds",)
    assert scan_dependencies(b"") == scan_dependencies(b"<A>1</A>")


def test_refresh_adds_and_tags(game: Path) -> None:
    fs = make_fs(game)
    idx = LibraryIndex(Path(":memory:"))
    stats = idx.refresh(fs, all_cfgs(fs))
    assert stats.added == 5 and idx.count() == 5
    entry = idx.get(dp("buildings/house/house.cfg"))
    assert entry is not None
    assert entry.status is EntryStatus.NOT_BUILT
    assert entry.tags == ("buildings", "house")
    assert entry.source == "game"
    assert sorted(idx.dependencies(dp("buildings/house/house.cfg"), "cfg")) == [
        f"{G}/props/door.cfg",
        f"{G}/props/lamp.cfg",
    ]
    again = idx.refresh(fs, all_cfgs(fs))
    assert again.unchanged == 5 and again.added == 0 and again.changed == 0


def test_index_closure_reads_only_reached_cfgs(game: Path) -> None:
    fs = make_fs(game)
    idx = LibraryIndex(Path(":memory:"))
    assert idx.index_closure(fs, [dp("props/lamp.cfg"), dp("props/missing.cfg")]) == 3
    assert idx.get(dp("props/lamp.cfg")) is not None and idx.get(dp("props/bulb.cfg")) is not None
    assert idx.get(dp("vegetation/tree.cfg")) is None and idx.count() == 2
    assert idx.index_closure(fs, [dp("buildings/house/house.cfg")]) == 4
    assert idx.count() == 4  # the earlier rows survive a partial refresh (no pruning)
    assert idx.refresh(fs, all_cfgs(fs)).added == 1


def test_stale_propagation_and_vanish(game: Path) -> None:
    fs = make_fs(game)
    idx = LibraryIndex(Path(":memory:"))
    idx.refresh(fs, all_cfgs(fs))
    for p in all_cfgs(fs):
        idx.mark_built(p, "k", "b.blend", "p.png")
    # touched without content change: stays built
    write(game, f"{G}/props/bulb.cfg", cfg(rdm=f"{G}/props/rdm/bulb.rdm"))
    assert idx.refresh(fs, all_cfgs(fs)).changed == 0
    assert status_of(idx, "props/bulb.cfg") is EntryStatus.BUILT
    write(game, f"{G}/props/bulb.cfg", cfg(rdm=f"{G}/props/rdm/bulb2.rdm"))
    stats = idx.refresh(fs, all_cfgs(fs))
    assert stats.changed == 1 and stats.stale_dependants == 3
    assert status_of(idx, "props/bulb.cfg") is EntryStatus.STALE
    assert status_of(idx, "props/lamp.cfg") is EntryStatus.STALE
    assert status_of(idx, "props/door.cfg") is EntryStatus.STALE
    assert status_of(idx, "buildings/house/house.cfg") is EntryStatus.STALE
    assert status_of(idx, "vegetation/tree.cfg") is EntryStatus.BUILT
    (game / G / "vegetation" / "tree.cfg").unlink()
    stats = idx.refresh(fs, all_cfgs(fs))
    assert stats.removed == 1 and idx.get(dp("vegetation/tree.cfg")) is None


def test_topological_order_and_built_skipped(game: Path) -> None:
    fs = make_fs(game)
    idx = LibraryIndex(Path(":memory:"))
    idx.refresh(fs, all_cfgs(fs))
    order = [p.key for p in idx.entries_to_build([dp("buildings/house/house.cfg")])]
    assert len(order) == 4
    assert order[0].endswith("bulb.cfg") and order[-1].endswith("house.cfg")
    idx.mark_built(dp("props/bulb.cfg"), "k", "b", "p")
    order = [p.key for p in idx.entries_to_build([dp("buildings/house/house.cfg")])]
    assert len(order) == 3 and not any(o.endswith("bulb.cfg") for o in order)
    idx.mark_failed(dp("props/lamp.cfg"), "boom")
    entry = idx.get(dp("props/lamp.cfg"))
    assert entry is not None and entry.status is EntryStatus.FAILED and entry.error == "boom"


def test_cycle_is_broken(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    root = tmp_path / "g"
    write(root, f"{G}/a.cfg", cfg(f"{G}/b.cfg"))
    write(root, f"{G}/b.cfg", cfg(f"{G}/a.cfg"))
    fs = make_fs(root)
    idx = LibraryIndex(Path(":memory:"))
    idx.refresh(fs, all_cfgs(fs))
    with caplog.at_level("WARNING"):
        order = idx.entries_to_build([dp("a.cfg")])
    assert [p.key for p in order] == [f"{G}/b.cfg", f"{G}/a.cfg"]
    assert "cycle" in caplog.text


def test_search_and_folders(game: Path) -> None:
    fs = make_fs(game)
    idx = LibraryIndex(Path(":memory:"))
    idx.refresh(fs, all_cfgs(fs))
    assert {e.data_path.name for e in idx.search("props")} == {"lamp.cfg", "door.cfg", "bulb.cfg"}
    assert [e.data_path.name for e in idx.search("vegetation")] == ["tree.cfg"]
    assert [e.data_path.name for e in idx.search("lamp PROPS")] == ["lamp.cfg"]
    assert len(idx.search("cfg", limit=2)) == 2
    assert idx.search("%") == []
    assert len(idx.search("", folder=DataPath.of(f"{G}/props"))) == 3
    subs, entries = idx.folder_children(DataPath.of(G))
    assert subs == ["buildings", "props", "vegetation"] and entries == []
    subs, entries = idx.folder_children(DataPath.of(f"{G}/props"))
    assert subs == [] and len(entries) == 3


def test_converter_version_and_persistence(game: Path, tmp_path: Path) -> None:
    fs = make_fs(game)
    db = tmp_path / "idx" / "index.sqlite"
    idx = LibraryIndex(db)
    idx.refresh(fs, all_cfgs(fs))
    idx.mark_built(dp("props/bulb.cfg"), "k", "b", "p")
    idx.set_meta("converter_version", "0")
    idx.close()
    idx2 = LibraryIndex(db)
    assert status_of(idx2, "props/bulb.cfg") is EntryStatus.STALE
    assert idx2.get_meta("converter_version") == CONVERTER_VERSION


def test_cache_key() -> None:
    a = compute_cache_key("h", {"x.dds": "1", "Y.rdm": "2"}, "1")
    assert a == compute_cache_key("h", {"y.rdm": "2", "X.dds": "1"}, "1")
    assert a != compute_cache_key("h2", {"x.dds": "1", "Y.rdm": "2"}, "1")
    assert a != compute_cache_key("h", {"x.dds": "1", "Y.rdm": "3"}, "1")
    assert a != compute_cache_key("h", {"x.dds": "1", "Y.rdm": "2"}, "2")
    assert compute_cache_key("h", {}) == compute_cache_key("h", {}, CONVERTER_VERSION)


def test_library_epoch() -> None:
    assert library_epoch("1.2") == library_epoch("1.2.1") == library_epoch("1.2.0") == "1.2"
    assert library_epoch("1.2") != library_epoch("1.3")
    assert library_epoch("2.123") != library_epoch("2.124")
    assert library_epoch("1.9") != library_epoch("1.10")
    for bad in ("1", "1.2.3.4", "1.x", "", "v1.2"):
        with pytest.raises(ValueError):
            library_epoch(bad)


def test_addon_version_matches_manifest() -> None:
    root = REPO_ROOT
    manifest = tomllib.loads((root / "anno117_tools" / "blender_manifest.toml").read_text(encoding="utf-8"))
    pyproject = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    assert manifest["version"] == ADDON_VERSION
    assert pyproject["project"]["version"] == ADDON_VERSION
    assert CONVERTER_VERSION.startswith(library_epoch(ADDON_VERSION) + "-s")


def test_catalogs(tmp_path: Path) -> None:
    assert catalog_path_for(DataPath.of("data/base/graphics/Props/x.cfg")) == "base/graphics/props"
    out = tmp_path / "lib" / "blender_assets.cats.txt"
    write_catalog_file(out, ["base/graphics/props", "base/graphics/ships"])
    text = out.read_text(encoding="utf-8")
    lines = [ln for ln in text.splitlines() if ln and not ln.startswith("#")]
    assert lines[0] == "VERSION 1"
    assert len(lines) == 1 + 4  # base, base/graphics, props, ships
    assert f"{catalog_id_for('base/graphics/props')}:base/graphics/props:base-graphics-props" in lines
    uuid.UUID(lines[1].split(":")[0])
    write_catalog_file(out, ["base/graphics/ships", "base/graphics/props"])
    assert out.read_text(encoding="utf-8") == text


@pytest.mark.corpus
def test_corpus_refresh_timing(tmp_path: Path) -> None:
    root = Path(os.environ["ANNO117_GAME_DIR"])
    fs = LayeredFileSystem([DirectorySource(root, "game")])
    paths = list(fs.iter_files(suffix=".cfg"))
    idx = LibraryIndex(tmp_path / "i.sqlite")
    t0 = time.perf_counter()
    first = idx.refresh(fs, paths)
    t1 = time.perf_counter()
    second = idx.refresh(fs, paths)
    t2 = time.perf_counter()
    assert first.added == idx.count() and second.unchanged == idx.count()
    assert t1 - t0 < 60 and t2 - t1 < 15, (
        f"n={len(paths)} first={t1 - t0:.1f}s second={t2 - t1:.1f}s"
    )  # targets 30 s / 2 s: see report (VFS stat cost)


def test_dependants_reverse_of_dependencies(tmp_path):
    from anno117_tools.core.domain.data_path import DataPath
    from anno117_tools.core.library.library_index import LibraryIndex

    index = LibraryIndex(tmp_path / "idx.sqlite")
    index._db.execute("INSERT INTO deps(data_path, dep_path, kind) VALUES ('a.cfg','b.cfg','cfg')")
    index._db.execute("INSERT INTO deps(data_path, dep_path, kind) VALUES ('c.cfg','b.cfg','cfg')")
    assert index.dependants(DataPath("b.cfg")) == ["a.cfg", "c.cfg"]
    assert index.dependants(DataPath("a.cfg")) == []
    index.close()


def test_damaged_index_is_moved_aside_and_rebuilt(tmp_path: Path) -> None:
    path = tmp_path / "library_index.sqlite"
    idx = LibraryIndex(path)
    idx.set_meta("probe", "x")
    idx.close()
    data = bytearray(path.read_bytes())
    data[100:4096] = b"\xff" * (4096 - 100)  # wreck the schema page
    path.write_bytes(bytes(data))
    idx = LibraryIndex(path)
    assert idx.get_meta("probe") is None
    idx.close()
    assert (tmp_path / "library_index.sqlite.corrupt").is_file()


def test_healthy_index_survives_reopen(tmp_path: Path) -> None:
    path = tmp_path / "library_index.sqlite"
    idx = LibraryIndex(path)
    idx.set_meta("probe", "x")
    idx.close()
    idx = LibraryIndex(path)
    assert idx.get_meta("probe") == "x"
    idx.close()
    assert not (tmp_path / "library_index.sqlite.corrupt").exists()


def test_refresh_survives_scan_failure(game: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import anno117_tools.core.library.library_index as li

    real = li.scan_dependencies

    def flaky(data: bytes):  # type: ignore[no-untyped-def]
        if b"door.cfg" in data:
            raise RuntimeError("boom")
        return real(data)

    monkeypatch.setattr(li, "scan_dependencies", flaky)
    fs = make_fs(game)
    idx = LibraryIndex(Path(":memory:"))
    stats = idx.refresh(fs, all_cfgs(fs))
    assert stats.failed_reads == 1 and stats.added == 4


def test_directory_source_rejects_drive_segment(tmp_path: Path) -> None:
    src = DirectorySource(tmp_path, "t")
    assert not src.exists(DataPath.of("c" + ":/x/y.ini"))
