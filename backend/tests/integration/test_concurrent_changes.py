"""Changes to one setup that arrive at the same moment (REQ-SI-096).

Two threads are released by a barrier and call the service against the real PostgreSQL.
Without the lock on the setup row both would pass a check that the other one invalidates
(data-model.md, "Concurrency and consistency").
"""

import threading
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from febio_platform import identity
from febio_platform.core.db import session_scope
from febio_platform.core.http_preconditions import NO_VERSION_CHECK
from febio_platform.geometry.internal.models import Geometry
from febio_platform.simulation_setup.internal import service
from febio_platform.simulation_setup.internal.errors import (
    ContactExists,
    LoadConflict,
    SetupNotFound,
)
from febio_platform.simulation_setup.internal.models import Contact, Setup
from febio_platform.simulation_setup.schemas import ContactInput, Fixation, Movement
from tests.integration.conftest import TEST_SIGN_IN_NAME
from tests.integration.geometry_helpers import count, get_setup, stored_folders
from tests.integration.loads_helpers import load_url, part_ids, setup_with_three_parts

pytestmark = pytest.mark.integration

ROUNDS = 8


@pytest.fixture
def setup_id(
    api: TestClient, fixture_file: Callable[[str], Path], run_jobs: Callable[[], list[uuid.UUID]]
) -> str:
    return setup_with_three_parts(api, fixture_file, run_jobs)


@pytest.fixture
def actor(api: TestClient) -> uuid.UUID:
    """The signed-in account of ``api``, which owns the setups it creates (REQ-OW-002)."""
    return identity.find_account(TEST_SIGN_IN_NAME).account_id


def at_the_same_moment(*calls: Callable[[], Any]) -> list[Any]:
    """Run the calls in threads that start together; a raised exception is the result."""
    barrier = threading.Barrier(len(calls))
    results: list[Any] = [None] * len(calls)

    def run(index: int, call: Callable[[], Any]) -> None:
        barrier.wait(timeout=10)
        try:
            results[index] = call()
        except Exception as exc:  # the test looks at what was raised
            results[index] = exc

    threads = [threading.Thread(target=run, args=(i, call)) for i, call in enumerate(calls)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
        assert not thread.is_alive()
    return results


def test_req_si_096_a_fixation_and_a_movement_in_the_same_direction(
    api: TestClient, setup_id: str, actor: uuid.UUID
) -> None:
    setup, target = uuid.UUID(setup_id), uuid.UUID(part_ids(api, setup_id)[0])
    for _ in range(ROUNDS):
        results = at_the_same_moment(
            lambda: service.set_fixation(
                setup,
                target,
                Fixation(x=False, y=True, z=False),
                actor=actor,
                expected_version=NO_VERSION_CHECK,
            ),
            lambda: service.set_movement(
                setup,
                target,
                Movement(dx_mm=0, dy_mm=-4.0, dz_mm=0),
                actor=actor,
                expected_version=NO_VERSION_CHECK,
            ),
        )
        refused = [result for result in results if isinstance(result, Exception)]
        assert len(refused) == 1, results
        assert isinstance(refused[0], LoadConflict)

        [view] = [p for p in get_setup(api, setup_id)["parts"] if p["part_id"] == str(target)]
        assert (view["fixation"] is None) != (view["movement"] is None)  # exactly one is stored
        for kind in ("fixation", "movement"):
            api.delete(load_url(setup_id, str(target), kind))


def test_req_si_096_the_same_contact_pair_created_twice(
    api: TestClient, setup_id: str, actor: uuid.UUID
) -> None:
    setup = uuid.UUID(setup_id)
    housing, _, ring = (uuid.UUID(part_id) for part_id in part_ids(api, setup_id))
    for _ in range(ROUNDS):
        results = at_the_same_moment(
            lambda: service.create_contact(
                setup,
                ContactInput(part_a_id=ring, part_b_id=housing, friction_coefficient=0.05),
                actor=actor,
                expected_version=NO_VERSION_CHECK,
            ),
            lambda: service.create_contact(
                setup,
                ContactInput(part_a_id=housing, part_b_id=ring, friction_coefficient=0.01),
                actor=actor,
                expected_version=NO_VERSION_CHECK,
            ),
        )
        refused = [result for result in results if isinstance(result, Exception)]
        assert len(refused) == 1, results
        assert isinstance(refused[0], ContactExists)  # a 409, never a 500

        with session_scope() as s:
            assert s.scalar(select(func.count()).select_from(Contact)) == 1
        [contact] = get_setup(api, setup_id)["contacts"]
        assert (
            api.delete(f"/api/v1/setups/{setup_id}/contacts/{contact['contact_id']}").status_code
            == 204
        )


def test_req_si_096_duplicate_while_the_original_is_deleted(
    api: TestClient,
    fixture_file: Callable[[str], Path],
    run_jobs: Callable[[], list[uuid.UUID]],
    storage_dir: Path,
    actor: uuid.UUID,
) -> None:
    """Either the duplicate finds no setup, or the copy keeps the geometry (REQ-SI-007)."""
    source = setup_with_three_parts(api, fixture_file, run_jobs)
    copies = 0

    def delete_after(delay_s: float, setup_id: str) -> None:
        time.sleep(delay_s)
        service.delete_setup(uuid.UUID(setup_id), actor=actor, expected_version=NO_VERSION_CHECK)

    for round_number in range(20):
        geometry_id = get_setup(api, source)["geometry"]["geometry_id"]
        # The duplicate reads the import state before it locks the setup, so a deletion
        # that starts with it always comes first. Later starts try the other orders too.
        delay_s = (round_number % 5) * 0.01
        duplicated, deleted = at_the_same_moment(
            lambda source=source: service.duplicate_setup(uuid.UUID(source), None, actor=actor),
            lambda source=source, delay_s=delay_s: delete_after(delay_s, source),
        )
        assert deleted is None, deleted
        assert api.get(f"/api/v1/setups/{source}").status_code == 404

        if isinstance(duplicated, Exception):
            assert isinstance(duplicated, SetupNotFound), duplicated  # a 404, never a 500
            assert count(Geometry) == 0 and stored_folders(storage_dir) == []
            source = setup_with_three_parts(api, fixture_file, run_jobs)
            continue
        copies += 1
        copy = get_setup(api, str(duplicated.setup_id))
        assert len(copy["parts"]) == 3
        assert copy["geometry"]["geometry_id"] == geometry_id
        assert count(Geometry) == 1 and stored_folders(storage_dir) == [geometry_id]
        assert api.get(copy["geometry"]["preview_url"]).status_code == 200
        source = str(duplicated.setup_id)
    assert count(Setup) == 1
    assert copies > 0  # with only 404s the interesting order was never tried
