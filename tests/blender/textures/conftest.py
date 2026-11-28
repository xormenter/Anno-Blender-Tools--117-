"""Texture tests need etcpak inside Blender's Python; ANNO117_EXTRA_DEPS may name a folder that holds it."""

from __future__ import annotations

import os
import sys

_extra = os.environ.get("ANNO117_EXTRA_DEPS")
if _extra and _extra not in sys.path:
    sys.path.append(_extra)
