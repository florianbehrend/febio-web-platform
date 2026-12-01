"""Geometry: upload, validation and storage of component geometries (for example O-ring cross-
sections).

Planned public API (later feature): upload a geometry file, validate it, return a stored
geometry reference.

No behaviour in this feature (spec 001, REQ-BF-050): this package only reserves the module and
its boundary. Public code goes in this package's `__init__.py`, `schemas.py` and `router.py`;
everything else goes in `internal/`, which other modules must not import (ADR-006).
"""
