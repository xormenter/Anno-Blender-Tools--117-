# anno117-blender-tools

Blender 5.3 extension for importing, editing and exporting Anno 117 assets (cfg/ifo/fc, rdm, materials, textures). Only the `anno117_tools/` folder is shipped; `tests/` and `tools/` are development material. Architecture rules are in `CLAUDE.md` and ADR-0001.

## Dev setup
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
