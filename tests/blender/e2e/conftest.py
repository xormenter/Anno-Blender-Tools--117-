"""Makes the service fixtures (env) importable for the e2e tests."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "services"))

from service_fixtures import env  # noqa: F401
