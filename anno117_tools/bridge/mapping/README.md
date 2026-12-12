# bridge/mapping

Generic machinery between `Element` (core) and Blender data. Mappers (`*_mapper.py`, other tasks) use it.

- `element_store.py`: `store_element(element, data, ctx, skip_lists)` / `load_element(data, ctx)`, the only Element <-> `AnnoElementData` conversion. Text goes through `text_escape`. Skipped (object) lists keep their `order` entry. `load_element` also returns empty lists for list keys present in `order` without stored items; `extract_children` replaces them.
- `build_context.py`: `BuildContext` (caches, `created`, deferred refs, `rollback_to`/`remove_created`), `SubFileProvider`, `PendingRef`. Call `resolve_refs()` once after all objects exist.
- `extract_context.py`: `ExtractContext` (`uid_of`, `load`, `extract_children`), `MeshExport`, `ImageExport`. Extraction has no fallback: failures raise `WriteError(uid=...)`.
- `children.py`: `build_children` (per-item isolation, PART fallback, issue `build.failed`) and `collect_children` (ownership rule in docs/architecture.md).
- `mapper_registry.py`: `MapperRegistry.discover()` imports `*_mapper` modules and reads `MAPPERS`; fallbacks are the mappers with `spec_names == ("*PART*",)` / `("*GROUP*",)`.
- `unique_namer.py`: `UniqueNamer`.
