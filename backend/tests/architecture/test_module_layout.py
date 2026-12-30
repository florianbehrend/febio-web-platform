"""US4 module layout and contracts (REQ-BF-050, REQ-BF-051)."""

import importlib
import tomllib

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
    "materials",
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
