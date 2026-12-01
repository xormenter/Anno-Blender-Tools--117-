"""Run pytest inside Blender.

From the repo root, with any Python (it starts the configured Blender, see tools/dev_paths.py):
    .venv\\Scripts\\python tools/run_blender_tests.py tests/blender -q
Or directly inside Blender:
    blender -b --factory-startup --python-exit-code 1 -P tools/run_blender_tests.py -- tests/blender -q
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # repo root, for tools.dev_paths

from tools.dev_paths import REPO_ROOT, blender_exe, bootstrap_blender, require


def _launch_blender(pytest_args: list[str]) -> int:
    blender = require(blender_exe(), "blender")
    cmd = [str(blender), "-b", "--factory-startup", "--python-exit-code", "1", "-P", __file__, "--", *pytest_args]
    return subprocess.run(cmd, cwd=REPO_ROOT, check=False).returncode


def main() -> None:
    argv = sys.argv
    if "bpy" not in sys.modules:  # plain Python (Blender preloads bpy): start Blender with this script
        sys.exit(_launch_blender(argv[1:]))
    pytest_args = argv[argv.index("--") + 1 :] if "--" in argv else []
    bootstrap_blender()

    import pytest

    import anno117_tools

    anno117_tools.register()
    code: int = 1
    try:
        code = int(pytest.main(["-c", str(REPO_ROOT / "pyproject.toml"), "--rootdir", str(REPO_ROOT), *pytest_args]))
    finally:
        anno117_tools.unregister()
    sys.exit(code)


main()
