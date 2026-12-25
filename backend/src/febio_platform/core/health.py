"""Shared health-check types (REQ-BF-010 to REQ-BF-015)."""

from typing import Literal

from pydantic import BaseModel


class ComponentStatus(BaseModel):
    """Reachability of one component. ``detail`` never contains credentials."""

    status: Literal["ok", "unavailable"]
    detail: str | None = None
    workers: int | None = None
    #: Solver version reported by the solver worker (spec 008, REQ-SR-054).
    version: str | None = None
