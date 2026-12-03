"""US5 Retry-After and configurable limits, without a database (REQ-AU-040, REQ-AU-043)."""

from datetime import UTC, datetime, timedelta

import pytest

from febio_platform.identity.internal import rate_limit
from febio_platform.identity.internal.rate_limit import RateLimited, retry_after_seconds
from tests.conftest import make_settings

NOW = datetime(2026, 12, 2, 12, 0, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("age_seconds", "expected"),
    [(0, 900), (0.5, 900), (100, 800), (899.2, 1), (899.9, 1), (900, 1), (1000, 1)],
)
def test_req_au_040_retry_after_is_seconds_until_oldest_counted_failure_leaves_window(
    age_seconds: float, expected: int
) -> None:
    oldest = NOW - timedelta(seconds=age_seconds)
    assert retry_after_seconds(oldest, NOW, window_seconds=900) == expected


def _with_failures(monkeypatch: pytest.MonkeyPatch, per_name: int, per_address: int) -> None:
    def failure_times(_db: object, column: object, _value: object, _since: datetime):
        count = per_name if column is rate_limit.SignInFailure.name_key else per_address
        return [NOW - timedelta(seconds=60 * (count - i)) for i in range(count)]

    monkeypatch.setattr(rate_limit, "failure_times", failure_times)
    monkeypatch.setattr(rate_limit, "lock_name_key", lambda *_: None)


def test_req_au_043_limits_come_from_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    _with_failures(monkeypatch, per_name=2, per_address=3)
    key = rate_limit.name_key("anna@example.com")

    rate_limit.check_limits(None, key, "198.51.100.7", make_settings(), now=NOW)  # type: ignore[arg-type]

    strict_name = make_settings(sign_in_max_failures_per_name=2)
    with pytest.raises(RateLimited) as by_name:
        rate_limit.check_limits(None, key, "198.51.100.7", strict_name, now=NOW)  # type: ignore[arg-type]
    assert by_name.value.limit == "name"
    assert by_name.value.retry_after_seconds == 900 - 120

    strict_address = make_settings(sign_in_max_failures_per_address=3)
    with pytest.raises(RateLimited) as by_address:
        rate_limit.check_limits(None, key, "198.51.100.7", strict_address, now=NOW)  # type: ignore[arg-type]
    assert by_address.value.limit == "address"

    short_window = make_settings(
        sign_in_max_failures_per_name=2, sign_in_failure_window_seconds=600
    )
    with pytest.raises(RateLimited) as windowed:
        rate_limit.check_limits(None, key, "198.51.100.7", short_window, now=NOW)  # type: ignore[arg-type]
    assert windowed.value.retry_after_seconds == 600 - 120
