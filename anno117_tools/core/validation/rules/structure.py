"""Structural hints: empty MAIN, raw-kept elements."""

from __future__ import annotations

from collections.abc import Iterable

from ...domain.element import Element
from ...schema.element_spec import RAW_SPEC_NAME
from ..issue import Issue, Severity
from ..validation_target import ValidationTarget
from ._walk import walk

PART_LISTS: tuple[str, ...] = ("Models", "Clothes", "Files", "Particles", "Lights", "Decals", "Collisions")


class StructureRule:
    """``structure.empty_main`` and ``structure.raw_elements``."""

    code_prefix = "structure"

    def check(self, target: ValidationTarget) -> Iterable[Issue]:
        """Yield structural hints for the whole asset."""
        path = str(target.asset.data_path)
        for main in target.asset.graphics.root.items("Config"):
            if not any(main.items(key) for key in PART_LISTS):
                yield Issue(
                    Severity.INFO, "structure.empty_main", "The asset has no parts.", element_uid=main.uid, path=path
                )
        raw_count = self._raw_count(target.asset.graphics.root)
        for document in (target.asset.info, target.asset.feedback):
            if document is not None:
                raw_count += self._raw_count(document.root)
        if raw_count:
            yield Issue(Severity.INFO, "structure.raw_elements", f"{raw_count} elements kept raw.", path=path)

    @staticmethod
    def _raw_count(root: Element) -> int:
        return sum(1 for element in walk(root) if element.spec == RAW_SPEC_NAME)


RULES: tuple[StructureRule, ...] = (StructureRule(),)
