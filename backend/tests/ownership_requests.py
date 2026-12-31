"""Every API operation that changes a setup or material, and a valid request for each (spec 006).

Shared by the coverage contract test (REQ-OW-061, no database) and the enforcement integration
test (REQ-OW-060). A new write operation under ``/api/v1/setups`` or ``/api/v1/materials``
needs an entry in ``OPEN_TO_EVERY_USER`` (only by changing the spec) or ``OWNER_ONLY_REQUESTS``;
the contract test fails and names it otherwise (research R5). An entry that needs no version of
the item says so with ``needs_version=False`` (spec 011, REQ-GR-123). ``history=`` names the
inputs whose change it records in the item's history, or ``NoHistory`` with the reason (spec 014,
REQ-CH-091).

Path placeholders of setup requests are filled from the setup the integration test builds
(``owned_setup`` in ``tests/integration/conftest.py``): three parts with materials (ready for
meshing); ``part_id`` is fixed in x, y and z, ``other_part_id`` moves -4 mm in y,
``third_part_id`` has a force; one contact between ``part_id`` and ``other_part_id`` is
``contact_id``. Material requests use ``material_id`` from ``owned_material``.
"""

from dataclasses import dataclass, field
from typing import Any

from febio_platform.materials import RUBBER_50_SHORE_A_ID

#: Operations every signed-in user may call; the new item belongs to the caller (REQ-OW-061).
OPEN_TO_EVERY_USER = frozenset(
    {
        "createMaterial",
        "copyMaterial",
        "estimateNeoHookeFromHardness",
        "createSetup",
        "duplicateSetup",
    }
)


#: The kinds of item that have a history (spec 014).
HISTORY_KINDS = ("setup", "material")


@dataclass(frozen=True)
class NoHistory:
    """The operation records no entry, for this reason."""

    reason: str


#: REQ-CH-016: the mesh is not an input of the setup.
_NOT_AN_INPUT = NoHistory("changes no input of the setup (REQ-CH-016)")


@dataclass(frozen=True)
class OwnerOnlyRequest:
    """A request that the item's owner may send and that succeeds for the owner."""

    method: str
    path: str
    json: dict[str, Any] | None = None
    params: dict[str, str] = field(default_factory=dict)
    #: Send ``assembly.step`` as the multipart field ``file``.
    upload: bool = False
    #: The kind of item the request changes, as in the ``ownership_refused`` event.
    item_kind: str = "setup"
    #: The request names the version of the item in ``If-Match`` (spec 011, REQ-GR-052).
    #: ``False`` only for the operations of REQ-GR-054, which change none of its inputs.
    needs_version: bool = True
    #: The field codes that the call records in one entry (spec 014, data-model.md).
    history: frozenset[str] | NoHistory | None = None
    #: The call records every accepted request, also with the same values (REQ-CH-013).
    always_records: bool = False

    def url(self, ids: dict[str, str]) -> str:
        return self.path.format(**ids)


_SETUP = "/api/v1/setups/{setup_id}"
_PART = _SETUP + "/parts/{part_id}"
_MATERIAL = "/api/v1/materials/{material_id}"

