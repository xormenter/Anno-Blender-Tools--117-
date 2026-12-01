"""Running jobs: blocking (headless, tests) and as a modal operator with progress and Esc to cancel."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, ClassVar

import bpy

from ..error_log import redraw, report_error
from ..session_state import get_session
from .job import Job, JobCancelledError, Progress
from .job_worker import JobWorker

if TYPE_CHECKING:
    from bpy.types import Context, Event

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 30
TICK_SECONDS = 0.02
STEP_BUDGET_SECONDS = 0.03  # main-thread time spent on job steps per timer tick


def run_blocking(job: Job, on_progress: Callable[[Progress], None] | None = None) -> Any:
    """Drive ``job`` to the end on the calling thread and return its result.

    Raises ``JobCancelledError`` for a cancelled job and re-raises the exception that stopped a failed job.
    """
    while not job.done:
        progress = job.step()
        if progress is not None and on_progress is not None:
            on_progress(progress)
    if job.cancelled:
        raise JobCancelledError(f"{job.name} was cancelled")
    if job.error is not None:
        raise job.error
    return job.result


def pump(job: Job, budget: float = STEP_BUDGET_SECONDS) -> bool:
    """Run steps for about ``budget`` seconds. Returns True when the job is done (finished, failed or cancelled)."""
    end = time.perf_counter() + budget
    while not job.done and time.perf_counter() < end:
        job.step()
    return job.done


@dataclass(slots=True)
class PendingJob:
    """A job waiting for the operator, with its completion callback."""

    job: Job
    on_done: Callable[[Job], None] | None


def _worker_name(job: Job) -> str:
    return f"job:{id(job)}"


def _register(entry: PendingJob) -> None:
    def detach() -> None:
        entry.on_done = None

    get_session().workers[_worker_name(entry.job)] = JobWorker(entry.job, detach)


def finish(entry: PendingJob) -> None:
    """Unregister the job and call the completion callback; its failure is reported, never raised into Blender."""
    get_session().workers.pop(_worker_name(entry.job), None)
    redraw()
    if entry.on_done is None:
        return
    try:
        entry.on_done(entry.job)
    except Exception:
        report_error(f"completion callback of job {entry.job.name} failed", logger=log)


def start_job(context: Context, job: Job, on_done: Callable[[Job], None] | None = None) -> None:
    """Run ``job`` modally (progress in the status bar, Esc cancels); ``on_done(job)`` is called at the end.

    Without a window (background mode) the job runs to the end immediately.
    """
    entry = PendingJob(job, on_done)
    _register(entry)
    if bpy.app.background or getattr(context, "window", None) is None:
        while not job.done:
            job.step()
        finish(entry)
        return
    ANNO_OT_run_job.pending.append(entry)
    try:
        bpy.ops.anno.run_job("INVOKE_DEFAULT")
    except Exception:
        report_error(f"could not start job {job.name}", logger=log)
        ANNO_OT_run_job.pending.remove(entry)
        job.cancel()
        finish(entry)


def _set_status(context: Context, text: str | None) -> None:
    try:
        context.workspace.status_text_set(text)
    except Exception:
        log.debug("cannot set status text", exc_info=True)


class ANNO_OT_run_job(bpy.types.Operator):
    """Run the queued job with progress; Esc cancels."""

    bl_idname = "anno.run_job"
    bl_label = "Run Anno Job"
    bl_options = {"INTERNAL"}  # noqa: RUF012

    pending: ClassVar[list[PendingJob]] = []

    def execute(self, context: Context) -> set[str]:
        """Blocking variant (scripts)."""
        if not self.pending:
            return {"CANCELLED"}
        entry = self.pending.pop(0)
        while not entry.job.done:
            entry.job.step()
        finish(entry)
        return self._result(entry.job)

    def invoke(self, context: Context, event: Event) -> set[str]:
        """Start the modal run."""
        if not self.pending:
            return {"CANCELLED"}
        try:
            self._entry = self.pending.pop(0)
            wm = context.window_manager
            wm.progress_begin(0, 100)
            self._timer = wm.event_timer_add(TICK_SECONDS, window=context.window)
            wm.modal_handler_add(self)
        except Exception as exc:
            report_error("cannot start modal job", logger=log)
            self.report({"ERROR"}, f"Cannot start job: {exc}")
            return {"CANCELLED"}
        return {"RUNNING_MODAL"}

    def modal(self, context: Context, event: Event) -> set[str]:
        """Timer-driven stepping. Esc cancels."""
        entry = self._entry
        try:
            if event.type == "ESC":
                entry.job.cancel()
            elif event.type == "TIMER":
                pump(entry.job)
                self._show(context, entry.job)
            else:
                return {"PASS_THROUGH"}
        except Exception:
            report_error(f"job {entry.job.name}: modal tick failed", logger=log)
            entry.job.cancel()
        if not entry.job.done:
            return {"RUNNING_MODAL"}
        self._teardown(context)
        finish(entry)
        return self._result(entry.job)

    def _show(self, context: Context, job: Job) -> None:
        progress = job.progress
        context.window_manager.progress_update(int(max(0.0, min(1.0, progress.fraction)) * 100))
        _set_status(context, f"{job.name}: {progress.phase} {progress.message}  (Esc to cancel)")
        if progress.total:
            redraw()  # panels showing the counts

    def _teardown(self, context: Context) -> None:
        wm = context.window_manager
        try:
            wm.event_timer_remove(self._timer)
            wm.progress_end()
        except Exception:
            log.exception("cannot tear down job progress")
        _set_status(context, None)

    def _result(self, job: Job) -> set[str]:
        if job.cancelled:
            self.report({"WARNING"}, f"{job.name} cancelled")
            return {"CANCELLED"}
        if job.error is not None:
            self.report({"ERROR"}, f"{job.name} failed: {job.error}")
            return {"CANCELLED"}
        return {"FINISHED"}


BPY_CLASSES = (ANNO_OT_run_job,)
