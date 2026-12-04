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
    return [step for job in workflow["jobs"].values() for step in job["steps"]]


def _text(workflow: dict[str, Any]) -> str:
    return yaml.safe_dump(workflow)


def test_req_dp_030_triggers(deploy: dict[str, Any]) -> None:
    on = deploy["on"]
    assert on["push"]["branches"] == ["main"]
    assert "ref" in on["workflow_dispatch"]["inputs"]


def test_req_dp_034_deploy_workflow_concurrency(
    deploy: dict[str, Any], backup: dict[str, Any]
) -> None:
    # Separate groups: GitHub keeps one pending run per group, so a shared group could cancel
    # a queued backup. Deployment and backup exclude each other on the VM instead (flock).
    assert deploy["concurrency"] == {"group": "deploy-staging", "cancel-in-progress": False}
    assert backup["concurrency"] == {"group": "backup-staging", "cancel-in-progress": False}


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
            assert job["environment"] == "staging" or job["environment"]["name"] == "staging"
        text = _text(workflow)
        assert "secrets.STAGING_SSH_KEY" in text
        assert "secrets.STAGING_SSH_KNOWN_HOSTS" in text


def test_req_dp_020_images_kept_and_pruned(deploy: dict[str, Any]) -> None:
    prune = [
        step
        for step in _steps(deploy)
        if str(step.get("uses", "")).startswith("actions/delete-package-versions")
    ]
    assert {step["with"]["package-name"] for step in prune} == {
        "febio-backend",
        "febio-frontend",
    }
    assert all(int(step["with"]["min-versions-to-keep"]) == 2 for step in prune)
    # A failed clean-up must be visible, or the package quota fills up unnoticed.
    assert not any(step.get("continue-on-error") for step in prune)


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
