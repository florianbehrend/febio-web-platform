"""What FEBio's output says about a run (spec 010 research R9; REQ-RN-062, REQ-RN-063).

Formats checked against FEBio 4.13.0 (``backend/tests/fixtures/febio/contact/``). A
``face_data`` log file holds, for every converged step, a ``*Time`` header and one
``facet id,value`` line per facet. For "contact gap" of a sliding-elastic contact, FEBio's
value is positive where the surface penetrates its partner and zero or negative elsewhere.
"""

from collections.abc import Iterable
from pathlib import Path

from febio_platform.solver_adapter.internal import febio_log


def max_penetration_mm(gap_files: Iterable[Path]) -> float | None:
    """The largest contact gap over all files and steps, at least 0; ``None`` without data."""
    largest: float | None = None
    for path in gap_files:
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for line in lines:
            if not line or line.startswith("*"):
                continue
            try:
                value = float(line.split(",")[1])
            except (IndexError, ValueError):
                continue
            largest = value if largest is None else max(largest, value)
    return None if largest is None else max(largest, 0.0)


def time_steps(log_file: Path) -> int:
    """Converged time steps in FEBio's log (a failed step is not counted)."""
    try:
        text = log_file.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return 0
    return len(febio_log.CONVERGED.findall(text))
