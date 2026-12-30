"""US6 configuration from environment variables (REQ-BF-062, REQ-BF-063)."""

from pathlib import Path

import pytest

from febio_platform.core.config import Settings, load_settings_or_exit
from tests.conftest import TEST_DB_PASSWORD


def test_req_bf_062_environment_overrides_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WORKER_CONCURRENCY", "4")
    monkeypatch.setenv("DUMMY_JOBS_ENABLED", "false")
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    settings = Settings()  # type: ignore[call-arg]
    assert settings.worker_concurrency == 4
    assert settings.dummy_jobs_enabled is False
    assert settings.log_level == "DEBUG"


def test_req_bf_062_defaults() -> None:
    settings = Settings()  # type: ignore[call-arg]
    assert settings.dummy_jobs_enabled is False  # REQ-BF-045: off unless enabled
    assert settings.job_max_runtime_limit_seconds == 21600
    assert settings.job_default_max_runtime_seconds == 600
    assert settings.health_check_timeout_seconds == 1.0


def test_req_bf_063_missing_variable_exits_naming_it(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("DATABASE_URL")
    with pytest.raises(SystemExit) as exc:
        load_settings_or_exit()
    assert exc.value.code != 0
    err = capsys.readouterr().err
    assert "DATABASE_URL" in err
    assert "Traceback" not in err


def test_req_bf_063_invalid_value_names_variable_without_echoing_secrets(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("LOG_LEVEL", "LOUD")
    monkeypatch.setenv("WORKER_CONCURRENCY", "-3")
    with pytest.raises(SystemExit):
        load_settings_or_exit()
    err = capsys.readouterr().err
    assert "LOG_LEVEL" in err
    assert "WORKER_CONCURRENCY" in err
    assert TEST_DB_PASSWORD not in err


@pytest.mark.parametrize(
    ("variable", "value"),
    [
        ("DATABASE_URL", ""),
        ("DATABASE_URL", "   "),
        ("DATABASE_URL", "not-a-url"),
        ("DATABASE_URL", "mysql://u:p@db/x"),
        ("BROKER_URL", ""),
        ("BROKER_URL", "amqp://broker:5672"),
        ("BROKER_URL", "redis:///0"),  # no host
    ],
)
def test_req_bf_063_empty_or_invalid_url_exits_naming_it(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], variable: str, value: str
) -> None:
    monkeypatch.setenv(variable, value)
    with pytest.raises(SystemExit) as exc:
        load_settings_or_exit()
    assert exc.value.code != 0
    err = capsys.readouterr().err
    assert variable in err
    if value.strip():
        assert value not in err  # the value itself is never echoed
    assert "Traceback" not in err


def test_req_bf_047_default_runtime_cannot_exceed_limit(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("JOB_DEFAULT_MAX_RUNTIME_SECONDS", "7200")
    monkeypatch.setenv("JOB_MAX_RUNTIME_LIMIT_SECONDS", "3600")
    with pytest.raises(SystemExit):
        load_settings_or_exit()
    assert "JOB_MAX_RUNTIME_LIMIT_SECONDS" in capsys.readouterr().err


def test_req_si_013_029_geometry_defaults() -> None:
    settings = Settings()  # type: ignore[call-arg]
    assert settings.storage_dir == Path("/data")
    assert settings.max_upload_bytes == 52_428_800
    assert settings.geometry_import_max_runtime_seconds == 300
    assert settings.geometry_import_max_wait_seconds == 600


def test_req_si_013_029_geometry_settings_come_from_the_environment(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path))
    monkeypatch.setenv("MAX_UPLOAD_BYTES", "1024")
    monkeypatch.setenv("GEOMETRY_IMPORT_MAX_RUNTIME_SECONDS", "60")
    monkeypatch.setenv("GEOMETRY_IMPORT_MAX_WAIT_SECONDS", "120")
    settings = Settings()  # type: ignore[call-arg]
    assert settings.storage_dir == tmp_path
    assert settings.max_upload_bytes == 1024
    assert settings.geometry_import_max_runtime_seconds == 60
    assert settings.geometry_import_max_wait_seconds == 120


def test_req_si_029_import_runtime_cannot_exceed_the_job_limit(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("JOB_MAX_RUNTIME_LIMIT_SECONDS", "600")
    monkeypatch.setenv("GEOMETRY_IMPORT_MAX_RUNTIME_SECONDS", "601")
    monkeypatch.setenv("GEOMETRY_IMPORT_MAX_WAIT_SECONDS", "900")
    with pytest.raises(SystemExit):
        load_settings_or_exit()
    assert "GEOMETRY_IMPORT_MAX_RUNTIME_SECONDS" in capsys.readouterr().err


@pytest.mark.parametrize("wait", ["300", "299"])
def test_req_si_029_import_wait_must_exceed_the_import_runtime(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], wait: str
) -> None:
    monkeypatch.setenv("GEOMETRY_IMPORT_MAX_WAIT_SECONDS", wait)
    with pytest.raises(SystemExit):
        load_settings_or_exit()
    assert "GEOMETRY_IMPORT_MAX_WAIT_SECONDS" in capsys.readouterr().err


def test_req_me_067_mesh_defaults() -> None:
    settings = Settings()  # type: ignore[call-arg]
    assert settings.mesh_sector_angle_deg == 3.0
    assert settings.mesh_generation_max_runtime_seconds == 1200
    assert settings.mesh_generation_max_wait_seconds == 1800
    assert settings.mesh_element_limit == 3000
    assert settings.mesh_quality_threshold == 0.3
    assert settings.mesh_view_surface_element_limit == 250_000


@pytest.mark.parametrize("angle", ["0", "10.1", "180", "-1"])
def test_req_me_067_sector_angle_must_be_in_open_zero_to_ten(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], angle: str
) -> None:
    monkeypatch.setenv("MESH_SECTOR_ANGLE_DEG", angle)
    with pytest.raises(SystemExit):
        load_settings_or_exit()
    assert "MESH_SECTOR_ANGLE_DEG" in capsys.readouterr().err


