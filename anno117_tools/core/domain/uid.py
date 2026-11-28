from __future__ import annotations

import uuid


def new_uid() -> str:
    """A fresh element uid (uuid4 hex). Never written to game files."""
    return uuid.uuid4().hex
