"""anno.setup_game_folder: check the game folder and build its file index as a job."""

import logging
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout

import bpy

from ...bridge.error_log import report_error
from ...bridge.jobs.job import CancelToken, Job, Progress
from ...bridge.jobs.job_runner import start_job
from ...bridge.services.project_service import ProjectService
from ...core.infra.cache_directory import CacheDirectory
from ...core.validation.issue import Severity
from ...core.vfs.directory_source import DirectorySource
from ...core.vfs.file_index import FileIndex
from ..menus.menu_item import MenuItem

log = logging.getLogger(__name__)

POLL_SECONDS = 0.1


def _index_steps(project: ProjectService, token: CancelToken) -> Generator[Progress, None, int]:
    """Build (or load) the file index off the main thread; result: number of files."""
    game = project.game_dir
    assert game is not None
    cache = CacheDirectory(project.settings.cache_dir).subdir("catalog") / "file_index.json"
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(FileIndex.load_or_build, DirectorySource(game, "game"), cache)
        while True:
            try:
                return int(future.result(timeout=POLL_SECONDS).count)
            except FutureTimeout:
                yield Progress("index", 0.5, str(game))


class ANNO_OT_setup_game_folder(bpy.types.Operator):
    bl_idname = "anno.setup_game_folder"
    bl_label = "Set Up Game Folder"
    bl_description = "Check the game folder from the preferences and build the file index"
    bl_options = {"REGISTER", "UNDO"}  # noqa: RUF012

    @classmethod
    def poll(cls, context: bpy.types.Context) -> bool:
        if ProjectService(context).game_dir is None:
            cls.poll_message_set("Set the game folder in the add-on preferences first")
            return False
        return True

    def execute(self, context: bpy.types.Context) -> set[str]:
        try:
            project = ProjectService(context)
            problems = project.ensure_ready()
            project.store_issues(problems)
            errors = [p for p in problems if p.severity == Severity.ERROR]
            if errors:
                self.report({"ERROR"}, errors[0].message)
                return {"CANCELLED"}
            job = Job("Index game folder", lambda token: _index_steps(project, token))
            start_job(context, job)
            if job.done:
                if job.error is not None:
                    self.report({"ERROR"}, f"Indexing failed: {job.error}")
                    return {"CANCELLED"}
                self.report({"INFO"}, f"Game folder ready: {job.result} files")
            return {"FINISHED"}
        except Exception:
            report_error("setup_game_folder failed", logger=log)
            self.report({"ERROR"}, "Could not set up the game folder (see log)")
            return {"CANCELLED"}


MENU_ITEMS: tuple[MenuItem, ...] = ()
BPY_CLASSES = (ANNO_OT_setup_game_folder,)
REGISTER_PRIORITY = 30
