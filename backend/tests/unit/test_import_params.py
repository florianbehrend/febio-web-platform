"""Parameters of the geometry import job (spec 011, research R7)."""

import uuid

from febio_platform.simulation_setup.internal.import_job import GeometryImportParams


def test_req_gr_051_import_params_without_requested_by_still_load() -> None:
    """Jobs submitted before the deploy do not say who uploaded the file."""
    stored = {"setup_id": str(uuid.uuid4()), "geometry_id": str(uuid.uuid4())}
    assert GeometryImportParams.model_validate(stored).requested_by is None


def test_req_gr_051_import_params_keep_the_account_of_the_upload() -> None:
    actor = uuid.uuid4()
    params = GeometryImportParams(
        setup_id=uuid.uuid4(), geometry_id=uuid.uuid4(), requested_by=actor
    )
    assert GeometryImportParams.model_validate(params.model_dump(mode="json")) == params
