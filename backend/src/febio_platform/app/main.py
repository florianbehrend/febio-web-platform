"""Composition root for the HTTP API (research R10, R15).

Start with ``uvicorn febio_platform.app.main:create_app --factory``. Building the app does not
connect to the database or broker, so the OpenAPI description can be exported without them.

Routers are added only with ``include_protected`` or ``include_public``; ``create_app`` fails
if any route is neither protected nor public (spec 004, REQ-AU-011).
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from febio_platform import (
    __version__,
    administration,
    geometry,
    groups,
    identity,
    jobs,
    materials,
    simulation_setup,
)
from febio_platform.app import health
from febio_platform.app.solver_jobs import SOLVER_QUEUE
from febio_platform.app.solver_smoke import register_solver_smoke
from febio_platform.core.body_limit import BodyLimit, BodyLimitMiddleware
from febio_platform.core.config import Settings, load_settings_or_exit
from febio_platform.core.db import wait_for_database
from febio_platform.core.errors import install_error_handlers
from febio_platform.core.logging import RequestContextMiddleware, configure_logging, log_startup
from febio_platform.identity import (
    CrossSiteRequestMiddleware,
    SessionBeforeBodyMiddleware,
    assert_all_routes_protected,
    include_protected,
    include_public,
    init_password_hashing,
    public_router,
)

#: Allowed size of a multipart request beyond the file itself.
UPLOAD_ENVELOPE_BYTES = 1024 * 1024


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the FastAPI application."""
    settings = settings or load_settings_or_exit()
    jobs.configure_celery(settings)
    # Also here, not only in the lifespan, so that test clients without a lifespan get the
    # dummy hash before the first sign-in (REQ-AU-003).
    init_password_hashing()

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        configure_logging(settings, "api")
        log_startup(settings, "api")
        init_password_hashing()
        wait_for_database(settings.db_connect_retry_seconds)
        yield

    app = FastAPI(
        title="FEBio Web Platform API",
        version=__version__,
        description=(
            "Health, authentication, groups, jobs, and simulation input setup: setups, geometry "
            "upload, parts and the material library."
        ),
        openapi_url="/api/v1/openapi.json",
        docs_url="/api/docs",
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.settings = settings
    install_error_handlers(app)
    # Added before the request-context middleware, so they run inside it: their refusals
    # (413, cross-site 403) carry the request ID and are logged like every other request
    # (REQ-AU-014).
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
    # An upload without a valid session is refused before its body is read (REQ-AU-010).
    app.add_middleware(
        SessionBeforeBodyMiddleware, routes=[("POST", simulation_setup.UPLOAD_PATH_PATTERN)]
    )
    app.add_middleware(CrossSiteRequestMiddleware)
    app.add_middleware(RequestContextMiddleware)
    include_public(app, health.router)
    include_public(app, public_router)
    include_protected(app, identity.router)
    include_protected(app, identity.accounts_router)
    include_protected(app, groups.router)
    include_protected(app, jobs.router)
    simulation_setup.register_job_types(settings)
    include_protected(app, simulation_setup.router)
    include_protected(app, geometry.router)
    include_protected(app, materials.router)
    include_protected(app, administration.router)
    # /health reports the solver worker even before a solver job type exists (spec 008).
    jobs.declare_worker_queue(SOLVER_QUEUE)
    if settings.dummy_jobs_enabled:
        jobs.register_dummy_job_type(settings)
        register_solver_smoke(settings)
        include_protected(app, jobs.dummy_router)
    assert_all_routes_protected(app)
    return app
