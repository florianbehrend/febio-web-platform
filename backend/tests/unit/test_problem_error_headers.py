"""Problem responses can carry headers such as Retry-After and Set-Cookie (REQ-AU-010)."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from febio_platform.core.errors import (
    _TITLES,
    FieldError,
    ProblemError,
    install_error_handlers,
    problem_responses,
)


def test_req_au_010_problem_error_can_carry_response_headers() -> None:
    app = FastAPI()
    install_error_handlers(app)

    @app.get("/limited")
    def limited() -> None:
        raise ProblemError(
            429,
            "Too Many Requests",
            "Try again later.",
            headers={"Retry-After": "30", "Set-Cookie": "febio_session=; Max-Age=0; Path=/api"},
        )

    response = TestClient(app).get("/limited")
    assert response.status_code == 429
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.headers["retry-after"] == "30"
    assert "max-age=0" in response.headers["set-cookie"].lower()
    assert response.json()["title"] == "Too Many Requests"


def test_req_au_029_problem_error_with_errors_is_a_validation_problem() -> None:
    app = FastAPI()
    install_error_handlers(app)

    @app.post("/password")
    def password() -> None:
        raise ProblemError(
            422,
            "Unprocessable Content",
            "The request contains invalid fields.",
            errors=[FieldError(field="new_password", message="Too short.")],
        )

    response = TestClient(app).post("/password")
    assert response.status_code == 422
    assert response.json()["errors"] == [{"field": "new_password", "message": "Too short."}]
    assert response.json()["instance"] == "/password"


def test_req_au_013_problem_responses_reference_component_schemas() -> None:
    responses = problem_responses(401, 422)
    content = "application/problem+json"
    assert responses[401]["content"][content]["schema"] == {"$ref": "#/components/schemas/Problem"}
    assert responses[422]["content"][content]["schema"] == {
        "$ref": "#/components/schemas/ValidationProblem"
    }


def test_req_au_010_titles_exist_for_401_403_429() -> None:
    assert _TITLES[401] == "Unauthorized"
    assert _TITLES[403] == "Forbidden"
    assert _TITLES[429] == "Too Many Requests"
