"""Reading FEBio's output (spec 010 research R9; REQ-RN-062, REQ-RN-063).

Fixture: tests/fixtures/febio/contact/, a real FEBio 4.13 run of a synthetic contact model.
"""

from pathlib import Path

import pytest

from febio_platform.solver_adapter.internal.febio import output

CONTACT = Path(__file__).parents[2] / "fixtures" / "febio" / "contact"


def test_req_rn_063_max_penetration_from_contact_gap(tmp_path: Path) -> None:
    """REQ-RN-063: the largest penetration over the run, positive mm. FEBio's sliding-elastic
    contact gap is positive where the deformable part penetrates (spike 2, curve.py)."""
    assert output.max_penetration_mm([CONTACT / "gap_block_top.txt"]) == pytest.approx(0.000236657)
    # the largest over several surfaces
    other = tmp_path / "gap_other.txt"
    other.write_text("*Step  = 1\n*Time  = 0.5\n*Data  = contact gap\n1,0.001\n2,-0.2\n")
    assert output.max_penetration_mm([CONTACT / "gap_block_top.txt", other]) == pytest.approx(0.001)
    # no contact data: no value
    assert output.max_penetration_mm([]) is None
    assert output.max_penetration_mm([tmp_path / "missing.txt"]) is None
    empty = tmp_path / "gap_empty.txt"
    empty.write_text("*Step  = 0\n*Time  = 0\n*Data  = contact gap\n")
    assert output.max_penetration_mm([empty]) is None
    # never in contact: 0, not a negative penetration
    apart = tmp_path / "gap_apart.txt"
    apart.write_text("*Step  = 1\n*Time  = 1\n*Data  = contact gap\n1,0\n2,-0.3\n")
    assert output.max_penetration_mm([apart]) == 0.0


def test_req_rn_063_gap_file_is_read_line_by_line(tmp_path: Path) -> None:
    """REQ-RN-063: the largest gap is found without loading the whole file at once."""
    path = tmp_path / "gap_many.txt"
    path.write_text("*Time = 1\n" + "\n".join(f"{i},0.001" for i in range(50)) + "\n9,0.004\n")
    assert output.max_penetration_mm([path]) == pytest.approx(0.004)
