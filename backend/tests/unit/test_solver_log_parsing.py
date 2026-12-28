"""Spec 008: reading FEBio's input and log (REQ-SR-012, REQ-SR-013, REQ-SR-014; research R3).

The fixtures are real FEBio 4.13.0 output: the smoke model, and the same cube compressed by
150 %, which ends with an error.
"""

from pathlib import Path

import pytest

from febio_platform.solver_adapter import smoke_model_path
from febio_platform.solver_adapter.internal import febio_log

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "febio"


def _read(name: str) -> febio_log.LogState:
    reader = febio_log.LogReader(FIXTURES / name)
    reader.finish()
    return reader.state


def test_req_sr_012_progress_from_converged_lines() -> None:
    state = _read("smoke_ok.log")
    assert state.converged_steps == 5
    assert state.sim_time == pytest.approx(1.0)
    assert state.normal_termination
    assert not state.error_termination
    assert state.version == "4.13.0"


def test_req_sr_013_error_termination_detected() -> None:
    state = _read("error.log")
    assert state.error_termination
    assert not state.normal_termination
    assert state.sim_time is None  # the only step failed to converge
    assert state.converged_steps == 0


def test_req_sr_012_reader_reads_only_new_lines(tmp_path: Path) -> None:
    log = tmp_path / "model.log"
    log.write_text("------- converged at time : 0.2\n------- converged at ti")
    reader = febio_log.LogReader(log)
    assert reader.poll() == 1
    assert reader.state.sim_time == pytest.approx(0.2)
    with log.open("a") as handle:
        handle.write("me : 0.4\n")
    assert reader.poll() == 1
    assert reader.state.sim_time == pytest.approx(0.4)
    assert reader.poll() == 0


def test_req_sr_012_missing_log_is_no_progress(tmp_path: Path) -> None:
    reader = febio_log.LogReader(tmp_path / "none.log")
    assert reader.poll() == 0
    assert reader.state.sim_time is None


def test_req_sr_012_total_time_from_control() -> None:
    assert febio_log.total_time(smoke_model_path()) == pytest.approx(1.0)


@pytest.mark.parametrize(
    "content",
    ["<febio_spec><Control/></febio_spec>", "not xml", "<febio_spec><Control>"],
)
def test_req_sr_010_unreadable_or_timeless_input_rejected(tmp_path: Path, content: str) -> None:
    model = tmp_path / "m.feb"
    model.write_text(content)
    with pytest.raises(febio_log.InputError):
        febio_log.total_time(model)


def test_req_sr_014_excerpt_ends_with_status_line() -> None:
    text = febio_log.excerpt(FIXTURES / "smoke_ok.log")
    lines = text.splitlines()
    assert len(lines) <= 100
    assert lines[-1].strip() == "N O R M A L   T E R M I N A T I O N"
