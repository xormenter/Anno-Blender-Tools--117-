"""Persistent object uids (custom property ``anno_uid``): session state keyed by them survives renames."""

from __future__ import annotations

from typing import Any

import bpy

from ...core.domain.uid import new_uid
from ..session_state import get_session

UID_KEY = "anno_uid"


def get_uid(obj: Any) -> str:
    """The uid of ``obj``, empty when it has none. Safe in draw callbacks (writes nothing to the object)."""
    return str(obj.get(UID_KEY, ""))


def ensure_uid(obj: Any) -> str:
    """The uid of ``obj``, assigned now when it has none (not allowed while drawing)."""
    uid = get_uid(obj)
    if not uid:
        uid = new_uid()
        obj[UID_KEY] = uid
    get_session().uid_names[uid] = obj.name
    return uid


def assign_new_uid(obj: Any) -> str:
    """Give a duplicate its own uid."""
    obj[UID_KEY] = ""
    return ensure_uid(obj)


def find_by_uid(uid: str) -> Any:
    """The object carrying ``uid`` or None. The uid -> name cache is rebuilt when it misses."""
    if not uid:
        return None
    names = get_session().uid_names
    obj = bpy.data.objects.get(names.get(uid, ""))
    if obj is not None and get_uid(obj) == uid:
        return obj
    names.clear()
    for other in bpy.data.objects:
        found = get_uid(other)
        if found:
            names.setdefault(found, other.name)
    return bpy.data.objects.get(names[uid]) if uid in names else None
