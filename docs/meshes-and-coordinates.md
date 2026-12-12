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
`VertexFormat` parses strings like `P4h_N4b_G4b_B4b_T2h_I4b_W4b` (position half, normals/tangent/bitangent byte, UV half, joint indices and weights byte). The exporter (`vertex_format_rules.derive_vertex_format`) keeps the imported format while it still fits the mesh, otherwise derives one from skinning (I4b/W4b), colour sets and UV sets; the shader is not used yet. Validation reports a missing colour attribute or more than 4 weights per vertex, with fix-its.

### What the game does with each element (research, 2026-12-12)
The game ships readable HLSL in `data/shaders` (`fx/*.fx`, `include/*.fxh`, `materials/*.fxm`; compiled permutations in `cache/windx12/*.fxo`). Findings from that source and from random samples (3000 cfgs, 2500 rdms). *Verified* = read in shader source or measured; *guess* = inferred.

**Vertex input** (`include/model_base.fxh`, `VSInModel`), verified:
- Always read: position, normal, UV0.
- Tangent/bitangent (`G`/`B`) are **never read**: they sit behind `VERTEX_TANGENT`, which `NO_TANGENT_FRAME_EXPORT` (always defined) disables. Their precision does not matter.
- UV1 (`TexCoord2`) only with `SECOND_UV_CHANNEL_ENABLED`, defined only by `model_vat2.fx`/`model_vat3.fx`. In the sample UV1 is a 1D vertex-animation-texture lookup (u 0..1, v constant 0.99), not a lightmap or tiling UV. It occurs in `P3f_N4b_G4b_B4b_T2f_T2f_C4b/C4h` ("die" meshes of walls, towers, siege weapons).
- Bone indices/weights are sized by `NUM_BONES_PER_VERTEX` = the cfg `NumBonesPerVertex`.
- Vertex colour (`COLOR0`) only with `VERTEX_COLOR_ENABLED`, switched on by material options, **not by the format string**: `VERTEX_COLORED_TERRAIN_ADAPTION`, `VERTEX_COLORED_LOCAL_PIVOTS`, `VERTEX_COLOR_WIND_RIPPLES_ENABLED`, `ENABLE_CAM_DEPEND_ALPHA`, `MATERIAL_BLEND_ENABLED`, `PLANT_VERTEX_AO_ENABLED`, `MODEL_TREE_SHADER`.

**Vertex colour channels** (per the shader source comment, verified as documented intent):

| Channel | Meaning |
|---|---|
| R | trunk/leaf mask (trees), foam (water) |
| G | local pivot offset X |
| B | local pivot offset Z; terrain-adaption strength when G == 0 |
| A | wind ripples (PBR), material blend, or per-vertex AO (trees) |

Corpus data agrees (guess at exact semantics): tree R correlates with height (`tree_palm_01_03_lod0.rdm`, r = 0.67); sail meshes carry many distinct G/B values without height correlation (pivots); many plants are constant (1,0,0,x). Consequence: a white default fill is wrong where pivot or mask options are on (white G/B = full pivot offset, white R = all leaf).

Unexplained: meshes with two colour sets (`C4b_C4b`) have C1 clustered around 0.5 and anti-correlated with height; meaning unknown.

**cfg vs rdm format**, verified on 200 models: 132 equal, 63 rdm is a subset of the cfg format, 5 differ, all cloth or VAT. Cloth materials carry the placeholder `P3f_N3b,T2f` while the rdm is `P3f_N3f_G3f_B3f_T2f_C4c`. How the engine builds the input layout at runtime is not known.

**Shader ID vs format**, verified: one ShaderID is used with several formats (PBR, ID 8: `P4h_N4b_T2h_C4b`, `P4h_N4b_G4b_B4b_T2h`, `..._I4b_W4b`, `..._T2h_C4b`, `..._C4c`), so the shader does not determine the format. Shader ID 1/2 materials use `P3f_N3f_G3f_T2f_T1f_T1f_T1f`, which is not in `KNOWN_FORMATS`.

**Open issues:** some VAT meshes decode UV0 to junk (e.g. `1e10` in `roman_tower_02_die_02_01_lod3.rdm`), possibly a reader bug. Planned addon work: label colour channels from the material options, per-option defaults instead of white, a cfg/rdm format check that allows subsets and ignores the cloth placeholder.

## Skeletons and animation
- The rdm skeleton becomes an Armature (bones created in Edit Mode from joint bind poses). The original joint matrices are kept per bone so an unedited skeleton exports its bind pose bit-exact.
- Animation rdms become Actions (keyframes added in bulk with `foreach_set`), loaded lazily per model. See [animations and sequences](animations-and-sequences.md) for the cfg side.
- Skinned meshes export with an unchanged skeleton; re-weighted meshes are fine.
