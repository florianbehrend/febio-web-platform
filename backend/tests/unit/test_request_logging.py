"""US5 request logging and request IDs (REQ-BF-070, REQ-BF-071)."""

import json
import logging
from collections.abc import Iterator

import pytest
import structlog
from fastapi.testclient import TestClient

from febio_platform.core.logging import configure_logging
from tests.conftest import make_settings


@pytest.fixture
def reset_logging() -> Iterator[None]:
    yield
    logging.getLogger().handlers.clear()
    structlog.reset_defaults()


def _http_entries(entries: list[dict[str, object]]) -> list[dict[str, object]]:
    return [e for e in entries if e.get("event") == "http_request"]


def test_req_bf_071_one_entry_per_request(
    client: TestClient, log_capture: list[dict[str, object]]
) -> None:
    response = client.get("/api/v1/does-not-exist")
    entries = _http_entries(log_capture)
    assert len(entries) == 1
    entry = entries[0]
    assert entry["method"] == "GET"
    assert entry["path"] == "/api/v1/does-not-exist"
    assert entry["status_code"] == 404
    assert isinstance(entry["duration_ms"], float)
    assert entry["request_id"] == response.headers["X-Request-ID"]


def test_req_bf_071_valid_client_request_id_is_reused(
    client: TestClient, log_capture: list[dict[str, object]]
) -> None:
    response = client.get("/api/v1/nope", headers={"X-Request-ID": "abc-123_X"})
    assert response.headers["X-Request-ID"] == "abc-123_X"
    assert response.json()["request_id"] == "abc-123_X"  # also in Problem Details
    assert _http_entries(log_capture)[0]["request_id"] == "abc-123_X"


@pytest.mark.parametrize("bad", ["has space", "x" * 129, "semi;colon", ""])
def test_req_bf_071_invalid_client_request_id_is_replaced(client: TestClient, bad: str) -> None:
    response = client.get("/api/v1/nope", headers={"X-Request-ID": bad})
    returned = response.headers["X-Request-ID"]
    assert returned != bad
    assert len(returned) == 32


def test_req_bf_070_json_lines_have_required_fields(
    capsys: pytest.CaptureFixture[str], reset_logging: None
) -> None:
    configure_logging(make_settings(log_format="json"), "api")
    structlog.get_logger("febio_platform.test").info("something_happened", answer=42)
    logging.getLogger("third.party").warning("stdlib message")
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line]
    assert len(lines) == 2
    for line in lines:
        assert {"timestamp", "level", "logger", "event", "service"} <= set(line)
        assert line["service"] == "api"
    assert lines[0]["event"] == "something_happened"
    assert lines[0]["answer"] == 42
    assert lines[0]["timestamp"].endswith("Z")
