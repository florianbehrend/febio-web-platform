"""US5 secrets never logged; level from config (REQ-BF-073, REQ-BF-074)."""

import logging
from collections.abc import Iterator

import pytest
import structlog

from febio_platform.core.logging import configure_logging, log_startup
from tests.conftest import TEST_DB_PASSWORD, make_settings


@pytest.fixture
def reset_logging() -> Iterator[None]:
    yield
    logging.getLogger().handlers.clear()
    structlog.reset_defaults()


def test_req_bf_073_startup_entry_masks_secrets(
    capsys: pytest.CaptureFixture[str], reset_logging: None
) -> None:
    settings = make_settings(
        database_url=f"postgresql+psycopg://febio:{TEST_DB_PASSWORD}@db/febio",
        broker_url="redis://:broker-pw-77@broker:6379/0",
    )
    configure_logging(settings, "api")
    log_startup(settings, "api")
    out = capsys.readouterr().out
    assert '"event": "startup"' in out
    assert '"database_url": "**********"' in out
    assert '"broker_url": "**********"' in out
    assert TEST_DB_PASSWORD not in out
    assert "broker-pw-77" not in out


def test_req_bf_074_level_comes_from_config(
    capsys: pytest.CaptureFixture[str], reset_logging: None
) -> None:
    configure_logging(make_settings(log_level="WARNING"), "api")
    log = structlog.get_logger("febio_platform.test")
    log.info("hidden_event")
    log.warning("visible_event")
    out = capsys.readouterr().out
    assert "hidden_event" not in out
    assert "visible_event" in out
