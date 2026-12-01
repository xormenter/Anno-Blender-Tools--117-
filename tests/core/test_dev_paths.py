"""tools/dev_paths.py: the single source of machine-specific paths for tests and tools."""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

from tools import dev_paths


@pytest.fixture
def config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "local_paths.toml"
    monkeypatch.setattr(dev_paths, "LOCAL_CONFIG", path)
    for env in dev_paths.ENV_VARS.values():
        monkeypatch.delenv(env, raising=False)
    return path


def test_nothing_configured(config: Path) -> None:
    assert dev_paths.game_dir() is None and dev_paths.anno_toolbox_dir() is None


def test_file_value_and_environment_override(config: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config.write_text('game_dir = "X:/from-file"\n', encoding="utf-8")
    assert dev_paths.game_dir() == Path("X:/from-file")
    monkeypatch.setenv("ANNO117_GAME_DIR", "Y:/from-env")
    assert dev_paths.game_dir() == Path("Y:/from-env")


def test_unknown_key_is_rejected(config: Path) -> None:
    config.write_text('game_folder = "X:/typo"\n', encoding="utf-8")
    with pytest.raises(ValueError, match="game_folder"):
        dev_paths.game_dir()


def test_export_keeps_existing_environment(config: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config.write_text('game_dir = "X:/file"\nanno_toolbox = "X:/toolbox"\n', encoding="utf-8")
    monkeypatch.setenv("ANNO117_GAME_DIR", "Y:/env")
    dev_paths.export_to_environment()
    assert os.environ["ANNO117_GAME_DIR"] == "Y:/env"
    assert os.environ["ANNO117_TOOLBOX_DIR"] == "X:/toolbox"


def test_require_names_the_setting(config: Path) -> None:
    with pytest.raises(SystemExit, match="ANNO117_GAME_DIR"):
        dev_paths.require(dev_paths.game_dir(), "game_dir")


def test_tests_and_tools_hard_code_no_outside_paths() -> None:
    """Paths outside the repository belong in tools/dev_paths.py only; test data paths are marked `# fake path`."""
    pattern = re.compile(r"""["'][A-Za-z]:[\\/]{1,2}[A-Za-z]|parents\[[4-9]\]|\.parent\.parent\.parent""")
    offenders = [
        f"{p.relative_to(dev_paths.REPO_ROOT)}:{n}"
        for folder in ("tests", "tools")
        for p in (dev_paths.REPO_ROOT / folder).rglob("*.py")
        if p.name not in ("dev_paths.py", "test_dev_paths.py")
        for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
        if pattern.search(line) and not line.rstrip().endswith("# fake path")
    ]
    assert not offenders, offenders
