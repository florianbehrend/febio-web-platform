"""A version never rises without an entry, and entries are never changed (spec 014, R3, R6)."""

import ast
from collections.abc import Iterator
from pathlib import Path

from tests.conftest import BACKEND_DIR

SRC = BACKEND_DIR / "src" / "febio_platform"
HISTORY_MODELS = {"SetupHistory", "MaterialHistory"}
HISTORY_TABLES = ("setup_history", "material_history")
#: The one place that deletes a single entry: that of an upload the system takes back.
MAY_DELETE = {"remove_upload_entry"}


def _name(node: ast.expr) -> str:
    """The last part of a dotted name."""
    return node.attr if isinstance(node, ast.Attribute) else getattr(node, "id", "")


def _calls(tree: ast.AST) -> Iterator[ast.Call]:
    return (node for node in ast.walk(tree) if isinstance(node, ast.Call))


def touch_without_changes(tree: ast.AST) -> list[int]:
    """Lines that call ``touch`` without its fourth argument, ``changes``."""
    return [
        call.lineno
        for call in _calls(tree)
        if _name(call.func) == "touch"
        and len(call.args) < 4
        and "changes" not in {keyword.arg for keyword in call.keywords}
    ]


def version_writes(tree: ast.AST) -> list[str]:
    """Functions that raise the version of something themselves."""
    return [
        function.name
        for function in ast.walk(tree)
        if isinstance(function, ast.FunctionDef)
        for node in ast.walk(function)
        if isinstance(node, ast.AugAssign) and _name(node.target) == "version"
    ]


def history_writes(tree: ast.AST) -> list[str]:
    """Functions with an update or a delete of history rows."""
    return [
        function.name
        for function in ast.walk(tree)
        if isinstance(function, ast.FunctionDef)
        for call in _calls(function)
        if _name(call.func) in {"update", "delete"}
        and any(_name(argument) in HISTORY_MODELS for argument in call.args)
    ]


def _sources() -> Iterator[tuple[Path, ast.Module]]:
    for path in sorted(SRC.rglob("*.py")):
        yield path.relative_to(SRC), ast.parse(path.read_text())


def test_req_ch_001_every_touch_call_passes_changes() -> None:
    assert touch_without_changes(ast.parse("repo.touch(setup, actor)")) == [1]
    assert touch_without_changes(ast.parse("repo.touch(setup, actor, 'request', changes)")) == []

    found = {
        str(path): lines for path, tree in _sources() if (lines := touch_without_changes(tree))
    }
    assert not found, f"touch without changes: {found}"
    for module in ("simulation_setup", "materials"):
        writers = [
            name
            for path, tree in _sources()
            if path.parts[0] == module
            for name in version_writes(tree)
        ]
        assert writers == ["touch"], module


def test_req_ch_051_no_update_of_history_rows_and_delete_only_for_a_refused_upload() -> None:
    bad = "def f(s):\n    s.execute(update(SetupHistory).values(version=1))"
    assert history_writes(ast.parse(bad)) == ["f"]

    writers = {name for _, tree in _sources() for name in history_writes(tree)}
    assert writers == MAY_DELETE
    # Raw SQL would escape the check above.
    raw = [
        str(path)
        for path, tree in _sources()
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and any(
            f"{verb} {table}" in node.value.lower()
            for table in HISTORY_TABLES
            for verb in ("update", "delete from")
        )
    ]
    assert raw == []
