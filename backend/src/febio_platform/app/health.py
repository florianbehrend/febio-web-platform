"""``GET /api/v1/health`` (REQ-BF-010 to REQ-BF-015, research R9).

Checks run concurrently with a per-check timeout, so the answer arrives within about one
timeout even if components hang. The worker check is informational only.
"""

import asyncio
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from febio_platform.core.config import Settings
from febio_platform.core.db import check_database
from febio_platform.core.health import ComponentStatus
from febio_platform.jobs import check_queue, check_workers

router = APIRouter(prefix="/api/v1", tags=["health"])


class HealthComponents(BaseModel):
    backend: ComponentStatus
    database: ComponentStatus
    queue: ComponentStatus
    worker: ComponentStatus


class HealthReport(BaseModel):
    """Overall status is derived from backend, database and queue only (REQ-BF-015)."""

    status: Literal["ok", "unavailable"]
    components: HealthComponents
    checked_at: datetime


async def _run_probe(
    probe: Callable[[float], ComponentStatus], timeout_s: float
) -> ComponentStatus:
    """Run a blocking probe in a daemon thread and stop waiting after ``timeout_s``.

    A daemon thread (not the shared executor) is used so that a hanging probe can neither
    exhaust the thread pool nor delay shutdown.
    """
    loop = asyncio.get_running_loop()
    future: asyncio.Future[ComponentStatus] = loop.create_future()

    def deliver(result: ComponentStatus) -> None:
        if not future.done():
            future.set_result(result)

    def target() -> None:
        try:
            result = probe(timeout_s)
        except Exception as exc:  # probes should not raise, but never crash the endpoint
            result = ComponentStatus(status="unavailable", detail=type(exc).__name__)
        try:
            loop.call_soon_threadsafe(deliver, result)
        except RuntimeError:  # loop already closed: nobody is waiting any more
            pass

    threading.Thread(target=target, daemon=True, name="health-probe").start()
    try:
        return await asyncio.wait_for(future, timeout_s)
    except TimeoutError:
        return ComponentStatus(status="unavailable", detail=f"timeout after {timeout_s:g}s")


@router.get(
    "/health",
    operation_id="getHealth",
    summary="Report reachability of backend, database, job queue and workers",
    response_model=HealthReport,
    responses={503: {"model": HealthReport, "description": "Database or job queue unreachable"}},
)
async def get_health(request: Request) -> JSONResponse:
    settings: Settings = request.app.state.settings
    timeout_s = settings.health_check_timeout_seconds
    database, queue, worker = await asyncio.gather(
        _run_probe(check_database, timeout_s),
        _run_probe(check_queue, timeout_s),
        _run_probe(check_workers, timeout_s),
    )
    components = HealthComponents(
        backend=ComponentStatus(status="ok"), database=database, queue=queue, worker=worker
    )
    required = (components.backend, components.database, components.queue)
    healthy = all(c.status == "ok" for c in required)
    report = HealthReport(
        status="ok" if healthy else "unavailable",
        components=components,
        checked_at=datetime.now(UTC),
    )
    return JSONResponse(
        report.model_dump(mode="json", exclude_none=True), status_code=200 if healthy else 503
    )
