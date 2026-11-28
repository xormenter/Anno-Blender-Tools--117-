# ADR-0001 Architecture baseline

## Context
The Anno 117 Blender extension is built from task packages by parallel agents. The plan chapters (01-13) were written before the architecture contract (`tasks/01-architecture-contract.md`) fixed the shared interfaces. Where they disagree, the contract wins. This ADR records the deviations from the plan.

## Decisions
1. Generic `Element` + schema instead of one dataclass per ConfigType (02 §2 `core/domain/graphics/*`, `info/*`, `feedback/*`). Typed *views* exist only where logic needs them (`core/domain/views/`).
2. Generic `AnnoFieldItem` collections drawn from the schema instead of PropertyGroup classes generated per ConfigType (01 §7). Reason: one storage path, no dynamic class generation, trivial schema growth; the UI is still schema-driven.
3. Each element stores its entry order (`order`); the schema order is only used for new entries (refines 03 §4 / 13 C3; makes byte-exact output independent of schema completeness).
4. Non-object child elements (transformers, sequences, tracks, animations, feedback configs...) are stored as a flattened `sub_elements` collection on their owner.
5. `tests/` and `tools/` live at the repo root, not inside the extension folder.
6. Python 3.11 compatibility (local venv), Blender 5.3 runtime.
7. Registration and plugin lookup by module discovery (§8) instead of hand-kept lists.
8. `Object.anno.asset` instead of `Object.anno_asset`; no `anno.name` (the game Name is a field); every ID type uses `.anno`.
9. Before the library exists (T38), FILE objects are placeholder Empties (no sub-file content shown).
10. No `handler_installer.py`; modules use `register_extra()`.
