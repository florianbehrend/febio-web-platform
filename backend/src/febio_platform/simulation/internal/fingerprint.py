"""Fingerprints of what a run is solved from (REQ-RN-024, REQ-RN-033, research R6).

Both are the SHA-256, as 64 hex characters, of canonical JSON (sorted keys, no spaces), so
the same inputs give the same fingerprint in every process.
"""

import hashlib
import json

from febio_platform.simulation.schemas import RunSettings
from febio_platform.simulation_setup import SetupSnapshot


def snapshot_fingerprint(snapshot: SetupSnapshot, mesh_fingerprint: str) -> str:
    """The setup's inputs and mesh, without settings: has it changed since (REQ-RN-033)?

    ``mesh_fingerprint`` is ``MeshInfo.fingerprint``.
    """
    return _sha256(_inputs(snapshot, mesh_fingerprint))


def run_fingerprint(snapshot: SetupSnapshot, mesh_fingerprint: str, settings: RunSettings) -> str:
    """The inputs, mesh and settings of a run: is a new start a duplicate (REQ-RN-024)?

    Every field of the settings counts, including their ``origin``.
    """
    inputs = _inputs(snapshot, mesh_fingerprint)
    return _sha256({**inputs, "settings": json.loads(settings.canonical_json())})


def _inputs(snapshot: SetupSnapshot, mesh_fingerprint: str) -> dict[str, object]:
    return {
        "snapshot": json.loads(snapshot.canonical_json()),
        "mesh_fingerprint": mesh_fingerprint,
    }


def _sha256(content: dict[str, object]) -> str:
    text = json.dumps(content, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()
