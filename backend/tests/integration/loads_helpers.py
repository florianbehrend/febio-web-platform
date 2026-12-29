"""Helpers shared by the load and contact integration tests (spec 003, US3 and US4)."""

import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from tests.integration.geometry_helpers import create_setup, get_setup, upload

PROBLEM = "application/problem+json"


def setup_with_three_parts(
    api: TestClient, fixture_file: Callable[[str], Path], run_jobs: Callable[[], list[uuid.UUID]]
) -> str:
    created = create_setup(api)
    assert upload(api, created, fixture_file("assembly.step")).status_code == 202
    run_jobs()
    run_jobs()  # geometry_revolution_analysis submitted after take-over (REQ-ME-016)
    return created


def part_ids(api: TestClient, setup_id: str) -> list[str]:
    return [part["part_id"] for part in get_setup(api, setup_id)["parts"]]


def part(api: TestClient, setup_id: str, part_id: str) -> dict[str, Any]:
    [found] = [p for p in get_setup(api, setup_id)["parts"] if p["part_id"] == part_id]
    return found


def load_url(setup_id: str, part_id: str, kind: str) -> str:
    return f"/api/v1/setups/{setup_id}/parts/{part_id}/{kind}"
