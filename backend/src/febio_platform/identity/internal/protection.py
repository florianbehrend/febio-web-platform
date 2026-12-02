"""Protection by default: routers are added only through these helpers (research R6,
REQ-AU-011, REQ-AU-012)."""

from fastapi import APIRouter, Depends, FastAPI
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute, iter_route_contexts

from febio_platform.core.errors import problem_responses
from febio_platform.identity.internal.dependencies import require_session

#: The only operations that need no session. The API description and the docs page are plain
#: Starlette routes, not operations, and are public too.
PUBLIC_OPERATION_IDS = frozenset({"getHealth", "signIn"})


def include_protected(app: FastAPI, router: APIRouter) -> None:
    """Add a router whose every route requires a valid session."""
    app.include_router(
        router, dependencies=[Depends(require_session)], responses=problem_responses(401)
    )


def include_public(app: FastAPI, router: APIRouter) -> None:
    """Add a router of public operations; refuses any operation not in the allow-list."""
    not_public = [
        route.operation_id or route.path
        for route in router.routes
        if isinstance(route, APIRoute) and route.operation_id not in PUBLIC_OPERATION_IDS
    ]
    if not_public:
        raise ValueError(f"Operations are not in PUBLIC_OPERATION_IDS: {', '.join(not_public)}")
    app.include_router(router)


def _uses_require_session(dependant: Dependant) -> bool:
    return any(
        dep.call is require_session or _uses_require_session(dep) for dep in dependant.dependencies
    )


def assert_all_routes_protected(app: FastAPI) -> None:
    """Raise ``RuntimeError`` naming every route that is neither protected nor public.

    Uses FastAPI's effective routes, which carry the dependencies added by ``include_router``.
    """
    unprotected = [
        f"{','.join(sorted(route.methods or ()))} {route.path}"
        for route in iter_route_contexts(app.routes)
        if isinstance(route.original_route, APIRoute)
        and route.operation_id not in PUBLIC_OPERATION_IDS
        and not _uses_require_session(route.dependant)
    ]
    if unprotected:
        raise RuntimeError(
            "Routes added without identity.include_protected or include_public: "
            + "; ".join(unprotected)
        )
