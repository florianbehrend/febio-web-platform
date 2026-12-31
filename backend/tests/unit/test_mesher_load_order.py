"""ADR-013: Netgen never takes Open CASCADE away from the CAD kernel (spec 010, T045f).

Netgen ships its own Open CASCADE libraries, and whichever copy loads first serves both; with
Netgen's, OCP can neither read nor write STEP and IGES. The mesher therefore loads the CAD
kernel before it imports Netgen. Checked in a fresh process, since the test session loads OCP
first (``tests/conftest.py``).
"""

import subprocess
import sys

import pytest

from tests.conftest import BACKEND_DIR

pytest.importorskip("netgen")

SCRIPT = """
import tempfile
from pathlib import Path

from febio_platform.simulation_setup.internal import mesher

mesher._netgen()

from tests.fixtures.geometry.generate import generate

generate(Path(tempfile.mkdtemp()))
print("cad files written")
"""


def test_req_me_013_netgen_after_cad_kernel_keeps_cad_files_readable() -> None:
    """REQ-ME-013: after the mesher has imported Netgen, OCP still writes STEP and IGES."""
    done = subprocess.run(
        [sys.executable, "-c", SCRIPT],
        cwd=BACKEND_DIR,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert "cad files written" in done.stdout, done.stderr[-2000:]
    # Workers run on Linux (Docker). Natively on macOS, a process holding both copies of
    # Open CASCADE aborts while the interpreter shuts down, after the files are written.
    if sys.platform == "linux":
        assert done.returncode == 0, done.stderr[-2000:]
