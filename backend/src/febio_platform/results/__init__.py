"""Results: storage and retrieval of simulation outputs (fields, plots, summary values).

Planned public API (later feature): store results of a finished simulation job; query results
for display.

No behaviour in this feature (spec 001, REQ-BF-050): this package only reserves the module and
its boundary. Public code goes in this package's `__init__.py`, `schemas.py` and `router.py`;
everything else goes in `internal/`, which other modules must not import (ADR-006).
"""
