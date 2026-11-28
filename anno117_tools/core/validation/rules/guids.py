"""Feedback GUIDs that the game's asset index does not know."""

from __future__ import annotations

import struct
from collections.abc import Iterable

from ...domain.element import Element
from ..issue import Issue, Severity
from ..validation_target import ValidationTarget
from ._walk import find_by_spec

_PAIR_SIZE = 8


def decode_guid_variations(raw: bytes) -> tuple[tuple[int, int], ...]:
    """Decode a ``GuidVariationList`` blob into ``(guid, variation)`` int32 pairs.

    The blob is ``[int32 payload size][pairs...]``; a blob without that header (size mismatch) is read as bare
    pairs. Trailing bytes that do not fill a pair are ignored; this function never raises.
    """
    data = raw
    if len(data) >= 4 and struct.unpack_from("<i", data, 0)[0] == len(data) - 4:
        data = data[4:]
    count = len(data) // _PAIR_SIZE
    return tuple(struct.unpack_from("<ii", data, i * _PAIR_SIZE) for i in range(count))


def element_guids(element: Element) -> tuple[int, ...]:
    """The GUIDs (first member of each pair) of the ``GuidVariationList`` field of ``element``."""
    value = element.value("GuidVariationList")
    if not isinstance(value, bytes):
        return ()
    return tuple(guid for guid, _variation in decode_guid_variations(value))


class UnknownGuidRule:
    """``fc.unknown_guid``: a GUID of a feedback config is not in the asset index (skipped without an index)."""

    code_prefix = "fc"

    def check(self, target: ValidationTarget) -> Iterable[Issue]:
        """Yield one warning per unknown GUID."""
        known = target.known_guids
        feedback = target.asset.feedback
        if known is None or feedback is None:
            return
        path = str(target.asset.data_path)
        for owner in find_by_spec(feedback.root, "FC_AssetVariationList"):
            for guid in element_guids(owner):
                if guid > 0 and guid not in known:
                    yield Issue(
                        Severity.WARNING,
                        "fc.unknown_guid",
                        f"Feedback GUID {guid} is not in the game's asset index.",
                        element_uid=owner.uid,
                        path=path,
                    )


RULES: tuple[UnknownGuidRule, ...] = (UnknownGuidRule(),)
