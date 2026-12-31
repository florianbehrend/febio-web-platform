"""Migrations apply, roll back, and block startup on failure (REQ-BF-021 to REQ-BF-023)."""

import shutil
import uuid
from pathlib import Path

import pytest
from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from febio_platform import identity
from febio_platform.core.db import get_engine
from febio_platform.materials import STEEL_ID
from tests.conftest import BACKEND_DIR
from tests.integration.conftest import TEST_SIGN_IN_NAME, MakeAccount, alembic_config

pytestmark = pytest.mark.integration

BROKEN_REVISION = '''"""broken on purpose"""
from alembic import op

revision = "9999"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("THIS IS NOT SQL")


def downgrade() -> None:
    pass
'''


def test_req_bf_021_022_upgrade_creates_job_table_and_round_trips(
    migrated_database: None,
) -> None:
    cfg = alembic_config()
    tables = {"job", "geometry", "geometry_body", "setup", "setup_part"}
    assert tables <= set(inspect(get_engine()).get_table_names())
    command.downgrade(cfg, "base")
    get_engine().dispose()
    assert not tables & set(inspect(get_engine()).get_table_names())
    command.upgrade(cfg, "head")
    get_engine().dispose()
    assert tables <= set(inspect(get_engine()).get_table_names())


def test_req_bf_023_failed_migration_logs_and_exits(
    migrated_database: None, tmp_path: Path, log_capture: list[dict[str, object]]
) -> None:
    scripts = tmp_path / "migrations"
    shutil.copytree(BACKEND_DIR / "migrations", scripts)
    (scripts / "versions" / "9999_broken.py").write_text(BROKEN_REVISION)
    cfg = alembic_config()
    cfg.set_main_option("script_location", str(scripts))

    with pytest.raises(SystemExit) as exc:
        command.upgrade(cfg, "head")
    assert exc.value.code != 0
    assert any(e.get("event") == "migration_failed" for e in log_capture)

    # The broken revision rolled back; the database is still usable at the last good revision.
    assert "job" in inspect(get_engine()).get_table_names()


def test_req_ow_006_setups_from_before_0009_have_no_owner(migrated_database: None) -> None:
    """REQ-OW-006: the migration gives existing setups no owner; it round-trips."""
    cfg = alembic_config()
    command.downgrade(cfg, "0008")
    get_engine().dispose()
    try:
        assert "owner_id" not in {c["name"] for c in inspect(get_engine()).get_columns("setup")}
        with get_engine().begin() as conn:
            conn.execute(text("INSERT INTO setup (id, name) VALUES (gen_random_uuid(), 'old')"))
        command.upgrade(cfg, "head")
        get_engine().dispose()
        with get_engine().begin() as conn:
            owners = conn.execute(text("SELECT owner_id FROM setup WHERE name = 'old'")).all()
        assert owners == [(None,)]
        inspector = inspect(get_engine())
        assert "ix_setup_owner_id" in {i["name"] for i in inspector.get_indexes("setup")}
        foreign_keys = {fk["name"]: fk for fk in inspector.get_foreign_keys("setup")}
        assert foreign_keys["fk_setup_owner"]["referred_table"] == "account"
        assert foreign_keys["fk_setup_owner"]["options"].get("ondelete") == "RESTRICT"
    finally:
        command.upgrade(cfg, "head")
        get_engine().dispose()
        with get_engine().begin() as conn:
            conn.execute(text("DELETE FROM setup WHERE name = 'old'"))


def test_req_ow_006_materials_from_before_0010_have_no_owner(migrated_database: None) -> None:
    """REQ-OW-006: the migration gives existing materials no owner; it round-trips."""
    cfg = alembic_config()
    command.downgrade(cfg, "0009")
    get_engine().dispose()
    try:
        columns = {c["name"] for c in inspect(get_engine()).get_columns("material")}
        assert "owner_id" not in columns
        with get_engine().begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO material (id, name, model, density_kg_m3, parameters) VALUES "
                    "(gen_random_uuid(), 'old material', 'linear_elastic', 1000, "
                    """'{"youngs_modulus_mpa": 1, "poissons_ratio": 0.3}')"""
                )
            )
        command.upgrade(cfg, "head")
        get_engine().dispose()
        with get_engine().begin() as conn:
            owners = conn.execute(
                text("SELECT owner_id FROM material WHERE name = 'old material'")
            ).all()
            predefined = conn.execute(
                text("SELECT count(*) FROM material WHERE predefined AND owner_id IS NOT NULL")
            ).scalar_one()
        assert owners == [(None,)]
        assert predefined == 0
        inspector = inspect(get_engine())
        assert "ix_material_owner_id" in {i["name"] for i in inspector.get_indexes("material")}
        foreign_keys = {fk["name"]: fk for fk in inspector.get_foreign_keys("material")}
        assert foreign_keys["fk_material_owner"]["referred_table"] == "account"
        assert foreign_keys["fk_material_owner"]["options"].get("ondelete") == "RESTRICT"
    finally:
        command.upgrade(cfg, "head")
        get_engine().dispose()
        with get_engine().begin() as conn:
            conn.execute(text("DELETE FROM material WHERE name = 'old material'"))


