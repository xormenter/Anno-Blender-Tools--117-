from __future__ import annotations

from pathlib import Path

import pytest

from anno117_tools.core.domain.data_path import DataPath
from anno117_tools.core.vfs.memory_source import MemorySource
from anno117_tools.core.vfs.path_resolver import (
    is_inside,
    lod_paths,
    model_path_candidates,
    relative_data_path,
    sibling,
    texture_candidates,
)


def test_model_candidates_for_fbx_and_rdm() -> None:
    assert [p.text for p in model_path_candidates("data/x/model.fbx")] == [
        "data/x/model.fbx",
        "data/x/model.rdm",
    ]
    assert [p.text for p in model_path_candidates("data/x/model.rdm")] == ["data/x/model.rdm"]
    assert [p.text for p in model_path_candidates("data/x/model.FBX")][1] == "data/x/model.rdm"


def test_lod_paths_discovers_consecutive_lods() -> None:
    fs = MemorySource(
        {
            "data/x/rock_lod0.rdm": b"",
            "data/x/rock_lod1.rdm": b"",
            "data/x/rock_lod2.rdm": b"",
            "data/x/rock_lod4.rdm": b"",
        }
    )
    found = [p.text for p in lod_paths(DataPath.of("data/x/rock_lod0.rdm"), fs)]
    assert found == ["data/x/rock_lod0.rdm", "data/x/rock_lod1.rdm", "data/x/rock_lod2.rdm"]


def test_lod_paths_respects_max_lod_and_plain_names() -> None:
    fs = MemorySource({"data/x/rock_lod1.rdm": b"", "data/x/rock_lod2.rdm": b""})
    limited = lod_paths(DataPath.of("data/x/rock_lod0.rdm"), fs, max_lod=1)
    assert [p.text for p in limited] == ["data/x/rock_lod0.rdm", "data/x/rock_lod1.rdm"]
    plain = lod_paths(DataPath.of("data/x/rock.rdm"), fs)
    assert [p.text for p in plain] == ["data/x/rock.rdm"]


def test_texture_candidates() -> None:
    assert [p.text for p in texture_candidates("maps/foo.psd", 0)] == ["maps/foo_0.dds"]
    assert [p.text for p in texture_candidates("maps/foo.psd", 2)] == ["maps/foo_2.dds", "maps/foo_0.dds"]
    assert [p.text for p in texture_candidates("maps/foo.dds", 1)] == [
        "maps/foo.dds",
        "maps/foo_1.dds",
        "maps/foo_0.dds",
    ]
    assert [p.text for p in texture_candidates("maps/foo_0.dds", 0)] == ["maps/foo_0.dds"]


def test_sibling_replaces_suffix() -> None:
    assert sibling(DataPath.of("data/x/a.cfg"), ".ifo").text == "data/x/a.ifo"
    assert sibling(DataPath.of("data/x/a.cfg"), ".fc").text == "data/x/a.fc"
    with pytest.raises(ValueError):
        sibling(DataPath.of("data/x/a.cfg"), "ifo")


def test_relative_data_path_uses_first_matching_root(tmp_path: Path) -> None:
    game = tmp_path / "game"
    mod = tmp_path / "mod"
    file = game / "data" / "base" / "Graphics" / "X.cfg"
    assert relative_data_path(file, [mod, game]) == DataPath.of("data/base/Graphics/X.cfg")
    assert relative_data_path(tmp_path / "elsewhere.cfg", [mod, game]) is None
    assert relative_data_path(game, [game]) is None


def test_is_inside(tmp_path: Path) -> None:
    game = tmp_path / "game"
    assert is_inside(game / "data" / "x.cfg", game)
    assert is_inside(game, game)
    assert not is_inside(tmp_path / "gamesave" / "x.cfg", game)
    assert not is_inside(tmp_path / "mod" / "x.cfg", game)
