"""Celery signal hooks shared by the ``worker`` and ``solver-worker`` services.

Both workers set up logging the same way and fail the jobs a previous instance of the same
worker left ``running`` (REQ-BF-044, REQ-SR-032). Only the default worker removes geometry
files that belong to no geometry any more (REQ-SI-009); the solver worker has no business
with geometry files.
"""

from celery.signals import celeryd_init, setup_logging, worker_ready

from febio_platform.app.solver_jobs import SOLVER_QUEUE
from febio_platform.core.config import Settings
from febio_platform.core.logging import configure_logging, log_startup
from febio_platform.geometry import remove_orphan_files
from febio_platform.jobs import fail_jobs_of_restarted_worker

_state: dict[str, Settings] = {}


def on_worker_ready(sender: object = None, **_kwargs: object) -> None:
    """Fail jobs left ``running`` by this worker's previous instance; clean geometry files."""
    hostname = getattr(sender, "hostname", None)
    if isinstance(hostname, str):
        fail_jobs_of_restarted_worker(hostname)
        if hostname.startswith(f"{SOLVER_QUEUE}@"):
            return
    remove_orphan_files()


def _keep_our_logging(**_kwargs: object) -> None:
    """Connected so that Celery does not install its own logging configuration."""


def _on_worker_init(**_kwargs: object) -> None:
    settings = _state["settings"]
    configure_logging(settings, "worker")
    log_startup(settings, "worker")


def connect(settings: Settings) -> None:
    """Connect the hooks; called once by the worker entrypoint."""
    _state["settings"] = settings
    setup_logging.connect(_keep_our_logging, weak=False)
    celeryd_init.connect(_on_worker_init, weak=False)
    worker_ready.connect(on_worker_ready, weak=False)
