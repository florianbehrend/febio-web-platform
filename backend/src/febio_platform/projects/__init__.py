"""Projects: a designer's workspace that groups geometries, simulation setups and their results.

Planned public API (later feature): create, list, rename and delete projects; look up a project
by ID.

No behaviour in this feature (spec 001, REQ-BF-050): this package only reserves the module and
its boundary. Public code goes in this package's `__init__.py`, `schemas.py` and `router.py`;
everything else goes in `internal/`, which other modules must not import (ADR-006).
"""
