# Meshes and coordinates

> **Caveat:** everything on this page was deduced from the unpacked game files and from reading shader sources, not from official documentation. It may be incomplete or wrong. Verify against the game data (or in game) before relying on it, and correct this page when you find a mistake.

## rdm to Blender mesh
Direct, no glTF detour: `rdm bytes -> (vendored reader) -> MeshArrays (numpy) -> Mesh via foreach_set`, and the reverse on export. Reference implementations to compare against when in doubt: anno-toolbox (`formats/rdmread.py`, `rdmwrite.py`) and rdm4 (Rust, `docs/RDM_BINARY_LAYOUT.md`). A sampled vanilla rdm plus the game decides when they disagree; record the finding in the code README or here.

`MeshArrays` (structure of arrays): `positions` (V,3), `corner_vertex` (index buffer), triangles only, `normals`, `tangents`, `bitangent_sign`, `uv[k]`, `colors[k]` (u8), `joint_indices`/`joint_weights`, submesh ranges with material index, and `extra_streams` (unknown vertex elements kept as raw bytes for the round trip).

**Build** (`bridge/mesh/mesh_builder.py`): `foreach_set` with flat numpy arrays, custom normals in one call (`normals_split_custom_set_from_vertices`), UVs and colours as attributes, material index per face from the submeshes, bone weights as vertex groups, unknown streams in a hidden attribute. Models sharing one rdm share one Mesh datablock.

**Extract** (`bridge/mesh/mesh_extractor.py`): evaluated mesh (modifiers applied), `foreach_get` into numpy, vertex splitting by a per-corner key (position, normal, uv, colour, weights, quantised to the target precision) with `np.unique(axis=0, return_inverse=True)`, split by material into submeshes, pack by `VertexFormat`. The object transform is **not** baked in: the rdm is in model space and the cfg transform carries the placement.

## Coordinate system
Anno model space is **left-handed, Y up**; Blender is right-handed, Z up. The single fixed convention lives in `core/geometry/coordinate_system.py` and applies to rdm data and cfg transforms:

- Positions, normals, tangents: `(x, y, z)_anno -> (x, z, y)_blender`. The determinant is -1, so **triangle winding is reversed** (two corner indices swapped).
- Rotations are conjugated (`R_b = M R_a M^-1`), scale axes permuted (sx, sz, sy). cfg `ORIENTATION_TRANSFORM` quaternions are standard quaternions in Anno space; they are not stored conjugated like rdm joint quaternions.
- Tangents and bitangents are stored negated in rdm. `-0.0` must keep its sign through the round trip.
- Evidence for the choice: in all sampled character skeletons the toes point -Z and the left hip is at +X, which only fits a left-handed frame; ships and vehicles face +X. Buildings have no fixed front side. Characters and animals therefore face Blender -Y (out of the Front view), matching Rigify and Mixamo habits.
- The convention version is stored on every asset (`coord_version`) so future changes can migrate.
- Property-based tests round trip random transforms (including `-0.0`) through anno -> blender -> anno.

## LODs
One object per model; `anno.model.lods` lists the LOD meshes and `active_lod` swaps `obj.data`. Only LOD0 is loaded by default; others load on demand or when export needs them. Validation checks that LODs share material slots and vertex format. See [file formats](file-formats.md) for how LODs are named.

## Vertex formats
`VertexFormat` parses strings like `P4h_N4b_G4b_B4b_T2h_I4b_W4b` (position half, normals/tangent/bitangent byte, UV half, joint indices and weights byte). The exporter derives the format from the material's shader, skinning (I4b/W4b) and plants/cloth (C4b colours); only an expert override exists. Validation reports a missing colour attribute or more than 4 weights per vertex, with fix-its.

## Skeletons and animation
- The rdm skeleton becomes an Armature (bones created in Edit Mode from joint bind poses). The original joint matrices are kept per bone so an unedited skeleton exports its bind pose bit-exact.
- Animation rdms become Actions (keyframes added in bulk with `foreach_set`), loaded lazily per model. See [animations and sequences](animations-and-sequences.md) for the cfg side.
- Skinned meshes export with an unchanged skeleton; re-weighted meshes are fine.
