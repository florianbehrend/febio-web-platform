"""Which container image versions to delete (spec 007, REQ-RL-030, research R3).

    gh api --paginate /users/OWNER/packages/container/NAME/versions --jq '.[]' \\
      | python3 .github/ci/prune_images.py

Reads the package versions as JSON lines and prints the IDs to delete, one per line: every
version with a release tag (vMAJOR.MINOR.PATCH) is kept, and so are the two newest other
versions; the rest goes. Standard library only.
"""

from __future__ import annotations

import json
import re
import sys
from typing import Any

RELEASE_TAG = re.compile(r"v(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)")
KEEP_OTHERS = 2


def read_versions(text: str) -> list[dict[str, Any]]:
    """Parse the JSON lines of ``gh api --paginate ... --jq '.[]'``."""
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def _is_release(version: dict[str, Any]) -> bool:
    tags = version.get("metadata", {}).get("container", {}).get("tags", [])
    return any(RELEASE_TAG.fullmatch(tag) for tag in tags)


def to_delete(versions: list[dict[str, Any]], keep: int = KEEP_OTHERS) -> list[int]:
    """IDs of the versions that are neither released nor among the ``keep`` newest others."""
    others = sorted(
        (v for v in versions if not _is_release(v)),
        key=lambda v: str(v["created_at"]),
        reverse=True,
    )
    return [int(v["id"]) for v in others[keep:]]


if __name__ == "__main__":
    for version_id in to_delete(read_versions(sys.stdin.read())):
        print(version_id)
