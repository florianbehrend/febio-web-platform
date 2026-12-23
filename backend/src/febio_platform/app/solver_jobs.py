"""What a solver job handler needs from the composition root (spec 008 research R6).

``jobs`` and ``solver_adapter`` stay independent of each other (layers contract), so code
that uses both lives here or in a higher feature module (``simulation``, spec 010).
"""

from typing import Any

from febio_platform.core.config import Settings
from febio_platform.jobs import current_job_max_runtime

#: Queue consumed only by the ``solver-worker`` service (REQ-SR-020, REQ-SR-025).
SOLVER_QUEUE = "solver"


def solver_options(settings: Settings) -> dict[str, Any]:
    """Adapter options from the settings and the running job's maximum run time."""
    return {
        "threads": settings.solver_threads,
        "stall_timeout_seconds": settings.solver_stall_timeout_seconds,
        "max_runtime_seconds": current_job_max_runtime() or settings.job_max_runtime_limit_seconds,
    }
