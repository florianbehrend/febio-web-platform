"""An upload without a session is refused before its body is read (REQ-AU-010, REQ-SI-013).

FastAPI parses a multipart body before it runs the session check of the route. Without an
earlier check, anyone who can reach the API could make it receive a file of the full allowed
size into its temporary upload files. The ASGI app is called directly here, because the
test client hands over the whole body at once and cannot show how much the app reads.
"""

import pytest

from tests.asgi_upload import post_large_upload


@pytest.mark.parametrize(
    "headers",
    [
        [],
        [(b"cookie", b"other=1")],
        [(b"cookie", b"febio_session=")],
    ],
    ids=["no cookie", "other cookie", "empty session cookie"],
)
def test_req_au_010_upload_without_session_cookie_is_refused_unread(
    headers: list[tuple[bytes, bytes]],
) -> None:
    status, problem, read = post_large_upload(headers)
    assert status == 401
    assert problem["title"] == "Not authenticated"
    assert problem["instance"].endswith("/geometry")
    assert read == 0
