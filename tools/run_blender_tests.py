"""Run pytest inside Blender (see CLAUDE.md for the blender command line)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def _main_checkout(worktree: Path) -> Path | None:
    """Root of the main checkout, via git's common dir (works from a linked worktree)."""
    try:
        out = subprocess.run(
            ["git", "-C", str(worktree), "rev-parse", "--path-format=absolute", "--git-common-dir"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None
    return Path(out).parent


def _find_deps(root: Path) -> Path | None:
    candidate = root / ".blender-deps"
    if candidate.is_dir():
        return candidate
    main = _main_checkout(root)
    if main is not None and (main / ".blender-deps").is_dir():
        return main / ".blender-deps"
    return None


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    argv = sys.argv
    pytest_args = argv[argv.index("--") + 1 :] if "--" in argv else []
    sys.path.insert(0, str(root))
    deps = _find_deps(root)
    if deps is not None:
        sys.path.append(str(deps))  # last, so Blender's own numpy wins

    import pytest

    import anno117_tools

    anno117_tools.register()
    code: int = 1
    try:
        code = int(pytest.main(["-c", str(root / "pyproject.toml"), "--rootdir", str(root), *pytest_args]))
    finally:
        anno117_tools.unregister()
    sys.exit(code)


main()
