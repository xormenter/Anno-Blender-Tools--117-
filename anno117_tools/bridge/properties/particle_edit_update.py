"""The update callback of the particle edit properties: rebuild the viewport preview at once."""

from __future__ import annotations

import logging
from typing import Any

log = logging.getLogger(__name__)


def particle_changed(self: Any, context: Any) -> None:
    try:
        from ..particles.particle_editing import refresh

        refresh(self.id_data, context)
    except Exception:
        log.exception("particle preview could not be refreshed")
