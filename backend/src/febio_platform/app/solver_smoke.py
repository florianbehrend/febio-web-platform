"""Smoke check of the solver runtime: a test-only job type and its CLI (spec 008 research R11).

python -m febio_platform.app.solver_smoke [--time-steps N] [--max-runtime S] [--no-wait]

The job runs the packaged smoke model (one hex8 element, 1 % compression) through the
``solver`` queue and the FEBio adapter and returns the reaction force on the compressed
face. The CLI submits it, waits, prints the job as JSON and exits non-zero with the reason
unless the job succeeded and the force is within 0.5 % of 0.02481 N (REQ-SR-060 to 062).
Registered only when ``DUMMY_JOBS_ENABLED`` is true (local and CI, never on staging). A large
``time_steps`` makes the same cube run longer, for the stopping tests.
"""

import argparse
import json
import re
import shutil
import sys
import time
import uuid
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from febio_platform import jobs
from febio_platform.app.solver_jobs import SOLVER_QUEUE, solver_options
from febio_platform.core.config import Settings, get_settings, load_settings_or_exit
from febio_platform.core.logging import configure_logging
from febio_platform.jobs import JobHandlerError, JobStatus, JobView
from febio_platform.solver_adapter import describe_exit, get_solver_adapter, smoke_model_path

JOB_TYPE = "solver_smoke"
#: Exact large-deformation reaction force of the smoke model (REQ-SR-062).
EXPECTED_N = 0.02481
TOLERANCE = 0.005
#: Ceiling of the job type; the stopping tests pass a shorter per-run limit.
MAX_RUNTIME_SECONDS = 3600
WAIT_SECONDS = 120.0


class SolverSmokeParams(BaseModel):
    """Parameters of the smoke job."""

    model_config = ConfigDict(extra="forbid")

    time_steps: int = Field(default=5, ge=1, le=1_000_000)


def write_smoke_model(path: Path, *, time_steps: int) -> None:
    """Copy the smoke model with ``time_steps`` steps over the same total time."""
    text = smoke_model_path().read_text()
    text = re.sub(r"<time_steps>\d+</time_steps>", f"<time_steps>{time_steps}</time_steps>", text)
    text = re.sub(
        r"<step_size>[^<]+</step_size>", f"<step_size>{1 / time_steps!r}</step_size>", text
    )
    path.write_text(text)


def read_reaction_force(path: Path) -> float:
    """|Sum of Rz| over the top nodes in the last block of the ``logfile`` output."""
    total: float | None = None
    for line in path.read_text().splitlines():
        if line.startswith("*Step"):
            total = 0.0
        elif line and not line.startswith("*") and total is not None:
            total += float(line.split(",")[1])
    if total is None:
        raise JobHandlerError(f"no reaction force in {path.name}")
    return abs(total)


def run_solver_smoke(params: SolverSmokeParams) -> Mapping[str, Any]:
    """Job handler: run the smoke model and return the reaction force."""
    settings = get_settings()
    run_dir = settings.storage_dir / "runs" / f"smoke-{uuid.uuid4().hex}"
    run_dir.mkdir(parents=True)
    try:
        write_smoke_model(run_dir / "smoke.feb", time_steps=params.time_steps)
        adapter = get_solver_adapter(settings)
        solver_input = adapter.prepare(run_dir, solver_options(settings))
        result = adapter.wait(adapter.run(solver_input))
        if not result.succeeded:
            last = (result.log_excerpt or result.error_output).splitlines()[-1:] or ["no log"]
            how = describe_exit(result.exit_code)
            raise JobHandlerError(f"the solver did not end normally ({how}): {last[0].strip()}")
        force = read_reaction_force(run_dir / "cube_rz.txt")
    finally:
        shutil.rmtree(run_dir, ignore_errors=True)
    return {
        "reaction_force_n": force,
        "expected_n": EXPECTED_N,
        "deviation": abs(force - EXPECTED_N) / EXPECTED_N,
        "solver_version": result.solver_version,
        "sim_time": result.sim_time,
    }


def register_solver_smoke(settings: Settings) -> None:
    """Register the smoke job type on the solver queue once."""
    if not jobs.is_job_type_registered(JOB_TYPE):
        jobs.register_job_type(
            JOB_TYPE,
            SolverSmokeParams,
            run_solver_smoke,
            max_runtime_seconds=MAX_RUNTIME_SECONDS,
            queue=SOLVER_QUEUE,
            settings=settings,
        )


def verdict(view: JobView, *, waited_seconds: float = WAIT_SECONDS) -> tuple[int, str]:
    """Exit code and reason for the CLI (REQ-SR-061, REQ-SR-062)."""
    if view.status is JobStatus.FAILED:
        error = view.error
        code = error.code.value if error else "unknown"
        return 1, f"job failed ({code}): {error.message if error else ''}"
    if view.status is not JobStatus.SUCCEEDED or view.result is None:
        return 1, f"job still {view.status.value} after {waited_seconds:g} s"
    deviation = float(view.result["deviation"])
    if deviation > TOLERANCE:
        return 1, (
            f"deviates {deviation * 100:.2f} % from {EXPECTED_N} N "
            f"(more than {TOLERANCE * 100:g} %)"
        )
    return 0, "ok"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the solver smoke model through a job.")
    parser.add_argument("--time-steps", type=int, default=5)
    parser.add_argument("--max-runtime", type=int, default=None, help="per-run limit in s")
    parser.add_argument("--wait", type=float, default=WAIT_SECONDS, help="seconds to wait")
    parser.add_argument(
        "--no-wait", action="store_true", help="only submit; print the queued job and exit 0"
    )
    args = parser.parse_args(argv)
    settings = load_settings_or_exit()
    configure_logging(settings, "cli", stream=sys.stderr)
    if not settings.dummy_jobs_enabled:
        sys.stderr.write("Error: the solver_smoke job needs DUMMY_JOBS_ENABLED=true.\n")
        return 2
    jobs.configure_celery(settings)
    register_solver_smoke(settings)
    view = jobs.submit_job(
        JOB_TYPE, {"time_steps": args.time_steps}, max_runtime_seconds=args.max_runtime
    )
    if args.no_wait:
        sys.stdout.write(json.dumps(view.model_dump(mode="json")) + "\n")
        return 0
    deadline = time.monotonic() + args.wait
    while view.status in (JobStatus.QUEUED, JobStatus.RUNNING) and time.monotonic() < deadline:
        time.sleep(0.5)
        view = jobs.get_job(view.job_id)
    sys.stdout.write(json.dumps(view.model_dump(mode="json"), indent=2) + "\n")
    code, reason = verdict(view, waited_seconds=args.wait)
    if code:
        sys.stderr.write(f"Error: {reason}\n")
    return code


if __name__ == "__main__":
    sys.exit(main())
