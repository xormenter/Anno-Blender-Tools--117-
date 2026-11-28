"""Fix-its for feedback issues."""

from __future__ import annotations

import logging
import re
from collections.abc import Callable, Iterable
from typing import TYPE_CHECKING

import bpy

from ....core.infra.text_escape import escape_text, unescape_text
from ....core.schema.field_spec import FieldKind
from ....core.validation.issue import Issue
from ...kinds import DUMMY, FEEDBACK_GROUP
from ...properties.field_access import get_scalar, set_scalar

if TYPE_CHECKING:
    from bpy.types import Context, Object

log = logging.getLogger(__name__)

_NUMBER_SUFFIX = re.compile(r"_\d+$")


def next_free_name(name: str, taken: Iterable[str]) -> str:
    """``name`` with a ``_<n>`` suffix (``n`` >= 1, replacing a numeric suffix) that is not in ``taken``."""
    used = set(taken)
    base = _NUMBER_SUFFIX.sub("", name) or name
    number = 1
    while f"{base}_{number}" in used:
        number += 1
    return f"{base}_{number}"


def _feedback_group(obj: Object) -> Object | None:
    current: Object | None = obj
    for _ in range(256):
        if current is None:
            return None
        if str(current.anno.kind) == FEEDBACK_GROUP:
            return current
        current = current.parent
    return None


def _dummies_under(group: Object) -> list[Object]:
    found: list[Object] = []
    stack = list(group.children)
    while stack:
        child = stack.pop()
        if str(child.anno.kind) == DUMMY:
            found.append(child)
        stack.extend(child.children)
    return found


def _name_of(obj: Object) -> str:
    return unescape_text(str(get_scalar(obj.anno.element.fields, "Name", "") or ""))


def auto_number(context: Context, issue: Issue) -> None:
    """Rename the dummy of ``issue`` to the first free ``<name>_<n>`` among the dummies of its feedback group."""
    uid = issue.element_uid
    if not uid:
        return
    target = next((o for o in bpy.data.objects if str(o.anno.kind) == DUMMY and str(o.anno.element.uid) == uid), None)
    if target is None:
        log.warning("auto_number: no dummy with uid %s", uid)
        return
    group = _feedback_group(target)
    siblings = _dummies_under(group) if group is not None else [target]
    new_name = next_free_name(_name_of(target), {_name_of(o) for o in siblings})
    set_scalar(target.anno.element.fields, "Name", FieldKind.STRING, escape_text(new_name))


FIXES: dict[str, Callable[[Context, Issue], None]] = {"fc.auto_number": auto_number}
