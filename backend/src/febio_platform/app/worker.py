"""Celery entrypoint for the ``worker`` and ``scheduler`` services (research R7, R15).

celery -A febio_platform.app.worker worker
celery -A febio_platform.app.worker beat
"""

from celery.signals import beat_init, celeryd_init, setup_logging, worker_ready

from febio_platform import simulation_setup
from febio_platform.core.config import load_settings_or_exit
from febio_platform.core.logging import configure_logging, log_startup
from febio_platform.geometry import remove_orphan_files
from febio_platform.jobs import (
    configure_celery,
    fail_jobs_of_restarted_worker,
    register_dummy_job_type,
)

settings = load_settings_or_exit()
app = configure_celery(settings)
if settings.dummy_jobs_enabled:
    register_dummy_job_type()
simulation_setup.register_job_types(settings)


@setup_logging.connect
def _keep_our_logging(**_kwargs: object) -> None:
    """Connected so that Celery does not install its own logging configuration."""


@celeryd_init.connect
def _on_worker_init(**_kwargs: object) -> None:
    configure_logging(settings, "worker")
    log_startup(settings, "worker")


@beat_init.connect
def _on_beat_init(**_kwargs: object) -> None:
    configure_logging(settings, "scheduler")
    log_startup(settings, "scheduler")


@worker_ready.connect
def _on_worker_ready(sender: object = None, **_kwargs: object) -> None:
    """Fail jobs that a previous instance of this worker left ``running`` (REQ-BF-044).

    Also removes geometry files that belong to no geometry any more (REQ-SI-009).
    """
    hostname = getattr(sender, "hostname", None)
    if isinstance(hostname, str):
        fail_jobs_of_restarted_worker(hostname)
    remove_orphan_files()
    simulation_setup.submit_missing_revolution_analyses()
    simulation_setup.reconcile_pending_mesh_generations()
