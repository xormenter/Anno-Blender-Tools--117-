# core/library

Pure-Python side of the game library (no Blender).

- `library_index.py`: `LibraryIndex` (SQLite: `entries`, `deps`, `meta`), `LibraryEntry`, `EntryStatus` (NOT_BUILT/BUILT/STALE/FAILED), `RefreshStats`. One connection per instance: use from a single thread. `refresh` compares size/mtime, then hash; a changed cfg turns it and all transitive cfg dependants STALE. `entries_to_build` returns dependencies first (cycles broken with a warning). A changed `CONVERTER_VERSION` marks built entries STALE on open.
- `cache_key.py`: `CONVERTER_VERSION`, `compute_cache_key(file_hash, dep_hashes, converter_version)`; dependency hashes are sub-cfg cache keys plus rdm/texture file hashes (supplied by the build service).
- `dependency_scanner.py`: `scan_dependencies(bytes)` regex scan of tag texts for cfg / mesh (rdm, fbx) / texture paths.
- `catalogs.py`: `catalog_path_for`, `catalog_id_for` (uuid5), `write_catalog_file` (`blender_assets.cats.txt`).

Index paths keep their original case; lookups are case-insensitive.
