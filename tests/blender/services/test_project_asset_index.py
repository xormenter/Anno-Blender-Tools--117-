"""ProjectService.asset_index: one loaded index per session while assets.xml is unchanged."""

from __future__ import annotations

import os

import bpy
import pytest
from service_fixtures import Env

from anno117_tools.bridge.services.project_service import ASSETS_XML, ProjectService
from anno117_tools.bridge.session_state import get_session
from anno117_tools.core.game_data.asset_index import AssetIndex

_XML = "<Assets><Asset><Template>A</Template><Values><Standard><GUID>{guid}</GUID><Name>{name}</Name></Standard>"
_XML += "</Values></Asset></Assets>"


def _write(env: Env, guid: int, name: str) -> None:
    xml = env.game.joinpath(*ASSETS_XML)
    xml.parent.mkdir(parents=True, exist_ok=True)
    xml.write_text(_XML.format(guid=guid, name=name), encoding="utf-8")


@pytest.fixture(autouse=True)
def _fresh_memo() -> None:
    get_session().asset_indexes.clear()


def test_index_is_loaded_once_per_session(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    _write(env, 1, "first")
    loads = []
    original = AssetIndex.load_or_build

    def counting(*args: object, **kwargs: object) -> AssetIndex:
        loads.append(args)
        return original(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(AssetIndex, "load_or_build", staticmethod(counting))
    first = ProjectService(bpy.context).asset_index()
    second = ProjectService(bpy.context).asset_index()
    assert first is not None and first is second
    assert len(loads) == 1
    assert first.record(1) is not None and first.record(1).name == "first"


def test_changed_assets_xml_reloads(env: Env) -> None:
    _write(env, 1, "first")
    first = ProjectService(bpy.context).asset_index()
    _write(env, 2, "second, longer name")
    xml = env.game.joinpath(*ASSETS_XML)
    stat = xml.stat()
    os.utime(xml, ns=(stat.st_atime_ns, stat.st_mtime_ns + 10_000_000))
    second = ProjectService(bpy.context).asset_index()
    assert second is not None and second is not first
    assert second.record(2) is not None and second.record(1) is None


def test_missing_assets_xml_is_none(env: Env) -> None:
    assert ProjectService(bpy.context).asset_index() is None
    assert get_session().asset_indexes == {}
