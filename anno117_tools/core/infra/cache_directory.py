"""Cache folder layout: one root with one subfolder per category."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path


def _check_name(name: str) -> None:
    if not name or name in (".", "..") or any(sep in name for sep in ("/", "\\", ":")):
        raise ValueError(f"invalid cache folder name: {name!r}")


class CacheDirectory:
    """Root of the add-on cache. Subfolders are created on demand."""

    def __init__(self, root: Path) -> None:
        """Use `root` as the cache root (not created until a subfolder is requested)."""
        self._root: Path = root

    @property
    def root(self) -> Path:
        """The cache root folder."""
        return self._root

    def subdir(self, *parts: str) -> Path:
        """Return `root/<parts>` and create it. Each part must be a plain folder name (ValueError otherwise)."""
        for part in parts:
            _check_name(part)
        target = self._root.joinpath(*parts)
        target.mkdir(parents=True, exist_ok=True)
        return target

    def clear(self, category: str) -> None:
        """Delete `root/<category>` with all its content, if it exists. OSError from deletion propagates."""
        _check_name(category)
        target = self._root / category
        if target.exists():
            shutil.rmtree(target)

    @staticmethod
    def default_root() -> Path:
        """`%LOCALAPPDATA%/anno117_tools/cache` on Windows, `~/.cache/anno117_tools` elsewhere."""
        if sys.platform == "win32":
            base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
            return Path(base) / "anno117_tools" / "cache"
        return Path.home() / ".cache" / "anno117_tools"
