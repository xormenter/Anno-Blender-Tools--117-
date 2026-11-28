# core/materials

Shader catalog derived at runtime from the user's game folder (nothing from the game is shipped).

- `fxm_parser.parse_fxm(text) -> FxmMaterial`: one `.fxm` (material name, `[option:]` list, sections with `[required:]`, params).
- `fx_source_reader.read_effect(text) -> FxEffect`: `MaterialRef Name[OPTS];` lines of a `.fx`; `resolve_includes` inlines `#include` (dev tool, best effort).
- `material_schema`: `ParamKind`, `ParamSpec`, `SectionSpec`, `MaterialDescription`, `ShaderSchema` (frozen, JSON-serialisable).
- `shader_catalog.ShaderCatalog`: `build(fs)`, `load_or_build(fs, cache_file, fingerprint)`, `shader(id)`, `shader_ids()`, `effect_for_headings()`, `unresolved_refs()`. `SHADER_EFFECTS` is the ShaderID -> effect table.
- `preview_semantics.preview_slots(shader)`: hand-made overlay naming the parameter per preview slot; `texture_role(param)`.

Contract: descriptions are looked up by their `material <Name>` line, never by file name. A section is part of a shader only if all its `[required:]` options are enabled by the effect's `MaterialRef` bracket list. Parameters or sections that are in a cfg but not here are the caller's business (keep them raw). Per-file failures are logged and skipped; unresolved refs are reported, not raised.
