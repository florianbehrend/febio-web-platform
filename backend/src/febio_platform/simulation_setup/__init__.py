"""Simulation setup: materials, boundary conditions and solver options for a geometry, validated
before a run.

Planned public API (later feature): create and validate a setup; turn a setup into a solver
input via the solver adapter.

No behaviour in this feature (spec 001, REQ-BF-050): this package only reserves the module and
its boundary. Public code goes in this package's `__init__.py`, `schemas.py` and `router.py`;
everything else goes in `internal/`, which other modules must not import (ADR-006).
"""
