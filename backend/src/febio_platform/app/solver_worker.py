"""Entrypoint of the ``solver-worker`` service (spec 008 research R10).

python -m febio_platform.app.solver_worker

Runs FEBio once on the packaged smoke model. If FEBio does not start, does not end normally
or is not the pinned version, the process exits with code 1, so the worker never answers and
the container is unhealthy (REQ-SR-054, REQ-SR-064). Otherwise it reports the version as a
worker fact and consumes only the ``solver`` queue, one job at a time (REQ-SR-020, 021).
"""

import sys

from febio_platform.core.config import load_settings_or_exit
from febio_platform.core.logging import configure_logging
from febio_platform.jobs import set_worker_facts
from febio_platform.solver_adapter import SolverNotAvailable, check_solver


def main() -> int:
    settings = load_settings_or_exit()
    configure_logging(settings, "solver-worker")
    try:
        version = check_solver(settings)
    except SolverNotAvailable:
        return 1  # logged as solver_check_failed
    set_worker_facts({"solver_version": version})

    from febio_platform.app.solver_jobs import SOLVER_QUEUE
    from febio_platform.app.worker import app

    app.worker_main(
        [
            "worker",
            "--queues",
            SOLVER_QUEUE,
            "--concurrency",
            "1",
            "--hostname",
            f"{SOLVER_QUEUE}@%h",
            f"--loglevel={settings.log_level}",
        ]
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
