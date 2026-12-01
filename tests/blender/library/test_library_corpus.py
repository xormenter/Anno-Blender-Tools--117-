"""Opt-in corpus run: build 25 random vanilla prop cfgs with one real worker and report the timings."""

from __future__ import annotations

import os
import random
import sys
from pathlib import Path

import pytest

from anno117_tools.bridge.jobs.job_runner import run_blocking
from anno117_tools.bridge.library.library_build_service import BuildReport, LibraryBuildService
from anno117_tools.core.domain.data_path import DataPath
from anno117_tools.core.infra.settings import Settings
from anno117_tools.core.library.library_index import EntryStatus, LibraryIndex
from anno117_tools.core.vfs.directory_source import DirectorySource
from anno117_tools.core.vfs.layered_file_system import LayeredFileSystem

GAME = os.environ.get("ANNO117_GAME_DIR")

pytestmark = [
    pytest.mark.corpus,
    pytest.mark.skipif(not GAME, reason="ANNO117_GAME_DIR is not set"),
]


def test_build_25_vanilla_props(tmp_path: Path, corpus_sample) -> None:
    assert GAME is not None
    fs = LayeredFileSystem([DirectorySource(Path(GAME), "game")])
    props = [p for p in fs.iter_files(None, ".cfg") if "/props/" in p.key]
    sample = corpus_sample(random.Random(117).sample(props, 25), light=3, full=25)
    index = LibraryIndex(tmp_path / "index.sqlite")
    index.refresh(fs, sample)
    settings = Settings(game_dir=Path(GAME), cache_dir=tmp_path / "cache", worker_count=1)
    service = LibraryBuildService(settings, index, previews=True, defer_previews=False, register_library=False)

    report: BuildReport = run_blocking(service.ensure_built(sample))

    built = [p for p in sample if (e := index.get(p)) is not None and e.status is EntryStatus.BUILT]
    sys.stderr.write(
        f"\nCORPUS props: {len(built)}/{len(sample)} built, {len(report.failed)} failed, "
        f"wall {report.wall_seconds:.1f} s, worker start-up {report.startup_seconds:.2f} s, "
        f"entries {report.entry_seconds:.1f} s ({report.entry_seconds / max(1, len(built)):.2f} s per entry), "
        f"launches {report.worker_launches}\n"
    )
    for path in report.failed:
        entry = index.get(path)
        sys.stderr.write(f"  FAILED {DataPath(path.text).text}: {entry.error if entry else ''}\n")
    assert len(built) >= len(sample) * 4 // 5
    index.close()


def test_warm_import_of_a_vanilla_building_with_sub_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Import a random vanilla cfg that has FILE parts twice: the second (warm cache) import is timed (target < 3 s)."""
    import time

    import bpy

    from anno117_tools.bridge.services.import_service import ImportService

    assert GAME is not None
    fs = LayeredFileSystem([DirectorySource(Path(GAME), "game")])
    pool = [p for p in fs.iter_files(None, ".cfg") if "/buildings/" in p.key]
    rng = random.Random(38)
    rng.shuffle(pool)
    chosen = next((p for p in pool[:200] if b"<Files>" in fs.read(p)), None)
    if chosen is None:
        pytest.skip("no sampled building has sub-files")
    monkeypatch.setenv("ANNO117_GAME_DIR", GAME)
    monkeypatch.setenv("ANNO117_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("ANNO117_WORKERS", "1")
    service = ImportService(bpy.context)
    started = time.perf_counter()
    service.import_now(chosen)
    cold = time.perf_counter() - started
    started = time.perf_counter()
    service.import_now(chosen)
    warm = time.perf_counter() - started
    assert warm <= cold, f"{chosen.text}: cold {cold:.1f} s, warm {warm:.2f} s (the cache should make it faster)"
