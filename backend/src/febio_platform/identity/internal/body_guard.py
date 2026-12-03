"""Check the session before a request body is read (REQ-AU-010, spec 003 REQ-SI-013).

FastAPI reads and parses a request body before it runs the session dependency of a route.
For most routes that is harmless: bodies are small. For an upload it would let anyone who
can reach the API send a file of the full allowed size into the API's temporary files before
the 401. This middleware validates the session cookie first for the routes it is given, and
without a valid session hands the application an empty body instead of the real one. The
application then answers exactly as for any other request without a session (the 401
problem of ``require_session``); nothing of the body is read.
"""

import re
from collections.abc import Sequence

from anyio import to_thread
from starlette.datastructures import MutableHeaders
from starlette.requests import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from febio_platform.core.config import Settings
from febio_platform.core.db import session_scope
from febio_platform.identity.internal.sessions import find_valid_session
from febio_platform.identity.internal.tokens import COOKIE_NAME


def _has_valid_session(secret: str, settings: Settings) -> bool:
    with session_scope() as db:
        return find_valid_session(db, secret, settings) is not None


class SessionBeforeBodyMiddleware:
    """Pure ASGI middleware: no valid session, no body, for ``(method, path pattern)`` routes."""

    def __init__(self, app: ASGIApp, routes: Sequence[tuple[str, str]]) -> None:
        self.app = app
        self._routes = [(method, re.compile(pattern)) for method, pattern in routes]

    def _guards(self, scope: Scope) -> bool:
        return scope["type"] == "http" and any(
            scope["method"] == method and pattern.match(scope["path"])
            for method, pattern in self._routes
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if not self._guards(scope):
            await self.app(scope, receive, send)
            return
        request = Request(scope)
        secret = request.cookies.get(COOKIE_NAME)
        settings: Settings = request.app.state.settings
        # Database access is synchronous (ADR-003), so it runs in a worker thread.
        valid = False
        if secret:
            valid = await to_thread.run_sync(_has_valid_session, secret, settings)
        if valid:
            await self.app(scope, receive, send)
            return

        async def empty_body() -> Message:
            return {"type": "http.request", "body": b"", "more_body": False}

        async def closing_send(message: Message) -> None:
            if message["type"] == "http.response.start":
                # The real body stays unread, so the connection cannot be reused.
                MutableHeaders(scope=message)["connection"] = "close"
            await send(message)

        await self.app(scope, empty_body, closing_send)
