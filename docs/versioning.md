# Versioning

The addon version is `MAJOR.MINOR[.PATCH]` and it is tied to the asset library (the cached `.blend` files of the game library).

| Change | Example | Library assets |
|---|---|---|
| MAJOR or MINOR bump | 1.2 -> 1.3, 2.123 -> 2.124, 1.9 -> 2.0 | **May break.** All built entries are marked STALE and rebuilt on demand. |
| PATCH bump | 1.2 -> 1.2.1, 1.2.1 -> 1.2.2 | **Guaranteed compatible.** Existing assets are kept. |

`1.2` and `1.2.0` are the same release train. Components are compared as integers (1.10 is newer than 1.9), and MINOR is not limited to one digit.

## Which bump to use

Bump MAJOR or MINOR in the same change as anything that makes a cache blend come out different for the same game files:

- mappers and mesh / material / image builders used by the import
- the collection / asset layout (name, tags, catalog, preview)
- how sub-files are linked
- the schema version stored in elements

Use MAJOR for large or user-visible reworks (the library rebuilds the same way), MINOR for the rest of the above. When unsure whether a change affects assets, bump MINOR: a needless rebuild is cheaper than a broken library.

Use PATCH only when existing assets are guaranteed unchanged: bug fixes, UI, validation, export, logging, docs. If a "patch" fix does change how assets look, it is a MINOR bump.

## How it is enforced

- `ADDON_VERSION` in `anno117_tools/core/library/cache_key.py` is the version the code runs with. `blender_manifest.toml` (`version`, always three parts for Blender, e.g. `1.2.0`) and `pyproject.toml` must equal it; `tests/core/library/test_library.py::test_addon_version_matches_manifest` fails otherwise.
- `CONVERTER_VERSION` is `MAJOR.MINOR` of `ADDON_VERSION`. It is part of every cache key and stored in the library index. On open, if the stored value differs, all built entries become STALE and are rebuilt when needed; a PATCH change leaves it unchanged.
- The stored value is the only record of what built the library, so a downgrade across MINOR versions also rebuilds.

## Release steps

1. Pick the bump from the rules above.
2. Set the new version in `ADDON_VERSION`, `anno117_tools/blender_manifest.toml` and `pyproject.toml`.
3. Run the core tests (`python -m pytest tests/core -q`).
