"""Library browser: search and folder queries over a synthetic index, and headless action guards."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from anno117_tools.bridge.properties.library_ui_properties import LibraryRow, library_query
from anno117_tools.core.library.library_index import EntryStatus, LibraryIndex, bulk_stats
from anno117_tools.core.vfs.directory_source import DirectorySource
from anno117_tools.core.vfs.layered_file_system import LayeredFileSystem
from anno117_tools.ui.operators.library_actions import ANNO_OT_library_build_folder, ANNO_OT_library_import
from anno117_tools.ui.panels.library_panel import ANNO_PT_library

CFG_FILES = (
    "data/base/graphics/celtic/buildings/house_a.cfg",
    "data/base/graphics/celtic/buildings/residence/house_b.cfg",
    "data/base/graphics/props/rock_small.cfg",
)


@pytest.fixture
def synthetic_index(tmp_path: Path) -> LibraryIndex:
    game = tmp_path / "game"
    for rel in CFG_FILES:
        target = game.joinpath(*rel.split("/"))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"<Config><ConfigType>MODEL</ConfigType></Config>")
    fs = LayeredFileSystem([DirectorySource(game, "game")])
    index = LibraryIndex(tmp_path / "library_index.sqlite")
    paths, stats = bulk_stats(fs)
    index.refresh(fs, paths, stats)
    yield index
    index.close()


def _names(rows: tuple[LibraryRow, ...]) -> list[str]:
    return [row.name for row in rows]


def test_search_matches_name_across_folders(synthetic_index: LibraryIndex) -> None:
    rows = library_query(synthetic_index, "house", "")
    assert _names(rows) == ["house_a.cfg", "house_b.cfg"]
    assert all(not row.is_folder for row in rows)
    assert {row.status for row in rows} == {EntryStatus.NOT_BUILT.value}


def test_search_matches_tags(synthetic_index: LibraryIndex) -> None:
    rows = library_query(synthetic_index, "props", "")
    assert _names(rows) == ["rock_small.cfg"]


def test_search_no_match_is_empty(synthetic_index: LibraryIndex) -> None:
    assert library_query(synthetic_index, "nothing-like-this", "") == ()


def test_root_folder_lists_top_level_folder_only(synthetic_index: LibraryIndex) -> None:
    rows = library_query(synthetic_index, "", "")
    assert len(rows) == 1
    assert rows[0].is_folder is True
    assert rows[0].data_path == "data"


def test_folder_lists_subfolders_then_entries(synthetic_index: LibraryIndex) -> None:
    rows = library_query(synthetic_index, "", "data/base/graphics/celtic/buildings")
    assert [(row.name, row.is_folder) for row in rows] == [("residence", True), ("house_a.cfg", False)]
    assert rows[0].data_path == "data/base/graphics/celtic/buildings/residence"
    assert rows[1].data_path == "data/base/graphics/celtic/buildings/house_a.cfg"


def test_panel_draw_without_library_state_shows_label() -> None:
    panel = MagicMock()
    context = SimpleNamespace(scene=SimpleNamespace())
    ANNO_PT_library._draw(panel, context, panel.layout)
    panel.layout.label.assert_called_once()


def test_build_folder_without_folder_is_cancelled() -> None:
    operator = MagicMock()
    context = SimpleNamespace(scene=SimpleNamespace(anno_library=SimpleNamespace(folder="")))
    assert ANNO_OT_library_build_folder.execute(operator, context) == {"CANCELLED"}
    operator.report.assert_called_once()


def test_import_without_selection_is_cancelled() -> None:
    operator = MagicMock()
    props = SimpleNamespace(active_index=0, results=[])
    context = SimpleNamespace(scene=SimpleNamespace(anno_library=props))
    assert ANNO_OT_library_import.execute(operator, context) == {"CANCELLED"}
    operator.report.assert_called_once()
