# core/textures

DDS export, no bpy. Import needs nothing here (Blender loads `.dds` directly, G4).

- `mipmaps.build_mips(rgba, srgb)`: box-filter chain to 1x1 (floor sizes, linear-light averaging for diffuse), float32 0..1.
- `texture_export_plan`: `format_for_role` (G5), `TextureJob` (target without suffix; writes `<target>_<q>.dds`, quality q = downscale 2**q).
- `bc_encoder.encode(level, fmt, backend)`: raw data of one level. ETCPAK (BC1/4/5/7, lazy import, only third-party import in core), NUMPY (BC1/BC4/BC5, bounding-box endpoint fit), TEXCONV (optional subprocess). Missing backend/format -> `UnsupportedError`.
- `dds_writer.write_dds(levels, w, h, dxgi)`: `DDS ` + 124-byte header + DX10 header; sizes validated.
- `encode_worker`: `encode_texture_job(job)` and `run_jobs(jobs, max_workers)` (spawn process pool, per-job failure isolated into `JobResult.error`). Inside Blender `sys.executable` is Blender's bundled python, which works as the child executable.