OWNER_ONLY_REQUESTS: dict[str, OwnerOnlyRequest] = {
    "renameSetup": OwnerOnlyRequest(
        "PATCH", _SETUP, json={"name": "Renamed setup"}, history=frozenset({"setup.name"})
    ),
    "deleteSetup": OwnerOnlyRequest(
        "DELETE", _SETUP, history=NoHistory("the history is deleted with the setup (REQ-CH-061)")
    ),
    "uploadSetupGeometry": OwnerOnlyRequest(
        "POST",
        _SETUP + "/geometry",
        params={"replace": "true"},
        upload=True,
        history=frozenset({"geometry.pending_file"}),
        always_records=True,
    ),
    "dismissGeometryImport": OwnerOnlyRequest(
        "DELETE", _SETUP + "/geometry-import", history=frozenset({"geometry.pending_file"})
    ),
    "updatePart": OwnerOnlyRequest(
        "PATCH",
        _PART,
        json={"name": "Renamed part", "max_mesh_size_mm": 0.75},
        history=frozenset({"part.name", "part.mesh_size"}),
    ),
    "assignPartMaterial": OwnerOnlyRequest(
        "PUT",
        _PART + "/material",
        json={"material_id": str(RUBBER_50_SHORE_A_ID)},
        history=frozenset({"part.material"}),
    ),
    "removePartMaterial": OwnerOnlyRequest(
        "DELETE", _PART + "/material", history=frozenset({"part.material"})
    ),
    "setPartFixation": OwnerOnlyRequest(
        "PUT",
        _PART + "/fixation",
        json={"x": True, "y": False, "z": True},
        history=frozenset({"part.fixation"}),
    ),
    "removePartFixation": OwnerOnlyRequest(
        "DELETE", _PART + "/fixation", history=frozenset({"part.fixation"})
    ),
    "setPartMovement": OwnerOnlyRequest(
        "PUT",
        _SETUP + "/parts/{other_part_id}/movement",
        json={"dx_mm": 0, "dy_mm": -3.5, "dz_mm": 0},
        history=frozenset({"part.movement"}),
    ),
    "removePartMovement": OwnerOnlyRequest(
        "DELETE", _SETUP + "/parts/{other_part_id}/movement", history=frozenset({"part.movement"})
    ),
    "setPartForce": OwnerOnlyRequest(
        "PUT",
        _SETUP + "/parts/{third_part_id}/force",
        json={"fx_n": 0, "fy_n": -2.0, "fz_n": 0},
        history=frozenset({"part.force"}),
    ),
    "removePartForce": OwnerOnlyRequest(
        "DELETE", _SETUP + "/parts/{third_part_id}/force", history=frozenset({"part.force"})
    ),
    "createContact": OwnerOnlyRequest(
        "POST",
        _SETUP + "/contacts",
        json={
            "part_a_id": "{other_part_id}",
            "part_b_id": "{third_part_id}",
            "friction_coefficient": 0.1,
        },
        history=frozenset({"contact", "contact.friction"}),
    ),
    "updateContact": OwnerOnlyRequest(
        "PATCH",
        _SETUP + "/contacts/{contact_id}",
        json={"friction_coefficient": 0.2},
        history=frozenset({"contact.friction"}),
    ),
    "deleteContact": OwnerOnlyRequest(
        "DELETE", _SETUP + "/contacts/{contact_id}", history=frozenset({"contact"})
    ),
    "startSetupMesh": OwnerOnlyRequest(
        "POST", _SETUP + "/mesh", needs_version=False, history=_NOT_AN_INPUT
    ),
    "deleteSetupMesh": OwnerOnlyRequest(
        "DELETE", _SETUP + "/mesh", needs_version=False, history=_NOT_AN_INPUT
    ),
    "dismissSetupMeshFailure": OwnerOnlyRequest(
        "DELETE", _SETUP + "/mesh/failure", needs_version=False, history=_NOT_AN_INPUT
    ),
    "updateMaterial": OwnerOnlyRequest(
        "PUT",
        _MATERIAL,
        json={
            "name": "Renamed material",
            "model": "neo_hooke",
            "density_kg_m3": 1250,
            "parameters": {"c10_mpa": 0.92, "bulk_modulus_mpa": 183.0},
        },
        item_kind="material",
        history=frozenset({"material.name"}),
    ),
    "deleteMaterial": OwnerOnlyRequest(
        "DELETE",
        _MATERIAL,
        item_kind="material",
        history=NoHistory("the history is deleted with the material (REQ-CH-061)"),
    ),
}


def owner_only(item_kind: str) -> list[str]:
    """The owner-only operations that change an item of this kind, sorted."""
    return sorted(
        operation_id
        for operation_id, request in OWNER_ONLY_REQUESTS.items()
        if request.item_kind == item_kind
    )


def needing_version(item_kind: str, needs_version: bool = True) -> list[str]:
    """The operations on an item of this kind that do, or do not, name its version, sorted."""
    return [
        operation_id
        for operation_id in owner_only(item_kind)
        if OWNER_ONLY_REQUESTS[operation_id].needs_version is needs_version
    ]


def recording_history(item_kind: str) -> list[str]:
    """The operations on an item of this kind that record a history entry, sorted."""
    return [
        operation_id
        for operation_id in owner_only(item_kind)
        if not isinstance(OWNER_ONLY_REQUESTS[operation_id].history, NoHistory)
    ]


def fill(value: Any, ids: dict[str, str]) -> Any:
    """``value`` with ``{placeholder}`` strings replaced from ``ids``, recursively."""
    if isinstance(value, str):
        return value.format(**ids)
    if isinstance(value, dict):
        return {key: fill(item, ids) for key, item in value.items()}
    return value
