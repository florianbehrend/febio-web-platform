"""RFC 9457 Problem Details for every error response (REQ-BF-004, REQ-BF-005, research R10)."""

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any, Literal

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.status import HTTP_422_UNPROCESSABLE_CONTENT

log = structlog.get_logger(__name__)

PROBLEM_MEDIA_TYPE = "application/problem+json"


class Problem(BaseModel):
    """RFC 9457 Problem Details."""

    type: str = "about:blank"
    title: str
    status: int
    detail: str | None = None
    instance: str | None = None
    request_id: str | None = None
    #: Machine-readable reason, where a client must tell refusals apart (spec 013,
    #: REQ-AD-021). Left out when not set.
    code: str | None = None

    def content(self) -> dict[str, Any]:
        """The JSON body; members without a value are left out."""
        return self.model_dump(mode="json", exclude_none=True)


class FieldError(BaseModel):
    """One invalid input field."""

    field: str
    message: str


class ValidationProblem(Problem):
    """Problem Details with the list of invalid fields."""

    errors: list[FieldError]


class PreconditionFailedProblem(Problem):
    """Problem Details of a change made on an old version, with the last change of the item
    (spec 011, REQ-GR-053)."""

    current_version: int
    #: Display name of the account that made the last change; null when it is not known.
    last_changed_by: str | None
    last_changed_at: datetime
    last_changed_by_me: bool
    last_change_source: Literal["request", "processing"]
    #: How many history entries the item has above the version the request named (spec 014,
    #: REQ-CH-045).
    changes_since: int = Field(ge=0)

    def content(self) -> dict[str, Any]:
        # Present also when null, so that a client can tell "not known" from a missing member.
        return {**super().content(), "last_changed_by": self.last_changed_by}


class ProblemError(Exception):
    """Raise to return a Problem Details response with the given status.

    With ``errors``, the response is a :class:`ValidationProblem` listing the invalid fields.
    """

    def __init__(
        self,
        status: int,
        title: str,
        detail: str | None = None,
        headers: Mapping[str, str] | None = None,
        errors: Sequence[FieldError] | None = None,
        code: str | None = None,
    ) -> None:
        super().__init__(detail or title)
        self.status = status
        self.title = title
        self.detail = detail
        self.headers = dict(headers or {})
        self.errors = list(errors) if errors is not None else None
        self.code = code

    def problem(self, *, instance: str, request_id: str | None) -> Problem:
        """The response body; a subclass may add members."""
        problem = Problem(
            title=self.title,
            status=self.status,
            detail=self.detail,
            instance=instance,
            request_id=request_id,
            code=self.code,
        )
        if self.errors is not None:
            return ValidationProblem(**problem.model_dump(), errors=self.errors)
        return problem


def _problem(e: Problem, headers: Mapping[str, str] | None = None) -> JSONResponse:
    return JSONResponse(
        e.content(),
        status_code=e.status,
        media_type=PROBLEM_MEDIA_TYPE,
        headers=dict(headers) if headers else None,
    )


def _request_id() -> str | None:
    value = structlog.contextvars.get_contextvars().get("request_id")
    return value if isinstance(value, str) else None


_TITLES = {
    400: "Bad Request",
    401: "Unauthorized",
    403: "Forbidden",
    404: "Not Found",
    405: "Method Not Allowed",
    409: "Conflict",
    412: "Precondition Failed",
    413: "Content Too Large",
    415: "Unsupported Media Type",
    422: "Unprocessable Content",
    428: "Precondition Required",
    429: "Too Many Requests",
    500: "Internal Server Error",
    503: "Service Unavailable",
}


def install_error_handlers(app: FastAPI) -> None:
    """Make every error response a Problem Details document."""

    @app.exception_handler(ProblemError)
    async def _problem_error(request: Request, exc: ProblemError) -> JSONResponse:
        problem = exc.problem(instance=request.url.path, request_id=_request_id())
        return _problem(problem, exc.headers)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        detail = exc.detail if isinstance(exc.detail, str) else None
        title = _TITLES.get(exc.status_code, detail or "Error")
        return _problem(
            Problem(
                title=title,
                status=exc.status_code,
                detail=detail if detail != title else None,
                instance=request.url.path,
                request_id=_request_id(),
            )
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [
            FieldError(field=".".join(str(p) for p in err["loc"]), message=str(err["msg"]))
            for err in exc.errors()
        ]
        return _problem(
            ValidationProblem(
                title="Unprocessable Content",
                status=HTTP_422_UNPROCESSABLE_CONTENT,
                detail="The request contains invalid fields.",
                instance=request.url.path,
                request_id=_request_id(),
                errors=errors,
            )
        )

    @app.exception_handler(Exception)
    async def _unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled_error", path=request.url.path)
        return _problem(
            Problem(
                title="Internal Server Error",
                status=500,
                instance=request.url.path,
                request_id=_request_id(),
            )
        )


def problem_responses(*statuses: int) -> dict[int | str, dict[str, Any]]:
    """OpenAPI ``responses`` entries documenting Problem Details for the given statuses."""
    out: dict[int | str, dict[str, Any]] = {}
    for status in statuses:
        model = {412: PreconditionFailedProblem, 422: ValidationProblem}.get(status, Problem)
        # A $ref to the component that "model" registers; an inlined model_json_schema()
        # would carry "#/$defs/..." references that do not resolve inside the document.
        schema_ref = {"$ref": f"#/components/schemas/{model.__name__}"}
        out[status] = {
            "model": model,
            "description": _TITLES.get(status, "Error"),
            "content": {PROBLEM_MEDIA_TYPE: {"schema": schema_ref}},
        }
        if status == 429:
            out[status]["headers"] = {
                "Retry-After": {
                    "description": "Seconds until the request may be repeated.",
                    "schema": {"type": "integer", "minimum": 1},
                }
            }
    return out
