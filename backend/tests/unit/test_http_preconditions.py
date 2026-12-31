"""US1 which version a request names in ``If-Match`` (REQ-GR-052, spec 011 research R6)."""

import pytest

from febio_platform.core.http_preconditions import (
    MALFORMED_VERSION,
    MalformedVersion,
    etag,
    if_match_version,
)


def test_req_gr_052_missing_if_match_is_none() -> None:
    """Not refused here: the item's service answers 428 after the access check (REQ-GR-055)."""
    assert if_match_version(None) is None


@pytest.mark.parametrize(("value", "version"), [('"1"', 1), ('"42"', 42), (' "7" ', 7)])
def test_req_gr_052_quoted_version_is_parsed(value: str, version: int) -> None:
    assert if_match_version(value) == version


def test_req_gr_050_etag_is_what_if_match_accepts() -> None:
    assert if_match_version(etag(12)) == 12


@pytest.mark.parametrize(
    "value",
    ["*", "", "7", '"0"', '"-1"', '"07"', '"abc"', 'W/"7"', '"7", "8"', '"٧"', f'"{"9" * 5000}"'],
)
def test_req_gr_055_malformed_or_star_if_match_is_left_to_the_service(value: str) -> None:
    """Not refused here: the item's service answers 400 after the access check."""
    assert if_match_version(value) is MALFORMED_VERSION


def test_req_gr_052_a_malformed_version_is_400() -> None:
    refused = MalformedVersion()
    assert (refused.status, refused.title) == (400, "Bad Request")
