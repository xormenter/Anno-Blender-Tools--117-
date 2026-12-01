# bridge/materials

MATERIAL `Element` <-> Blender `Material`.

- `MaterialBuilder.build(element, ctx, catalog)`: dedupes by element hash (uid ignored), stores the element in `Material.anno.element`, loads enabled texture fields into `AnnoFieldItem.image`, builds the preview tree. `extract(mat, ctx, asset_dir)` never reads the node tree; images whose `anno.data_path` differs from the field (or that are new/dirty) update the path and add an `ImageExport`.
- `ImageLoader.load(text, role)`: `texture_candidates` with the quality setting, dedupe by DataPath, sRGB for diffuse else Non-Color; missing -> shared magenta `AnnoMissingTexture` + issue `texture.missing` (never exported).
- `PreviewNodeGroupFactory`: one group `AnnoPreview_<FAMILY>_v1` per family (PBR/CLOTH full, others simplified), shared input interface; `rebuild(mat, state)` clears and rebuilds the material tree.
- `PreviewUpdater` / `refresh_material(mat)` / `register_extra()`: hash of the stored fields in `mat["_anno_preview_hash"]`; a subscriber of the update dispatcher rebuilds changed materials and pushes night/player colour.
