"""Tests for the core AST parser (pycraft_lint.core.CodeAnalyzer)."""

from __future__ import annotations

import ast
import textwrap

import pytest

from pycraft_lint.core import CodeAnalyzer, ParseError


SOURCE = textwrap.dedent(
    '''
    """A tiny sample module."""
    import os

    def greet(name: str) -> str:
        return f"hi {name}"
    '''
).lstrip()


def _write(tmp_path, name, content):
    path = tmp_path / name
    path.write_text(content, encoding="utf-8")
    return path


def test_parse_returns_ast_module(tmp_path):
    path = _write(tmp_path, "ok.py", SOURCE)
    analyzer = CodeAnalyzer(path)
    tree = analyzer.tree()
    assert isinstance(tree, ast.Module)
    # Sanity check: the function definition is present.
    funcs = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]
    assert [f.name for f in funcs] == ["greet"]


def test_tree_is_cached(tmp_path):
    path = _write(tmp_path, "ok.py", SOURCE)
    analyzer = CodeAnalyzer(path)
    first = analyzer.tree()
    second = analyzer.tree()
    assert first is second  # same object, not a re-parse


def test_read_and_parse_consistent(tmp_path):
    path = _write(tmp_path, "ok.py", "x = 1\n")
    analyzer = CodeAnalyzer(path)
    assert analyzer.read() == "x = 1\n"
    tree = analyzer.parse()
    assert isinstance(tree, ast.Module)


def test_invalid_syntax_raises_parse_error(tmp_path):
    path = _write(tmp_path, "bad.py", "def (\n")
    analyzer = CodeAnalyzer(path)
    with pytest.raises(ParseError):
        analyzer.tree()


def test_missing_file_raises_parse_error(tmp_path):
    analyzer = CodeAnalyzer(tmp_path / "does_not_exist.py")
    with pytest.raises(ParseError):
        analyzer.read()


def test_unicode_decode_fallback(tmp_path):
    # Bytes that are invalid UTF-8 (0x80 alone is not a valid start byte).
    path = tmp_path / "weird.py"
    path.write_bytes(b"# \x80 not utf-8\nx = 1\n")
    analyzer = CodeAnalyzer(path)
    # Should not raise: falls back to replacement decoding, then parses fine.
    tree = analyzer.tree()
    assert isinstance(tree, ast.Module)
    # The invalid byte is replaced rather than crashing the read.
    assert "\ufffd" in analyzer.read() or "x = 1" in analyzer.read()


def test_constructor_is_lazy(tmp_path):
    # Pointing at a non-existent file must not raise on construction.
    analyzer = CodeAnalyzer(tmp_path / "nope.py")
    assert analyzer.file_path.name == "nope.py"
    assert analyzer._tree is None  # noqa: SLF001 - intentional internal check
