# Contributing

On Windows the venv tools live in `.venv\Scripts\` (`.venv\Scripts\python`); on Linux/macOS use `.venv/bin/python`.

Python 3.11 (tests) and 3.13 (Blender). Set up with `pip install -r requirements-dev.txt`. Before a commit run:

```
python -m ruff check anno117_tools tests tools
python -m ruff format anno117_tools tests tools
python -m mypy anno117_tools/core
lint-imports
python -m pytest tests/core -q
blender -b --factory-startup --python-exit-code 1 -P tools/run_blender_tests.py -- tests/blender -q
```

Rules: relative imports inside the package, type hints everywhere, no `print`, no bare `except`, one public class per file, synthetic fixtures only (never game files). Field reference pages: `python tools/field_reference.py`, then `mkdocs serve -f docs/mkdocs.yml`.

Versions: `MAJOR.MINOR` bumps may invalidate the asset library, `.PATCH` bumps never do; see [versioning](versioning.md).

## Development setup
On Windows (on Linux/macOS use `.venv/bin/python` and `.venv/bin/pip`, and `python3.11 -m venv .venv`):
```
py -3.11 -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\pip install --target .blender-deps pytest hypothesis
.venv\Scripts\python -m pytest tests/core -q
.venv\Scripts\lint-imports
.venv\Scripts\python tools/run_blender_tests.py tests/blender -q
```

## Machine-specific paths
Paths outside the repository are resolved in one place, `tools/dev_paths.py`; tests and tools never hard-code them.
Copy `local_paths.example.toml` to `local_paths.toml` (gitignored) and fill in what you have, or set the environment
variables instead (they win over the file). Everything is optional: tests that need a missing path are skipped.

| Key | Environment variable | Used for |
|---|---|---|
| `game_dir` | `ANNO117_GAME_DIR` | corpus tests and corpus tools (`--game` defaults to it) |
| `blender` | `BLENDER` | `run_blender_tests.py`, `build_extension.py`, `roundtrip_corpus.py`; default: `blender` on PATH, else the standard install folder |
| `anno_toolbox` | `ANNO117_TOOLBOX_DIR` | comparing poses with the anno-toolbox reference rig |

Corpus tests (`@pytest.mark.corpus`) run in light mode by default (a few game files each). Set `ANNO117_TESTS=full` for larger samples (capped at a few dozen files); `-m "not corpus"` skips them.
