"""US4 seeded boundary violations are caught (REQ-BF-052, REQ-BF-053, SC-006).

Each test copies the package to a temporary directory, injects one violation and runs the
real tools, proving the contracts in pyproject.toml actually fail CI.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.conftest import BACKEND_DIR

BIN = Path(sys.executable).parent


@pytest.fixture
def project(tmp_path: Path) -> Path:
    shutil.copytree(BACKEND_DIR / "src", tmp_path / "src")
    shutil.copy(BACKEND_DIR / "pyproject.toml", tmp_path / "pyproject.toml")
    return tmp_path


def _append(path: Path, line: str) -> None:
    path.write_text(path.read_text() + f"\n{line}\n")


def lint_imports(project: Path) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONPATH": str(project / "src")}
    return subprocess.run(
        [str(BIN / "lint-imports"), "--config", str(project / "pyproject.toml"), "--no-cache"],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def ruff_banned_api(project: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(BIN / "ruff"), "check", "--select", "TID251", "--no-cache", "src"],
        cwd=project,
        capture_output=True,
        text=True,
        check=False,
    )


def test_sc_006_clean_copy_passes(project: Path) -> None:
    result = lint_imports(project)
    assert result.returncode == 0, result.stdout + result.stderr
    assert ruff_banned_api(project).returncode == 0


def test_req_bf_052_cross_module_internal_import_fails(project: Path) -> None:
    _append(
        project / "src/febio_platform/projects/__init__.py",
        "from febio_platform.jobs.internal import models  # noqa",
    )
    result = lint_imports(project)
    assert result.returncode != 0
    assert "febio_platform.projects" in result.stdout
    assert "febio_platform.jobs.internal" in result.stdout


def test_req_bf_052_core_importing_a_feature_module_fails(project: Path) -> None:
    _append(project / "src/febio_platform/core/health.py", "import febio_platform.jobs  # noqa")
    result = lint_imports(project)
    assert result.returncode != 0
    assert "febio_platform.core" in result.stdout


def test_req_bf_053_process_call_outside_solver_adapter_fails(project: Path) -> None:
    target = project / "src/febio_platform/geometry/__init__.py"
    _append(target, "import subprocess")
    result = ruff_banned_api(project)
    assert result.returncode != 0
    # Ruff may print Windows backslashes; normalise for the assertion.
    assert "geometry/__init__.py" in result.stdout.replace("\\", "/")
    assert "TID251" in result.stdout


def test_req_bf_053_process_call_inside_solver_adapter_is_allowed(project: Path) -> None:
    _append(project / "src/febio_platform/solver_adapter/internal/stub.py", "import subprocess")
    assert ruff_banned_api(project).returncode == 0


def test_req_si_090_cad_kernel_import_outside_geometry_fails(project: Path) -> None:
    _append(project / "src/febio_platform/simulation_setup/__init__.py", "import OCP  # noqa")
    result = lint_imports(project)
    assert result.returncode != 0
    assert "OCP is used only by geometry.internal.cad_kernel" in result.stdout
    assert "febio_platform.simulation_setup" in result.stdout


def test_req_si_090_cad_kernel_import_in_another_geometry_file_fails(project: Path) -> None:
    _append(project / "src/febio_platform/geometry/internal/glb.py", "import OCP.gp  # noqa")
    result = lint_imports(project)
    assert result.returncode != 0
    assert "febio_platform.geometry.internal.glb" in result.stdout


def test_req_si_090_materials_internal_import_from_simulation_setup_fails(project: Path) -> None:
    _append(
        project / "src/febio_platform/simulation_setup/__init__.py",
        "import febio_platform.materials.internal  # noqa",
    )
    result = lint_imports(project)
    assert result.returncode != 0
    assert "febio_platform.materials.internal" in result.stdout


def test_req_si_090_geometry_importing_simulation_setup_fails(project: Path) -> None:
    _append(
        project / "src/febio_platform/geometry/schemas.py",
        "import febio_platform.simulation_setup  # noqa",
    )
    result = lint_imports(project)
    assert result.returncode != 0
    assert "Layers" in result.stdout
