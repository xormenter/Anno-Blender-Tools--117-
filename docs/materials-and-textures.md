# Materials and textures

> **Caveat:** everything on this page was deduced from the unpacked game files and from reading shader sources, not from official documentation. It may be incomplete or wrong. Verify against the game data (or in game) before relying on it, and correct this page when you find a mistake.

## The game is the schema
Shader parameters are not hand-copied. The game folder contains `data/shaders/`:

| Folder | Content |
|---|---|
| `materials/` | `*.fxm` material descriptions (cloth, cutout, flipbook, low_poly...) |
| `fx/` | `*.fx` effect files |
| `include/` | `*.fxh` shader source includes |
| `cache/` | compiled `*.fxo`, not used |

`core/materials/shader_catalog.py` builds a `ShaderSchema` per ShaderID (effect, sections, parameters with defaults and dependencies) from the user's game folder and caches it. It is never shipped with the add-on, so no game content is redistributed. ShaderID maps to an effect (for example 0 cloth, 1 decal_pbr, 5 model_cutout, 7 model_water, 8 model_pbr, 22 model_plant). A small hand-maintained overlay (`preview_semantics.py`) says which parameters feed which preview slot; unknown shaders still get an editable parameter UI and a neutral preview. `fx_source_reader.py` resolves includes and defines so a dev tool can print, per parameter, the shader lines that use it; use it to re-check the overlay after game patches.

## Material data model
`Material.anno` holds the MATERIAL element with its parameters **in file order** (order varies between vanilla materials). Headings are entries of that list (see [file formats](file-formats.md)). The UI is drawn from the schema: sections as boxes, dependencies grey out parameters, texture parameters get an image picker. Switching shaders keeps parameters with matching keys, adds defaults, and moves the rest to an "unused" list that is not exported unless restored. `MaterialLODInfos` is kept verbatim.

## Preview node tree: generated, one way
- One versioned node group per preview family (pbr, cloth, decal, cutout, glass, water, plant); each material gets a small generated tree. The tree is marked generated and rebuilt on parameter change.
- **Export never reads the node tree.** Users can hand-edit it for renders.
- Decoding the game's channel layouts (verified against the shader sources):
  - `cModelDiffTex`: RGB albedo (sRGB decoded in the shader), A = alpha test or opacity.
  - `cModelNormalTex`: RG = normal xy, z reconstructed (`sqrt(1 - dot(xy, xy))`), B = glow factor, A = gloss. Linear data. BC5 is not usable for it.
  - Glow: B passed through `FixBC7GlowArtifacts` (below 0.35 it is squared and scaled to suppress block noise); glow colour = diffuse rgb x `cEmissiveColor`.
  - `cModelMetallicTex` (PBR only, plants have none): R = metallic, A = AO.
  - `cDyeMask`: R = dye mask; with multi-dye, R and G are two non-overlapping regions colour-picked from `cMultiDyeColorVariationTex`.
  - `cNightGlowMap`: RGB = three window groups; each instance picks one channel; at night the glow turns orange.
  - `cHeightMap` (BC4) and the `c2ndModel*` blend textures are ignored by the preview.
  - Plants: alpha-ref cut-out, double sided, vertex colour alpha = AO, no metallic.

## Textures
**References.** cfg references look like `.../maps/<name>_<role>.<ext>` with extensions `psd`, `png`, `tga` (and a few `dds`). The engine ignores the extension and loads `<base>_<q>.dds`. Keep the original extension on unchanged references. Vanilla ships almost only quality `_0`; import must fall back to the lowest existing `_q`, and writing only `_0` is the default.

**DDS facts** (vanilla):
- BC7 files use DXGI 98 (`BC7_UNORM`, not `_SRGB`), diffuse included; sRGB decoding is done in the shader. Match that on export.
- Format by role: diffuse, normal, metal BC7; height BC4; night-glow mask BC1 (rarely BC7); dye mask BC7 or BC1; multi-dye strips uncompressed 32 bpp; vertex animation textures `*.exr.dds` uncompressed A16B16G16R16F.
- Full mipmap chain is the norm and export must generate it. Sizes are mostly powers of two but not always (192, 384, 448, 768, 1536...); dimensions are padded to multiples of 4.

**Import:** decode (BC1 to BC7, BC6H) into numpy in a thread pool, write once into the texture cache as PNG or EXR named by content hash, load as an external Image with the right colour space (sRGB for diffuse, Non-Color for normal, metal, masks). Images are de-duplicated by data path, not by file name.

**Export:** an image whose `anno.data_path` points at an unchanged vanilla texture is not written; new or changed images are encoded to DDS. Encoder: etcpak (bundled wheels, BC7) with numpy for BC1/BC4; texconv is an optional, auto-detected extra on Windows and is never required. The cache key includes the encoder.

## Validation examples
Enabled texture parameter without an image (error); image outside the mod and not vanilla (error, fix-it "Copy into mod"); vertex format required by the shader does not match the mesh (error, fix-its); plain Blender material in a slot (error, fix-it "Convert to Anno material"); two materials with one name but different parameters (warning).
