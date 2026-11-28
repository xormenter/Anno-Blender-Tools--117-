"""Normalised, case-insensitive game path such as data/base/graphics/x.cfg."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, eq=False)
class DataPath:
    text: str  # forward slashes, no leading "./" or "/", original case

    @staticmethod
    def of(raw: str) -> DataPath:
        text = raw.strip().replace("\\", "/")
        while "//" in text:
            text = text.replace("//", "/")
        while text.startswith("./"):
            text = text[2:]
        return DataPath(text.lstrip("/"))

    @property
    def key(self) -> str:
        return self.text.lower()

    @property
    def name(self) -> str:
        return self.text.rsplit("/", 1)[-1]

    @property
    def suffix(self) -> str:
        name = self.name
        dot = name.rfind(".")
        return name[dot:].lower() if dot > 0 else ""

    @property
    def stem(self) -> str:
        name = self.name
        dot = name.rfind(".")
        return name[:dot] if dot > 0 else name

    @property
    def parent(self) -> DataPath:
        return DataPath(self.text.rsplit("/", 1)[0] if "/" in self.text else "")

    def with_suffix(self, suffix: str) -> DataPath:
        parent = self.parent.text
        name = self.stem + suffix
        return DataPath(f"{parent}/{name}" if parent else name)

    def join(self, *parts: str) -> DataPath:
        return DataPath.of("/".join((self.text, *parts)) if self.text else "/".join(parts))

    def __eq__(self, other: object) -> bool:
        return isinstance(other, DataPath) and self.key == other.key

    def __hash__(self) -> int:
        return hash(self.key)

    def __str__(self) -> str:
        return self.text
