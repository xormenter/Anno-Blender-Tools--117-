# Architecture

The binding decisions are in [ADR-0001](decisions/ADR-0001-architecture-baseline.md). Summary:

- `core/`: no Blender imports (stdlib, numpy, vendored formats only). The domain model is generic: schema-driven `Element` trees, unknown content kept as raw fragments.
- `bridge/`: Blender-facing mapping, mesh/material/texture building, jobs and services. Imports `core`, never `ui`.
- `ui/`: operators, panels, lists, menus. No format or domain logic.
- Relative imports only inside the package; layer rules are enforced by import-linter in CI.
- Failures never crash Blender: per-element errors are logged, recorded as issues and replaced by placeholders; only export stops for incomplete data.
