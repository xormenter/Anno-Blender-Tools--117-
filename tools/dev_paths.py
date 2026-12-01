"""The one place that knows where things live on a developer's machine (tests and dev tools only, not the add-on).

Paths inside the repository are derived from this file. Paths outside it differ per machine and come from, in order:

1. an environment variable (handy for CI and one-off runs),
2. ``local_paths.toml`` in the repository root (gitignored; copy ``local_paths.example.toml``),
3. a sensible default where one exists (Blender on PATH or in its standard install folder).

Nothing else in ``tests/`` or ``tools/`` should hard-code a path outside the repository.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures"
LOCAL_CONFIG = REPO_ROOT / "local_paths.toml"

# local_paths.toml key -> environment variable that overrides it
ENV_VARS = {
    "game_dir": "ANNO117_GAME_DIR",
    "blender": "BLENDER",
    "anno_toolbox": "ANNO117_TOOLBOX_DIR",
}
_STANDARD_BLENDER = (
    Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "Blender Foundation" / "Blender 5.3" / "blender.exe",
    Path("/Applications/Blender.app/Contents/MacOS/Blender"),
)


def _local_config() -> dict[str, str]:
    try:
        data = tomllib.loads(LOCAL_CONFIG.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    unknown = set(data) - set(ENV_VARS)
    if unknown:
        raise ValueError(f"{LOCAL_CONFIG.name}: unknown keys {sorted(unknown)}; known: {sorted(ENV_VARS)}")
    return {key: str(value) for key, value in data.items() if str(value).strip()}


def local_path(key: str) -> Path | None:
    """The configured path for `key` (see ENV_VARS), or None when it is not configured."""
    value = os.environ.get(ENV_VARS[key], "").strip() or _local_config().get(key)
    return Path(value).expanduser() if value else None


def game_dir() -> Path | None:
    """The unpacked Anno 117 game folder (the one that contains ``data/``)."""
    return local_path("game_dir")


def anno_toolbox_dir() -> Path | None:
    """A checkout of anno-toolbox (the repository root, which contains ``src/annotoolbox``)."""
    return local_path("anno_toolbox")


def blender_exe() -> Path | None:
    """The Blender executable: configured, else on PATH, else the standard install location."""
    configured = local_path("blender")
    if configured is not None:
        return configured
    on_path = shutil.which("blender")
    if on_path:
        return Path(on_path)
    return next((p for p in _STANDARD_BLENDER if p.is_file()), None)


def require(value: Path | None, key: str) -> Path:
    """`value`, or exit with a message that says how to configure `key`."""
    if value is None:
        raise SystemExit(f"{key} is not configured: set {ENV_VARS[key]} or add `{key} = ...` to {LOCAL_CONFIG}")
    return value


def add_game_dir_argument(parser: argparse.ArgumentParser, flag: str = "--game") -> None:
    """A game-folder option that defaults to the configured game_dir and is required only when none is configured."""
    default = game_dir()
    parser.add_argument(
        flag,
        type=Path,
        default=default,
        required=default is None,
        help=f"unpacked game folder (default: {ENV_VARS['game_dir']} or game_dir in {LOCAL_CONFIG.name})",
    )


def export_to_environment() -> None:
    """Copy configured paths into the environment, so code that only reads environment variables sees them too."""
    for key, env in ENV_VARS.items():
        value = _local_config().get(key)
        if value and not os.environ.get(env):
            os.environ[env] = value


def _main_checkout() -> Path | None:
    """Root of the main checkout via git's common dir (differs from REPO_ROOT in a linked worktree)."""
    try:
        out = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "rev-parse", "--path-format=absolute", "--git-common-dir"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None
    return Path(out).parent


def blender_deps_dir() -> Path | None:
    """``.blender-deps`` of this checkout, else of the main checkout (worktrees share it)."""
    for root in (REPO_ROOT, _main_checkout()):
        if root is not None and (root / ".blender-deps").is_dir():
            return root / ".blender-deps"
    return None


def bootstrap_blender() -> None:
    """Inside Blender: make the repository and its extra wheels importable and export configured paths."""
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    deps = blender_deps_dir()
    if deps is not None and str(deps) not in sys.path:
        sys.path.append(str(deps))  # last, so Blender's own numpy wins
    export_to_environment()
