"""Hand-made overlay: which parameter of a shader feeds which preview slot, and texture roles for export."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .material_schema import ShaderSchema


class PreviewFamily(str, Enum):
    """Preview node group family."""

    PBR = "PBR"
    PLANT = "PLANT"
    CLOTH = "CLOTH"
    DECAL = "DECAL"
    CUTOUT = "CUTOUT"
    WATER = "WATER"
    NEUTRAL = "NEUTRAL"


@dataclass(frozen=True, slots=True)
class PreviewSlots:
    """Parameter names per preview slot (None when the shader has no such parameter)."""

    family: PreviewFamily
    diffuse_tex: str | None = None
    diffuse_color: str | None = None
    normal_tex: str | None = None
    metal_tex: str | None = None
    height_tex: str | None = None
    night_glow_tex: str | None = None
    dye_mask_tex: str | None = None
    multi_dye_tex: str | None = None
    gloss_tex: str | None = None
    alpha_tex: str | None = None
    separate_ao_tex: str | None = None
    alpha_mode: str = "OPAQUE"  # "OPAQUE" | "CLIP" | "BLEND"
    channel_layout: tuple[tuple[str, str], ...] = ()  # (slot, channel meaning)


_PBR_LAYOUT = (
    ("normal_tex", "RG = normal xy (z rebuilt), B = glow factor, A = gloss"),
    ("metal_tex", "R = metallic, A = ambient occlusion"),
    ("dye_mask_tex", "R = dye mask"),
    ("night_glow_tex", "one channel per window group"),
)
_CLOTH_LAYOUT = (
    ("normal_tex", "RG = normal xy (z rebuilt), B = glow factor, A = gloss"),
    ("metal_tex", "R = metallic, A = ambient occlusion"),
    ("dye_mask_tex", "R = dye mask"),
)

_FAMILY_BY_SHADER = {
    0: PreviewFamily.CLOTH,
    1: PreviewFamily.DECAL,
    5: PreviewFamily.CUTOUT,
    6: PreviewFamily.DECAL,
    7: PreviewFamily.WATER,
    8: PreviewFamily.PBR,
    21: PreviewFamily.PLANT,
    22: PreviewFamily.PLANT,
    23: PreviewFamily.PLANT,
    26: PreviewFamily.DECAL,
}


def _present(shader: ShaderSchema, name: str) -> str | None:
    return name if shader.param(name) is not None else None


def preview_slots(shader: ShaderSchema) -> PreviewSlots:
    """The preview slot assignment of ``shader``. Unknown shaders get NEUTRAL with a diffuse texture if one exists."""

    def has(name: str) -> str | None:
        return _present(shader, name)

    family = _FAMILY_BY_SHADER.get(shader.shader_id, PreviewFamily.NEUTRAL)
    if shader.shader_id in (8, 21, 22, 23):
        return PreviewSlots(
            family=family,
            diffuse_tex=has("cModelDiffTex"),
            diffuse_color=has("cDiffuseColor"),
            normal_tex=has("cModelNormalTex"),
            metal_tex=has("cModelMetallicTex") if shader.shader_id == 8 else None,
            height_tex=has("cHeightMap"),
            night_glow_tex=has("cNightGlowMap"),
            dye_mask_tex=has("cDyeMask"),
            multi_dye_tex=has("cMultiDyeColorVariationTex"),
            gloss_tex=has("cGlossTex"),
            alpha_tex=has("cAlphaTex"),
            separate_ao_tex=has("cSeparateAOTex"),
            alpha_mode="CLIP",
            channel_layout=_PBR_LAYOUT,
        )
    if shader.shader_id == 0:
        return PreviewSlots(
            family=family,
            diffuse_tex=has("cClothDiffuseTex"),
            diffuse_color=has("cDiffuseColor"),
            normal_tex=has("cClothNormalTex"),
            metal_tex=has("cClothMetallicTex"),
            dye_mask_tex=has("cClothDyeMask"),
            alpha_mode="CLIP",
            channel_layout=_CLOTH_LAYOUT,
        )
    return PreviewSlots(
        family=family,
        diffuse_tex=has("cModelDiffTex") or has("cDiffuseTex"),
        diffuse_color=has("cDiffuseColor"),
        normal_tex=has("cModelNormalTex"),
        alpha_tex=has("cAlphaTex"),
        alpha_mode="CLIP" if family in (PreviewFamily.DECAL, PreviewFamily.CUTOUT) else "OPAQUE",
    )


def texture_role(param_name: str) -> str:
    """Role of a texture parameter for export formats: diffuse, normal, metal, height, mask or other."""
    low = param_name.lower()
    if "normal" in low:
        return "normal"
    if "metal" in low:
        return "metal"
    if "height" in low:
        return "height"
    if "mask" in low or "glow" in low:
        return "mask"
    if "diff" in low:
        return "diffuse"
    return "other"
