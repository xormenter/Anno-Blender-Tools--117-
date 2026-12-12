"""Building child objects from element lists and collecting them back (docs/architecture.md)."""

from __future__ import annotations

import logging
from collections.abc import Iterable
from typing import TYPE_CHECKING

from ...core.validation.issue import Severity
from .. import kinds

if TYPE_CHECKING:
    import bpy

    from ...core.domain.element import Element
    from .build_context import BuildContext

log = logging.getLogger(__name__)


def build_children(
    ctx: BuildContext,
    element: Element,
    parent_obj: bpy.types.Object,
    list_keys: Iterable[str],
) -> list[bpy.types.Object]:
    """Build one object per item of each list in ``list_keys``.

    A failing item is rolled back and rebuilt with the PART fallback mapper so its element survives;
    if that fails too, an ERROR issue is recorded and the item is skipped.
    """
    built: list[bpy.types.Object] = []
    for key in list_keys:
        for index, item in enumerate(element.items(key)):
            obj = _build_item(ctx, item, parent_obj)
            if obj is None:
                continue
            obj.anno.list_key = key
            obj.anno.order = index
            ctx.objects_by_uid[item.uid] = obj
            built.append(obj)
    return built


def _build_item(ctx: BuildContext, item: Element, parent_obj: bpy.types.Object) -> bpy.types.Object | None:
    mark = ctx.created_mark()
    try:
        return ctx.mappers.get(item.spec).build(item, parent_obj, ctx)
    except Exception:
        log.exception("building %s (uid %s) failed; using PART placeholder", item.spec, item.uid)
        ctx.rollback_to(mark)
    ctx.add_issue(Severity.ERROR, "build.failed", f"Could not build {item.spec}; kept as a plain part", uid=item.uid)
    fallback = ctx.mappers.fallback_part
    if fallback is None:
        return None
    try:
        return fallback.build(item, parent_obj, ctx)
    except Exception:
        log.exception("PART fallback for %s (uid %s) failed; item skipped", item.spec, item.uid)
        ctx.rollback_to(mark)
        ctx.add_issue(Severity.ERROR, "build.failed", f"Could not build {item.spec} at all; skipped", uid=item.uid)
        return None


def collect_children(owner_obj: bpy.types.Object, list_key: str) -> list[bpy.types.Object]:
    """Objects owned by ``owner_obj`` for ``list_key`` (ownership rule in docs/architecture.md), by (order, name)."""
    found: list[bpy.types.Object] = []
    stack: list[bpy.types.Object] = list(owner_obj.children)
    while stack:
        obj = stack.pop()
        kind = obj.anno.kind
        if kind != kinds.NONE and obj.anno.list_key == list_key:
            found.append(obj)
        if kind not in kinds.OWNER_KINDS:
            stack.extend(obj.children)
    found.sort(key=lambda o: (o.anno.order, o.name))
    return found
