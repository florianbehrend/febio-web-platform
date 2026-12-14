"""Deployment and backup workflows (spec 005, research R4-R6, R9; contracts/deployment.md)."""

from typing import Any

import pytest
import yaml

from tests.conftest import REPO_ROOT

WORKFLOWS = REPO_ROOT / ".github" / "workflows"


def _load(name: str) -> dict[str, Any]:
    workflow: dict[str, Any] = yaml.safe_load((WORKFLOWS / name).read_text())
    # PyYAML reads the bare key "on" as the boolean True.
    if True in workflow:
        workflow["on"] = workflow.pop(True)
    return workflow


@pytest.fixture(scope="module")
def deploy() -> dict[str, Any]:
    return _load("deploy-staging.yml")


@pytest.fixture(scope="module")
def backup() -> dict[str, Any]:
    return _load("backup-staging.yml")


def _steps(workflow: dict[str, Any]) -> list[dict[str, Any]]:
    return [step for job in workflow["jobs"].values() for step in job.get("steps", [])]


def _text(workflow: dict[str, Any]) -> str:
    return yaml.safe_dump(workflow)


def test_req_dp_030_triggers(deploy: dict[str, Any]) -> None:
    on = deploy["on"]
    assert on["push"]["branches"] == ["main"]
    assert "ref" in on["workflow_dispatch"]["inputs"]
    # Called by the release workflow with the version tag (spec 007, REQ-RL-020).
    assert set(on["workflow_call"]["inputs"]) == {"ref", "image_tag"}


def test_req_rl_020_given_image_tag_is_deployed_without_building(
    deploy: dict[str, Any],
) -> None:
    builds = [
        step
        for step in _steps(deploy)
        if str(step.get("uses", "")).startswith("docker/build-push-action")
    ]
    assert len(builds) == 2
    assert all(step["if"] == "inputs.image_tag == ''" for step in builds)
    meta = next(step for step in _steps(deploy) if step.get("id") == "meta")
    assert "inputs.image_tag" in yaml.safe_dump(meta)


def test_req_dp_034_deploy_workflow_concurrency(
    deploy: dict[str, Any], backup: dict[str, Any]
) -> None:
    # Separate groups: GitHub keeps one pending run per group, so a shared group could cancel
    # a queued backup. Deployment and backup exclude each other on the VM instead (flock).
    # On the job, not the workflow: a called workflow's workflow-level group would join the
    # release run instead of waiting for a merge deployment (spec 007, REQ-RL-023).
    assert "concurrency" not in deploy
    assert deploy["jobs"]["deploy"]["concurrency"] == {
        "group": "deploy-staging",
        "cancel-in-progress": False,
    }
    assert backup["concurrency"] == {"group": "backup-staging", "cancel-in-progress": False}


def test_req_rl_023_images_are_built_outside_the_deployment_group(
    deploy: dict[str, Any],
) -> None:
    # GitHub keeps one pending job per group and cancels the older one. The build runs in its
    # own job without the group, so a cancelled deployment still leaves the commit's images
    # for a later release (review of pull request 62).
    build = deploy["jobs"]["build"]
    assert "concurrency" not in build
    assert any(
        str(step.get("uses", "")).startswith("docker/build-push-action") for step in build["steps"]
    )
    grouped = deploy["jobs"]["deploy"]
    assert grouped["needs"] == "build"
    assert not any(
        str(step.get("uses", "")).startswith("docker/build-push-action")
        for step in grouped["steps"]
    )


# A run by hand ("Deploy staging", "Run workflow") deploys what it is given; a merge to main
# and a release (also a release started by hand) deploy only the head of main.
HEAD_OF_MAIN_EXEMPT = "github.event_name == 'workflow_dispatch' && inputs.image_tag == ''"


def _head_of_main_check(job: dict[str, Any]) -> dict[str, Any]:
    return next(step for step in job["steps"] if step.get("id") == "current")


