"""Send a large upload straight to the ASGI app and count how much of it the app reads.

The test client hands the whole request body over at once, so it cannot show this.
"""

import asyncio
import json
import uuid
from typing import Any

from febio_platform.app.main import create_app
from tests.conftest import make_settings

CHUNK = 64 * 1024
CHUNKS = 160  # about 10 MB, well under the upload limit
BOUNDARY = "testboundary"


def post_large_upload(headers: list[tuple[bytes, bytes]]) -> tuple[int, dict[str, Any], int]:
    """Send a large multipart upload; return status, Problem body and the body bytes read."""
    head = (
        f'--{BOUNDARY}\r\nContent-Disposition: form-data; name="file"; filename="a.step"\r\n'
        "Content-Type: application/octet-stream\r\n\r\n"
    ).encode()
    tail = f"\r\n--{BOUNDARY}--\r\n".encode()
    parts = [head, *([b"x" * CHUNK] * CHUNKS), tail]
    path = f"/api/v1/setups/{uuid.uuid4()}/geometry"
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "root_path": "",
        "client": ("203.0.113.9", 50000),
        "server": ("testserver", 80),
        "headers": [
            (b"host", b"testserver"),
            (b"content-type", f"multipart/form-data; boundary={BOUNDARY}".encode()),
            (b"content-length", str(sum(len(part) for part in parts)).encode()),
            *headers,
        ],
    }
    read = 0
    pending = iter(parts)
    sent: list[dict[str, Any]] = []

    async def receive() -> dict[str, Any]:
        nonlocal read
        part = next(pending, None)
        if part is None:
            return {"type": "http.disconnect"}
        read += len(part)
        return {"type": "http.request", "body": part, "more_body": read < sum(map(len, parts))}

    async def send(message: dict[str, Any]) -> None:
        sent.append(message)

    asyncio.run(create_app(make_settings())(scope, receive, send))
    status = next(m["status"] for m in sent if m["type"] == "http.response.start")
    body = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    return status, json.loads(body), read
