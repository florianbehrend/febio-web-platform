"""FEBio: the adapter, the input writer and the material conversion (spec 008, spec 010).

Only this package knows FEBio's file formats (constitution Principle V, spec 010 research R2).
"""

from febio_platform.solver_adapter.internal.febio.adapter import (
    FebioSolverAdapter,
    check_solver,
    smoke_model_path,
)

__all__ = ["FebioSolverAdapter", "check_solver", "smoke_model_path"]
