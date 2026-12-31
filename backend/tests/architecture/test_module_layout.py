"""US4 module layout and contracts (REQ-BF-050, REQ-BF-051)."""

import ast
import importlib
import tomllib
from pathlib import Path

import pytest

from tests.conftest import BACKEND_DIR

MODULES = [
    "jobs",
    "solver_adapter",
    "projects",
    "geometry",
    "simulation_setup",
    "simulation",
    "results",
    "identity",
    "groups",
    "materials",
    "administration",
]
SRC = BACKEND_DIR / "src" / "febio_platform"


@pytest.mark.parametrize("module", MODULES)
def test_req_bf_050_module_has_docstring_and_internal_package(module: str) -> None:
    mod = importlib.import_module(f"febio_platform.{module}")
    assert mod.__doc__ and mod.__doc__.strip(), f"{module} needs a docstring"
    assert (SRC / module / "internal" / "__init__.py").is_file()


@pytest.mark.parametrize("module", MODULES)
def test_req_bf_051_module_internal_is_protected_by_a_contract(module: str) -> None:
    config = tomllib.loads((BACKEND_DIR / "pyproject.toml").read_text())
    contracts = config["tool"]["importlinter"]["contracts"]
    protected = {
        forbidden
        for contract in contracts
        if contract["type"] == "forbidden"
        for forbidden in contract["forbidden_modules"]
    }
    assert f"febio_platform.{module}.internal" in protected


def test_req_bf_050_no_unexpected_top_level_modules() -> None:
    packages = {p.name for p in SRC.iterdir() if (p / "__init__.py").is_file()}
    assert packages == {*MODULES, "app", "core"}


ADMINISTRATION = SRC / "administration"


def test_req_ad_063_no_update_or_delete_of_the_administration_record() -> None:
    """The record is only inserted and read (spec 013, REQ-AD-063)."""
    record = (ADMINISTRATION / "internal" / "record.py").read_text(encoding="utf-8")
    router = (ADMINISTRATION / "router.py").read_text(encoding="utf-8")
    for forbidden in ("update(", "delete(", ".delete", "session.merge", "text("):
        assert forbidden not in record, forbidden
    # Entries are created in one place; no other file of the product builds or changes one.
    using = sorted(
        str(path.relative_to(SRC))
        for path in SRC.rglob("*.py")
        if "AdministrationRecord" in path.read_text(encoding="utf-8")
    )
    assert using == ["administration/internal/models.py", "administration/internal/record.py"]
    record_routes = [line for line in router.splitlines() if '"/record' in line]
    assert record_routes == ['    "/record",']
    assert '@router.get(\n    "/record",' in router


def _imports_administration(path: Path) -> bool:
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.module:
            if node.module.startswith("febio_platform.administration"):
                return True
            if node.module == "febio_platform" and any(
                alias.name == "administration" for alias in node.names
            ):
                return True
        if isinstance(node, ast.Import) and any(
            alias.name.startswith("febio_platform.administration") for alias in node.names
        ):
            return True
    return False


def test_req_ad_050_no_module_below_imports_administration() -> None:
    """Only the composition root knows the administration module (spec 013, research R1)."""
    importing = sorted(
        str(path.relative_to(SRC))
        for path in SRC.rglob("*.py")
        if path.relative_to(SRC).parts[0] != "administration" and _imports_administration(path)
    )
    assert importing == ["app/accounts.py", "app/main.py", "app/ownership.py"]
    config = tomllib.loads((BACKEND_DIR / "pyproject.toml").read_text())
    [layers] = [c for c in config["tool"]["importlinter"]["contracts"] if c["type"] == "layers"]
    assert layers["layers"][:2] == ["febio_platform.app", "febio_platform.administration"]


def test_req_gr_124_groups_imports_only_identity_and_core() -> None:
    """``groups`` sits between the feature modules and ``identity`` (spec 011, research R1)."""
    config = tomllib.loads((BACKEND_DIR / "pyproject.toml").read_text())
    [layers] = [c for c in config["tool"]["importlinter"]["contracts"] if c["type"] == "layers"]
    position = layers["layers"].index("febio_platform.groups")
    assert layers["layers"][position + 1 :] == ["febio_platform.identity", "febio_platform.core"]
    imported = {
        node.module.split(".")[1]
        for path in (SRC / "groups").rglob("*.py")
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.ImportFrom)
        and node.module
        and node.module.startswith("febio_platform.")
    }
    assert imported <= {"groups", "identity", "core"}
