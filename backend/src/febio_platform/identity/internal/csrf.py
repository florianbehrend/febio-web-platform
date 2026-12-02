"""Refuse unsafe cross-site requests (research R2, REQ-AU-014).

The "verify origin with standard headers" and "Fetch Metadata" defences from the OWASP CSRF
Prevention Cheat Sheet, as a second layer behind the SameSite=Strict cookie. Requests without
``Origin`` and ``Sec-Fetch-Site`` (curl, scripts, tests) cannot be forged by a browser and pass.
"""

from urllib.parse import urlsplit

import structlog
from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from febio_platform.core.errors import PROBLEM_MEDIA_TYPE, Problem

log = structlog.get_logger(__name__)

UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
ALLOWED_FETCH_SITES = frozenset({"same-origin", "none"})


def is_cross_site(headers: Headers) -> bool:
    """True if Fetch Metadata or ``Origin`` show that another site started the request."""
    fetch_site = headers.get("sec-fetch-site")
    if fetch_site is not None and fetch_site.lower() not in ALLOWED_FETCH_SITES:
        return True
    origin = headers.get("origin")
    if origin is not None:
        origin_host = urlsplit(origin).netloc.lower()
        return not origin_host or origin_host != headers.get("host", "").lower()
    return False


class CrossSiteRequestMiddleware:
    """Pure ASGI middleware: 403 Problem for unsafe methods started by another site."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] in UNSAFE_METHODS:
            headers = Headers(scope=scope)
            if is_cross_site(headers):
                log.warning(
                    "cross_site_request_refused",
                    method=scope["method"],
                    path=scope["path"],
                    origin=headers.get("origin"),
                    sec_fetch_site=headers.get("sec-fetch-site"),
                )
                request_id = structlog.contextvars.get_contextvars().get("request_id")
                problem = Problem(
                    title="Forbidden",
                    status=403,
                    detail="Cross-site request refused.",
                    instance=scope["path"],
                    request_id=request_id if isinstance(request_id, str) else None,
                )
                response = JSONResponse(
                    problem.model_dump(exclude_none=True),
                    status_code=403,
                    media_type=PROBLEM_MEDIA_TYPE,
                )
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)
