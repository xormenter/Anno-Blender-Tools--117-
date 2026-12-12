# Contributing

Humans and AI agents follow the same rules. Agents read `AGENTS.md` / `CLAUDE.md` first; both point here.

## Prerequisites
- Windows, Linux or macOS, Python 3.11 (tests) and Blender 5.3 (runs Python 3.13).
- The **unpacked Anno 117 game files** (a folder that contains `data/` and `shared/`). Many tests are corpus tests over real game files; without the game folder they skip silently and a run is not green. Game files are read only and are never copied into the repo.
- anno-toolbox is optional (only for comparing poses with its reference rig).

## Setup
On Windows the venv tools live in `.venv\Scripts\`; on Linux/macOS use `.venv/bin/` and `python3.11`.

```
py -3.11 -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python tools/build_extension.py
.venv\Scripts\pip install --target .blender-deps pytest hypothesis
.venv\Scripts\pip install --target .blender-deps --no-deps anno117_tools/wheels/archspec-*.whl anno117_tools/wheels/etcpak-*win_amd64.whl
```

`build_extension.py` downloads the etcpak/archspec wheels into the gitignored `anno117_tools/wheels/` and builds the zip into `dist/`. `.blender-deps` is the extra site-packages folder used by the Blender test runner (adjust the etcpak wheel name for your platform). Install `pre-commit` hooks with `pre-commit install` if you like.

### Machine-specific paths
Paths outside the repository are resolved in one place, `tools/dev_paths.py`; tests and tools never hard-code them. Copy `local_paths.example.toml` to `local_paths.toml` (gitignored) and fill it in, or set environment variables (they win over the file).

| Key | Environment variable | Used for |
|---|---|---|
| `game_dir` | `ANNO117_GAME_DIR` | corpus tests and corpus tools (**set this before any test run**) |
| `blender` | `BLENDER` | `run_blender_tests.py`, `build_extension.py`, `roundtrip_corpus.py`; default: `blender` on PATH, else the standard install folder |
| `anno_toolbox` | `ANNO117_TOOLBOX_DIR` | comparing poses with the anno-toolbox reference rig |

## Commands (from the repo root)
Always run Python tools through the venv. `tests/conftest.py` aborts pytest otherwise.

```
.venv\Scripts\python -m pytest tests/core -q
.venv\Scripts\python tools/run_blender_tests.py tests/blender -q
.venv\Scripts\python -m ruff check anno117_tools tests tools
.venv\Scripts\python -m ruff format anno117_tools tests tools
.venv\Scripts\python -m mypy anno117_tools/core
.venv\Scripts\lint-imports
```

Run all of them before a commit. CI only lints (GitHub runners have no game files or Blender), so a green CI does not mean the tests pass.

Check the skip reasons of a run (`-rs`) before calling it green. Without `game_dir` the counts drop (for example 364 passed / 36 skipped instead of 390 / 10). Corpus tests (`@pytest.mark.corpus`) use light mode (a few game files each); set `ANNO117_TESTS=full` for larger samples (capped at a few dozen files); `-m "not corpus"` skips them. Texture tests need etcpak: core tests use `.venv`, Blender tests use `.blender-deps`; if they fail or skip for etcpak, redo the `pip install --target .blender-deps` step.

## Conventions
The layer rules, error handling and domain model are in [architecture](architecture.md); read it before your first change. In short: Python 3.11 compatible, `from __future__ import annotations`, relative imports inside the package, type hints everywhere, no `print`, no bare `except`, one public class per file, synthetic fixtures only (never game files). Keep the `README.md` of a `core/`/`bridge/` folder current when you change its contract.

Tests: every public function or class gets tests. Core tests go in `tests/core/<area>/`, Blender tests in `tests/blender/<area>/`, fixtures in `tests/fixtures/<area>/`, self-written. Each failure path you guard (a caught exception, a placeholder) gets a test. Corpus tests are opt-in via the game folder.

Reference pages for the schema fields: `python tools/field_reference.py`, then `mkdocs serve -f docs/mkdocs.yml`.

## Working with AI agents
- Point the agent at `AGENTS.md`. It contains the rules and commands above in short form.
- Give each agent its own git worktree. A new worktree lacks the gitignored machine files: copy `local_paths.toml` and junction `.venv`, `.blender-deps` and `anno117_tools/wheels` from the main checkout (`cmd /c mklink /J .venv <main>\.venv`), or tests abort or skip.
- Agents must not change `pyproject.toml` or the shared base types in `core/domain/` and `core/errors.py` casually; if a task needs it, say so in the pull request.
- Run long corpus tools on a small `--sample` first and redirect long output to a file.

## Documentation rules
- `docs/` holds generally valid information only: how things work, rules, format findings, known issues. No task plans, status reports, review logs or work-in-progress notes; those belong in the pull request or issue.
- When you learn something about a file format or the game that is not obvious, put it into the matching page ([file formats](file-formats.md), [meshes](meshes-and-coordinates.md), [materials](materials-and-textures.md), [animations](animations-and-sequences.md), [particles](particles.md)) with how it was verified. Format knowledge is deduced from game files, not official: say so, and mark guesses as guesses.
- Record newly found limitations in [known issues](known-issues.md) and remove entries when fixed.

## Versions and releases
`MAJOR.MINOR` bumps may invalidate the asset library, `.PATCH` bumps never do; see [versioning](versioning.md). A release is a tag `vX.Y.Z` pushed to GitHub; the workflow builds the zip. Release after a commit that changes user-visible behaviour, only when tests, ruff, mypy and lint-imports are green; do not tag for docs-only, tests-only, CI-only or refactor-only commits. Never move an existing tag. Before a release, run the [manual in-game checklist](manual-test-checklist.md).