def test_req_rl_025_build_says_whether_its_commit_is_still_the_head_of_main(
    deploy: dict[str, Any],
) -> None:
    # Builds run in parallel outside the group, so they can finish out of merge order (second
    # review of pull request 62). A stale build never joins the group, where it could cancel the
    # newer pending deployment.
    build = deploy["jobs"]["build"]
    check = _head_of_main_check(build)
    assert build["steps"][-1] is check, "checked after the images are built"
    assert "refs/heads/main" in check["run"]
    assert "::notice::" in check["run"]
    assert HEAD_OF_MAIN_EXEMPT in check["env"]["BY_HAND"]
    assert build["outputs"]["current"] == "${{ steps.current.outputs.current }}"
    assert "needs.build.outputs.current == 'true'" in deploy["jobs"]["deploy"]["if"]


def test_req_rl_024_025_deployment_checks_the_head_of_main_again_after_the_wait(
    deploy: dict[str, Any],
) -> None:
    # The group makes the job wait; main can move on in the meantime, also for a release.
    job = deploy["jobs"]["deploy"]
    check = _head_of_main_check(job)
    steps = job["steps"]
    position = steps.index(check)
    assert position <= 1, "the check comes before anything is changed on the VM"
    assert "refs/heads/main" in check["run"]
    assert "::notice::" in check["run"]
    assert HEAD_OF_MAIN_EXEMPT in check["env"]["BY_HAND"]
    for step in steps[position + 1 :]:
        assert step.get("if") == "steps.current.outputs.current == 'true'", step.get("name")


def test_req_dp_036_smoke_step(deploy: dict[str, Any]) -> None:
    smoke = [step for step in _steps(deploy) if "/api/v1/health" in step.get("run", "")]
    assert smoke, "no step calls the health endpoint"
    script = smoke[0]["run"]
    assert "https://" in script
    assert "--max-time" in script or "--retry" in script
    assert "300" in script


def test_req_dp_003_smoke_checks_redirect_and_closed_ports(deploy: dict[str, Any]) -> None:
    text = _text(deploy)
    assert "http://" in text
    for port in ("8000", "4200", "5432", "6379"):
        assert port in text, port


def test_req_dp_060_secrets_only_from_environment(
    deploy: dict[str, Any], backup: dict[str, Any]
) -> None:
    for workflow in (deploy, backup):
        for job in workflow["jobs"].values():
            if "secrets.STAGING" not in yaml.safe_dump(job):
                continue
            assert job["environment"] == "staging" or job["environment"]["name"] == "staging"
        text = _text(workflow)
        assert "secrets.STAGING_SSH_KEY" in text
        assert "secrets.STAGING_SSH_KNOWN_HOSTS" in text


def test_req_dp_020_rl_030_images_kept_and_pruned(deploy: dict[str, Any]) -> None:
    # Releases and the two newest other versions stay (spec 007, REQ-RL-030), by script:
    # actions/delete-package-versions cannot keep versions by tag and runs on Node.js 20.
    text = _text(deploy)
    assert "delete-package-versions" not in text
    prune = [step for step in _steps(deploy) if "prune_images.py" in step.get("run", "")]
    assert len(prune) == 1
    script = prune[0]["run"]
    assert "febio-backend" in script
    assert "febio-frontend" in script
    assert "-X DELETE" in script
    # The version staging now runs is never removed (REQ-RL-030, second review of PR 62).
    assert "--keep" in script
    assert prune[0]["env"]["TAG"] == "${{ needs.build.outputs.tag }}"
    # A failed clean-up must be visible, or the package quota fills up unnoticed (REQ-RL-031).
    assert not prune[0].get("continue-on-error")
    assert "set -euo pipefail" in script or "pipefail" in script


def test_req_dp_041_backup_schedule(backup: dict[str, Any]) -> None:
    assert backup["on"]["schedule"] == [{"cron": "30 2 * * *"}]
    assert "workflow_dispatch" in backup["on"]


def test_req_dp_043_backup_failure_opens_issue(backup: dict[str, Any]) -> None:
    on_failure = [step for step in _steps(backup) if step.get("if") == "failure() || cancelled()"]
    assert on_failure
    script = on_failure[0]["run"]
    assert "gh issue" in script
    assert "Staging backup failed" in script
    assert "ops" in script