def test_req_si_072_mesh_sizes_from_before_0012_are_raised_to_the_minimum(
    migrated_database: None, log_capture: list[dict[str, object]]
) -> None:
    """REQ-SI-072: smaller stored sizes become 0.01 mm, the others stay; it round-trips."""
    cfg = alembic_config()
    command.downgrade(cfg, "0011")
    get_engine().dispose()
    try:
        with get_engine().begin() as conn:
            conn.execute(text("INSERT INTO setup (id, name) VALUES (gen_random_uuid(), 'fine')"))
            for name, size in (("tiny", 1e-9), ("limit", 0.01), ("usual", 0.15)):
                conn.execute(
                    text(
                        "INSERT INTO setup_part (id, setup_id, body_id, name, max_mesh_size_mm) "
                        "SELECT gen_random_uuid(), id, gen_random_uuid(), :name, :size "
                        "FROM setup WHERE name = 'fine'"
                    ),
                    {"name": name, "size": size},
                )
        command.upgrade(cfg, "head")
        get_engine().dispose()
        with get_engine().begin() as conn:
            sizes = conn.execute(
                text(
                    "SELECT p.name, p.max_mesh_size_mm FROM setup_part p "
                    "JOIN setup s ON s.id = p.setup_id WHERE s.name = 'fine'"
                )
            ).all()
        assert {name: size for name, size in sizes} == {"tiny": 0.01, "limit": 0.01, "usual": 0.15}
        raised = [e for e in log_capture if e.get("event") == "mesh_sizes_raised_to_minimum"]
        assert [e["count"] for e in raised] == [1]
    finally:
        command.upgrade(cfg, "head")
        get_engine().dispose()
        with get_engine().begin() as conn:
            conn.execute(text("DELETE FROM setup WHERE name = 'fine'"))


def test_req_ow_005_check_refuses_owner_on_predefined_material(
    make_account: MakeAccount,
) -> None:
    """REQ-OW-005: the database itself never lets a predefined material have an owner."""
    make_account()
    account_id = identity.find_account(TEST_SIGN_IN_NAME).account_id
    with pytest.raises(IntegrityError, match="ck_material_predefined_has_no_owner"):
        with get_engine().begin() as conn:
            conn.execute(
                text("UPDATE material SET owner_id = :owner WHERE id = :id"),
                {"owner": account_id, "id": STEEL_ID},
            )


def test_req_si_044_the_yeoh_model_is_allowed_from_0011_on(
    migrated_database: None, log_capture: list[dict[str, object]]
) -> None:
    """REQ-SI-044: before 0011 the check refuses a Yeoh material; going back is refused while
    one exists, because the old check would not accept it."""
    cfg = alembic_config()
    insert = text(
        "INSERT INTO material (id, name, model, density_kg_m3, parameters) VALUES "
        "(gen_random_uuid(), 'yeoh rubber', 'yeoh', 1400, "
        """'{"c10_mpa": 0.39, "c20_mpa": -0.005, "c30_mpa": 0.0015, "bulk_modulus_mpa": 2000}')"""
    )
    try:
        with get_engine().begin() as conn:
            conn.execute(insert)
        with pytest.raises(SystemExit):  # migrations/env.py logs the error and exits
            command.downgrade(cfg, "0010")
        assert any("Yeoh materials" in str(e.get("error")) for e in log_capture)
        get_engine().dispose()
        with get_engine().begin() as conn:
            conn.execute(text("DELETE FROM material WHERE name = 'yeoh rubber'"))
        command.downgrade(cfg, "0010")
        get_engine().dispose()
        with pytest.raises(IntegrityError, match="ck_material_model"), get_engine().begin() as conn:
            conn.execute(insert)
    finally:
        command.upgrade(cfg, "head")
        get_engine().dispose()
        with get_engine().begin() as conn:
            conn.execute(text("DELETE FROM material WHERE name = 'yeoh rubber'"))


