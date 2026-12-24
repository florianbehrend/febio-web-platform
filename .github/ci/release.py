"""Release helpers for .github/workflows/release.yml (spec 007, research R4).

    python3 .github/ci/release.py tag v0.1.0                 # prints 0.1.0 (REQ-RL-001)
    python3 .github/ci/release.py notes 0.1.0 CHANGELOG.md notes.md  # writes the section
                                                             # (REQ-RL-003)
    python3 .github/ci/release.py check CHANGELOG.md         # format check (REQ-RL-040, -041)

Standard library only; it runs on the plain GitHub runner and in the backend's contract tests.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

TAG = re.compile(r"v(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)")
VERSION_HEADING = re.compile(r"## \[(\d+\.\d+\.\d+)\](?: - (\d{4}-\d{2}-\d{2}))?$")
GROUPS = {"Added", "Changed", "Deprecated", "Removed", "Fixed", "Security"}
# A feature entry names its spec and a REQ-ID range (REQ-RL-041).
FEATURE_ENTRY = re.compile(r"spec \d{3}\b.*REQ-[A-Z]+-\d{3}")


def version_from_tag(tag: str) -> str:
    """The version of a release tag; ``ValueError`` for any other tag (REQ-RL-001)."""
    if not TAG.fullmatch(tag):
        raise ValueError(f"{tag!r} is not a release tag; use vMAJOR.MINOR.PATCH, e.g. v0.1.0")
    return tag[1:]


def _sections(changelog: str) -> list[tuple[str, list[str]]]:
    """The level-2 sections in order: (heading, lines), without link references."""
    sections: list[tuple[str, list[str]]] = []
    for line in changelog.splitlines():
        if line.startswith("## "):
            sections.append((line.rstrip(), []))
        elif sections and not re.match(r"\[[^\]]+\]: ", line):
            sections[-1][1].append(line)
    return sections


def section(changelog: str, version: str) -> str:
    """The text of one version's section; ``ValueError`` if missing or empty (REQ-RL-003)."""
    for heading, lines in _sections(changelog):
        match = VERSION_HEADING.match(heading)
        if match and match.group(1) == version:
            text = "\n".join(lines).strip()
            if text:
                return text + "\n"
    raise ValueError(f"CHANGELOG.md has no entries for {version}; add a section '## [{version}]'")


def _key(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def check(changelog: str) -> list[str]:
    """Format errors of the changelog (Keep a Changelog 1.1.0, REQ-RL-040, REQ-RL-041)."""
    errors: list[str] = []
    sections = _sections(changelog)
    if not sections or sections[0][0] != "## [Unreleased]":
        errors.append("the first section must be '## [Unreleased]'")
    versions: list[str] = []
    for heading, lines in sections:
        if heading == "## [Unreleased]":
            pass
        else:
            match = VERSION_HEADING.match(heading)
            if not match or not match.group(2):
                errors.append(f"'{heading}' must read '## [X.Y.Z] - YYYY-MM-DD'")
            if match:
                versions.append(match.group(1))
        group = ""
        entries: list[str] = []
        for line in lines:
            if line.startswith("### "):
                group = line[4:].strip()
                if group not in GROUPS:
                    errors.append(f"'{heading}': unknown group '{group}'")
            elif line.startswith("- ") and group == "Added":
                entries.append(line[2:])
            elif line.startswith("  ") and entries and group == "Added":
                # Continuation of the entry (wrapped text or a nested detail line).
                entries[-1] += " " + line.strip()
        for entry in entries:
            if not FEATURE_ENTRY.search(entry):
                errors.append(f"'{heading}': entry without spec and REQ-ID range: {entry[:60]}")
    if versions != sorted(versions, key=_key, reverse=True):
        errors.append("versions must be in descending order, newest first")
    return errors


def main(argv: list[str]) -> int:
    try:
        match argv:
            case ["tag", tag]:
                print(version_from_tag(tag))
            case ["notes", version, path, out]:
                # Written to a file, so that errors on stdout reach the run's log.
                text = section(Path(path).read_text(encoding="utf-8"), version)
                Path(out).write_text(text, encoding="utf-8")
            case ["check", path]:
                errors = check(Path(path).read_text(encoding="utf-8"))
                for error in errors:
                    print(f"::error file={path}::{error}")
                return 1 if errors else 0
            case _:
                print(__doc__, file=sys.stderr)
                return 2
    except ValueError as exc:
        print(f"::error::{exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
