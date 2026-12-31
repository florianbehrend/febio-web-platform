"""Fixtures shared by unit tests."""

import shutil
import sys
from pathlib import Path

import pytest

from febio_platform.core.config import Settings
from febio_platform.solver_adapter import smoke_model_path
from febio_platform.solver_adapter.internal.febio import adapter as febio
from tests.conftest import make_settings
from tests.unit.jobs_fakes import fake_jobs

__all__ = ["fake_jobs", "fake_solver_settings", "model_dir"]

FAKE_FEBIO = Path(__file__).resolve().parents[1] / "fakes" / "fake_febio.py"
#: Variables the fake solver reads (see its docstring).
FAKE_VARIABLES = tuple(
    f"FAKE_FEBIO_{name}"
    for name in (
        "MODE",
        "STEPS",
        "STEP_SECONDS",
        "RZ",
        "VERSION",
        "EXTRA_LINES",
        "STDERR_CHARS",
        "GAP",
    )
)

#: The adapter starts the solver under GNU ``timeout``, which macOS lacks; these tests run on
#: Linux (CI, or locally in a container).
needs_linux = pytest.mark.skipif(
    not sys.platform.startswith("linux") or shutil.which("timeout") is None,
    reason="needs Linux with GNU timeout",
)


@pytest.fixture
def fake_solver_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    """Settings that point the adapter at the fake solver (research R14)."""
    monkeypatch.setenv("FAKE_FEBIO_STEP_SECONDS", "0.01")
    # The adapter passes the solver only a fixed set of variables (REQ-SR-077); let the
    # fake's own settings through as well.
    monkeypatch.setattr(febio, "SOLVER_ENVIRONMENT", febio.SOLVER_ENVIRONMENT + FAKE_VARIABLES)
    return make_settings(
        solver_executable=str(FAKE_FEBIO),
        storage_dir=tmp_path / "store",
        solver_stall_timeout_seconds=5,
    )


@pytest.fixture
def model_dir(tmp_path: Path) -> Path:
    """A run directory holding a copy of the smoke model."""
    directory = tmp_path / "run"
    directory.mkdir()
    shutil.copyfile(smoke_model_path(), directory / "model.feb")
    return directory
