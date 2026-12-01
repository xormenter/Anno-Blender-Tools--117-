"""report_error, the error counter's operators and the job / process workers."""

from __future__ import annotations

import subprocess
import sys
import threading
from collections.abc import Generator, Iterator

import bpy
import pytest

from anno117_tools.bridge.error_log import report_error
from anno117_tools.bridge.jobs.job import CancelToken, Job, Progress
from anno117_tools.bridge.jobs.job_runner import PendingJob, _register, finish
from anno117_tools.bridge.jobs.process_worker import ProcessWorker
from anno117_tools.bridge.library.active_builds import build_progress, library_workers
from anno117_tools.bridge.session_state import get_session


@pytest.fixture(autouse=True)
def clean() -> Iterator[None]:
    bpy.ops.anno117.clear_errors()
    yield
    get_session().stop_workers()
    bpy.ops.anno117.clear_errors()


def test_report_error_records_context_and_short_message() -> None:
    try:
        raise ValueError("first line\nsecond line")
    except ValueError:
        report_error("loading x failed")
    entry = get_session().errors[-1]
    assert (entry.context, entry.message) == ("loading x failed", "ValueError: first line")


def test_once_reports_a_context_a_single_time() -> None:
    for _ in range(5):
        report_error("draw failed", RuntimeError("x"), once=True)
    assert len(get_session().errors) == 1
    assert bpy.ops.anno117.clear_errors() == {"FINISHED"}
    report_error("draw failed", RuntimeError("x"), once=True)
    assert len(get_session().errors) == 1


def test_a_repeated_error_is_listed_once() -> None:
    for _ in range(3):
        report_error("again", RuntimeError("x"))
    report_error("again", RuntimeError("y"))
    assert [e.message for e in get_session().errors] == ["RuntimeError: x", "RuntimeError: y"]


def test_report_error_off_the_main_thread_only_logs() -> None:
    thread = threading.Thread(target=report_error, args=("in a thread", RuntimeError("x")))
    thread.start()
    thread.join()
    assert not get_session().errors


def test_failed_job_is_counted() -> None:
    def broken(_token: CancelToken) -> Generator[Progress, None, None]:
        yield Progress("a")
        raise RuntimeError("nope")

    job = Job("broken job", broken)
    while not job.done:
        job.step()
    assert get_session().errors[-1].context == "job broken job failed"


def _counting(cleaned: list[bool]) -> Job:
    def steps(_token: CancelToken) -> Generator[Progress, None, None]:
        try:
            for i in range(1, 11):
                yield Progress("build", i / 10, "", i, 10)
        finally:
            cleaned.append(True)

    return Job("count", steps, group="library")


def test_progress_counts_and_cancel_mid_build() -> None:
    cleaned: list[bool] = []
    entry = PendingJob(_counting(cleaned), None)
    _register(entry)
    for _ in range(3):
        entry.job.step()
    assert build_progress() == (3, 10, 3)
    assert bpy.ops.anno117.cancel_library_build() == {"FINISHED"}
    assert entry.job.cancelled and cleaned == [True] and not library_workers()
    finish(entry)
    assert not get_session().workers


def test_shutdown_detaches_the_completion_callback() -> None:
    called: list[Job] = []
    entry = PendingJob(_counting([]), called.append)
    _register(entry)
    entry.job.step()
    get_session().teardown()
    finish(entry)
    assert entry.job.cancelled and not called


def test_teardown_ends_processes_and_leaves_no_thread() -> None:
    process = subprocess.Popen([sys.executable if "python" in sys.executable else bpy.app.binary_path, "--version"])
    worker = ProcessWorker(process)
    get_session().workers["library:previews"] = worker
    get_session().teardown()
    assert process.poll() is not None and not get_session().workers
