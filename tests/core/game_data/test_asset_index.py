from __future__ import annotations

import json
from pathlib import Path

import pytest

from anno117_tools.core.errors import MissingFileError, ReadError
from anno117_tools.core.game_data.asset_index import CACHE_VERSION, AssetIndex

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "game_data"


def _small_index() -> AssetIndex:
    return AssetIndex.build(FIXTURES / "assets_small.xml")


def test_build_indexes_guid_name_and_template() -> None:
    index = _small_index()
    assert len(index) == 3
    assert index.name(1000212) == "Collectable Flotsam Water"
    assert index.template(1000212) == "Collectable"
    assert index.name(28573) == "RO| resolver fire 01"
    assert index.template(1001608) == "River"


def test_first_duplicate_wins_and_bad_or_missing_guids_are_skipped() -> None:
    index = _small_index()
    assert index.name(1000212) == "Collectable Flotsam Water"
    assert 0 not in index
    assert index.name(999) is None
    assert index.template(999) is None
    assert 1000212 in index
    assert "x" not in index


def test_search_is_case_insensitive_and_ordered_by_guid() -> None:
    index = _small_index()
    assert index.search("RIVER") == [(1001608, "River", "River")]
    assert [guid for guid, _, _ in index.search("")] == [28573, 1000212, 1001608]


def test_search_respects_limit_and_template_filter() -> None:
    index = _small_index()
    assert len(index.search("", limit=2)) == 2
    assert index.search("", limit=0) == []
    assert index.search("", template_filter="FeedbackActor") == [(28573, "RO| resolver fire 01", "FeedbackActor")]
    assert index.search("flotsam", template_filter="River") == []


def test_build_missing_file_raises_missing_file_error(tmp_path: Path) -> None:
    with pytest.raises(MissingFileError):
        AssetIndex.build(tmp_path / "assets.xml")


def test_build_invalid_xml_raises_read_error(tmp_path: Path) -> None:
    broken = tmp_path / "assets.xml"
    broken.write_text("<AssetList><Groups>", encoding="utf-8")
    with pytest.raises(ReadError):
        AssetIndex.build(broken)


def test_load_or_build_writes_cache_and_reuses_it(tmp_path: Path) -> None:
    cache = tmp_path / "cache" / "guid_index.json"
    first = AssetIndex.load_or_build(FIXTURES / "assets_small.xml", cache)
    assert cache.is_file()
    payload = json.loads(cache.read_text(encoding="utf-8"))
    assert payload["version"] == CACHE_VERSION
    second = AssetIndex.load_or_build(FIXTURES / "assets_small.xml", cache)
    assert second.name(28573) == first.name(28573) == "RO| resolver fire 01"
    assert len(second) == 3


def test_stale_cache_is_rebuilt(tmp_path: Path) -> None:
    source = tmp_path / "assets.xml"
    source.write_text((FIXTURES / "assets_small.xml").read_text(encoding="utf-8"), encoding="utf-8")
    cache = tmp_path / "guid_index.json"
    AssetIndex.load_or_build(source, cache)
    cache.write_text(
        json.dumps({"version": CACHE_VERSION, "size": -1, "mtime_ns": -1, "entries": []}), encoding="utf-8"
    )
    rebuilt = AssetIndex.load_or_build(source, cache)
    assert len(rebuilt) == 3


def test_corrupt_cache_is_rebuilt(tmp_path: Path) -> None:
    cache = tmp_path / "guid_index.json"
    cache.write_text("{not json", encoding="utf-8")
    index = AssetIndex.load_or_build(FIXTURES / "assets_small.xml", cache)
    assert len(index) == 3


def test_malformed_cache_rows_are_rebuilt(tmp_path: Path) -> None:
    source = FIXTURES / "assets_small.xml"
    cache = tmp_path / "guid_index.json"
    stat = source.stat()
    payload = {
        "version": CACHE_VERSION,
        "size": stat.st_size,
        "mtime_ns": stat.st_mtime_ns,
        "entries": [["not-a-number", "x", "y"]],
    }
    cache.write_text(json.dumps(payload), encoding="utf-8")
    assert len(AssetIndex.load_or_build(source, cache)) == 3


def test_unwritable_cache_does_not_fail(tmp_path: Path) -> None:
    blocker = tmp_path / "blocker"
    blocker.write_text("file, not a folder", encoding="utf-8")
    index = AssetIndex.load_or_build(FIXTURES / "assets_small.xml", blocker / "guid_index.json")
    assert len(index) == 3


def test_load_or_build_missing_source_raises(tmp_path: Path) -> None:
    with pytest.raises(MissingFileError):
        AssetIndex.load_or_build(tmp_path / "missing.xml", tmp_path / "cache.json")
