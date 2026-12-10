"""Fail if a tracked file names the industry partner (AGENTS.md, Workflow rule 8).

The repository is public, so neither the name nor anything derived from it is stored here.
CI passes it in the environment variable PARTNER_NAME from the repository secret of the same
name; GitHub masks secrets in the log. Matches are reported as file and line only.

    PARTNER_NAME=... python3 .github/ci/check_partner_name.py
"""

import os
import subprocess
import sys


def main() -> int:
    name = os.environ.get("PARTNER_NAME", "").strip().lower()
    if not name:
        print("::error::PARTNER_NAME is not set (repository secret PARTNER_NAME)")
        return 2
    files = subprocess.run(["git", "ls-files", "-z"], capture_output=True, check=True)
    hits = []
    for path in filter(None, files.stdout.decode().split("\0")):
        try:
            with open(path, encoding="utf-8") as f:
                hits += [f"{path}:{n}" for n, line in enumerate(f, 1) if name in line.lower()]
        except (UnicodeDecodeError, IsADirectoryError, FileNotFoundError):
            continue  # binary files, submodules, deleted but still listed
    for hit in hits:
        print(f"::error::{hit} names the project partner; write 'project partner' instead")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
