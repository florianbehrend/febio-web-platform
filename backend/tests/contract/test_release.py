"""Releases with changelog (spec 007, research R1-R4; issue #24)."""

import importlib.util
import json
import sys
from types import ModuleType
from typing import Any

import pytest
import yaml

from tests.conftest import REPO_ROOT

CI_DIR = REPO_ROOT / ".github" / "ci"
WORKFLOWS = REPO_ROOT / ".github" / "workflows"
CHANGELOG = REPO_ROOT / "CHANGELOG.md"


def _module(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, CI_DIR / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def release_py() -> ModuleType:
    return _module("release")


@pytest.fixture(scope="module")
def prune() -> ModuleType:
    return _module("prune_images")


@pytest.fixture(scope="module")
def workflow() -> dict[str, Any]:
    loaded: dict[str, Any] = yaml.safe_load((WORKFLOWS / "release.yml").read_text())
    # PyYAML reads the bare key "on" as the boolean True.
    loaded["on"] = loaded.pop(True)
    return loaded


def _release_steps(workflow: dict[str, Any]) -> list[str]:
    """The release job's steps as text, in order."""
    return [yaml.safe_dump(step, width=10**6) for step in workflow["jobs"]["release"]["steps"]]


def _first(steps: list[str], marker: str) -> int:
    for index, step in enumerate(steps):
        if marker in step:
            return index
    raise AssertionError(f"no step contains {marker!r}")


# --- Tag rule ---------------------------------------------------------------------------


@pytest.mark.parametrize(("tag", "version"), [("v0.1.0", "0.1.0"), ("v10.0.12", "10.0.12")])
def test_req_rl_001_version_tags_are_accepted(
    release_py: ModuleType, tag: str, version: str
) -> None:
    assert release_py.version_from_tag(tag) == version


@pytest.mark.parametrize("tag", ["v0.1", "0.1.0", "v0.1.0-rc", "v01.0.0", "v0.1.0.1", "va.b.c"])
def test_req_rl_001_other_tags_are_refused(release_py: ModuleType, tag: str) -> None:
    with pytest.raises(ValueError, match="vMAJOR.MINOR.PATCH"):
        release_py.version_from_tag(tag)


def test_req_rl_001_only_version_tags_start_a_release(workflow: dict[str, Any]) -> None:
    assert workflow["on"]["push"] == {"tags": ["v[0-9]+.[0-9]+.[0-9]+"]}
    assert "tag" in workflow["on"]["workflow_dispatch"]["inputs"]


# --- Changelog --------------------------------------------------------------------------

SAMPLE = """# Changelog

Intro.

## [Unreleased]

## [0.2.0] - 2027-02-01

### Added

- Running a simulation (spec 008, REQ-SR-001 to REQ-SR-040).

## [0.1.0] - 2026-12-10

### Added

- Backend foundation (spec 001, REQ-BF-001 to REQ-BF-080).
  - A detail line that is not an entry.

### Fixed

- A fixed bug.

## [0.0.1] - 2026-11-01

[Unreleased]: https://example.org/compare/v0.2.0...HEAD
"""


def test_req_rl_003_section_of_a_version(release_py: ModuleType) -> None:
    section = release_py.section(SAMPLE, "0.1.0")
    assert section.startswith("### Added")
    assert "REQ-BF-001 to REQ-BF-080" in section
    assert "### Fixed" in section
    assert "0.0.1" not in section
    assert "0.2.0" not in section


@pytest.mark.parametrize("version", ["0.3.0", "0.0.1"])
def test_req_rl_003_missing_or_empty_section_is_refused(
    release_py: ModuleType, version: str
) -> None:
    with pytest.raises(ValueError, match=f"CHANGELOG.md has no entries for {version}"):
        release_py.section(SAMPLE, version)


def test_req_rl_040_well_formed_changelog_passes(release_py: ModuleType) -> None:
    assert release_py.check(SAMPLE) == []


@pytest.mark.parametrize(
    ("broken", "error"),
    [
        (SAMPLE.replace("## [Unreleased]\n", ""), "Unreleased"),
        (SAMPLE.replace("[0.1.0] - 2026-12-10", "[0.1.0]"), "0.1.0"),
        (SAMPLE.replace("[0.2.0] - 2027-02-01", "[0.0.5] - 2027-02-01"), "descending"),
        (SAMPLE.replace("### Fixed", "### Improvements"), "Improvements"),
        (SAMPLE.replace("(spec 001, REQ-BF-001 to REQ-BF-080)", ""), "spec"),
    ],
)
def test_req_rl_040_041_broken_changelog_is_reported(
    release_py: ModuleType, broken: str, error: str
) -> None:
    errors = release_py.check(broken)
    assert any(error in message for message in errors), errors


def test_req_rl_044_repository_changelog_is_well_formed(release_py: ModuleType) -> None:
    assert release_py.check(CHANGELOG.read_text()) == []


def test_req_rl_042_changelog_lists_the_merged_specs() -> None:
    text = CHANGELOG.read_text()
    for spec in ("spec 001", "spec 002", "spec 003", "spec 004", "spec 005"):
        assert spec in text, spec


def test_req_rl_044_changelog_change_runs_the_contract_tests() -> None:
    backend_ci = (WORKFLOWS / "backend-ci.yml").read_text()
    assert "- 'CHANGELOG.md'" in backend_ci
    assert "- '.github/workflows/release.yml'" in backend_ci


# --- Release workflow -------------------------------------------------------------------


def test_req_rl_006_one_release_at_a_time(workflow: dict[str, Any]) -> None:
    assert workflow["concurrency"] == {"group": "release", "cancel-in-progress": False}


def test_req_rl_002_to_005_checks_come_before_publishing(workflow: dict[str, Any]) -> None:
    steps = _release_steps(workflow)
    publish = _first(steps, "imagetools create")
    for check in (
        "release.py tag",  # REQ-RL-001
        "merge-base --is-ancestor",  # REQ-RL-002
        "release.py notes",  # REQ-RL-003
        "imagetools inspect",  # REQ-RL-004
    ):
        assert _first(steps, check) < publish, check
    assert publish < _first(steps, "gh release create")


def test_req_rl_002_commit_must_be_on_main(workflow: dict[str, Any]) -> None:
    steps = _release_steps(workflow)
    step = steps[_first(steps, "merge-base --is-ancestor")]
    assert "origin/main" in step
    assert "Releases are cut from main" in step


def test_req_rl_004_missing_images_name_the_fix(workflow: dict[str, Any]) -> None:
    steps = _release_steps(workflow)
    step = steps[_first(steps, "imagetools inspect")]
    assert "sha-" in step
    assert "deploy that commit to staging first" in step


def test_req_rl_010_images_are_retagged_not_rebuilt(workflow: dict[str, Any]) -> None:
    text = yaml.safe_dump(workflow)
    assert "build-push-action" not in text
    steps = _release_steps(workflow)
    step = steps[_first(steps, "imagetools create")]
    assert "--prefer-index=false" in step
    assert "febio-backend" in step
    assert "febio-frontend" in step
    # SC-004: the released image is the commit's image.
    assert "Manifest.Digest" in step


def test_req_rl_011_release_text_is_the_changelog_section(workflow: dict[str, Any]) -> None:
    steps = _release_steps(workflow)
    step = steps[_first(steps, "gh release create")]
    assert "--notes-file" in step
    assert "--verify-tag" in step
    assert "--title" in step


def test_req_rl_012_existing_release_is_left_alone(workflow: dict[str, Any]) -> None:
    steps = _release_steps(workflow)
    seen = _first(steps, "gh release view")
    assert seen < _first(steps, "imagetools create")
    assert "already released" in steps[seen]


def test_req_rl_013_permissions(workflow: dict[str, Any]) -> None:
    assert workflow["permissions"] == {"contents": "write", "packages": "write"}


def test_req_rl_020_release_deploys_through_the_staging_deployment(
    workflow: dict[str, Any],
) -> None:
    deploy = workflow["jobs"]["deploy"]
    assert deploy["uses"] == "./.github/workflows/deploy-staging.yml"
    assert deploy["needs"] == "release"
    assert deploy["secrets"] == "inherit"
    assert set(deploy["with"]) == {"ref", "image_tag"}


def test_req_rl_022_missing_staging_is_reported(workflow: dict[str, Any]) -> None:
    steps = _release_steps(workflow)
    step = steps[_first(steps, "STAGING_HOST")]
    assert "::notice::" in step


def test_req_rl_022_024_summary_reports_a_skipped_deployment(workflow: dict[str, Any]) -> None:
    # The summary said "deployed" even when the deployment was skipped (review of PR 62).
    summary = next(
        step
        for step in workflow["jobs"]["release"]["steps"]
        if step.get("name", "").startswith("Summary")
    )
    text = yaml.safe_dump(summary)
    assert "STAGING_HOST" in text
    assert "skipped" in text


def test_req_rl_024_release_is_not_deployed_when_main_moved_on(workflow: dict[str, Any]) -> None:
    # A re-run after main moved on would put an older version back on staging (review of PR 62).
    release = workflow["jobs"]["release"]
    assert "current" in release["outputs"]
    current = next(step for step in release["steps"] if step.get("id") == "current")
    assert "origin/main" in current["run"]
    assert "::notice::" in current["run"]
    assert "needs.release.outputs.current == 'true'" in workflow["jobs"]["deploy"]["if"]


# --- Clean-up ---------------------------------------------------------------------------


def _version(id_: int, created: str, *tags: str) -> dict[str, Any]:
    return {"id": id_, "created_at": created, "metadata": {"container": {"tags": list(tags)}}}


def test_req_rl_030_releases_and_two_newest_others_are_kept(prune: ModuleType) -> None:
    versions = [
        _version(7, "2026-12-20T10:00:00Z", "sha-g", "staging"),
        _version(6, "2026-12-19T10:00:00Z", "sha-f"),
        _version(5, "2026-12-18T10:00:00Z", "sha-e"),
        _version(4, "2026-12-15T10:00:00Z", "sha-d", "v0.1.0"),
        _version(3, "2026-12-14T10:00:00Z", "sha-c"),
        _version(2, "2026-12-01T10:00:00Z"),
        _version(1, "2026-11-30T10:00:00Z", "sha-a", "v0.0.1"),
    ]
    assert sorted(prune.to_delete(versions)) == [2, 3, 5]


def test_req_rl_030_order_of_the_input_does_not_matter(prune: ModuleType) -> None:
    versions = [
        _version(1, "2026-12-01T10:00:00Z", "sha-a"),
        _version(3, "2026-12-03T10:00:00Z", "sha-c"),
        _version(2, "2026-12-02T10:00:00Z", "sha-b"),
    ]
    assert prune.to_delete(versions) == [1]


def test_req_rl_030_tags_that_only_look_like_versions_are_not_kept(prune: ModuleType) -> None:
    versions = [
        _version(3, "2026-12-03T10:00:00Z", "sha-c"),
        _version(2, "2026-12-02T10:00:00Z", "sha-b"),
        _version(1, "2026-12-01T10:00:00Z", "v0.1.0-rc"),
    ]
    assert prune.to_delete(versions) == [1]


def test_req_rl_030_reads_json_lines(prune: ModuleType) -> None:
    # The output of `gh api --paginate ... --jq '.[]'`: one version per line.
    versions = [_version(n, f"2026-12-0{n}T10:00:00Z") for n in (2, 1, 3)]
    lines = "\n".join(json.dumps(v) for v in versions) + "\n\n"
    assert prune.to_delete(prune.read_versions(lines)) == [1]


def test_req_rl_030_the_deployed_version_is_always_kept(prune: ModuleType) -> None:
    # Builds of later merges can be newer than the deployment that runs the clean-up (second
    # review of pull request 62).
    versions = [
        _version(4, "2026-12-04T10:00:00Z", "sha-d", "staging"),
        _version(3, "2026-12-03T10:00:00Z", "sha-c"),
        _version(2, "2026-12-02T10:00:00Z", "sha-b"),
        _version(1, "2026-12-01T10:00:00Z", "sha-a"),
    ]
    assert sorted(prune.to_delete(versions, keep_tags={"sha-a"})) == [2]


def test_req_rl_030_keep_is_read_from_the_command_line(prune: ModuleType) -> None:
    assert prune.parse_keep(["--keep", "sha-a"]) == {"sha-a"}
    assert prune.parse_keep([]) == set()
    with pytest.raises(SystemExit):
        prune.parse_keep(["--keep"])
