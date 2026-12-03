"""Operator scripts on the staging VM (spec 005, research R5, R9; contracts/deployment.md)."""

import re

from tests.conftest import DEPLOY_DIR

SCRIPTS = DEPLOY_DIR / "scripts"


def _text(name: str) -> str:
    return (SCRIPTS / name).read_text()


def test_req_dp_035_deploy_records_commit_and_image_tag() -> None:
    script = _text("deploy.sh")
    assert "DEPLOYED_COMMIT" in script
    assert re.search(r"IMAGE_TAG=%s.*DEPLOYED_TAG", script)


def test_req_dp_041_backup_and_restore_use_the_deployed_image_tag() -> None:
    # Without the deployed tag, compose.prod.yaml falls back to ":staging", which is not on the
    # VM; recreating api, worker and scheduler would then fail (review of PR #32).
    for name in ("backup.sh", "restore.sh"):
        script = _text(name)
        assert "DEPLOYED_TAG" in script, name
        assert "IMAGE_TAG" in script, name


def test_req_dp_034_deploy_backup_and_restore_exclude_each_other() -> None:
    for name in ("deploy.sh", "backup.sh", "restore.sh"):
        assert re.search(r"^flock 9$", _text(name), re.M), name
        assert "9>" in _text(name), name
