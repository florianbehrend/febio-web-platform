"""Shared base layer: configuration, logging, database, errors, health types.

``core`` must not import any feature module (import-linter layers contract, ADR-006).
"""

from febio_platform.core.config import Settings, get_settings
from febio_platform.core.db import Base, session_scope
from febio_platform.core.errors import ProblemError
from febio_platform.core.health import ComponentStatus
from febio_platform.core.logging import configure_logging

__all__ = [
    "Base",
    "ComponentStatus",
    "ProblemError",
    "Settings",
    "configure_logging",
    "get_settings",
    "session_scope",
]
