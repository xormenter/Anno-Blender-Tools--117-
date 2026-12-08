"""Bridge rule ``particle.unsaved_edit``: a particle effect has edits that are not saved to an .rdp yet (18 step 4)."""

from __future__ import annotations

import logging
from collections.abc import Iterable
from typing import TYPE_CHECKING, Any

from ...core.validation.issue import Issue, Severity
from ..particles.particle_editing import unsaved_edits

if TYPE_CHECKING:
    from bpy.types import Object

log = logging.getLogger(__name__)

CODE = "particle.unsaved_edit"


def check_unsaved_particles(root: Object, objects: list[Object], ctx: Any) -> Iterable[Issue]:
    """Warn per particle effect whose sidebar edits differ from its .rdp; export writes only the .rdp on disk."""
    context = getattr(ctx, "context", None)
    if context is None:
        return
    for obj in unsaved_edits(objects, context):
        yield Issue(
            Severity.WARNING,
            CODE,
            f"{obj.name}: particle edits are not saved; use Save .rdp in Element > Particle to keep them.",
            element_uid=str(obj.anno.element.uid) or None,
        )
