from __future__ import annotations

import logging
import uuid
from pathlib import Path

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from anno117_tools.core.infra.cache_directory import CacheDirectory
from anno117_tools.core.infra.content_hash import combine, hash_arrays, hash_bytes, hash_file
from anno117_tools.core.infra.logging_setup import get_log_path, setup_logging, teardown_logging
from anno117_tools.core.infra.text_escape import escape, escape_text, unescape, unescape_text


def _logger_name() -> str:
    return f"anno117_test_{uuid.uuid4().hex}"


def test_cache_directory_creates_subdirs_and_clears(tmp_path: Path) -> None:
    cache = CacheDirectory(tmp_path / "cache")
    made = cache.subdir("index", "v1")
    assert made.is_dir()
    (made / "x.json").write_text("{}", encoding="utf-8")
    cache.clear("index")
    assert not (tmp_path / "cache" / "index").exists()
    cache.clear("never-created")
    assert cache.root == tmp_path / "cache"


def test_cache_directory_rejects_bad_names(tmp_path: Path) -> None:
    cache = CacheDirectory(tmp_path)
    for bad in ("", ".", "..", "a/b", "a\\b", "c:"):
        with pytest.raises(ValueError):
            cache.subdir(bad)
        with pytest.raises(ValueError):
            cache.clear(bad)


def test_cache_default_root_on_windows_and_elsewhere(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr("sys.platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert CacheDirectory.default_root() == tmp_path / "anno117_tools" / "cache"
    monkeypatch.setattr("sys.platform", "linux")
    assert CacheDirectory.default_root().parts[-2:] == (".cache", "anno117_tools")


def test_content_hash_is_stable_and_sensitive(tmp_path: Path) -> None:
    assert hash_bytes(b"abc") == hash_bytes(b"abc")
    assert hash_bytes(b"abc") != hash_bytes(b"abd")
    assert len(hash_bytes(b"")) == 32
    target = tmp_path / "f.bin"
    payload = b"x" * (3 * 1024 * 1024 + 7)
    target.write_bytes(payload)
    assert hash_file(target) == hash_bytes(payload)


def test_hash_arrays_uses_dtype_shape_and_bytes() -> None:
    a = np.arange(6, dtype=np.float32)
    assert hash_arrays(a) == hash_arrays(a.copy())
    assert hash_arrays(a) != hash_arrays(a.astype(np.float64))
    assert hash_arrays(a) != hash_arrays(a.reshape(2, 3))
    assert hash_arrays(a, a) != hash_arrays(a)
    strided = np.arange(12, dtype=np.float32)[::2]
    assert hash_arrays(strided) == hash_arrays(np.ascontiguousarray(strided))


def test_combine_is_order_sensitive() -> None:
    one, two = hash_bytes(b"1"), hash_bytes(b"2")
    assert combine(one, two) != combine(two, one)
    assert combine(one, two) == combine(one, two)


def test_setup_logging_is_idempotent_and_writes_file(tmp_path: Path) -> None:
    name = _logger_name()
    try:
        setup_logging(tmp_path, "info", name)
        setup_logging(tmp_path, "info", name)
        logger = logging.getLogger(name)
        assert len(logger.handlers) == 2
        assert logger.propagate is False
        logging.getLogger(f"{name}.child").info("hello from child")
        for handler in logger.handlers:
            handler.flush()
        assert "hello from child" in get_log_path(tmp_path).read_text(encoding="utf-8")
    finally:
        teardown_logging(name)
    assert logging.getLogger(name).handlers == []


def test_setup_logging_rejects_unknown_level(tmp_path: Path) -> None:
    name = _logger_name()
    try:
        with pytest.raises(ValueError):
            setup_logging(tmp_path, "LOUD", name)
    finally:
        teardown_logging(name)


def test_teardown_keeps_foreign_handlers(tmp_path: Path) -> None:
    name = _logger_name()
    foreign = logging.NullHandler()
    logging.getLogger(name).addHandler(foreign)
    try:
        setup_logging(tmp_path, "debug", name)
        teardown_logging(name)
        assert logging.getLogger(name).handlers == [foreign]
    finally:
        teardown_logging(name)
        logging.getLogger(name).removeHandler(foreign)


def test_escape_examples() -> None:
    assert escape(b"abc") == "abc"
    assert escape(b"a\\b") == "a\\\\b"
    assert escape(b"\x00\n\xff") == "\\x00\\x0a\\xff"
    assert unescape("\\\\x41") == b"\\x41"
    assert escape_text("Grüße") == "Gr\\xfc\\xdfe"
    assert unescape_text("Gr\\xfc\\xdfe") == "Grüße"


@pytest.mark.parametrize("bad", ["\\", "\\q", "\\x4", "\\xzz", "\x01", "ä"])
def test_unescape_rejects_invalid_text(bad: str) -> None:
    with pytest.raises(ValueError):
        unescape(bad)


@given(st.binary())
def test_escape_round_trip_any_bytes(data: bytes) -> None:
    text = escape(data)
    assert all(0x20 <= ord(c) <= 0x7E for c in text)
    assert unescape(text) == data


@given(st.text(alphabet=st.characters(min_codepoint=0, max_codepoint=255)))
def test_escape_text_round_trip_latin1(text: str) -> None:
    assert unescape_text(escape_text(text)) == text
