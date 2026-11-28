from __future__ import annotations

from dataclasses import dataclass

from .field_spec import FieldSpec
from .list_spec import ListSpec

RAW_SPEC_NAME = "RAW"


@dataclass(frozen=True, slots=True)
class ElementSpec:
    name: str  # "MODEL", "MATERIAL", "CFG_FILE", "IFO_BuildBlocker", "FC_Dummy"…
    tag: str  # on-disk tag of the element node
    config_type: str | None  # ConfigType text for Config nodes, else None
    fields: tuple[FieldSpec, ...] = ()
    lists: tuple[ListSpec, ...] = ()
    order: tuple[str, ...] = ()  # canonical entry order (field and list keys)
    keep_order: bool = False  # MATERIAL: order varies per element
    help: str = ""

    def field(self, key: str) -> FieldSpec | None:
        return next((spec for spec in self.fields if spec.key == key), None)

    def list(self, key: str) -> ListSpec | None:
        return next((spec for spec in self.lists if spec.key == key), None)
