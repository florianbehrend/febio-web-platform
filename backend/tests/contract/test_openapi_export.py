"""The committed API description matches the code (REQ-BF-003)."""

import json

import pytest

from febio_platform.app import export_openapi
from tests.conftest import BACKEND_DIR


def test_req_bf_003_committed_openapi_matches_export(capsys: pytest.CaptureFixture[str]) -> None:
    export_openapi.main()
    exported = capsys.readouterr().out
    committed = (BACKEND_DIR / "openapi.json").read_text()
    assert exported == committed, (
        "backend/openapi.json is out of date: "
        "run `uv run python -m febio_platform.app.export_openapi > openapi.json`"
    )
    assert json.loads(exported)["openapi"].startswith("3.1")
