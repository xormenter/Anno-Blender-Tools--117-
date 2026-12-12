# Review 1 (QA)

Zip: dist/anno117_tools-<version>.zip (5,921,139 bytes; build OK, `extension validate` OK).
Environment: Blender 5.3.0, headless (`-b`) because the Blender MCP tools were not available to this reviewer; renders are Workbench renders (docs/qa/img/r*.png), not GUI viewport screenshots. Library panel UI and library build were NOT exercised.

## Verified
- Install via `blender --command extension install-file -r user_default -e zip` works; enabled and persisted in userpref.blend (`bl_ext.user_default.anno117_tools`).
- anno.import_asset on 6 cfgs (forum_01, residence_tier03_02, chemical_fat, archer_training_01 feedback, fire_basket_03_daynight lamp, flower_mix01): all FINISHED. Visual check of forum, residence, chemical_fat: geometry, orientation (upright, Z up), scale and textures correct, no pink. Lights imported (forum 2, chemical_fat 1).
- Export (anno.export_asset) after moving a child object: FINISHED, wrote cfg/ifo/fc. Only reported file path list checked, not byte diff.

## Findings
1. MEDIUM (UX): without the game folder set in addon preferences, import reports "Imported X.cfg" (FINISHED, Info) but all models are 8-vertex placeholder cubes, 24 empty material slots, and shared/ assets are not resolved. No warning that the game dir is unset. Suggest a visible warning/error on import when game_dir is empty or models unresolved.
2. LOW: flower_mix01 (cdlc02 ornament) and archer_training_01 feedback/ground-plane meshes render as plain white/gray flat planes (white ground tiles in forum/chemical_fat too); presumably decal/area meshes without textures, not confirmed intentional. Not verified against the game look.
3. Crash NOT reproduced: 3 headless runs x (1 + 8 repeated imports of chemical_fat, 19 meshes) plus 6-cfg batches = ~30 imports, no EXCEPTION_ACCESS_VIOLATION. Known issue stays open (call site: mesh_builder.build_mesh -> Mesh.normals_split_custom_set_from_vertices). Only exercised a handful of assets; the corpus tool batch mode is the only known repro.
4. LOW: register time, 155 modules imported (known, 0.58 s; not re-measured). (Import durations in my logs include a 10 s sleep from the QA script; not an addon issue.)
