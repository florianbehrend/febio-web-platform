"""Request-body size limit as pure ASGI middleware (spec 003 research R4, REQ-SI-013).

FastAPI hands an uploaded file to an endpoint only after the whole request body has been
received, so a size check inside the endpoint comes too late. This middleware refuses an
oversized body for the configured routes while it arrives: by ``Content-Length`` before
anything is read, and by counting bytes for requests without or with a wrong one.
"""

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass

import structlog
from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from febio_platform.core.errors import PROBLEM_MEDIA_TYPE, Problem

log = structlog.get_logger(__name__)


@dataclass(frozen=True)
class BodyLimit:
    """Largest request body for requests of ``method`` whose path matches ``path_pattern``.

    ``detail`` gives the message shown to the user. A refusal is logged as ``log_event``
    with ``reason="body_too_large"`` and the pattern's named groups as fields.
    """

    method: str
    path_pattern: str
    max_bytes: int
    detail: Callable[[], str]
    log_event: str = "request_body_rejected"


class _BodyTooLarge(Exception):
    pass


class BodyLimitMiddleware:
    """Answers 413 (Problem Details) once a limited route's body exceeds its limit."""

    def __init__(self, app: ASGIApp, limits: Sequence[BodyLimit]) -> None:
        self.app = app
        self._limits = [(limit, re.compile(limit.path_pattern)) for limit in limits]

    def _match(self, scope: Scope) -> tuple[BodyLimit, dict[str, str]] | None:
        for limit, pattern in self._limits:
            if scope["method"] == limit.method and (found := pattern.match(scope["path"])):
                return limit, found.groupdict()
        return None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        matched = self._match(scope) if scope["type"] == "http" else None
        if matched is None:
            await self.app(scope, receive, send)
            return
        limit, fields = matched

        async def refuse(size_bytes: int | None) -> None:
            log.warning(
                limit.log_event,
                reason="body_too_large",
                **fields,
                **({} if size_bytes is None else {"size_bytes": size_bytes}),
            )
            request_id = structlog.contextvars.get_contextvars().get("request_id")
            problem = Problem(
                title="Content Too Large",
                status=413,
                detail=limit.detail(),
                instance=scope["path"],
                request_id=request_id if isinstance(request_id, str) else None,
            )
            body = problem.model_dump_json(exclude_none=True).encode()
            await send(
                {
                    "type": "http.response.start",
                    "status": 413,
                    "headers": [
                        (b"content-type", PROBLEM_MEDIA_TYPE.encode()),
                        (b"content-length", str(len(body)).encode()),
                        # The rest of the body is not read, so the connection cannot be reused.
                        (b"connection", b"close"),
                    ],
                }
            )
            await send({"type": "http.response.body", "body": body})

        declared = Headers(scope=scope).get("content-length", "")
        if declared.isdigit() and int(declared) > limit.max_bytes:
            await refuse(int(declared))  # nothing of the body has been read
            return

        received = 0
        exceeded = False
        response_started = False

        async def counting_receive() -> Message:
            nonlocal received, exceeded
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit.max_bytes:
                    exceeded = True
                    raise _BodyTooLarge
            return message

        async def guarded_send(message: Message) -> None:
            nonlocal response_started
            if exceeded:
                return  # whatever the application answers to the aborted read is replaced
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, counting_receive, guarded_send)
        except _BodyTooLarge:
            pass
        if exceeded and not response_started:
            await refuse(None)
