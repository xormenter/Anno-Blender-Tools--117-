# core/schema

Schema-driven description of cfg, ifo and fc files. It is read-only data plus loading code.

- `element_spec.py`, `field_spec.py`, `list_spec.py`: spec dataclasses (contract).
- `schema_registry.py`: `SchemaRegistry`, the only public entry point. `load_default()` loads
  `data/`. `load_files()` loads given base files with their overlays. `validate()` lists consistency
  problems.
- `schema_loader.py`: functions only. Reads JSON, merges overlays, builds the specs.
- `data/`: schema JSON files. Format in `data/README.md`.

No bpy imports. No global state; callers keep the registry instance.
