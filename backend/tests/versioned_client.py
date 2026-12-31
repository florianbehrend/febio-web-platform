"""An API client that names the current version of the item it changes (spec 011, REQ-GR-052).

Most tests are about something else than the version check. Their client behaves like a screen
that has just read the item: a change of an existing setup or material without ``If-Match`` gets
the item's current version. ``tests/integration/test_version_check.py`` tests the check itself
and switches this off with :func:`without_version`.
"""

import re
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import text

from febio_platform.core.db import session_scope
from febio_platform.core.http_preconditions import etag

_ITEM_PATH = re.compile(r"/api/v1/(setup|material)s/([0-9a-f-]{36})(/[^?]*)?")
#: What follows the item in the path of a change that needs no version (REQ-GR-054).
_NO_VERSION = ("/duplicate", "/copy", "/mesh", "/shares")


def current_version(path: str) -> int | None:
    """The version of the item a path names; ``None`` when there is no such item."""
    match = _ITEM_PATH.match(path)
    if match is None or (match[3] or "").startswith(_NO_VERSION):
        return None
    with session_scope() as s:
        version: int | None = s.scalar(
            text(f"SELECT version FROM {match[1]} WHERE id = :id"),  # noqa: S608 (fixed names)
            {"id": uuid.UUID(match[2])},
        )
    return version


class VersionedClient(TestClient):
    """``TestClient`` that adds ``If-Match`` where a change needs it and has none."""

    add_version = True

    def request(self, method: str, url: Any, **kwargs: Any) -> Response:  # type: ignore[override]
        headers = dict(kwargs.pop("headers", None) or {})
        named = any(name.lower() == "if-match" for name in headers)
        if self.add_version and method.upper() != "GET" and not named:
            version = current_version(str(url))
            if version is not None:
                headers["If-Match"] = etag(version)
        return super().request(method, url, headers=headers, **kwargs)


@contextmanager
def without_version(client: TestClient) -> Iterator[TestClient]:
    """The client as it is, without an added ``If-Match``."""
    assert isinstance(client, VersionedClient)
    client.add_version = False
    try:
        yield client
    finally:
        client.add_version = True
