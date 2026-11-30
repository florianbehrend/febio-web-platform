"""Celery application for the jobs module (ADR-002, research R7, plan "Key settings").

The app is created at import time without a broker; :func:`configure_celery` applies the
settings. The composition root (``febio_platform.app``) calls it for API, worker and scheduler.
Do not change these settings without a new ADR.
"""

from celery import Celery

from febio_platform.core.config import Settings

#: Broker redelivers unacknowledged messages after this many seconds. Must be longer than
#: the longest allowed job (default max runtime 600 s), see ADR-002.
VISIBILITY_TIMEOUT_SECONDS = 660

celery_app = Celery("febio_platform", include=["febio_platform.jobs.internal.tasks"])


def configure_celery(settings: Settings) -> Celery:
    """Apply broker URL and the required reliability settings."""
    # Drop cached connection and producer pools so a changed broker URL takes effect.
    celery_app.close()
    celery_app.conf.update(
        broker_url=settings.broker_url.get_secret_value(),
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        worker_prefetch_multiplier=1,
        task_ignore_result=True,
        result_backend=None,
        task_serializer="json",
        accept_content=["json"],
        broker_transport_options={
            "visibility_timeout": VISIBILITY_TIMEOUT_SECONDS,
            "socket_connect_timeout": 1.0,
            "socket_timeout": 5.0,
            # Publishing from the API fails fast when the broker is down (REQ-BF-037)
            # instead of waiting for kombu's default 2 s reconnect interval.
            "max_retries": 1,
            "interval_start": 0,
            "interval_step": 0.2,
            "interval_max": 0.2,
        },
        broker_connection_timeout=0.5,
        broker_connection_retry_on_startup=True,
        worker_concurrency=settings.worker_concurrency,
        worker_hijack_root_logger=False,
        worker_send_task_events=False,
        enable_utc=True,
        beat_schedule={
            "reconcile-jobs": {
                "task": "jobs.reconcile",
                "schedule": float(settings.job_reconcile_interval_seconds),
            }
        },
    )
    return celery_app
