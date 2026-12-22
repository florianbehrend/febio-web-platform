"""Which container image versions to delete (spec 007, REQ-RL-030, research R3).

    gh api --paginate /users/OWNER/packages/container/NAME/versions --jq '.[]' \\
      | python3 .github/ci/prune_images.py --keep sha-<commit>

Reads the package versions as JSON lines and prints the IDs to delete, one per line: every
version with a release tag (vMAJOR.MINOR.PATCH) is kept, so is the version carrying the tag
given with ``--keep`` (the one the run has just deployed), and so are the two newest other
versions; the rest goes. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Collection
from typing import Any

RELEASE_TAG = re.compile(r"v(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)")
KEEP_OTHERS = 2


def read_versions(text: str) -> list[dict[str, Any]]:
    """Parse the JSON lines of ``gh api --paginate ... --jq '.[]'``."""
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def _is_release(version: dict[str, Any]) -> bool:
    return any(RELEASE_TAG.fullmatch(tag) for tag in _tags(version))


def _tags(version: dict[str, Any]) -> list[str]:
    tags: list[str] = version.get("metadata", {}).get("container", {}).get("tags", [])
    return tags


def to_delete(
    versions: list[dict[str, Any]],
    keep: int = KEEP_OTHERS,
    keep_tags: Collection[str] = (),
) -> list[int]:
    """IDs of the versions that are not released, carry none of ``keep_tags`` and are not
    among the ``keep`` newest others."""
    others = sorted(
        (
            v
            for v in versions
            if not _is_release(v) and not any(tag in keep_tags for tag in _tags(v))
        ),
        key=lambda v: str(v["created_at"]),
        reverse=True,
    )
    return [int(v["id"]) for v in others[keep:]]


def parse_keep(args: list[str]) -> set[str]:
    """The tags given as ``--keep TAG`` (any number of times)."""
    parser = argparse.ArgumentParser(description="Print the IDs of image versions to delete.")
    parser.add_argument("--keep", action="append", default=[], metavar="TAG")
    return set(parser.parse_args(args).keep)


if __name__ == "__main__":
    keep_tags = parse_keep(sys.argv[1:])
    for version_id in to_delete(read_versions(sys.stdin.read()), keep_tags=keep_tags):
        print(version_id)
