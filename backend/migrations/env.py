"""Alembic environment (ADR-003, REQ-BF-021 to REQ-BF-023).

Runs as the one-shot ``migrate`` service before the API starts. On failure it logs
``migration_failed`` and exits non-zero, so Docker Compose does not start the API.
"""

import sys

import structlog
from alembic import context
from sqlalchemy import create_engine

import febio_platform.administration.internal.models  # noqa: F401  (administration_record)
import febio_platform.geometry.internal.models  # noqa: F401  (geometry, geometry_body)
import febio_platform.identity.internal.models  # noqa: F401  (registers the identity tables)
import febio_platform.jobs.internal.models  # noqa: F401  (registers the job table)
import febio_platform.materials.internal.models  # noqa: F401  (material)
import febio_platform.simulation.internal.models  # noqa: F401  (simulation_run, simulation_attempt)
import febio_platform.simulation_setup.internal.mesh_models  # noqa: F401  (setup_mesh)
import febio_platform.simulation_setup.internal.models  # noqa: F401  (setup, setup_part)
from febio_platform.core.config import load_settings_or_exit
from febio_platform.core.db import Base
from febio_platform.core.logging import configure_logging

settings = load_settings_or_exit()
if not context.config.attributes.get("skip_logging_setup"):
    configure_logging(settings, "migrate")
log = structlog.get_logger("febio_platform.migrations")

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=settings.database_url.get_secret_value(),
        target_metadata=target_metadata,
        literal_binds=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = context.config.attributes.get("connection")
    if connectable is not None:
        context.configure(connection=connectable, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()
        return

    engine = create_engine(settings.database_url.get_secret_value())
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


try:
    if context.is_offline_mode():
        run_migrations_offline()
    else:
        run_migrations_online()
except Exception as exc:
    try:
        revision = context.get_context().get_current_revision()
    except Exception:
        revision = None
    log.error("migration_failed", revision=revision, error=f"{type(exc).__name__}: {exc}")
    sys.exit(1)
