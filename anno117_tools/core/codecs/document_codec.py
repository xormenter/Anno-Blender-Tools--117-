"""Whole cfg/ifo/fc files <-> AssetDocument (tag tree, element codec, float style, references, file end)."""

from __future__ import annotations

import logging
import re
from dataclasses import replace

from ..domain.asset_document import AssetDocument, FileType, FloatStyle
from ..schema.schema_registry import SchemaRegistry
from ..tagtree.number_formatter import float_text_matches
from ..tagtree.tag_node import CRLF, TagNode
from ..tagtree.tag_reader import read_tree
from ..tagtree.tag_style import TagStyle, apply_style
from ..tagtree.tag_writer import write_tree
from .codec_context import DecodeContext
from .element_codec import ElementCodec
from .reference_pass import make_encode_context, resolve_references

log = logging.getLogger(__name__)

# What apply_style writes after the last top-level close tag; any other file end is kept on the root element.
DEFAULT_ENDING: dict[FileType, bytes] = {FileType.CFG: CRLF, FileType.FC: CRLF, FileType.IFO: b""}

_BARE_LF = re.compile(rb"(?<!\r)\n")


def _accept_lf(tree: TagNode) -> None:
    """Give a file with LF line ends the game's CR LF layout (no indentation), else its elements stay raw."""
    nodes = [node for node in tree.iter() if node is not tree]
    if not any(_BARE_LF.search(space) for node in nodes for space in (node.head, node.tail, node.trail)):
        return
    for node in nodes:
        if b"\n" in node.head:
            node.head = b""
        if b"\n" in node.trail:
            node.trail = b""
        if b"\n" in node.tail:
            node.tail = CRLF


def detect_float_style(tree: TagNode) -> FloatStyle:
    """FIXED6 when strictly more fractional number texts match ``%.6f`` than the shortest form, else SHORTEST."""
    shortest = 0
    fixed = 0
    for node in tree.iter():
        text = node.text
        if text is None or node.children or ("." not in text and "e" not in text):
            continue
        if float_text_matches(text, FloatStyle.SHORTEST):
            shortest += 1
        if float_text_matches(text, FloatStyle.FIXED6):
            fixed += 1
    return FloatStyle.FIXED6 if fixed > shortest else FloatStyle.SHORTEST


class DocumentCodec:
    """Read and write one whole game file as an ``AssetDocument``.

    The preamble (bytes before the first tag) is kept in ``AssetDocument.preamble``. A file end other than the
    style's default (CRLF for cfg/fc, nothing for ifo) is kept as latin-1 text in ``root.text`` (file roots have
    no text of their own).
    """

    def __init__(self, registry: SchemaRegistry) -> None:
        self._registry = registry
        self._codec = ElementCodec(registry)

    def read(self, data: bytes, file_type: FileType, stats: dict[str, int] | None = None) -> AssetDocument:
        """Decode file bytes. ``stats`` (optional) receives the codec counters. Raises ReadError / SchemaError."""
        tree = read_tree(data)
        if file_type is not FileType.IFO:
            _accept_lf(tree)
        preamble = tree.head + (tree.text.encode("latin-1") if tree.text is not None else b"") + tree.trail
        style = detect_float_style(tree)
        ctx = DecodeContext(float_style=style, lenient_shape=file_type is FileType.IFO)
        if stats is not None:
            ctx.stats = stats
        spec = self._registry.root_spec(file_type)
        body = tree
        if file_type is FileType.IFO and len(tree.children) == 1 and tree.children[0].name == spec.tag:
            body = tree.children[0]  # the ifo tree is nameless; its single child is <Info>
        root = self._codec.decode(body, spec, ctx)
        ending = self._ending(tree, file_type)
        if ending is not None:
            root = replace(root, text=ending.decode("latin-1"))
        short = file_type is FileType.IFO and any(n.short for n in tree.iter() if n.verbatim is None)
        doc = AssetDocument(file_type=file_type, root=root, float_style=style, preamble=preamble, short_close=short)
        return resolve_references(doc, self._registry)

    @staticmethod
    def _ending(tree: TagNode, file_type: FileType) -> bytes | None:
        if not tree.children:
            return None
        last = tree.children[-1]
        if last.verbatim is not None or last.tail == DEFAULT_ENDING[file_type]:
            return None
        return last.tail

    def write(self, doc: AssetDocument) -> bytes:
        """Encode a document to file bytes. Raises WriteError (e.g. a dangling reference without index)."""
        tree = self._codec.encode(doc.root, make_encode_context(doc))
        ending = tree.text
        tree.text = None
        if doc.file_type is FileType.IFO and tree.name == self._registry.root_spec(doc.file_type).tag and tree.name:
            tree = TagNode(name="", children=[tree], tail=b"")
        apply_style(tree, TagStyle(doc.file_type.value))
        if ending is not None and tree.children and tree.children[-1].verbatim is None:
            tree.children[-1].tail = ending.encode("latin-1")
        if doc.short_close:
            for node in tree.iter():
                if node.verbatim is None and not node.empty and node.name:
                    node.short = True
        tree.head = b""
        tree.trail = doc.preamble
        return write_tree(tree)
