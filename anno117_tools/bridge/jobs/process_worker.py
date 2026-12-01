"""ProcessWorker: a detached child process the add-on can stop."""

from __future__ import annotations

import subprocess


class ProcessWorker:
    """A running process. It keeps running when another .blend is loaded."""

    survives_load = True

    def __init__(self, process: subprocess.Popen[bytes]) -> None:
        self.process = process
        self.cancelled = False

    @property
    def active(self) -> bool:
        """Whether the process is still running."""
        return self.process.poll() is None

    def cancel(self) -> None:
        """Kill the process (safe when it already ended)."""
        if self.process.poll() is None:
            self.cancelled = True
            self.process.kill()

    def join(self, timeout: float) -> bool:
        """Wait for the process to end."""
        try:
            self.process.wait(timeout)
        except subprocess.TimeoutExpired:
            return False
        return True
