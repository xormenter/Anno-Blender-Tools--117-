# Particles (`.rdp`)

A PARTICLE part imports as a sphere Empty that owns the cfg element (transform, `FileName`, transformers).
When its `.rdp` file can be found, the Empty also gets a child `<name>.fx` that plays the effect in the viewport
and in renders. The child can't be selected and is never exported. Design: plan `17-particles.md`.

## What an `.rdp` is

It is a recording of a particle effect that was already simulated, not a simulation. For every particle, the file
stores its first and last frame. For every frame in between, it stores the position, rotation, scale and RGBA
colour, plus one to six sprite materials. Code: `core/particles/` (`RdpFile`, `RdpTicks`, `read_rdp` /
`write_rdp`, byte-exact on all 417 game files).

## How the preview works

- **Cache mesh `RDP:<stem>`**: one vertex per particle-frame. It holds the attributes `anno_frame`, `anno_mat`,
  `anno_rot`, `anno_scale`, `anno_color`, `anno_billboard`, `anno_age` and `anno_age_s`. Every particle that plays
  the same file shares this one mesh.
- **Node group `ANNO_RDP_Playback`**: keeps the vertices of the current recording frame and draws each one as a
  quad. View-aligned materials face the 3D viewport (a timer keeps the tiny helper Empty `ANNO_ParticleView` on the
  view, since Geometry Nodes cannot read it) and the active camera in renders; others are turned by the rotation
  track. Inputs: `Start` (the scene time in seconds where frame 0 plays), `Speed`, `Frame Time`, `Frame Count`
  and `Loop`.
- **Positions** are signed 16-bit values: `Center + value / 32767 * Extents`, so every particle starts at the
  emitter.
- **Materials `RDP:<stem>:<i>`**: unlit sprites, either additive or alpha-blended. The colour is texture × tick
  colour × object colour. The `cropUVWH` atlas crop is applied. Flipbooks are detected from the texture: square
  n×n sheets with transparent gutters, and horizontal strips of square cells. A flipbook cell is picked from the
  particle's age, or from `MovieFPS` when that is set. The materials are linked to the object's material slots,
  because the quads the node group builds have no material list of their own.

## How the effect follows the asset

| Game behaviour | Preview |
|---|---|
| VISIBILITY_TRANSFORM conditions | The child is hidden together with its Empty (condition state) |
| COLOR_TRANSFORM tint | The Empty's object colour is copied to the child, and the material multiplies by it |
| Sequence effect track (`ParticleID`) | The child shows during the track span and plays from the span start. It loops only if the file is looped |
| cfg `TimeScale` | Sets `Speed` (playback rate) |
| cfg `Color` / `Alpha` | Multiplied onto the child's object colour, together with the COLOR_TRANSFORM tint |
| `EmissiveRampPath` (else `AlbedoRampPath`) | The sprite's green channel indexes the ramp, which gives its colour. Fire sprites are pure green masks, so without the ramp they showed green |
| cfg `SubImageSize` | The flipbook layout (columns x rows); without it the texture is scanned |
| Standalone (no sequence) | The effect loops so it stays visible while you scrub |

## Not previewed yet

- Six-way smoke lightmaps.
- Refraction, `LineType` ribbons, wave and churn particles.
- Exact `ColorBoost` brightness: the preview uses a gentle approximation.
- How the rotation bytes encode non-billboard orientation is still unknown.
- Authoring and baking new `.rdp` files is planned (`17-particles.md` phase 3). Unchanged files are referenced by
  path, so exports keep them as they are.