def test_req_me_067_sector_angle_ten_is_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MESH_SECTOR_ANGLE_DEG", "10")
    settings = Settings()  # type: ignore[call-arg]
    assert settings.mesh_sector_angle_deg == 10.0


def test_req_me_067_mesh_wait_must_exceed_runtime(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("MESH_GENERATION_MAX_RUNTIME_SECONDS", "100")
    monkeypatch.setenv("MESH_GENERATION_MAX_WAIT_SECONDS", "100")
    with pytest.raises(SystemExit):
        load_settings_or_exit()
    assert "MESH_GENERATION_MAX_WAIT_SECONDS" in capsys.readouterr().err


def test_req_rn_059_simulation_settings(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """REQ-RN-059: run time limits and the full 3D switch are platform settings (spec 010)."""
    settings = Settings()  # type: ignore[call-arg]
    assert settings.simulation_sector_max_runtime_seconds == 3600
    assert settings.simulation_full3d_max_runtime_seconds == 21600
    assert settings.simulation_check_max_runtime_seconds == 120
    assert settings.simulation_full3d_enabled is False

    monkeypatch.setenv("SIMULATION_SECTOR_MAX_RUNTIME_SECONDS", "1800")
    monkeypatch.setenv("SIMULATION_FULL3D_ENABLED", "true")
    settings = Settings()  # type: ignore[call-arg]
    assert settings.simulation_sector_max_runtime_seconds == 1800
    assert settings.simulation_full3d_enabled is True

    for name in (
        "SIMULATION_SECTOR_MAX_RUNTIME_SECONDS",
        "SIMULATION_FULL3D_MAX_RUNTIME_SECONDS",
        "SIMULATION_CHECK_MAX_RUNTIME_SECONDS",
    ):
        for value in ("0", "-5"):
            monkeypatch.setenv(name, value)
            with pytest.raises(SystemExit):
                load_settings_or_exit()
            assert name in capsys.readouterr().err
        monkeypatch.delenv(name)


def test_req_rn_059_run_time_limits_capped_by_the_job_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """REQ-RN-059, research R12: a run's limit is capped by the job ceiling, not refused."""
    monkeypatch.setenv("JOB_MAX_RUNTIME_LIMIT_SECONDS", "3600")
    monkeypatch.setenv("JOB_DEFAULT_MAX_RUNTIME_SECONDS", "600")
    settings = Settings()  # type: ignore[call-arg]
    assert settings.simulation_runtime_limit(full3d=True) == 3600
    assert settings.simulation_runtime_limit(full3d=False) == 3600
    monkeypatch.setenv("SIMULATION_SECTOR_MAX_RUNTIME_SECONDS", "1800")
    assert Settings().simulation_runtime_limit(full3d=False) == 1800  # type: ignore[call-arg]
    assert settings.simulation_check_runtime_limit == 120
    monkeypatch.setenv("SIMULATION_CHECK_MAX_RUNTIME_SECONDS", "5000")
    assert Settings().simulation_check_runtime_limit == 3600  # type: ignore[call-arg]
