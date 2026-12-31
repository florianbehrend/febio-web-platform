"""Every write operation says which history entry it records (spec 014, REQ-CH-091, R12).

``tests/integration/test_history_per_operation.py`` then sends each request and compares.
"""

from dataclasses import replace

from tests.ownership_requests import (
    HISTORY_KINDS,
    OWNER_ONLY_REQUESTS,
    NoHistory,
    OwnerOnlyRequest,
    recording_history,
)


def undeclared(requests: dict[str, OwnerOnlyRequest]) -> list[str]:
    return sorted(
        operation_id
        for operation_id, request in requests.items()
        if request.item_kind in HISTORY_KINDS and not request.history
    )


def test_req_ch_091_every_item_write_request_declares_history() -> None:
    missing = undeclared(OWNER_ONLY_REQUESTS)
    assert not missing, (
        "These operations change a setup or material but do not declare history= in "
        f"tests/ownership_requests.py: {', '.join(missing)}"
    )


def test_req_ch_091_an_operation_without_a_declaration_is_named() -> None:
    requests = {"renameSetup": replace(OWNER_ONLY_REQUESTS["renameSetup"], history=None)}
    assert undeclared(requests) == ["renameSetup"]


def test_req_ch_016_only_operations_without_an_input_record_nothing() -> None:
    without = {
        operation_id
        for operation_id, request in OWNER_ONLY_REQUESTS.items()
        if isinstance(request.history, NoHistory)
    }
    assert without == {
        "deleteMaterial",
        "deleteSetup",
        "startSetupMesh",
        "deleteSetupMesh",
        "dismissSetupMeshFailure",
    }
    always = {o for o in recording_history("setup") if OWNER_ONLY_REQUESTS[o].always_records}
    assert always == {"uploadSetupGeometry"}  # REQ-CH-013
