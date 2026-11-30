"""``fc.unknown_spline``: a FollowSpline step names a spline that ``SplineData`` does not contain."""

from __future__ import annotations

from collections.abc import Iterable

from ...feedback import spline_data_codec as codec
from ..issue import Issue, Severity
from ..validation_target import ValidationTarget
from ._walk import find_by_spec

FOLLOW_SPLINE_TYPE = 4
_OPEN, _CLOSE = b"<SplineData>", b"</SplineData>"


def spline_names(raw_fragments: Iterable[bytes]) -> frozenset[str]:
    """Names of every spline of the ``SplineData`` node found in ``raw_fragments`` (empty when there is none)."""
    for data in raw_fragments:
        start = data.find(_OPEN)
        end = data.rfind(_CLOSE)
        if start >= 0 and end > start:
            return frozenset(s.name for s in codec.decode(data[start : end + len(_CLOSE)]))
    return frozenset()


class UnknownSplineRule:
    """Error for each FollowSpline step with a ``SplineName`` that no spline carries."""

    code_prefix = "fc"

    def check(self, target: ValidationTarget) -> Iterable[Issue]:
        """Yield one error per FollowSpline step with an unknown spline."""
        feedback = target.asset.feedback
        if feedback is None:
            return
        path = str(target.asset.data_path)
        names = spline_names(fragment.data for fragment in feedback.root.raw)
        for step in find_by_spec(feedback.root, "FC_Step"):
            if step.value("elementType") != FOLLOW_SPLINE_TYPE:
                continue
            name = step.value("SplineName")
            if isinstance(name, str) and name and name not in names:
                yield Issue(
                    Severity.ERROR,
                    "fc.unknown_spline",
                    f"FollowSpline uses spline {name!r}, but there is no spline of that name.",
                    element_uid=step.uid,
                    path=path,
                )


RULES: tuple[UnknownSplineRule, ...] = (UnknownSplineRule(),)
