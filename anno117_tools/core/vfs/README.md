# core/vfs: virtual file system

All file reads of the core layer go through a `FileSource` (protocol in `file_source.py`). Paths are `DataPath`s.

- `DirectorySource(root, name)`: a folder on disk (game folder or mod folder). Case-insensitive lookup, read-only.
- `MemorySource(files, name)`: a dict of bytes, for tests. `write()` adds files.
- `LayeredFileSystem(sources)`: ordered stack, the first source that has a path wins (`[mod, game]`).
- `FileIndex`: sorted path snapshot of a `DirectorySource`, cached as JSON; rebuilt when `root/data` or its child folders change.
- `path_resolver`: model (`.fbx` to `.rdm`), LOD, texture (`_<quality>.dds`), sibling and disk-to-game path helpers.

Missing files raise `MissingFileError` with the path. No bpy imports.
