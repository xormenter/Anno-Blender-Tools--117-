"""Background catalog loading: status transitions, stale results, and no thread left behind."""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from concurrent.futures import Executor, Future
from pathlib import Path
from typing import Any

import bpy
import pytest

from anno117_tools.bridge.catalog_status import CatalogPhase
from anno117_tools.bridge.session_state import get_session
from anno117_tools.ui.panels import catalog_access
from anno117_tools.ui.panels.catalog_loader import CatalogLoader


class FakeExecutor(Executor):
    """Runs a submitted function only when the test says so."""

    def __init__(self) -> None:
        self.queued: list[tuple[Future[Any], Callable[[], Any]]] = []

    def submit(self, fn: Callable[..., Any], /, *args: Any, **kwargs: Any) -> Future[Any]:
        future: Future[Any] = Future()
        self.queued.append((future, lambda: fn(*args, **kwargs)))
        return future

    def run(self) -> None:
        queued, self.queued = self.queued, []
        for future, call in queued:
            if not future.set_running_or_notify_cancel():
                continue
            try:
                future.set_result(call())
            except BaseException as exc:
                future.set_exception(exc)

    def shutdown(self, wait: bool = True, *, cancel_futures: bool = False) -> None:
        self.queued = []


@pytest.fixture
def executor(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[FakeExecutor]:
    fake = FakeExecutor()
    (tmp_path / "data").mkdir()
    monkeypatch.setenv("ANNO117_GAME_DIR", str(tmp_path))
    monkeypatch.setenv("ANNO117_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(catalog_access, "new_executor", lambda: fake)
    monkeypatch.setattr(catalog_access, "synchronous", lambda: False)
    get_session().stop_workers()
    catalog_access.reset_catalogs()
    yield fake
    get_session().stop_workers()
    catalog_access.reset_catalogs()
    get_session().errors.clear()


def _phase(name: str) -> CatalogPhase:
    return catalog_access.catalog_status(name).phase


def test_idle_loading_then_ready_or_failed(executor: FakeExecutor) -> None:
    assert _phase("conditions") is CatalogPhase.IDLE
    loaded = catalog_access.catalogs(bpy.context)
    assert loaded.assets is None and loaded.conditions is not None
    assert _phase("conditions") is CatalogPhase.LOADING and _phase("assets") is CatalogPhase.LOADING
    assert catalog_access.poll() == catalog_access.POLL_SECONDS
    executor.run()
    assert catalog_access.poll() is None
    assert _phase("conditions") is CatalogPhase.READY
    assert _phase("assets") is CatalogPhase.FAILED  # the folder has no assets.xml
    assert "assets.xml" in catalog_access.catalog_status("assets").error
    assert any("asset index" in e.context for e in get_session().errors)


def test_reload_during_a_load_drops_the_older_result(executor: FakeExecutor) -> None:
    catalog_access.catalogs(bpy.context)
    loader = get_session().workers[catalog_access.WORKER]
    assert isinstance(loader, CatalogLoader)
    old = loader._pending[0][2]
    old.set_running_or_notify_cancel()  # already on the thread: cannot be cancelled
    executor.queued = [item for item in executor.queued if item[0] is not old]
    old_generation = get_session().catalog_generation
    catalog_access.reset_catalogs()
    catalog_access.catalogs(bpy.context)
    old.set_result("stale")
    # even a stale result that reaches poll() is ignored
    loader._pending.append(("conditions", old_generation, old))
    catalog_access.poll()
    assert "conditions" not in get_session().catalog_values
    executor.run()
    catalog_access.poll()
    assert get_session().catalog_values["conditions"] != "stale"


def test_reload_button_tooltip_names_the_failed_catalog(executor: FakeExecutor) -> None:
    from anno117_tools.ui.operators.reload_catalogs import ANNO_OT_reload_catalogs

    catalog_access.catalogs(bpy.context)
    executor.run()
    catalog_access.poll()
    assert "asset index" in ANNO_OT_reload_catalogs.description(bpy.context, None)


def test_teardown_leaves_no_loader_thread() -> None:
    release = threading.Event()
    loader = CatalogLoader(catalog_access.new_executor())
    loader.submit({"slow": lambda: release.wait(1.0), "next": lambda: None}, 0)
    get_session().workers["test:loader"] = loader
    release.set()
    get_session().stop_workers()
    assert not [t for t in threading.enumerate() if t.name.startswith("anno-catalog")]
