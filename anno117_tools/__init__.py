"""Anno 117 Tools: Blender extension. register()/unregister() delegate to registration.class_registry."""

from __future__ import annotations


def register() -> None:
    from .registration import class_registry

    class_registry.register()


def unregister() -> None:
    from .registration import class_registry

    class_registry.unregister()
