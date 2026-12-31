"""Celery entrypoint for the ``worker``, ``solver-worker`` and ``scheduler`` services.

celery -A febio_platform.app.worker worker -Q celery -n default@%h
celery -A febio_platform.app.worker beat
python -m febio_platform.app.solver_worker      (spec 008, consumes the solver queue)

Every job type is registered here, so each worker knows every type; which jobs a worker runs
is decided by the queues it consumes (research R7).
"""

from celery.signals import beat_init

from febio_platform import simulation, simulation_setup
from febio_platform.app import worker_signals
from febio_platform.app.solver_jobs import SOLVER_QUEUE
from febio_platform.app.solver_smoke import register_solver_smoke
from febio_platform.core.config import load_settings_or_exit
from febio_platform.core.logging import configure_logging, log_startup
from febio_platform.jobs import configure_celery, declare_worker_queue, register_dummy_job_type

settings = load_settings_or_exit()
app = configure_celery(settings)
declare_worker_queue(SOLVER_QUEUE)
if settings.dummy_jobs_enabled:
    register_dummy_job_type()
    register_solver_smoke(settings)
simulation_setup.register_job_types(settings)
simulation.register_job_types(settings, solver_queue=SOLVER_QUEUE)
worker_signals.connect(settings)


@beat_init.connect
def _on_beat_init(**_kwargs: object) -> None:
    configure_logging(settings, "scheduler")
    log_startup(settings, "scheduler")
