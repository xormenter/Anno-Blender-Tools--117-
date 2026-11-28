# core/geometry

Pure numpy geometry code (no `bpy`/`mathutils`). One section per module; later tasks add their own section.

## coordinate_system.py / quaternion.py (T04)

The only Anno <-> Blender conversion (D1, `COORD_VERSION = 1`). Anno is Y-up, Blender is Z-up; Anno `(x, y, z)`
maps to Blender `(x, z, y)`:

```
M = | 1 0 0 |     det M = -1,  M^-1 = M,  M4 = M padded to 4x4
    | 0 0 1 |
    | 0 1 0 |
```

Derivation: points convert as `p_b = M p_a`. A transform `A = T(p) R(q) S(s)` acting in Anno space becomes
`B = M4 A M4^-1` in Blender space, i.e. translation `M p`, rotation `M R M^-1`, scale `(sx, sz, sy)`. Because `M`
is a reflection, handedness flips: triangle winding is reversed (`flip_winding` swaps corners 1 and 2) so face
normals computed from corners agree with the converted vertex normals. For quaternions, conjugating by a
reflection maps `(x, y, z, w)` to `(-M v, w) = (-x, -z, -y, w)`. A rotation by `t` about Anno +Y becomes
`R_z(-t)` in Blender, hence dummy `RotationY` degrees -> Blender `rz = -radians(yaw)`.

`blender_matrix_to_transform(m, previous)` returns `previous` unchanged if it still produces `m` (D3, keeps
quaternion sign and Scale/NonUniformScale split); otherwise it decomposes (column norms, negative det -> negative
x scale, SVD for the closest rotation). Vertex arrays are float32, single transforms float64; positions are a
pure permutation so `-0.0` survives.

## vertex_format.py / rdm_mesh_reader.py / skeleton.py (T13)

`read_rdm_meshes(data) -> RdmContent` decodes every mesh with `np.frombuffer` views over the whole vertex buffer (no
per-vertex Python; 200k vertices in about 0.11 s). `VertexFormat` parses/describes layout names via the vendored
`rdmlayout`; bad names raise `UnsupportedError`.

Kind letters (vendor `rdmlayout._KINDS`/`_STRUCT`, `rdmread.SVertexElement.code`):

| kind | on disk | decoded as |
|---|---|---|
| `h` | float16 x count | float32 |
| `f` | float32 x count | float32 |
| `s` | uint16 x count | not decoded, kept in `extra` |
| `b` | packed 4 bytes (type 5) | direction `b/127.5 - 1` (N, G, B); colour, weight `b/255`; bone index uint8 |
| `c` | packed 4 bytes, cloth colour (subtype 4) | `b/255` |

Rules (credit: anno-toolbox, MIT, `models/rdmmesh.py`, `formats/rdmglb.py`):
- Positions: xyz of `P4h`/`P3f` (w dropped), then `(x, z, y)`. Indices: `flip_winding`; submeshes keep their ranges.
- Normals: packed or float, normalised, then `directions_to_blender`. Tangents and bitangents are stored negated
  (T = -dP/du, B = -dP/dv, rdm.md), so they are negated back, normalised and converted.
- Bitangent sign: `+1` if `dot(cross(N, T), -B) >= 0`, else `-1` (all in Blender space; `-B` because Blender UV
  `v' = 1 - v` flips dP/dv).
- UV: the toolbox glTF exporter does not flip v (rdm.md: "v not flipped"), so glTF UV = rdm UV and Blender
  `v' = 1 - v`. Several `T` elements give several UV sets.
- Colours: `C4b`/`C4c` bytes `/255`, `C4h` halves as stored; at most two sets, further ones go to `extra`.
- Skin: `I4b` -> uint8; `W4b` -> `/255`, columns beyond `bones_per_vertex` (1..3) zeroed; no `W4b` or one bone ->
  weights `(1, 0, 0, 0)`.
- Unknown / surplus elements: `extra["<code>_<index>"] = (V, size)` raw bytes.
- Skeleton joints: position as stored (the inverse bind pose) permuted to Blender; rotation un-conjugated, then
  `(x, y, z, w) -> (-x, -z, -y, w)`; parent `-1` for roots; name as latin-1 bytes.

## corner_arrays.py / vertex_welder.py / vertex_codec.py / rdm_mesh_writer.py / rdm_meta.py (T18)

`weld(CornerArrays, VertexFormat) -> MeshArrays`: triangles are stably sorted by material slot (one `Submesh` per used
slot, slot order, G12), then every corner is keyed by (vertex index, normal, tangent, sign, UVs, colours, joints,
weights) **quantised to what the format stores** (`vertex_codec`: half -> float16, packed bytes -> `round((c+1)*127.5)`
or `round(x*255)`). `np.unique` on the int32 key rows (as void) gives unique vertices; output order is order of first
use, so a file already in that order is stable. Only streams the format has are kept.

`write_rdm_mesh(arrays, fmt, material_count, meta)`: Blender -> Anno (positions/directions permuted, winding flipped),
elements packed with the inverse of the reader (tangent stored negated, bitangent = `cross(N, T) * sign`, UV `v -> 1-v`,
P4h `w = 0` as in vanilla), indices u16 or u32 by the vendored writer, bbox from the stored positions.
Missing streams: normal +Z, any perpendicular tangent, white colours, UV 0, joints 0 / weight (1,0,0,0).
`RdmMeta` carries header size, export strings/path, `+0x1c` floats, material names/textures/`word8`, mesh name,
skeleton index, bones per vertex and the skeletons; `to_json()/from_json()`. Not carried: animations, extra streams.
Because the bitangent is re-derived from N, T and the sign, its packed bytes may move by one step once; formats without
`B` (and everything else) round-trip byte-identically.

## bounds.py / vertex_format_rules.py (T18)

`Aabb`, `aabb_of_points`, `aabb_union`, `transform_aabb(aabb, matrix4)`, `main_bounds(parts, mesh_parts)` (Radius =
|Extent|, E5). `derive_vertex_format(...)` picks the layout from skinning, colour sets and UV sets; `current` wins while
it still supplies everything the mesh has.
