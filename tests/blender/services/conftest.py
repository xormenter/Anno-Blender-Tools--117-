"""Makes service_fixtures importable."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from service_fixtures import env  # noqa: F401
