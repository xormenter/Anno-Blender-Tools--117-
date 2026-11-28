from __future__ import annotations

from pathlib import Path

from anno117_tools.core.validation.rules.export_target import RULES

from .helpers import target


def _codes(mod: Path | None, game: Path | None) -> list[str]:
    return [i.code for i in RULES[0].check(target(mod_root=mod, game_dir=game))]


def test_none(tmp_path: Path) -> None:
    assert _codes(None, tmp_path) == ["export.no_mod_root"]


def test_inside(tmp_path: Path) -> None:
    (tmp_path / "mod").mkdir()
    assert _codes(tmp_path / "mod", tmp_path) == ["export.inside_game_dir"]


def test_outside(tmp_path: Path) -> None:
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    assert _codes(tmp_path / "a", tmp_path / "b") == []
    assert _codes(tmp_path / "a", None) == []
