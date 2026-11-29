# Contributing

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
