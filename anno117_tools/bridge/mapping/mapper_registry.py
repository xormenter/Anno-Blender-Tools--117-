"""MapperRegistry: spec name -> Mapper, with PART / group fallbacks (docs/architecture.md)."""

from __future__ import annotations

import importlib
import logging
import pkgutil
from collections.abc import Iterable

from ...core.errors import SchemaError
from ..error_log import report_error
from .mapper import Mapper

log = logging.getLogger(__name__)

PART_MARKER = "*PART*"
GROUP_MARKER = "*GROUP*"
_GROUP_SPECS = frozenset({"IFO_FILE", "FC_FILE"})


class MapperRegistry:
    """Looks mappers up by element spec name. Fallbacks are recognised by their marker spec names."""

    def __init__(
        self,
        mappers: Iterable[Mapper],
        fallback_part: Mapper | None = None,
        fallback_group: Mapper | None = None,
    ) -> None:
        self._all: list[Mapper] = []
        self._by_spec: dict[str, Mapper] = {}
        self.fallback_part = fallback_part
        self.fallback_group = fallback_group
        for mapper in mappers:
            names = tuple(mapper.spec_names)
            if names == (PART_MARKER,):
                self.fallback_part = self.fallback_part or mapper
            elif names == (GROUP_MARKER,):
                self.fallback_group = self.fallback_group or mapper
            else:
                for name in names:
                    if name in self._by_spec:
                        raise SchemaError(f"two mappers handle spec {name!r}")
                    self._by_spec[name] = mapper
            self._all.append(mapper)

    @staticmethod
    def discover() -> MapperRegistry:
        """Import every ``*_mapper`` module of this package and collect its ``MAPPERS``."""
        package = __name__.rsplit(".", 1)[0]
        module = importlib.import_module(package)
        mappers: list[Mapper] = []
        for info in pkgutil.iter_modules(module.__path__):
            if not info.name.endswith("_mapper"):
                continue
            try:
                loaded = importlib.import_module(f"{package}.{info.name}")
            except Exception:
                report_error(f"cannot import mapper module {info.name}", logger=log)
                continue
            mappers.extend(getattr(loaded, "MAPPERS", ()))
        return MapperRegistry(mappers)

    def get(self, spec_name: str) -> Mapper:
        """Registered mapper, else the group fallback (IFO_FILE/FC_FILE) or the PART fallback."""
        mapper = self._by_spec.get(spec_name)
        if mapper is not None:
            return mapper
        if spec_name in _GROUP_SPECS:
            if self.fallback_group is None:
                raise SchemaError(f"no mapper and no group fallback for spec {spec_name!r}")
            return self.fallback_group
        if self.fallback_part is None:
            raise SchemaError(f"no mapper and no PART fallback for spec {spec_name!r}")
        return self.fallback_part

    def for_kind(self, kind: str) -> list[Mapper]:
        """All mappers (fallbacks included) that create objects of ``kind``."""
        return [mapper for mapper in self._all if mapper.kind == kind]
