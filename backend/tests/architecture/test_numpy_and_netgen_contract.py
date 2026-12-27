"""Direct numpy needs an ADR; Netgen stays in mesher.py (AGENTS.md, ADR-013)."""

import tomllib

from tests.conftest import BACKEND_DIR


def test_adr013_numpy_is_not_a_direct_backend_dependency() -> None:
    config = tomllib.loads((BACKEND_DIR / "pyproject.toml").read_text(encoding="utf-8"))
    deps = config["project"]["dependencies"]
    assert not any(dep.startswith("numpy") for dep in deps)


def test_adr013_netgen_contract_covers_every_module_except_mesher() -> None:
    text = (BACKEND_DIR / "pyproject.toml").read_text(encoding="utf-8")
    block = text.split('name = "netgen is used only by simulation_setup.internal.mesher"', 1)[1]
    block = block.split("[[tool.importlinter.contracts]]", 1)[0]
    assert "febio_platform.simulation_setup.internal.mesh_state" in block or (
        'source_modules = ["febio_platform"]' in block
        or 'source_modules = [\n    "febio_platform"' in block
    )
    assert "ignore_imports" in block or "mesh_state" in block
