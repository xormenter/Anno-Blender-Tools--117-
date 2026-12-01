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
- Multi-mesh rdm files (about 4% of the corpus, e.g. `market_desk_11.rdm`, `residence_tier01_estate02_wall.rdm`)
  are imported as ONE merged Blender mesh (`core/geometry/mesh_merge.py`). Their meshes are separate objects of the
  artist's scene that share the file's material table, and the cfg's MODEL draws all of them, so one mesh with
  per-face materials is the correct model. Consequences:
  - Unedited meshes are not rewritten: export keeps the original rdm byte for byte.
  - An edited (or force-rewritten) multi-mesh rdm is written as a single mesh: same geometry and materials, but
    one mesh record instead of N, different mesh names and a different byte layout. A rdm round trip of such a file
    is therefore NOT byte-identical and not field-equal at the mesh level; this is expected, not a regression. Treat
    it as EQUIVALENT when vertex count, triangle count and per-material triangle sets match.
  - Meshes that cannot be joined (different vertex formats, layouts or skeletons) keep the old behaviour: the first
    mesh is imported with WARNING `mesh.multiple`. Only `wildlife/horses/rdm/pony_02.rdm` hit this in a
    3000-file sample: its body is `P3f_...` and a stray `celtic_chariot_front_single` piece is `P4h_...`. No vanilla
    cfg references that file (`pony_02.cfg` uses `pony_01.rdm`), so it looks like a leftover export.
