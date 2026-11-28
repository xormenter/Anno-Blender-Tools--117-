# core/validation

Pure validation of a `ModelAsset`. `Validator.discover()` collects `RULES` from every module in `rules/`
(modules starting with `_` are helpers). `Validator.run(ValidationTarget)` returns `Issue`s sorted by
severity (errors first), then code. A rule that raises becomes an ERROR `validation.rule_crashed`; other rules still run.

Codes: `ref.broken`, `ref.dangling`, `export.no_mod_root`, `export.inside_game_dir`, `ifo.polygon_points`,
`ifo.polygon_self_intersect`, `ifo.off_grid`, `ifo.box_negative_extent` (fix `ifo.abs_extents`),
`ifo.heightmap_size`, `ifo.no_bounding_box`, `structure.empty_main`, `structure.raw_elements`.

Bridge-only checks (mesh attributes, Blender images) live in `bridge/validation/` (T35).
