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


def test_req_dp_044_restore_migrates_before_starting_the_application() -> None:
    script = _text("restore.sh")
    migrate = script.index("run --rm --no-deps migrate")
    start = script.index("up --detach --wait --no-deps api worker solver-worker scheduler")
    assert migrate < start


def test_req_dp_044_failed_restore_leaves_the_application_stopped() -> None:
    finish = _text("restore.sh").split("finish() {", 1)[1].split("\n}", 1)[0]
    commands = [line.strip() for line in finish.splitlines()]
    assert not any(line.startswith("docker compose") for line in commands)


def test_req_dp_033_deploy_migrates_before_replacing_the_running_version() -> None:
    # `up` alone removes the running api before a failing migrate finishes (seen in CI), so
    # deploy.sh migrates on its own first (REQ-DP-032, REQ-DP-033).
    script = _text("deploy.sh")
    migrate = script.index("docker compose run --rm --no-deps migrate")
    start = script.index("docker compose up --detach --wait --remove-orphans")
    assert migrate < start


def test_req_dp_032_deploy_starts_the_database_before_migrating() -> None:
    # `run --no-deps migrate` does not start db; on the first deployment of a VM no database is
    # running yet and the migration fails with "failed to resolve host 'db'" (first staging run).
    script = _text("deploy.sh")
    database = script.index("docker compose up --detach --wait db")
    migrate = script.index("docker compose run --rm --no-deps migrate")
    assert database < migrate


def test_req_dp_044_restore_empties_the_schema_before_restoring() -> None:
    # `pg_restore --clean` leaves tables of later migrations, whose foreign keys block the
    # restore (review of PR #32).
    commands = "\n".join(
        line for line in _text("restore.sh").splitlines() if not line.lstrip().startswith("#")
    )
    empty = commands.index("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
    restore = commands.index("pg_restore")
    assert empty < restore
    assert "--clean" not in commands


def test_req_dp_041_044_backup_and_restore_stop_the_solver_worker() -> None:
    """Spec 008 review of #145: restore empties /data, so no worker may write there."""
    for name in ("backup.sh", "restore.sh"):
        script = _text(name)
        assert "stop api worker solver-worker scheduler" in script, name
        assert "--no-deps api worker solver-worker scheduler" in script, name
