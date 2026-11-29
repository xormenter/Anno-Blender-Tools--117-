# anno117-tools

Blender 5.3 extension for importing, editing and exporting Anno 117 assets (cfg/ifo/fc, rdm, materials, textures). Only the `anno117_tools/` folder is shipped; `tests/` and `tools/` are development material. Architecture rules are in `CLAUDE.md` and ADR-0001.

## Dev setup
```
py -3.11 -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\pip install --target .blender-deps pytest hypothesis
.venv\Scripts\python -m pytest tests/core -q
.venv\Scripts\lint-imports
"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" -b --factory-startup --python-exit-code 1 -P tools/run_blender_tests.py -- tests/blender -q
```

Corpus tests (`@pytest.mark.corpus`) run in light mode by default (a few game files each). Set `ANNO117_TESTS=full` for larger samples (capped at a few dozen files); `-m "not corpus"` skips them.
