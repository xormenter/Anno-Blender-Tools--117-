"""Broken and dangling references."""

from __future__ import annotations

from collections.abc import Iterable

from ...domain.element import ElementRef
from ...domain.views.references import iter_refs
from ..issue import Issue, Severity
from ..validation_target import ValidationTarget


class ReferenceRule:
    """``ref.broken`` (nothing set) and ``ref.dangling`` (unresolved import)."""

    code_prefix = "ref"

    def check(self, target: ValidationTarget) -> Iterable[Issue]:
        """Yield issues for every unresolved reference in the graphics document."""
        path = str(target.asset.data_path)
        for owner, fvalue in iter_refs(target.asset.graphics.root):
            ref = fvalue.value
            if not isinstance(ref, ElementRef) or ref.is_resolved:
                continue
            if ref.unresolved_index is None and ref.unresolved_name is None:
                yield Issue(
                    Severity.ERROR,
                    "ref.broken",
                    f"{owner.spec}.{fvalue.key} points to a deleted element.",
                    element_uid=owner.uid,
                    path=path,
                )
            else:
                shown = ref.unresolved_index if ref.unresolved_index is not None else ref.unresolved_name
                yield Issue(
                    Severity.WARNING,
                    "ref.dangling",
                    f"{owner.spec}.{fvalue.key} refers to {shown!r}, which does not exist.",
                    element_uid=owner.uid,
                    path=path,
                )


RULES: tuple[ReferenceRule, ...] = (ReferenceRule(),)
