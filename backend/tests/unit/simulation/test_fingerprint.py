"""Snapshot and run fingerprints (spec 010 research R6, REQ-RN-024, REQ-RN-033)."""

import os
import re
import subprocess
import sys

from febio_platform.simulation import DEFAULT_SETTINGS, SHARP_CORNER_SETTINGS
from febio_platform.simulation.internal.fingerprint import run_fingerprint, snapshot_fingerprint
from febio_platform.simulation_setup import SetupSnapshot
from tests.conftest import BACKEND_DIR
from tests.unit.simulation import cases

MESH = "a" * 64
OTHER_MESH = "b" * 64
SHA256_HEX = re.compile(r"[0-9a-f]{64}")

PRINT_FINGERPRINTS = f"""
from febio_platform.simulation import DEFAULT_SETTINGS
from febio_platform.simulation.internal.fingerprint import run_fingerprint, snapshot_fingerprint
from tests.unit.simulation import cases
print(snapshot_fingerprint(cases.snapshot(), "{MESH}"))
print(run_fingerprint(cases.snapshot(), "{MESH}", DEFAULT_SETTINGS))
"""


def _with_seal_parameter(name: str, value: float) -> SetupSnapshot:
    data = cases.snapshot().model_dump(mode="json")
    data["parts"][0]["material"]["parameters"][name] = value
    return SetupSnapshot.model_validate(data)


def test_req_rn_024_fingerprint_includes_settings() -> None:
    """REQ-RN-024: a duplicate has the same snapshot, mesh and settings."""
    run = run_fingerprint(cases.snapshot(), MESH, DEFAULT_SETTINGS)
    assert SHA256_HEX.fullmatch(run)
    # equal inputs, built again
    assert run_fingerprint(cases.snapshot(), MESH, DEFAULT_SETTINGS.model_copy()) == run
    # one changed field of the settings is enough
    finer = DEFAULT_SETTINGS.model_copy(update={"max_step_mm": 0.02})
    others = {
        run_fingerprint(cases.snapshot(), MESH, finer),
        run_fingerprint(cases.snapshot(), MESH, SHARP_CORNER_SETTINGS),
        run_fingerprint(cases.snapshot(friction=0.1), MESH, DEFAULT_SETTINGS),
        run_fingerprint(cases.snapshot(), OTHER_MESH, DEFAULT_SETTINGS),
    }
    assert len(others | {run}) == 5


def test_req_rn_033_snapshot_fingerprint_excludes_settings() -> None:
    """REQ-RN-033: "changed since" depends on the setup's inputs and mesh, not on settings."""
    current = snapshot_fingerprint(cases.snapshot(), MESH)
    assert SHA256_HEX.fullmatch(current)
    assert snapshot_fingerprint(cases.snapshot(), MESH) == current
    # it is not the run fingerprint of any settings
    assert run_fingerprint(cases.snapshot(), MESH, DEFAULT_SETTINGS) != current
    assert run_fingerprint(cases.snapshot(), MESH, SHARP_CORNER_SETTINGS) != current
    # a changed contact, material value or mesh is a change
    others = {
        snapshot_fingerprint(cases.snapshot(friction=0.1), MESH),
        snapshot_fingerprint(_with_seal_parameter("c10_mpa", 0.4), MESH),
        snapshot_fingerprint(cases.snapshot(), OTHER_MESH),
    }
    assert len(others | {current}) == 4


def test_req_rn_033_fingerprint_ignores_order_of_material_parameters() -> None:
    """REQ-RN-033: the same values read in another order are not a change."""
    data = cases.snapshot().model_dump(mode="json")
    material = data["parts"][0]["material"]
    material["parameters"] = dict(reversed(material["parameters"].items()))
    reordered = SetupSnapshot.model_validate(data)
    assert snapshot_fingerprint(reordered, MESH) == snapshot_fingerprint(cases.snapshot(), MESH)


def test_req_rn_024_fingerprints_same_in_every_process() -> None:
    """REQ-RN-024, REQ-RN-033: API and worker processes get the same fingerprints."""
    expected = [
        snapshot_fingerprint(cases.snapshot(), MESH),
        run_fingerprint(cases.snapshot(), MESH, DEFAULT_SETTINGS),
    ]
    for seed in ("0", "1", "4242"):
        result = subprocess.run(
            [sys.executable, "-c", PRINT_FINGERPRINTS],
            cwd=BACKEND_DIR,
            env={**os.environ, "PYTHONHASHSEED": seed},
            capture_output=True,
            text=True,
            timeout=120,
        )
        assert result.returncode == 0, result.stderr
        assert result.stdout.split() == expected, f"PYTHONHASHSEED={seed}"
