"""Shared synthetic schema and documents for the document-level codec tests."""

from __future__ import annotations

from pathlib import Path

from anno117_tools.core.schema.schema_registry import SchemaRegistry

FIXTURES = Path(__file__).parents[2] / "fixtures"
REG = SchemaRegistry.load_files(
    [
        FIXTURES / "schema" / "test_graphics.json",
        FIXTURES / "codecs" / "test_info.json",
        FIXTURES / "codecs" / "test_feedback.json",
    ]
)


def lines(*parts: str) -> bytes:
    return "".join(part + "\r\n" for part in parts).encode("latin-1")


def model(name: str, *transformers: str) -> list[str]:
    out = ["<Config><ConfigType>MODEL</ConfigType>", f"<Name>{name}</Name>"]
    if transformers:
        out += ["<Transformer>" + transformers[0], *transformers[1:], "</Transformer>"]
    return [*out, "</Config>"]


def bonelink(model_id: int) -> str:
    return f"<Config><ConfigType>BONELINK_TRANSFORM</ConfigType>\r\n<ModelID>{model_id}</ModelID>\r\n</Config>"


def main(*body: str) -> list[str]:
    return ["<Config><ConfigType>MAIN</ConfigType>", *body, "</Config>"]


TWO_MAINS = lines(
    *main(
        "<Models>" + "<Config><ConfigType>MODEL</ConfigType>",
        "<Name>a</Name>",
        "<Transformer>" + bonelink(1),
        "</Transformer>",
        "</Config>",
        *model("b"),
        "</Models>",
        "<Particles><Config><ConfigType>PARTICLE</ConfigType>",
        "<FileName>p.rdp</FileName>",
        "</Config>",
        "</Particles>",
        "<Sequences><Config><ConfigType>SEQUENCE</ConfigType>",
        "<Track><TrackID>0</TrackID>",
        "<TrackElement><Type>1</Type>",
        "<ModelID>0</ModelID>",
        "<ParticleID>0</ParticleID>",
        "</TrackElement>",
        "</Track>",
        "</Config>",
        "</Sequences>",
    ),
    *main(
        "<Models>" + "<Config><ConfigType>MODEL</ConfigType>",
        "<Name>c</Name>",
        "<Transformer>" + bonelink(0),
        bonelink(5),
        "</Transformer>",
        "</Config>",
        "</Models>",
    ),
)
