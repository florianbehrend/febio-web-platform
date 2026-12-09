"""Fail if a tracked file names the industry partner (AGENTS.md, Workflow rule 8).

The repository is public, so this script does not contain the name either: it compares the
SHA-256 of every 11-letter window of every run of letters (lower case) in the tracked text
files with the hash of the name. A match is reported as file and line, without the text.

    python3 .github/ci/check_partner_name.py
"""

import hashlib
import re
import subprocess
import sys

NAME_LENGTH = 11
NAME_SHA256 = "f230324beaaa6004fcc257e4ae70c022cce0ef803407d3cf9c23caa2e31dce40"
LETTERS = re.compile(rf"[a-z]{{{NAME_LENGTH},}}")


def names_partner(line: str) -> bool:
    for run in LETTERS.findall(line.lower()):
        for i in range(len(run) - NAME_LENGTH + 1):
            window = run[i : i + NAME_LENGTH].encode()
            if hashlib.sha256(window).hexdigest() == NAME_SHA256:
                return True
    return False


def main() -> int:
    files = subprocess.run(
        ["git", "ls-files", "-z"], capture_output=True, check=True
    ).stdout.decode().split("\0")
    hits = []
    for path in filter(None, files):
        try:
            with open(path, encoding="utf-8") as f:
                for number, line in enumerate(f, 1):
                    if names_partner(line):
                        hits.append(f"{path}:{number}")
        except (UnicodeDecodeError, IsADirectoryError, FileNotFoundError):
            continue  # binary files, submodules, deleted but still listed
    for hit in hits:
        print(f"::error::{hit} names the project partner; write 'project partner' instead")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
