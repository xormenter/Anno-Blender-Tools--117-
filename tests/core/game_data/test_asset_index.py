from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from anno117_tools.core.errors import MissingFileError, ReadError
from anno117_tools.core.game_data.asset_index import CACHE_VERSION, AssetIndex
from anno117_tools.core.game_data.asset_record import AssetRecord
from tools.dev_paths import FIXTURES_DIR

FIXTURES = FIXTURES_DIR / "game_data"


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
        json.dumps({"version": CACHE_VERSION, "size": -1, "mtime_ns": -1, "hash": "x", "records": []}), encoding="utf-8"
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
        "hash": "x",
        "records": [["not-a-number", "x", "y"]],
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


_XML = """<AssetList><Groups><Group><Assets>
<Asset><Template>A</Template><Values><Standard><GUID>1</GUID><Name>root</Name></Standard>
<Object><Variations><Item><Filename>a.cfg</Filename></Item><Item><Filename>a.cfg</Filename></Item>
<Item><Filename>b.cfg</Filename></Item></Variations></Object>
<Movement><RotationSpeed>90</RotationSpeed><SpotTurnRotationSpeed>30.5</SpotTurnRotationSpeed></Movement>
</Values></Asset>
<Asset><BaseAssetGUID>1</BaseAssetGUID><Template>A</Template><Values><Standard><GUID>2</GUID><Name>child</Name></Standard>
<Movement><RotationSpeed>45</RotationSpeed></Movement></Values></Asset>
<Asset><Template>A</Template><Values><Standard><GUID>3</GUID><Name>inner</Name><BaseAssetGUID>2</BaseAssetGUID></Standard>
</Values></Asset>
<Asset><BaseAssetGUID>5</BaseAssetGUID><Values><Standard><GUID>4</GUID><Name>loop4</Name></Standard></Values></Asset>
<Asset><BaseAssetGUID>4</BaseAssetGUID><Values><Standard><GUID>5</GUID><Name>loop5</Name></Standard></Values></Asset>
<Asset><BaseAssetGUID>1</BaseAssetGUID><Values><Standard><Name>noguid</Name></Standard></Values></Asset>
</Assets></Group></Groups></AssetList>"""


def _xml(tmp_path: Path) -> Path:
    path = tmp_path / "assets.xml"
    path.write_text(_XML, encoding="utf-8")
    return path


def test_records_hold_base_variations_and_speeds(tmp_path: Path) -> None:
    index = AssetIndex.build(_xml(tmp_path))
    assert len(index) == 5
    root = index.record(1)
    assert root is not None
    assert root.variations == ("a.cfg", "a.cfg", "b.cfg")
    assert (root.rotation_speed, root.spot_turn_speed, root.base_guid) == (90.0, 30.5, None)
    child = index.record(2)
    assert child is not None
    assert (child.base_guid, child.variations, child.spot_turn_speed) == (1, None, None)
    inner = index.record(3)
    assert inner is not None and inner.base_guid == 2
    assert index.record(99) is None


def test_resolve_walks_base_chain(tmp_path: Path) -> None:
    index = AssetIndex.build(_xml(tmp_path))
    resolved = index.resolve(3)
    assert resolved is not None
    assert resolved.name == "inner"
    assert resolved.variations == ("a.cfg", "a.cfg", "b.cfg")
    assert resolved.rotation_speed == 45.0
    assert resolved.spot_turn_speed == 30.5
    assert index.resolve(3) is resolved
    assert index.resolve(99) is None


def test_resolve_survives_cycle(tmp_path: Path) -> None:
    index = AssetIndex.build(_xml(tmp_path))
    resolved = index.resolve(4)
    assert resolved is not None and resolved.name == "loop4"


def test_overlay_wins_for_asset_and_base(tmp_path: Path) -> None:
    index = AssetIndex.build(_xml(tmp_path))
    overlay = {
        2: AssetRecord(guid=2, name="mod", base_guid=1, rotation_speed=10.0),
        1: AssetRecord(guid=1, name="root", variations=("x.cfg",)),
        77: AssetRecord(guid=77, name="new"),
    }
    resolved = index.resolve(3, overlay)
    assert resolved is not None
    assert resolved.rotation_speed == 10.0
    assert resolved.variations == ("x.cfg",)
    own = index.resolve(2, overlay)
    assert own is not None and own.name == "mod"
    new = index.resolve(77, overlay)
    assert new is not None and new.name == "new"
    plain = index.resolve(3)
    assert plain is not None and plain.rotation_speed == 45.0


def test_search_with_variations_uses_resolved(tmp_path: Path) -> None:
    index = AssetIndex.build(_xml(tmp_path))
    assert [g for g, _, _ in index.search("", with_variations=True)] == [1, 2, 3]


def test_search_templates_filter_applies_before_limit(tmp_path: Path) -> None:
    index = AssetIndex.build(_xml(tmp_path))
    assert [g for g, _, _ in index.search("", templates={"A"})] == [1, 2, 3]
    assert [g for g, _, _ in index.search("", limit=1, templates={"A"})] == [1]
    assert index.search("", templates={"B"}) == []


def _spy_build(monkeypatch: pytest.MonkeyPatch) -> list[Path]:
    calls: list[Path] = []
    original = AssetIndex.build

    def spy(assets_xml: Path) -> AssetIndex:
        calls.append(assets_xml)
        return original(assets_xml)

    monkeypatch.setattr(AssetIndex, "build", staticmethod(spy))
    return calls


def test_cache_hit_after_touch_without_rebuild(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = _xml(tmp_path)
    cache = tmp_path / "c.json"
    AssetIndex.load_or_build(source, cache)
    stat = source.stat()
    os.utime(source, ns=(stat.st_atime_ns, stat.st_mtime_ns + 5_000_000_000))
    calls = _spy_build(monkeypatch)
    index = AssetIndex.load_or_build(source, cache)
    assert calls == []
    assert index.name(2) == "child"
    assert json.loads(cache.read_text(encoding="utf-8"))["mtime_ns"] == source.stat().st_mtime_ns


def test_changed_content_rebuilds_and_force_rehashes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = _xml(tmp_path)
    cache = tmp_path / "c.json"
    AssetIndex.load_or_build(source, cache)
    calls = _spy_build(monkeypatch)
    AssetIndex.load_or_build(source, cache)
    assert calls == []
    stat = source.stat()
    source.write_text(_XML.replace("child", "kidzz"), encoding="utf-8")  # same size, same mtime restored
    os.utime(source, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    assert AssetIndex.load_or_build(source, cache).name(2) == "child"  # fast path trusts the stamp
    forced = AssetIndex.load_or_build(source, cache, force=True)
    assert len(calls) == 1
    assert forced.name(2) == "kidzz"
    source.write_text(_XML.replace("child", "other!"), encoding="utf-8")
    assert AssetIndex.load_or_build(source, cache).name(2) == "other!"
    assert len(calls) == 2
