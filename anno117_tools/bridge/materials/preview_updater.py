"""PreviewUpdater: keeps generated preview trees in sync with the stored element (06 §3)."""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Iterable
from typing import TYPE_CHECKING, Any

import bpy
from bpy.app.handlers import persistent

from .preview_node_group_factory import (
    GROUP_VERSION,
    PreviewNodeGroupFactory,
    PreviewState,
    apply_state,
    scene_state,
)

if TYPE_CHECKING:
    from ...core.materials.shader_catalog import ShaderCatalog

log = logging.getLogger(__name__)

HASH_KEY = "_anno_preview_hash"
REGISTER_PRIORITY = 60
BPY_CLASSES: tuple[type, ...] = ()
_HANDLER_MARK = "_anno_preview_handler"


def _field_signature(mat: bpy.types.Material) -> str:
    parts: list[str] = [f"preview-v{GROUP_VERSION}"]  # shader changes rebuild trees built by older versions
    for f in mat.anno.element.fields:
        image = f.image
        parts.append(
            f"{f.name}|{f.int_value}|{f.float_value:.6g}|{f.string_value}|"
            f"{tuple(round(v, 5) for v in f.vector_value)}|{f.vector_mask}|{image.name if image else ''}"
        )
    return hashlib.sha1("\n".join(parts).encode("utf-8", "backslashreplace")).hexdigest()


class PreviewUpdater:
    """Rebuilds preview trees when a material's element (or the scene preview state) changed."""

    def __init__(self, catalog: ShaderCatalog | None = None) -> None:
        self.factory = PreviewNodeGroupFactory(catalog)
        self._state: PreviewState | None = None

    def refresh(self, mat: bpy.types.Material) -> None:
        """Rebuild the tree of ``mat`` now and remember its hash."""
        try:
            self.factory.rebuild(mat)
            mat[HASH_KEY] = _field_signature(mat)
        except Exception:
            log.exception("preview refresh of material %s failed", mat.name)

    def refresh_changed(self, candidates: Iterable[Any] | None = None) -> int:
        """Refresh generated materials whose element changed; apply night/player colour changes. Returns rebuilds.

        ``candidates`` limits the hash check to these materials (the ones a depsgraph update touched); a change of
        the scene preview state always checks every material. ``None`` checks every material.
        """
        state = scene_state()
        state_changed = state != self._state
        self._state = state
        materials: Iterable[Any] = bpy.data.materials if candidates is None or state_changed else candidates
        rebuilt = 0
        for mat in materials:
            try:
                if not mat.anno.generated_tree:
                    continue
                if mat.get(HASH_KEY) != _field_signature(mat):
                    self.refresh(mat)
                    rebuilt += 1
                elif state_changed:
                    apply_state(mat, state)
            except Exception:
                log.exception("preview update of material %s failed", mat.name)
        return rebuilt


def refresh_material(mat: bpy.types.Material, catalog: ShaderCatalog | None = None) -> None:
    """Called by the UI after editing a material's fields."""
    PreviewUpdater(catalog).refresh(mat)


def _make_handler(updater: PreviewUpdater) -> Any:
    @persistent  # type: ignore[untyped-decorator]
    def anno_preview_depsgraph(scene: object, depsgraph: Any = None) -> None:
        try:
            screen = getattr(bpy.context, "screen", None)
            if screen is not None and screen.is_animation_playing:
                return
            candidates = None
            if depsgraph is not None:
                # Only touched materials can have a new field hash; a preview-state change still checks all.
                candidates = {u.id.original for u in depsgraph.updates if isinstance(u.id, bpy.types.Material)}
            updater.refresh_changed(candidates)
        except Exception:
            log.exception("preview depsgraph handler failed")

    setattr(anno_preview_depsgraph, _HANDLER_MARK, True)
    return anno_preview_depsgraph


def register_extra() -> None:
    """Install the depsgraph handler (one PreviewUpdater lives in the handler's closure)."""
    unregister_extra()
    bpy.app.handlers.depsgraph_update_post.append(_make_handler(PreviewUpdater()))


def unregister_extra() -> None:
    """Remove the handler installed by :func:`register_extra`."""
    handlers = bpy.app.handlers.depsgraph_update_post
    for handler in [h for h in handlers if getattr(h, _HANDLER_MARK, False)]:
        handlers.remove(handler)
