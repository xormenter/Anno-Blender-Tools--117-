"""feedback_services._overlay: the patch-file check is throttled only when the caller asks for it."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from anno117_tools.bridge.feedback import feedback_services
from anno117_tools.bridge.session_state import get_session
from anno117_tools.core.game_data.asset_index import AssetIndex
from anno117_tools.core.game_data.modops_overlay import ModOpsOverlay


@pytest.fixture
def mod(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    calls: list[str] = []
    monkeypatch.setattr(ModOpsOverlay, "is_current", lambda self, root: calls.append("check") or True)
    cache = get_session().feedback_overlay
    saved = dict(cache)
    cache.clear()
    yield calls
    cache.clear()
    cache.update(saved)


def test_throttled_checks_skip_within_interval(tmp_path: Path, mod: list[str]) -> None:
    index = AssetIndex({})
    first = feedback_services._overlay(tmp_path, index, True, 60.0)
    assert first is not None and mod == []  # first read, nothing to check
    assert feedback_services._overlay(tmp_path, index, True, 60.0) is first
    assert mod == []  # read just now: no re-check
    get_session().feedback_overlay["checked"] -= 120.0
    assert feedback_services._overlay(tmp_path, index, True, 60.0) is first
    assert mod == ["check"]


def test_unthrottled_checks_every_time(tmp_path: Path, mod: list[str]) -> None:
    index = AssetIndex({})
    first = feedback_services._overlay(tmp_path, index, True)
    feedback_services._overlay(tmp_path, index, True)
    feedback_services._overlay(tmp_path, index, True)
    assert first is not None and mod == ["check", "check"]


def test_changed_patches_are_reread(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mod: list[str]) -> None:
    index = AssetIndex({})
    first = feedback_services._overlay(tmp_path, index, True)
    monkeypatch.setattr(ModOpsOverlay, "is_current", lambda self, root: False)
    second = feedback_services._overlay(tmp_path, index, True, 60.0)
    assert second is first  # throttled: still the cached one
    get_session().feedback_overlay["checked"] -= 120.0
    third = feedback_services._overlay(tmp_path, index, True, 60.0)
    assert third is not None and third is not first
