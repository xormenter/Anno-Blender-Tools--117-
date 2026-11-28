# bridge/validation

Validation that needs Blender data (core rules live in `core/validation`).

- `bridge_rules.py`: `run_bridge_rules(root, ctx) -> list[Issue]`. Issues carry the uid of the *object's* element.
  Codes: `material.plain`, `mesh.needs_colors`, `mesh.too_many_weights`, `texture.outside_mod`,
  `material.duplicate_name`, `ifo.polygon_not_flat`, `lod.slot_mismatch`. A crashing rule becomes `validation.rule_crashed`.
- `fixes/*.py`: each module has `FIXES: dict[str, Callable[[Context, Issue], None]]`; modules starting with `_` are helpers.
  A fix raises `AnnoError` when it cannot run. `fix_registry.discover_fixes()` / `find_fix(id)` collect them.
