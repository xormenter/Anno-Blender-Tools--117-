"""Jobs: blocking runner, modal operator driver, cancel, failure, worker pool."""

from __future__ import annotations

import bpy
import pytest

from anno117_tools.bridge.jobs.job import CancelToken, Job, JobCancelledError, JobGenerator, Progress
from anno117_tools.bridge.jobs.job_runner import ANNO_OT_run_job, PendingJob, pump, run_blocking, start_job
from anno117_tools.bridge.jobs.worker_pool import WorkerPool


def _dummy(steps: int, log: list[str], fail_at: int | None = None) -> Job:
    def gen(token: CancelToken) -> JobGenerator:
        for i in range(steps):
            if i == fail_at:
                raise RuntimeError("boom")
            yield Progress("work", i / steps, str(i))
        return "result"

    return Job("dummy", gen, lambda: log.append("cleanup"))


def test_run_blocking_returns_result() -> None:
    seen: list[Progress] = []
    log: list[str] = []
    assert run_blocking(_dummy(3, log), seen.append) == "result"
    assert [p.message for p in seen] == ["0", "1", "2"]
    assert log == []


def test_failure_is_contained_and_cleaned_up() -> None:
    log: list[str] = []
    job = _dummy(3, log, fail_at=1)
    with pytest.raises(RuntimeError, match="boom"):
        run_blocking(job)
    assert job.done and isinstance(job.error, RuntimeError)
    assert log == ["cleanup"]


def test_cancel_runs_cleanup_once() -> None:
    log: list[str] = []
    job = _dummy(5, log)
    job.step()
    job.cancel()
    job.cancel()
    assert job.cancelled and job.done
    assert log == ["cleanup"]
    with pytest.raises(JobCancelledError):
        run_blocking(job)


def test_cancel_token_from_outside_stops_next_step() -> None:
    log: list[str] = []
    job = _dummy(5, log)
    job.step()
    job.token.cancel()
    assert job.step() is None
    assert job.cancelled and log == ["cleanup"]


def test_pump_drives_job_like_the_modal_timer() -> None:
    job = _dummy(4, [])
    while not pump(job, 0.0005):
        pass
    assert job.result == "result"


def test_operator_executes_queued_job() -> None:
    done: list[Job] = []
    job = _dummy(3, [])
    ANNO_OT_run_job.pending.append(PendingJob(job, done.append))
    assert bpy.ops.anno.run_job("EXEC_DEFAULT") == {"FINISHED"}
    assert done == [job] and job.result == "result"
    assert ANNO_OT_run_job.pending == []


def test_operator_reports_failure() -> None:
    job = _dummy(3, [], fail_at=0)
    ANNO_OT_run_job.pending.append(PendingJob(job, None))
    with pytest.raises(RuntimeError, match="failed"):
        bpy.ops.anno.run_job("EXEC_DEFAULT")


def test_start_job_in_background_runs_to_the_end() -> None:
    done: list[Job] = []
    job = _dummy(2, [])
    start_job(bpy.context, job, done.append)
    assert done == [job] and job.result == "result"


def test_failing_completion_callback_is_contained() -> None:
    def broken(job: Job) -> None:
        raise ValueError("callback")

    start_job(bpy.context, _dummy(1, []), broken)


def test_worker_pool_keeps_order_and_shuts_down() -> None:
    with WorkerPool(3) as pool:
        futures = pool.map(lambda x: x * 2, range(10))
        assert [f.result() for f in futures] == [i * 2 for i in range(10)]
        assert pool.submit(sum, [1, 2, 3]).result() == 6