def test_req_si_044_a_yeoh_copy_on_a_part_also_blocks_the_downgrade(
    migrated_database: None, log_capture: list[dict[str, object]]
) -> None:
    """REQ-SI-044, REQ-SI-038: a part keeps its copy of a material after the library material
    is deleted. The code before 0011 cannot read a Yeoh copy, so the downgrade is refused
    while one exists, also when no Yeoh material is left in the library."""
    cfg = alembic_config()
    try:
        with get_engine().begin() as conn:
            conn.execute(text("INSERT INTO setup (id, name) VALUES (gen_random_uuid(), 'yeoh')"))
            conn.execute(
                text(
                    "INSERT INTO setup_part (id, setup_id, body_id, name, max_mesh_size_mm, "
                    "material_snapshot) SELECT gen_random_uuid(), id, gen_random_uuid(), "
                    """'O-Ring', 0.1, '{"name": "gone", "model": "yeoh", "density_kg_m3": 1400, """
                    """"parameters": {"c10_mpa": 0.39, "c20_mpa": -0.005, "c30_mpa": 0.0015, """
                    """"bulk_modulus_mpa": 2000}, "estimated_from_shore_a": null}' """
                    "FROM setup WHERE name = 'yeoh'"
                )
            )
        with pytest.raises(SystemExit):
            command.downgrade(cfg, "0010")
        assert any("1 part" in str(e.get("error")) for e in log_capture)
        get_engine().dispose()
        with get_engine().begin() as conn:
            current = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        # Refused: the database stays at the newest revision.
        assert current == ScriptDirectory.from_config(cfg).get_current_head()
    finally:
        get_engine().dispose()
        with get_engine().begin() as conn:
            conn.execute(text("DELETE FROM setup WHERE name = 'yeoh'"))
        command.upgrade(cfg, "head")
        get_engine().dispose()


def test_req_me_010_setup_mesh_tables_exist_after_0014(migrated_database: None) -> None:
    cfg = alembic_config()
    tables = {"setup_mesh", "setup_mesh_part"}
    assert tables <= set(inspect(get_engine()).get_table_names())
    columns = {col["name"] for col in inspect(get_engine()).get_columns("setup_mesh")}
    assert {
        "generation_id",
        "pending_generation_id",
        "pending_job_id",
        "pending_fingerprint",
        "cut_plane_nodes",
        "input_fingerprint",
    } <= columns
    assert "job_id" not in columns
    command.downgrade(cfg, "0013")
    get_engine().dispose()
    assert not tables & set(inspect(get_engine()).get_table_names())
    command.upgrade(cfg, "head")
    get_engine().dispose()
    assert tables <= set(inspect(get_engine()).get_table_names())


def test_req_me_016_geometry_revolution_columns_exist_after_0015(
    migrated_database: None,
) -> None:
    cfg = alembic_config()
    geometry_cols = {col["name"] for col in inspect(get_engine()).get_columns("geometry")}
    body_cols = {col["name"] for col in inspect(get_engine()).get_columns("geometry_body")}
    assert {"analysis_job_id", "analysis_failure_detail"} <= geometry_cols
    assert {
        "is_revolution",
        "axis_name",
        "axis_origin_x",
        "axis_origin_y",
        "axis_origin_z",
        "section_area_mm2",
        "section_touches_axis",
    } <= body_cols
    command.downgrade(cfg, "0014")
    get_engine().dispose()
    geometry_cols = {col["name"] for col in inspect(get_engine()).get_columns("geometry")}
    assert "analysis_job_id" not in geometry_cols
    command.upgrade(cfg, "head")
    get_engine().dispose()
    geometry_cols = {col["name"] for col in inspect(get_engine()).get_columns("geometry")}
    assert "analysis_job_id" in geometry_cols


