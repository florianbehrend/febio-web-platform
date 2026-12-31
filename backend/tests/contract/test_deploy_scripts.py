"""Operator scripts on the staging VM (spec 005, research R5, R9; contracts/deployment.md)."""

import os
import re
import subprocess
from pathlib import Path

import pytest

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


def _deploy(
    tmp_path: Path,
    *,
    free_kb: int,
    deployed: str | None = "old-commit",
    arguments: tuple[str, ...] = ("sha-new-commit", "new-commit"),
) -> tuple[subprocess.CompletedProcess[str], list[str]]:
    """Run deploy.sh with stand-ins for docker, df and flock; return it and the docker calls."""
    commands = tmp_path / "bin"
    commands.mkdir()
    calls = tmp_path / "calls"
    stand_ins = {
        "docker": f'printf "%s\\n" "$*" >> "{calls}"',
        "df": 'echo "Filesystem 1024-blocks Used Available Capacity Mounted on"\n'
        f'echo "/dev/root 30000000 1 {free_kb} 1% /"',
        "flock": ":",
    }
    for name, body in stand_ins.items():
        (commands / name).write_text(f"#!/bin/sh\n{body}\n")
        (commands / name).chmod(0o755)
    if deployed is not None:
        (tmp_path / "DEPLOYED_COMMIT").write_text(f"{deployed}\n")
    result = subprocess.run(  # noqa: S603
        [str(SCRIPTS / "deploy.sh"), *arguments],
        cwd=tmp_path,
        env={"PATH": f"{commands}{os.pathsep}{os.environ['PATH']}", "GHCR_USER": "someone"},
        input="token",
        capture_output=True,
        text=True,
        check=False,
    )
    return result, calls.read_text().splitlines() if calls.exists() else []


@pytest.mark.parametrize("deployed", ["old-commit", None], ids=["later", "first deployment"])
def test_req_dp_052_deploy_removes_old_images_before_pulling(
    tmp_path: Path, deployed: str | None
) -> None:
    """Issue 189: at the end it is too late, a full disk fails the pull before it."""
    result, calls = _deploy(tmp_path, free_kb=20 * 1024 * 1024, deployed=deployed)

    assert result.returncode == 0, result.stderr
    prunes = [call for call in calls if "prune" in call]
    assert len(prunes) == 1
    assert prunes[0].startswith("image prune --all --force")
    assert "until=" not in prunes[0]
    if deployed is not None:  # its images stay, also when no container uses them
        assert f"label!=org.opencontainers.image.revision={deployed}" in prunes[0]
    assert calls.index(prunes[0]) < calls.index("compose pull --quiet")
    assert (tmp_path / "DEPLOYED_COMMIT").read_text() == "new-commit\n"


def test_req_dp_052_deploy_needs_the_commit(tmp_path: Path) -> None:
    """Without it DEPLOYED_COMMIT would hold a tag, which no image label matches (PR #190)."""
    result, calls = _deploy(tmp_path, free_kb=20 * 1024 * 1024, arguments=("v1.2.3",))

    assert result.returncode != 0
    assert "usage: deploy.sh <image-tag> <commit>" in result.stderr
    assert calls == []
    assert (tmp_path / "DEPLOYED_COMMIT").read_text() == "old-commit\n"


def test_req_dp_052_images_carry_the_commit_the_clean_up_looks_for() -> None:
    workflow = (DEPLOY_DIR.parent / ".github/workflows/deploy-staging.yml").read_text()
    label = "labels: org.opencontainers.image.revision=${{ steps.meta.outputs.commit }}"
    assert workflow.count(label) == 2  # backend and frontend


def test_req_dp_054_deploy_stops_without_enough_disk_space(tmp_path: Path) -> None:
    result, calls = _deploy(tmp_path, free_kb=5 * 1024 * 1024 - 1)

    assert result.returncode == 1
    assert "only 4.9 GiB" in result.stderr  # rounded down, never "only 5.0"
    assert "5 GiB are needed" in result.stderr
    assert not [call for call in calls if call.startswith(("login", "compose"))]
    assert (tmp_path / "DEPLOYED_COMMIT").read_text() == "old-commit\n"


def test_req_dp_054_deploy_continues_with_just_enough_disk_space(tmp_path: Path) -> None:
    result, calls = _deploy(tmp_path, free_kb=5 * 1024 * 1024)

    assert result.returncode == 0, result.stderr
    assert "compose pull --quiet" in calls
