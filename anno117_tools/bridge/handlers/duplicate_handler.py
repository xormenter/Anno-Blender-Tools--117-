"""Gives Shift+D copies fresh element uids and remaps their internal pointers to the copies."""

from __future__ import annotations

import logging
import re
from collections.abc import Callable, Iterable
from typing import Any

import bpy
from bpy.app.handlers import persistent

from .. import kinds
from ..feedback.object_uid import assign_new_uid, ensure_uid, get_uid
from ..services.copy_service import assign_fresh_uids, remap_refs
from ..session_state import get_session

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 60
_MARK = "_anno_duplicate_handler"
_SUFFIX = re.compile(r"\.(\d+)$")
_UID_KINDS = frozenset({kinds.ASSET, kinds.FEEDBACK_GROUP})


class DuplicateWatcher:
    """Keeps a ``uid -> object name`` snapshot and repairs duplicated uids when the object count changes."""

    def __init__(self) -> None:
        self.snapshot: dict[str, str] = {}
        self.names: set[str] = set()
        self.count = -1

    def reset(self) -> None:
        """Forget the snapshot (file load); the next check treats every uid as unseen."""
        self.snapshot = {}
        self.names = set()
        self.count = -1

    def needs_check(self, updated_names: Iterable[str]) -> bool:
        """Whether the object count changed or an updated object is unknown (a copy or rename at equal count)."""
        return len(bpy.data.objects) != self.count or any(n not in self.names for n in updated_names)

    def check(self, force: bool = False, updated_names: Iterable[str] = ()) -> int:
        """Fix duplicated uids if :meth:`needs_check` (or ``force``). Returns the number of fixed copies."""
        objects = bpy.data.objects
        if not force and not self.needs_check(updated_names):
            return 0
        self.count = len(objects)
        self.names = {o.name for o in objects}
        _repair_object_uids(objects)
        groups: dict[str, list[Any]] = {}
        for obj in objects:
            if obj.anno.kind == "NONE":
                continue
            uid = str(obj.anno.element.uid)
            if uid:
                groups.setdefault(uid, []).append(obj)
        keepers: dict[str, Any] = {}
        copies_by_uid: dict[str, list[Any]] = {}
        for uid, group in groups.items():
            if len(group) < 2:
                continue
            keeper = self._keeper(uid, group)
            keepers[uid] = keeper
            copies_by_uid[uid] = sorted((o for o in group if o is not keeper), key=_sort_key)
        fixed = 0
        # Pair the i-th copy of every uid: A.001 with B.001 (index 0), A.002 with B.002 (index 1), ...
        generations = max((len(c) for c in copies_by_uid.values()), default=0)
        for index in range(generations):
            mapping = {keepers[uid]: copies[index] for uid, copies in copies_by_uid.items() if index < len(copies)}
            copies = list(mapping.values())
            remap_refs(copies, mapping)
            for copy in copies:
                try:
                    assign_fresh_uids(copy)
                    fixed += 1
                except Exception:
                    log.exception("could not assign fresh uids to duplicate %s", copy.name)
        self.snapshot = {
            str(o.anno.element.uid): o.name for o in objects if o.anno.kind != "NONE" and o.anno.element.uid
        }
        return fixed

    def _keeper(self, uid: str, group: list[Any]) -> Any:
        known = self.snapshot.get(uid)
        for obj in group:
            if obj.name == known:
                return obj
        return min(group, key=_sort_key)


def _repair_object_uids(objects: Iterable[Any]) -> None:
    """Every asset root and feedback group has its own ``anno_uid``: new ones get one, duplicates a fresh one."""
    groups: dict[str, list[Any]] = {}
    for obj in objects:
        if str(obj.anno.kind) not in _UID_KINDS or obj.library is not None:
            continue
        if get_uid(obj):
            groups.setdefault(get_uid(obj), []).append(obj)
        else:
            ensure_uid(obj)
    names = get_session().uid_names
    for uid, group in groups.items():
        if len(group) > 1:
            keeper = next((o for o in group if o.name == names.get(uid)), None) or min(group, key=_sort_key)
            for obj in group:
                if obj is not keeper:
                    assign_new_uid(obj)
            names[uid] = keeper.name
        else:
            names[uid] = group[0].name


def _sort_key(obj: Any) -> tuple[int, str]:
    match = _SUFFIX.search(obj.name)
    return (int(match.group(1)) if match else -1, obj.name)


def _make_depsgraph_handler(watcher: DuplicateWatcher) -> Callable[..., None]:
    @persistent  # type: ignore[untyped-decorator]
    def anno_duplicate_depsgraph(_scene: Any = None, depsgraph: Any = None) -> None:
        try:
            names: list[str] = []
            if depsgraph is not None:
                names = [u.id.original.name for u in depsgraph.updates if isinstance(u.id, bpy.types.Object)]
            watcher.check(updated_names=names)
        except Exception:
            log.exception("duplicate uid check failed")

    setattr(anno_duplicate_depsgraph, _MARK, True)
    return anno_duplicate_depsgraph


def _make_load_handler(watcher: DuplicateWatcher) -> Callable[..., None]:
    @persistent  # type: ignore[untyped-decorator]
    def anno_duplicate_load(*_args: Any) -> None:
        try:
            watcher.reset()
            watcher.check(force=True)
        except Exception:
            log.exception("duplicate uid scan after load failed")

    setattr(anno_duplicate_load, _MARK, True)
    return anno_duplicate_load


def register_extra() -> None:
    """Install the depsgraph and load_post handlers (one watcher lives in their closures)."""
    unregister_extra()
    watcher = DuplicateWatcher()
    bpy.app.handlers.depsgraph_update_post.append(_make_depsgraph_handler(watcher))
    bpy.app.handlers.load_post.append(_make_load_handler(watcher))


def unregister_extra() -> None:
    """Remove the handlers installed by :func:`register_extra`."""
    for handlers in (bpy.app.handlers.depsgraph_update_post, bpy.app.handlers.load_post):
        for handler in [h for h in handlers if getattr(h, _MARK, False)]:
            handlers.remove(handler)
