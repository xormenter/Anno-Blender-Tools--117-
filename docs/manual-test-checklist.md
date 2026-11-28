# Manual in-game test checklist (per release)

Automated tests prove that files round-trip. They cannot prove that Anno 117 accepts and renders the result. Run this
list once per release with a **fresh mod folder** (never the game folder). Tick every box; note the add-on version and
the game build at the top of your notes.

## 0. Setup (once)

1. Blender: Edit > Preferences > Add-ons > Anno 117 Tools. Set the game folder (unpacked `data/`), then use
   **Set Up Game Folder** (Anno tab, sidebar N panel) and wait for the index and the library build to finish.
2. Create an empty mod folder, e.g. `D:\Mods\anno117-test`. In the Anno tab set it as the **mod folder**.
3. In Anno 117 enable mod loading and point it at that folder. Keep `Player.log` open for errors.

Every case below ends with the same three checks, called **Gate**:

- **Gate A** the game starts and loads the mod without errors in the log mentioning the exported files.
- **Gate B** the asset appears in the game, correctly placed, scaled and oriented.
- **Gate C** open the exported cfg in Blender again (**Import Anno Asset (.cfg)**): it looks the same as before the export.

## 1. Static building

1. File > Import > **Import Anno Asset (.cfg)**: pick a small vanilla building, for example a roman residence.
2. Move one model part by 1 m, then **Export Anno Asset** (Anno tab > Export, or File > Export).
3. Ensure the issues list of **Validate Anno Asset** has no errors (warnings are fine).
4. In the game, build or place the asset (use the mod's asset id; the building must reference your exported cfg).
5. Expect: the moved part sits 1 m away, everything else is unchanged, textures and shadows are right. Gate A to C.

## 2. Prop-heavy building (many FILE instances)

1. Import a building with hundreds of prop sub-files (a modular level kit such as a large villa or harbour piece).
2. Export it unchanged. Expect: no `.rdm` files appear in the mod folder; only cfg, ifo and fc.
3. In the game the building looks identical to the vanilla one. Frame rate is not visibly worse. Gate A to C.
4. Use **Edit this Sub-file** on one prop, change it, return and export. Expect: only that sub-file and the cfg
   referencing it change.

## 3. Decal

1. Import an asset with decals (a residence with ground decals). Select a decal object.
2. Or add one: **Add Decal** on an asset root, choose a texture, position it on the ground.
3. Export. In the game the decal projects onto the terrain and not through walls. Gate A to C.

## 4. Light

1. Import an asset with lights (lamp post or lit building). **Add Light** adds another; change colour and radius in the
   Element panel.
2. Export. At night in the game the new light is visible with the chosen colour and radius. Day/night switching still
   works for the existing lights. Gate A to C.

## 5. Feedback (ifo / fc)

1. Import an asset with feedback and info data (a production building with workers).
2. Move a **Dummy** (worker spot) and **Add Dummy Group**; adjust the **Build Blocker** with
   **Generate Build Blocker**, and **Generate Bounding Boxes**.
3. Export. In the game: workers walk to the moved spot, the build blocker stops placement where expected, selection and
   the build preview use the new bounds. Gate A to C.

## 6. Kitbash

1. Import two vanilla assets. Select parts of the first, **Copy to Asset** onto the second asset root.
2. Export the second asset. In the game both original parts and the copied parts are present. Gate A to C.

## 7. Failure behaviour

1. Remove a texture file the asset points to from the mod folder copy of the export and re-import: a placeholder
   texture appears and an issue is listed, Blender does not crash.
2. Edit a skinned mesh (an animated unit) and export: the export reports that skinned meshes cannot be edited yet and
   keeps the original rdm; nothing half-written remains in the mod folder.

## Result

Write a line per case: PASS / FAIL, add-on version, game build, and for each FAIL the `Player.log` excerpt and the cfg
path. Attach them to the release issue.
