"""GitHub Actions run on Node.js 24 (issue #35).

Every action in the workflows is pinned to a major version whose ``action.yml`` uses
``node24`` (checked 2026-12-04), the same major in all workflows. The only exception is
``actions/delete-package-versions``, which has no Node.js 24 release yet. ``astral-sh/setup-uv``
publishes no floating major tags since v8, so it is pinned to a full v10 release.
"""

import re

from tests.conftest import REPO_ROOT

WORKFLOWS = REPO_ROOT / ".github" / "workflows"

NODE24_MAJORS = {
    "actions/checkout": "v7",
    "actions/setup-node": "v7",
    "actions/upload-artifact": "v7",
    # Playwright browsers and their system packages in the frontend e2e job (issue #65).
    "actions/cache": "v6",
    "astral-sh/setup-uv": "v10",
    "dorny/paths-filter": "v4",
    "docker/setup-buildx-action": "v4",
    "docker/login-action": "v4",
    "docker/build-push-action": "v7",
    # Exposes the Actions cache runtime to `docker compose` builds in the e2e job (issue #33).
    "crazy-max/ghaction-github-runtime": "v4",
    # Composite action (no Node.js runtime of its own).
    "anthropics/claude-code-action": "v1",
}
# No Node.js 24 release exists yet; named in PR #32 as the exception.
EXCEPTIONS = {"actions/delete-package-versions": "v5"}


def _uses() -> list[tuple[str, str, str]]:
    found = []
    for path in sorted(WORKFLOWS.glob("*.yml")):
        for match in re.finditer(r"uses:\s*([\w.-]+/[\w.-]+)@([\w.-]+)", path.read_text()):
            found.append((path.name, match.group(1), match.group(2)))
    return found


def test_every_action_is_pinned_to_its_node24_major() -> None:
    expected = {**NODE24_MAJORS, **EXCEPTIONS}
    for workflow, action, version in _uses():
        assert action in expected, f"{workflow}: unknown action {action}; check its runtime"
        major = version.split(".")[0]
        assert major == expected[action], f"{workflow}: {action}@{version}, want {expected[action]}"
