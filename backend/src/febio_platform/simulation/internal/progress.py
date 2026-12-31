"""Progress of an attempt as travel of the moving parts (REQ-RN-053, research R8).

The solver reports simulation time (REQ-SR-012). The movements are linear in the second
step, so travel follows from the time; it is 0 during the first step (fitting and seating).
Where a setup has only forces, there is no travel and progress is the share of time.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Progress:
    #: Travel reached (mm), or ``None`` for a setup with forces only.
    travel_mm: float | None
    #: Between 0 and 1.
    share: float


def progress_at(
    sim_time: float | None, *, step2_start_time: float, total_time: float, total_travel_mm: float
) -> Progress:
    """Progress at ``sim_time`` (``None`` before the first converged step)."""
    t = 0.0 if sim_time is None else sim_time
    if total_travel_mm <= 0:
        share = min(max(t / total_time, 0.0), 1.0) if total_time > 0 else 0.0
        return Progress(travel_mm=None, share=share)
    span = total_time - step2_start_time
    share = min(max((t - step2_start_time) / span, 0.0), 1.0) if span > 0 else 0.0
    return Progress(travel_mm=share * total_travel_mm, share=share)
