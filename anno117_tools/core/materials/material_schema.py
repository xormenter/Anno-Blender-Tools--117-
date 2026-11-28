"""Data model of the shader catalog: parameters, sections, material descriptions and per-shader schemas."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any

ParamDefault = tuple[float, ...] | float | int | bool | None


class ParamKind(str, Enum):
    """Kind of one material parameter as declared in a ``.fxm``."""

    TEXTURE = "TEXTURE"
    COLOR = "COLOR"
    FLOAT = "FLOAT"
    VECTOR2 = "VECTOR2"
    VECTOR3 = "VECTOR3"
    VECTOR4 = "VECTOR4"
    INT = "INT"
    BOOL_DEFINE = "BOOL_DEFINE"
    INT_DEFINE = "INT_DEFINE"


@dataclass(frozen=True, slots=True)
class ParamSpec:
    """One parameter. ``enable_define`` is the BOOL_DEFINE that switches a texture on."""

    name: str
    kind: ParamKind
    default: ParamDefault = None
    enable_define: str | None = None
    min: float | None = None
    max: float | None = None
    label: str = ""
    description: str = ""

    def to_json(self) -> dict[str, Any]:
        """Serialise to JSON-compatible data."""
        default: Any = list(self.default) if isinstance(self.default, tuple) else self.default
        return {
            "name": self.name,
            "kind": self.kind.value,
            "default": default,
            "enable_define": self.enable_define,
            "min": self.min,
            "max": self.max,
            "label": self.label,
            "description": self.description,
        }

    @staticmethod
    def from_json(data: dict[str, Any]) -> ParamSpec:
        """Inverse of :meth:`to_json`."""
        default = data.get("default")
        if isinstance(default, list):
            default = tuple(float(v) for v in default)
        return ParamSpec(
            name=data["name"],
            kind=ParamKind(data["kind"]),
            default=default,
            enable_define=data.get("enable_define"),
            min=data.get("min"),
            max=data.get("max"),
            label=data.get("label", ""),
            description=data.get("description", ""),
        )


@dataclass(frozen=True, slots=True)
class SectionSpec:
    """A ``section`` of a material description, shown only when all ``required_options`` are enabled."""

    name: str
    required_options: tuple[str, ...]
    params: tuple[ParamSpec, ...]

    def to_json(self) -> dict[str, Any]:
        """Serialise to JSON-compatible data."""
        return {
            "name": self.name,
            "required_options": list(self.required_options),
            "params": [p.to_json() for p in self.params],
        }

    @staticmethod
    def from_json(data: dict[str, Any]) -> SectionSpec:
        """Inverse of :meth:`to_json`."""
        return SectionSpec(
            name=data["name"],
            required_options=tuple(data["required_options"]),
            params=tuple(ParamSpec.from_json(p) for p in data["params"]),
        )


@dataclass(frozen=True, slots=True)
class MaterialDescription:
    """One ``.fxm``: ``name`` is the ``material <Name>`` line (the heading bracket), not the file name."""

    name: str
    file: str
    options: tuple[str, ...]
    sections: tuple[SectionSpec, ...]

    def active_sections(self, enabled: tuple[str, ...]) -> tuple[SectionSpec, ...]:
        """Sections whose required options are all in ``enabled``."""
        return tuple(s for s in self.sections if all(o in enabled for o in s.required_options))

    def to_json(self) -> dict[str, Any]:
        """Serialise to JSON-compatible data."""
        return {
            "name": self.name,
            "file": self.file,
            "options": list(self.options),
            "sections": [s.to_json() for s in self.sections],
        }

    @staticmethod
    def from_json(data: dict[str, Any]) -> MaterialDescription:
        """Inverse of :meth:`to_json`."""
        return MaterialDescription(
            name=data["name"],
            file=data["file"],
            options=tuple(data["options"]),
            sections=tuple(SectionSpec.from_json(s) for s in data["sections"]),
        )


@dataclass(frozen=True, slots=True)
class ShaderSchema:
    """Everything a ShaderID exposes: its effect and the (description, enabled options) pairs of its MaterialRefs."""

    shader_id: int
    effect: str
    descriptions: tuple[tuple[MaterialDescription, tuple[str, ...]], ...]

    def active_sections(self) -> tuple[tuple[str, SectionSpec], ...]:
        """(heading text, section) in schema order, only sections enabled by the effect's options."""
        out: list[tuple[str, SectionSpec]] = []
        for desc, enabled in self.descriptions:
            for sec in desc.active_sections(enabled):
                out.append((f"{sec.name} [{desc.name}]", sec))
        return tuple(out)

    def headings(self) -> tuple[str, ...]:
        """Section headings such as ``Common [ModelCommon]`` in schema order."""
        return tuple(h for h, _ in self.active_sections())

    def param(self, name: str) -> ParamSpec | None:
        """The parameter called ``name`` (first match in schema order), or None."""
        for _, sec in self.active_sections():
            for p in sec.params:
                if p.name == name:
                    return p
        return None

    def section_of(self, param_name: str) -> str | None:
        """Heading text of the section that declares ``param_name``."""
        for heading, sec in self.active_sections():
            if any(p.name == param_name for p in sec.params):
                return heading
        return None

    def all_params(self) -> tuple[ParamSpec, ...]:
        """All parameters of all active sections in schema order."""
        return tuple(p for _, sec in self.active_sections() for p in sec.params)
