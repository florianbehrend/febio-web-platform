"""Composition root for the HTTP API (research R10, R15).

Start with ``uvicorn febio_platform.app.main:create_app --factory``. Building the app does not
connect to the database or broker, so the OpenAPI description can be exported without them.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from febio_platform import __version__, geometry, jobs, simulation_setup
from febio_platform.app import health
from febio_platform.core.body_limit import BodyLimit, BodyLimitMiddleware
from febio_platform.core.config import Settings, load_settings_or_exit
from febio_platform.core.db import wait_for_database
from febio_platform.core.errors import install_error_handlers
from febio_platform.core.logging import RequestContextMiddleware, configure_logging, log_startup

#: Allowed size of a multipart request beyond the file itself.
UPLOAD_ENVELOPE_BYTES = 1024 * 1024


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the FastAPI application."""
    settings = settings or load_settings_or_exit()
    jobs.configure_celery(settings)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        configure_logging(settings, "api")
        log_startup(settings, "api")
        wait_for_database(settings.db_connect_retry_seconds)
        yield

    app = FastAPI(
        title="FEBio Web Platform API",
        version=__version__,
        description=(
            "Health, jobs, and simulation input setup: setups, geometry upload and parts."
        ),
        openapi_url="/api/v1/openapi.json",
        docs_url="/api/docs",
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.settings = settings
    install_error_handlers(app)
    # Added before the request-context middleware, so it runs inside it: its 413 answers
    # carry the request ID and are logged like every other request.
    app.add_middleware(
        BodyLimitMiddleware,
        limits=[
            BodyLimit(
                method="POST",
                path_pattern=simulation_setup.UPLOAD_PATH_PATTERN,
                # Room for the multipart envelope around the file (research R4).
                max_bytes=settings.max_upload_bytes + UPLOAD_ENVELOPE_BYTES,
                detail=simulation_setup.upload_too_large_detail,
                log_event="geometry_upload_rejected",
            )
        ],
    )
    app.add_middleware(RequestContextMiddleware)
    app.include_router(health.router)
    app.include_router(jobs.router)
    simulation_setup.register_job_types(settings)
    app.include_router(simulation_setup.router)
    app.include_router(geometry.router)
    if settings.dummy_jobs_enabled:
        jobs.register_dummy_job_type()
        app.include_router(jobs.dummy_router)
    return app
