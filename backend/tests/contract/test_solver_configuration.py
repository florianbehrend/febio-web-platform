"""Spec 008: solver settings are documented (REQ-SR-070)."""

from tests.conftest import REPO_ROOT

VARIABLES = (
    "SOLVER_THREADS",
    "SOLVER_STALL_TIMEOUT_SECONDS",
    "SOLVER_EXECUTABLE",
    "SOLVER_CPUS",
    "SOLVER_MEMORY_LIMIT",
)


def test_req_sr_070_solver_variables_documented() -> None:
    example = (REPO_ROOT / ".env.example").read_text()
    contract = (
        REPO_ROOT / "specs/001-backend-foundation/contracts/configuration-and-logs.md"
    ).read_text()
    for name in VARIABLES:
        assert f"{name}=" in example, name
        assert name in contract, name


def test_req_sr_071_staging_limits_not_overridden_by_example() -> None:
    """The VM's .env starts from .env.example; the Compose limits must stay commented there."""
    lines = (REPO_ROOT / ".env.example").read_text().splitlines()
    for name in ("SOLVER_CPUS", "SOLVER_MEMORY_LIMIT"):
        assert not any(line.startswith(f"{name}=") for line in lines), name
