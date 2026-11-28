from __future__ import annotations

import logging

import pytest
from codec_fixtures import REG, TWO_MAINS, lines

from anno117_tools.core.codecs import asset_reader
from anno117_tools.core.codecs.asset_reader import asset_files, read_asset
from anno117_tools.core.domain.data_path import DataPath
from anno117_tools.core.errors import MissingFileError
from anno117_tools.core.validation.issue import Issue
from anno117_tools.core.vfs.memory_source import MemorySource

IFO = b"<Height>1.5</Height>"
FC = lines("<DummyRoot><Dummies><i><Name>door</Name>", "</i>", "</Dummies>", "</DummyRoot>")


def test_all_parts() -> None:
    fs = MemorySource({"data/x/a.cfg": TWO_MAINS, "data/x/a.ifo": IFO, "data/x/a.fc": FC, "data/x/a.cf7": b"junk"})
    asset = read_asset(fs, DataPath.of("data/x/a.cfg"), REG)
    assert asset.info is not None and asset.feedback is not None
    files = asset_files(asset, REG)
    assert files == {
        DataPath.of("data/x/a.cfg"): TWO_MAINS,
        DataPath.of("data/x/a.ifo"): IFO,
        DataPath.of("data/x/a.fc"): FC,
    }


def test_cfg_only() -> None:
    asset = read_asset(MemorySource({"a.cfg": TWO_MAINS}), DataPath.of("a.cfg"), REG)
    assert asset.info is None and asset.feedback is None
    assert list(asset_files(asset, REG)) == [DataPath.of("a.cfg")]


def test_missing_cfg_raises() -> None:
    with pytest.raises(MissingFileError):
        read_asset(MemorySource({}), DataPath.of("a.cfg"), REG)


def test_bad_sibling_reported_and_skipped(caplog: pytest.LogCaptureFixture) -> None:
    fs = MemorySource({"a.cfg": TWO_MAINS, "a.ifo": b"<x>CDATA[\x05\x00"})  # cut-short CDATA -> ReadError
    issues: list[Issue] = []
    asset = read_asset(fs, DataPath.of("a.cfg"), REG, issues)
    assert asset.info is None
    assert [issue.code for issue in issues] == ["asset.sibling_unreadable"]
    assert read_asset(fs, DataPath.of("a.cfg"), REG).info is None  # also without an issue list


def test_large_file_warns(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    monkeypatch.setattr(asset_reader, "LARGE_FILE_BYTES", 10)
    with caplog.at_level(logging.WARNING):
        asset = read_asset(MemorySource({"a.cfg": TWO_MAINS}), DataPath.of("a.cfg"), REG)
    assert asset.graphics.root.items("Config")
    assert "large" in caplog.text
