"""Celery signal hooks shared by the ``worker`` and ``solver-worker`` services.

Both workers set up logging the same way and fail the jobs a previous instance of the same
worker left ``running`` (REQ-BF-044, REQ-SR-032). Only the default worker removes geometry
files that belong to no geometry any more (REQ-SI-009), starts missing revolution analyses
(REQ-ME-016) and records dead mesh jobs (REQ-ME-022); the solver worker has no business with
geometry or meshes.
"""

from celery.signals import celeryd_init, setup_logging, worker_ready

from febio_platform import simulation_setup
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
    simulation_setup.submit_missing_revolution_analyses()
    simulation_setup.reconcile_pending_mesh_generations()


def _keep_our_logging(**_kwargs: object) -> None:
    """Connected so that Celery does not install its own logging configuration."""


def service_name(node_name: object) -> str:
    """The log ``service`` of a worker: ``solver-worker`` for ``solver@…``, else ``worker``."""
    return "solver-worker" if str(node_name).startswith(f"{SOLVER_QUEUE}@") else "worker"


def _on_worker_init(sender: object = None, **_kwargs: object) -> None:
    """Set up logging; the solver worker keeps its own service name (review of #145)."""
    settings = _state["settings"]
    service = service_name(sender)
    configure_logging(settings, service)
    log_startup(settings, service)


def connect(settings: Settings) -> None:
    """Connect the hooks; called once by the worker entrypoint."""
    _state["settings"] = settings
    setup_logging.connect(_keep_our_logging, weak=False)
    celeryd_init.connect(_on_worker_init, weak=False)
    worker_ready.connect(on_worker_ready, weak=False)
