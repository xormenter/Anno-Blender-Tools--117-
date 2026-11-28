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
