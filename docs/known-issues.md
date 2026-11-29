# Known issues

- Uncontained lists (T12): only the first consecutive run of an uncontained list is decoded. About 6% of ifo files
  interleave `Dummy` / `IntersectBox` with other tags (e.g. `Dummy x7, VersionNumber, Dummy x6`); items after the
  first run stay raw fragments (lossless, but not mapped).
- ifo files in the legacy flat style (no indentation, `</>` closes, CRLF after each leaf; about 0.1% of ifo, e.g.
  `limestone_heap_*.ifo`) round-trip EQUIVALENT, not byte-identical (whitespace only).
- `MODEL.MaterialLODInfos[].Indices` and `MODEL.Colors` color entries (`ColorN.r/g/b`) stay raw fragments.
- fc steps repeat `StartDummyId`/`TargetDummyId`; the second copy is raw, so id write-back updates only the first.
- Blender 5.3 native crash (EXCEPTION_ACCESS_VIOLATION in `Mesh.normals_split_custom_set_from_vertices`, called by
  `mesh_builder.build_mesh`): seen in headless corpus batches (T41, `roundtrip_corpus.py --blender --batch-size 20`).
  Not data dependent and not deterministic: the cfgs of the crashed batch round trip IDENTICAL when run singly (a
  few single runs still crash intermittently), and the shape/finite guards on the normals do not trigger.
  `normals_split_custom_set(normals[corner_vertex])` crashes the same way (bug inside Blender's
  `mesh_normals_corner_custom_set`). Not isolated further; if it shows up in the GUI, report to Blender with
  `blender.crash.txt`. The corpus tool reports such a batch as ERROR "worker crashed".
- Add-on `register()` takes about 0.3 s (0.6 s with a cold numpy import) against the 0.1 s budget: it imports
  all ~155 bridge/ui modules for class discovery. Fixing it needs a static module manifest instead of discovery.
