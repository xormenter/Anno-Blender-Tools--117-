"""Asset library registration and catalog file."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import bpy
import pytest

from anno117_tools.bridge.library.asset_library_registration import (
    LIBRARY_NAME,
    register_asset_library,
    unregister_asset_library,
    write_library_catalogs,
)
from anno117_tools.core.library.catalogs import catalog_id_for


@pytest.fixture
def clean_libraries() -> Iterator[None]:
    unregister_asset_library()
    yield
    unregister_asset_library()


def _libraries() -> list[bpy.types.UserAssetLibrary]:
    return [lib for lib in bpy.context.preferences.filepaths.asset_libraries if lib.name == LIBRARY_NAME]


def test_register_is_idempotent_and_links(tmp_path: Path, clean_libraries: None) -> None:
    assert register_asset_library(tmp_path) is True
    assert register_asset_library(tmp_path) is False
    (library,) = _libraries()
    assert Path(library.path) == tmp_path and library.import_method == "LINK"


def test_register_repoints_an_existing_library(tmp_path: Path, clean_libraries: None) -> None:
    register_asset_library(tmp_path / "a")
    assert register_asset_library(tmp_path / "b") is True
    (library,) = _libraries()
    assert Path(library.path) == tmp_path / "b"


def test_unregister(tmp_path: Path, clean_libraries: None) -> None:
    assert unregister_asset_library() is False
    register_asset_library(tmp_path)
    assert unregister_asset_library() is True and not _libraries()


def test_catalog_file_lists_paths_and_ancestors(tmp_path: Path) -> None:
    target = write_library_catalogs(tmp_path, ["base/graphics/props", ""])
    text = target.read_text(encoding="utf-8")
    assert target.name == "blender_assets.cats.txt"
    assert f"{catalog_id_for('base/graphics/props')}:base/graphics/props" in text
    assert f"{catalog_id_for('base')}:base:" in text
