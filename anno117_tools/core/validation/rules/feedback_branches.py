"""``fc.branch_not_cumulative``: the thresholds of a Branch must rise and end at 100."""

from __future__ import annotations

import itertools
from collections.abc import Iterable

from ...domain.element import Element
from ..issue import Issue, Severity
from ..validation_target import ValidationTarget
from ._walk import find_by_spec


def _threshold(item: Element) -> int | None:
    value = item.value("pair1")
    return value if isinstance(value, int) and not isinstance(value, bool) else None


class BranchWeightsRule:
    """Warn for every Branch step whose cumulative percentages are not strictly rising or do not end at 100."""

    code_prefix = "fc"

    def check(self, target: ValidationTarget) -> Iterable[Issue]:
        """Yield one warning per malformed Branch (nothing when the asset has no feedback)."""
        feedback = target.asset.feedback
        if feedback is None:
            return
        path = str(target.asset.data_path)
        for step in find_by_spec(feedback.root, "FC_Step"):
            items = step.items("BranchList")
            if not items:
                continue
            values = [_threshold(item) for item in items]
            numbers = [v for v in values if v is not None]
            rising = all(a < b for a, b in itertools.pairwise(numbers))
            if rising and len(numbers) == len(values) and numbers[-1] == 100:
                continue
            shown = ", ".join("?" if v is None else str(v) for v in values)
            yield Issue(
                Severity.WARNING,
                "fc.branch_not_cumulative",
                f"Branch weights are cumulative percents that must rise and end at 100; found {shown}.",
                element_uid=step.uid,
                path=path,
            )


RULES: tuple[BranchWeightsRule, ...] = (BranchWeightsRule(),)
