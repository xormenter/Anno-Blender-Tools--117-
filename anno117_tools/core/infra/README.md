# core/infra: shared helpers

- `settings.py`: `Settings` value object (contract).
- `cache_directory.py`: `CacheDirectory`, cache root and per-category subfolders.
- `content_hash.py`: blake2b hashes of bytes, files and numpy arrays.
- `logging_setup.py`: package logger setup (rotating file in the cache dir plus stderr at WARNING), idempotent, with teardown.
- `text_escape.py`: reversible escaping of bytes into printable text for Blender string properties.

No bpy imports. Helpers hold no module-level state.
