"""Protection by default: every route is protected unless explicitly public (REQ-AU-011,
REQ-AU-012, research R6)."""

import pytest
from fastapi import APIRouter, FastAPI

from febio_platform.app import main
from febio_platform.identity import (
    PUBLIC_OPERATION_IDS,
    assert_all_routes_protected,
    include_protected,
    include_public,
)
from tests.conftest import make_settings


def _router(path: str, operation_id: str) -> APIRouter:
    router = APIRouter()

    @router.get(path, operation_id=operation_id)
    def endpoint() -> dict[str, str]:
        return {}

    return router


def test_req_au_011_router_added_without_helper_fails_the_check() -> None:
    app = FastAPI()
    include_public(app, _router("/api/v1/health", "getHealth"))
    include_protected(app, _router("/api/v1/things", "listThings"))
    app.include_router(_router("/api/v1/rogue", "getRogue"))
    with pytest.raises(RuntimeError, match="/api/v1/rogue"):
        assert_all_routes_protected(app)


def test_req_au_011_protected_and_public_routers_pass_the_check() -> None:
    app = FastAPI()
    include_public(app, _router("/api/v1/health", "getHealth"))
    include_protected(app, _router("/api/v1/things", "listThings"))
    assert_all_routes_protected(app)


def test_req_au_011_public_helper_refuses_non_public_operations() -> None:
    with pytest.raises(ValueError, match="listThings"):
        include_public(FastAPI(), _router("/api/v1/things", "listThings"))


def test_req_au_011_router_added_without_helper_makes_create_app_fail(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_include_public = main.include_public

    def include_public_and_a_rogue_router(app: FastAPI, router: APIRouter) -> None:
        real_include_public(app, router)
        app.include_router(_router("/api/v1/rogue", "getRogue"))

    monkeypatch.setattr(main, "include_public", include_public_and_a_rogue_router)
    with pytest.raises(RuntimeError, match="/api/v1/rogue"):
        main.create_app(make_settings())


@pytest.mark.parametrize("dummy_jobs_enabled", [True, False])
def test_req_au_011_every_api_route_of_the_app_is_protected_or_public(
    dummy_jobs_enabled: bool,
) -> None:
    assert_all_routes_protected(
        main.create_app(make_settings(dummy_jobs_enabled=dummy_jobs_enabled))
    )


def test_req_au_012_public_operation_ids_are_exactly_get_health_and_sign_in() -> None:
    assert PUBLIC_OPERATION_IDS == {"getHealth", "signIn"}
    assert isinstance(PUBLIC_OPERATION_IDS, frozenset)
