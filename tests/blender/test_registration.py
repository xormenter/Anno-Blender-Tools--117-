from __future__ import annotations

import anno117_tools


def test_register_unregister_twice() -> None:
    # The harness registered once already.
    anno117_tools.unregister()
    anno117_tools.register()
    anno117_tools.unregister()
    anno117_tools.register()
