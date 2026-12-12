# bridge/textures

Blender image -> pixels for the dds export.

- `texture_export.image_to_rgba(image)`: top-down float32 `(H, W, 4)` via `pixels.foreach_get`.
- `texture_export.pack_channels(slots, role)`: channel packing. normal: RG from `normal`, B from `glow`, A from `gloss`; metal: R from `metal`, A from `ao`; other roles return `main`. Missing extra slots use defaults (glow 0, gloss 0, ao 1). Extra slots are the red channel of an image, resized (nearest) to the main image.
- `texture_export.image_hash(image)`: hash of the 8-bit pixels; compared with `Image.anno.source_hash`.

Export step: `services/export_steps/texture_step.plan_textures(ctx)` encodes each `ctx.image_exports` entry whose hash differs from `anno.source_hash` to `<data_path without extension>_0.dds` (`run_jobs`, `settings.worker_count`), sets `source_hash` after the file is written. Pack images for a normal/metal image are named in the image ID properties `anno_pack_glow`, `anno_pack_gloss`, `anno_pack_ao`. Failures add ERROR `texture.encode_failed` and block the export.
