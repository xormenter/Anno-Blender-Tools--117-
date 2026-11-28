# bridge/mesh

Bulk (numpy `foreach_set` / `foreach_get`) conversion between `MeshArrays`/`CornerArrays` (core) and Blender meshes.

- `build_mesh(arrays, name)`: mesh with split vertices, custom normals, UV maps `UVMap`, `UVMap.001`.., `BYTE_COLOR` POINT
  attributes `Col`, `Col.001`.. (written as sRGB bytes), per-face material index from submeshes, extra streams as INT8 POINT
  attributes `_anno_raw_<name>_<k>` (one per byte column, uint8 reinterpreted as int8), `_anno_bitangent_sign`.
- `assign_vertex_groups(obj, arrays, joint_names)`: vertex groups from joint indices/weights (zero weights skipped).
- `extract_corners(obj, depsgraph, ...)`: evaluated (modifiers applied) triangulated corners, real tangents via `calc_tangents`
  on the first UV map, optional top-4 weights via `joint_index`. Object transform is not baked.
- `mesh_content_hash(arrays_or_corners)`: blake2b over all arrays.
