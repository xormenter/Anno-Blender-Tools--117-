# Anno 117 Tools (Blender 5.3 extension)

Read [docs/architecture.md](docs/architecture.md) (binding rules) and [docs/contributing.md](docs/contributing.md) (setup, tests, conventions) first. File format findings are in `docs/file-formats.md`, `docs/meshes-and-coordinates.md`, `docs/materials-and-textures.md`. Every `core/`/`bridge/` folder has a `README.md` with its contract.

## Rules (details in docs/architecture.md)
- Python 3.11 compatible (Blender runs 3.13). Every module starts with `from __future__ import annotations`.
- Relative imports only inside `anno117_tools`; tests import absolutely.
- Layers: `core` (no bpy/mathutils/bmesh/gpu) < `bridge` < `ui`. `vendor` only imported by core/geometry rdm_mesh_reader/writer, vertex_format.
- One public class per file, frozen slotted dataclasses, tuples for collections, no module-level mutable state, no `print`, no bare `except`.
- Type hints everywhere; mypy strict on `core`.
- Discovery, no central lists: `BPY_CLASSES`, `REGISTER_PRIORITY`, `register_extra`/`unregister_extra`, `MAPPERS`, `RULES`, `FIXES`, `MENU_ITEMS`.
- Logging via `logging.getLogger(__name__)`. Never crash Blender: catch `Exception` at every Blender callback and per-element/per-file boundary, `log.exception` with path+uid, record an `Issue`, continue with a placeholder. Export is the exception: any failed element blocks that asset's export. Never `except Exception: pass`.
- Shared base types (`core/errors.py`, `core/domain/`, `core/schema/*_spec.py`) and `pyproject.toml`: change only deliberately, with all dependants and tests in the same commit; say so in the summary.
- `docs/` holds generally valid information only. Never add task plans, status reports, review logs or per-task notes there; put non-obvious format findings into the matching docs page.
- Stay inside the files your task needs; do not refactor unrelated code.

## Commands (from repo root)
ALWAYS run pytest, ruff, mypy and lint-imports through `.venv\Scripts\...` (never the system `python`/`pytest`); `tests/conftest.py` aborts pytest otherwise. Blender tests run only via Blender (below).
```
.venv\Scripts\python -m pytest tests/core -q
.venv\Scripts\python -m ruff check anno117_tools tests tools
.venv\Scripts\python -m ruff format anno117_tools tests tools
.venv\Scripts\python -m mypy anno117_tools/core
.venv\Scripts\lint-imports
.venv\Scripts\python tools/run_blender_tests.py tests/blender -q
```
Paths outside the repo (game folder, Blender, anno-toolbox) come only from `tools/dev_paths.py` (environment variable or gitignored `local_paths.toml`, see docs/contributing.md). Never hard-code such a path in tests or tools; use `game_dir` (fixture), `dev_paths.FIXTURES_DIR` / `REPO_ROOT` for repo paths.
Corpus tests (`@pytest.mark.corpus`) run in light mode by default (a few game files each). Set `ANNO117_TESTS=full` for larger samples (capped at a few dozen files); `-m "not corpus"` skips them.
Game files are read-only and never copied into the repo; corpus tests need `ANNO117_GAME_DIR` (`@pytest.mark.corpus`).
Contributors are assumed to have the game installed (unpacked). Set the game dir (`game_dir` in `local_paths.toml`, or `ANNO117_GAME_DIR`) before any test run; without it corpus tests and about 26 Blender tests skip silently (364 passed / 36 skipped instead of 390 / 10). Check skip reasons (`-rs`) before calling a run green.
Texture tests need etcpak: core tests use `.venv` (has it); Blender tests use `.blender-deps`, which must hold etcpak + archspec (first run `.venv\Scripts\python tools/build_extension.py` to download the wheels; rebuild: `.venv\Scripts\python -m pip install --target .blender-deps --no-deps anno117_tools/wheels/archspec-*.whl anno117_tools/wheels/etcpak-*win_amd64.whl`). If texture tests fail/skip for etcpak, run that command instead of treating it as unrelated.
A new git worktree lacks the gitignored machine files: copy `local_paths.toml` and junction `.venv`, `.blender-deps` and `anno117_tools/wheels` from the main checkout (`cmd /c mklink /J .venv <main>\.venv`), or tests abort or skip.

## Releases (automatic zip)
GitHub builds the installable extension zip only when a tag `vX.Y.Z` is pushed (`.github/workflows/release.yml` creates the release and attaches `anno117_tools-<version>.zip`). Without a tag there is no zip. CI itself only lints (no game files on GitHub), so run the tests locally first.
- After a commit on `main` that changes user-visible behaviour (features, fixes, export/import/UI changes), release it: bump the version per `docs/versioning.md` (`ADDON_VERSION`, `blender_manifest.toml`, `pyproject.toml`; this bump is allowed despite the pyproject rule above), run the tests, commit, then `git tag vX.Y.Z` and `git push origin main vX.Y.Z`.
- Do NOT tag for docs-only, tests-only, CI-only or refactor-only commits, or when tests/ruff/mypy/lint-imports are not green. Never reuse or move an existing tag; take the next PATCH (or MINOR, see versioning.md) instead.
- Tag only when the user's task is complete, and mention the tag in your final report. Batch several small commits into one release rather than tagging each.
