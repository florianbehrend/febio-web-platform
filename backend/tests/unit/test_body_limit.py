"""Request-body limit middleware on its own (REQ-SI-013, spec 003 research R4)."""

from collections.abc import Iterator

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from febio_platform.core.body_limit import BodyLimit, BodyLimitMiddleware
from febio_platform.core.logging import RequestContextMiddleware

LIMIT = 1000


@pytest.fixture
def client() -> TestClient:
    app = FastAPI()

    @app.post("/files/{file_id}/content")
    async def limited(file_id: str, request: Request) -> dict[str, object]:
        return {"file_id": file_id, "size": len(await request.body())}

    @app.post("/other")
    async def unlimited(request: Request) -> dict[str, int]:
        return {"size": len(await request.body())}

    @app.get("/files/{file_id}/content")
    async def read(file_id: str) -> dict[str, str]:
        return {"file_id": file_id}

    app.add_middleware(
        BodyLimitMiddleware,
        limits=[
            BodyLimit(
                method="POST",
                path_pattern=r"^/files/(?P<file_id>[^/]+)/content$",
                max_bytes=LIMIT,
                detail=lambda: "The file is larger than the limit of 1000 bytes.",
                log_event="file_rejected",
            )
        ],
    )
    app.add_middleware(RequestContextMiddleware)
    return TestClient(app)


def _stream(size: int) -> Iterator[bytes]:
    for _ in range(size // 100):
        yield b"x" * 100


def test_req_si_013_body_within_the_limit_passes_unchanged(client: TestClient) -> None:
    response = client.post("/files/a1/content", content=b"x" * LIMIT)
    assert response.status_code == 200
    assert response.json() == {"file_id": "a1", "size": LIMIT}
    assert client.post("/files/a1/content", content=_stream(LIMIT)).json()["size"] == LIMIT


def test_req_si_013_declared_length_over_the_limit_is_refused_unread(
    client: TestClient, log_capture: list[dict[str, object]]
) -> None:
    response = client.post("/files/a1/content", content=b"x" * (LIMIT + 1))
    assert response.status_code == 413
    assert response.headers["content-type"] == "application/problem+json"
    assert response.headers["connection"] == "close"
    body = response.json()
    assert body == {
        "type": "about:blank",
        "title": "Content Too Large",
        "status": 413,
        "detail": "The file is larger than the limit of 1000 bytes.",
        "instance": "/files/a1/content",
        "request_id": response.headers["X-Request-ID"],
    }
    rejected = [e for e in log_capture if e.get("event") == "file_rejected"]
    assert rejected == [
        {
            "event": "file_rejected",
            "log_level": "warning",
            "reason": "body_too_large",
            "file_id": "a1",
            "size_bytes": LIMIT + 1,
        }
    ]


def test_req_si_013_streamed_body_is_refused_once_it_exceeds_the_limit(
    client: TestClient, log_capture: list[dict[str, object]]
) -> None:
    produced = 0

    def stream() -> Iterator[bytes]:
        nonlocal produced
        for _ in range(1000):
            produced += 100
            yield b"x" * 100

    response = client.post("/files/a1/content", content=stream())
    assert "content-length" not in response.request.headers
    assert response.status_code == 413
    assert response.json()["title"] == "Content Too Large"
    assert [e["reason"] for e in log_capture if e.get("event") == "file_rejected"] == [
        "body_too_large"
    ]


def test_req_si_013_other_routes_and_methods_are_not_limited(client: TestClient) -> None:
    assert client.post("/other", content=b"x" * (LIMIT * 5)).json() == {"size": LIMIT * 5}
    assert client.get("/files/a1/content").json() == {"file_id": "a1"}