def test_req_rn_031_simulation_tables(migrated_database: None) -> None:
    """REQ-RN-031 (spec 010 data-model.md): run and attempt tables, their checks and keys."""
    cfg = alembic_config()
    inspector = inspect(get_engine())
    tables = {"simulation_run", "simulation_attempt"}
    assert tables <= set(inspector.get_table_names())
    runs = {c["name"]: c for c in inspector.get_columns("simulation_run")}
    for name in (
        "id",
        "setup_id",
        "started_by",
        "started_at",
        "fingerprint",
        "snapshot_fingerprint",
        "model_kind",
        "has_tetrahedra",
        "settings_origin",
        "settings",
        "marks",
        "storage_key",
    ):
        assert runs[name]["nullable"] is False, name
    for name in ("sector_angle_deg", "rerun_of", "cancel_requested_at", "ended_at"):
        assert runs[name]["nullable"] is True, name
    attempts = {c["name"]: c for c in inspector.get_columns("simulation_attempt")}
    for name in ("id", "run_id", "number", "kind", "job_id", "settings", "automatic_changes"):
        assert attempts[name]["nullable"] is False, name
    for name in (
        "repeat_of",
        "outcome",
        "reason",
        "travel_reached_mm",
        "total_travel_mm",
        "sim_time_reached",
        "total_time_s",
        "run_time_s",
        "nodes",
        "elements",
        "contact_pairs",
        "time_steps",
        "max_penetration_mm",
        "log_excerpt",
        "files_bytes",
        "force_scale",
        "step2_start_time",
        "reaction_files",
        "started_at",
        "ended_at",
    ):
        assert attempts[name]["nullable"] is True, name
    run_fks = {
        fk["referred_table"] + "." + fk["constrained_columns"][0]: fk
        for fk in inspector.get_foreign_keys("simulation_run")
    }
    assert run_fks["setup.setup_id"]["options"]["ondelete"] == "CASCADE"
    assert run_fks["simulation_run.rerun_of"]["options"]["ondelete"] == "SET NULL"
    [attempt_fk] = [
        fk
        for fk in inspector.get_foreign_keys("simulation_attempt")
        if fk["referred_table"] == "simulation_run"
    ]
    assert attempt_fk["options"]["ondelete"] == "CASCADE"
    uniques = inspector.get_unique_constraints("simulation_attempt")
    assert any(u["column_names"] == ["run_id", "number"] for u in uniques)
    indexes = inspector.get_indexes("simulation_run")
    assert not any(i["unique"] for i in indexes)
    assert any(i["column_names"][:2] == ["setup_id", "fingerprint"] for i in indexes)
    run_checks = " ".join(c["sqltext"] for c in inspector.get_check_constraints("simulation_run"))
    for value in ("sector", "full3d", "default", "sharp_corner", "user"):
        assert value in run_checks
    attempt_checks = " ".join(
        c["sqltext"] for c in inspector.get_check_constraints("simulation_attempt")
    )
    for value in (
        "first",
        "retry",
        "repeat",
        "normal",
        "ended_early",
        "solver_stalled",
        "timeout",
        "solver_killed",
        "worker_lost",
        "cancelled",
        "prepare_failed",
        "platform_error",
    ):
        assert value in attempt_checks

    command.downgrade(cfg, "0015")
    get_engine().dispose()
    assert not tables & set(inspect(get_engine()).get_table_names())
    command.upgrade(cfg, "head")
    get_engine().dispose()
    assert tables <= set(inspect(get_engine()).get_table_names())


def _attempt_checks() -> str:
    checks = inspect(get_engine()).get_check_constraints("simulation_attempt")
    return " ".join(c["sqltext"] for c in checks)


def test_req_rn_039_platform_error_outcome_round_trips(migrated_database: None) -> None:
    """REQ-RN-039: 0018 adds ``platform_error``; its downgrade turns it into ``ended_early``."""
    cfg = alembic_config()
    assert "platform_error" in _attempt_checks()
    setup_id, run_id = uuid.uuid4(), uuid.uuid4()
    with get_engine().begin() as conn:
        conn.execute(text("INSERT INTO setup (id, name) VALUES (:id, 'r')"), {"id": setup_id})
        conn.execute(
            text(
                "INSERT INTO simulation_run (id, setup_id, started_by, started_at, fingerprint, "
                "snapshot_fingerprint, model_kind, has_tetrahedra, settings_origin, settings, "
                "storage_key) VALUES (:run, :setup, gen_random_uuid(), now(), repeat('f', 64), "
                "repeat('s', 64), 'sector', false, 'default', '{}', 'runs/x')"
            ),
            {"run": run_id, "setup": setup_id},
        )
        conn.execute(
            text(
                "INSERT INTO simulation_attempt (id, run_id, number, kind, job_id, settings, "
                "outcome) VALUES (gen_random_uuid(), :run, 1, 'first', gen_random_uuid(), '{}', "
                "'platform_error')"
            ),
            {"run": run_id},
        )
    try:
        command.downgrade(cfg, "0017")
        get_engine().dispose()
        assert "platform_error" not in _attempt_checks()
        with get_engine().begin() as conn:
            outcomes = conn.execute(
                text("SELECT outcome FROM simulation_attempt WHERE run_id = :run"),
                {"run": run_id},
            ).all()
        assert outcomes == [("ended_early",)]
    finally:
        command.upgrade(cfg, "head")
        get_engine().dispose()
        with get_engine().begin() as conn:
            conn.execute(text("DELETE FROM setup WHERE id = :id"), {"id": setup_id})
    assert "platform_error" in _attempt_checks()
