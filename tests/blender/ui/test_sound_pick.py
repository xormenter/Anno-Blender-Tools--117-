"""anno.pick_sound: sounds come from audio_generated.xml and set a track element's GUID."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import bpy
import pytest

from anno117_tools.bridge.session_state import get_session
from anno117_tools.ui.operators import fields
from anno117_tools.ui.panels import catalog_access

_ASSET = "<Asset><Template>{}</Template><Values><Standard><GUID>{}</GUID><Name>{}</Name></Standard></Values></Asset>"


@pytest.fixture
def game(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[Path]:
    export = tmp_path / "data" / "base" / "config" / "export"
    export.mkdir(parents=True)
    rows = [("Audio", 2, "evt_b"), ("Audio", 3, "evt_a"), ("SoundBank", 4, "bank")]
    xml = "<Assets>" + "".join(_ASSET.format(*r) for r in rows) + "</Assets>"
    (export / "audio_generated.xml").write_text(xml, encoding="utf-8")
    monkeypatch.setenv("ANNO117_GAME_DIR", str(tmp_path))
    monkeypatch.setenv("ANNO117_CACHE_DIR", str(tmp_path / "cache"))
    get_session().stop_workers()
    catalog_access.reset_catalogs()
    yield tmp_path
    get_session().stop_workers()
    catalog_access.reset_catalogs()
    get_session().errors.clear()


def test_sound_items_are_the_audio_assets_by_name(game: Path) -> None:
    items = fields._sound_items(None, bpy.context)  # type: ignore[arg-type]
    assert [(i[0], i[1]) for i in items] == [("3", "evt_a  (3)"), ("2", "evt_b  (2)")]
    assert hasattr(bpy.types, "ANNO_OT_pick_sound")
