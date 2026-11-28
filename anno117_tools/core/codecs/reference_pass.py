"""Resolve REF / NAME_REF fields of a decoded document to target uids, and build the encode callbacks for them."""

from __future__ import annotations

import logging
from dataclasses import replace

from ..domain.asset_document import AssetDocument, FileType, FloatStyle
from ..domain.element import Element, ElementRef, FieldValue
from ..schema.field_spec import FieldKind, FieldSpec
from ..schema.schema_registry import SchemaRegistry
from .codec_context import EncodeContext

log = logging.getLogger(__name__)

MAIN_SPEC = "MAIN"  # scope of REF fields: indices point into a list of the enclosing MAIN
NAME_FIELD = "Name"
ID_FIELD = "Id"


def _document_order(root: Element) -> dict[str, list[Element]]:
    found: dict[str, list[Element]] = {}

    def walk(element: Element) -> None:
        found.setdefault(element.spec, []).append(element)
        for child_list in element.lists:
            for item in child_list.items:
                walk(item)

    walk(root)
    return found


class _Resolver:
    def __init__(self, registry: SchemaRegistry, root: Element) -> None:
        self._registry = registry
        self._by_spec = _document_order(root)
        self._name_maps: dict[str, dict[str, Element]] = {}
        self.resolved = 0
        self.dangling = 0

    def _name_map(self, spec_name: str) -> dict[str, Element]:
        cached = self._name_maps.get(spec_name)
        if cached is None:
            cached = {}
            for element in self._by_spec.get(spec_name, []):
                name = element.value(NAME_FIELD)
                if isinstance(name, str) and name not in cached:
                    cached[name] = element
            self._name_maps[spec_name] = cached
        return cached

    def element(self, element: Element, main: Element | None) -> Element:
        if element.spec == MAIN_SPEC:
            main = element
        spec = self._registry.spec(element.spec) if self._registry.has_spec(element.spec) else None
        fields = element.fields
        if spec is not None:
            fields = tuple(self._field(fv, element, spec.field(fv.key), main) for fv in element.fields)
        lists = tuple(
            replace(child_list, items=tuple(self.element(item, main) for item in child_list.items))
            for child_list in element.lists
        )
        return replace(element, fields=fields, lists=lists)

    def _field(self, fvalue: FieldValue, owner: Element, fspec: FieldSpec | None, main: Element | None) -> FieldValue:
        ref = fvalue.value
        if not isinstance(ref, ElementRef) or fspec is None or ref.is_resolved:
            return fvalue
        target: Element | None = None
        if fspec.kind == FieldKind.REF and ref.unresolved_index is not None and main is not None:
            items = main.items(fspec.ref_list or "")
            if 0 <= ref.unresolved_index < len(items):
                target = items[ref.unresolved_index]
        elif fspec.kind == FieldKind.NAME_REF and ref.unresolved_name is not None:
            target = self._name_map(fspec.ref_list or "").get(ref.unresolved_name)
            if target is not None and fspec.ref_id_field is not None:
                own_id = owner.value(fspec.ref_id_field)
                target_id = target.value(ID_FIELD)
                if own_id is not None and own_id != target_id:
                    target = None  # id pair disagrees: keep as imported so the file is written back unchanged
        if target is None:
            self.dangling += 1
            log.debug("reference %s of %s stays unresolved: %s", fvalue.key, owner.uid, ref)
            return fvalue
        self.resolved += 1
        return replace(fvalue, value=ElementRef(target_uid=target.uid))


def resolve_references(doc: AssetDocument, registry: SchemaRegistry) -> AssetDocument:
    """Return ``doc`` with in-range REF indices and known NAME_REF names replaced by target uids.

    REF fields resolve against the lists of their enclosing MAIN element; NAME_REF fields against all elements of
    the spec named by ``ref_list`` (first one wins for a duplicate name). Unresolvable references stay as imported.
    """
    resolver = _Resolver(registry, doc.root)
    root = resolver.element(doc.root, None)
    return replace(doc, root=root)


def make_encode_context(doc: AssetDocument, float_style: FloatStyle | None = None) -> EncodeContext:
    """Encode options for ``doc``: indices come from the list order at encode time, names from the targets."""
    index_of: dict[tuple[str, str], int] = {}
    by_uid: dict[str, Element] = {}
    for spec_name, elements in _document_order(doc.root).items():
        for element in elements:
            by_uid[element.uid] = element
            if spec_name == MAIN_SPEC:
                for child_list in element.lists:
                    for position, item in enumerate(child_list.items):
                        index_of[(child_list.key, item.uid)] = position

    def ref_index(list_key: str, uid: str) -> int | None:
        return index_of.get((list_key, uid))

    def ref_name(uid: str) -> tuple[str, int | None] | None:
        target = by_uid.get(uid)
        if target is None:
            return None
        name = target.value(NAME_FIELD)
        if not isinstance(name, str):
            return None
        ident = target.value(ID_FIELD)
        return name, ident if isinstance(ident, int) else None

    return EncodeContext(
        float_style=float_style if float_style is not None else doc.float_style,
        ref_index=ref_index,
        ref_name=ref_name,
        empty_when_blank=doc.file_type is FileType.IFO,
    )
