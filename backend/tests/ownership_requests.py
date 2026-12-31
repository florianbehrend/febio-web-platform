"""Every API operation that changes a setup, a material or a group, with a valid request and the
answer each kind of caller gets (spec 006; spec 011, research R12).

Shared by the coverage contract test (REQ-OW-061, REQ-GR-122, no database) and the enforcement
integration tests (REQ-GR-120, REQ-GR-121). A new write operation under ``/api/v1/setups``,
``/api/v1/materials`` or ``/api/v1/groups`` needs an entry in ``ITEM_WRITE_REQUESTS`` or
``GROUP_WRITE_REQUESTS``, or in ``OPEN_TO_EVERY_USER`` (only by changing the spec); the contract
test fails and names it otherwise. An entry that needs no version of the item says so with
``needs_version=False`` (REQ-GR-123).

Path placeholders of setup requests are filled from the setup the integration test builds
(``owned_setup`` in ``tests/integration/conftest.py``): three parts with materials (ready for
meshing); ``part_id`` is fixed in x, y and z, ``other_part_id`` moves -4 mm in y,
``third_part_id`` has a force; one contact between ``part_id`` and ``other_part_id`` is
``contact_id``. ``group_id`` is "O-ring team", which the setup is shared with. Material requests
use ``material_id`` from ``owned_material``. Group requests act on "O-ring team": ``member_id``
is a plain member who sends none of them, ``new_member_id`` is not in the group.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from febio_platform.materials import STEEL_ID

#: Operations every signed-in user may call; the new item belongs to the caller (REQ-OW-061,
#: REQ-GR-122).
OPEN_TO_EVERY_USER = frozenset(
    {
        "createMaterial",
        "copyMaterial",
        "estimateNeoHookeFromHardness",
        "createSetup",
        "duplicateSetup",
        "createGroup",
    }
)


class Caller(StrEnum):
    """Who changes an item, seen from the item (REQ-GR-120)."""

    OWNER = "owner"
    #: Member of a group the item is shared with.
    MEMBER = "member"
    #: In no group.
    OUTSIDER = "outsider"
    #: Member of a group the item is not shared with.
    OTHER_GROUP_MEMBER = "other_group_member"


class GroupCaller(StrEnum):
    """Who changes a group (REQ-GR-121)."""

    MANAGER = "manager"
    MEMBER = "member"
    NON_MEMBER = "non_member"


def _members_too(success: int) -> dict[Caller, int]:
    """A change of an input: the owner and the members may make it (REQ-GR-030)."""
    return {
        Caller.OWNER: success,
        Caller.MEMBER: success,
        Caller.OUTSIDER: 403,
        Caller.OTHER_GROUP_MEMBER: 403,
    }


def _owner_only(success: int) -> dict[Caller, int]:
    """Deleting and sharing stay with the owner (REQ-GR-031, REQ-GR-032)."""
    return {**_members_too(success), Caller.MEMBER: 403}


#: Materials cannot be shared yet, so nobody is a member of one (spec 011, PR 3).
_MATERIAL_OWNER = {Caller.OWNER: 200, Caller.OUTSIDER: 403}


@dataclass(frozen=True)
class ItemWriteRequest:
    """A valid request that changes an item, and the answer for each caller."""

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
    #: The declared status for each caller (REQ-GR-120).
    expect: Mapping[Caller, int] = field(default_factory=lambda: _members_too(200))

    def url(self, ids: dict[str, str]) -> str:
        return self.path.format(**ids)


@dataclass(frozen=True)
class GroupWriteRequest:
    """A valid request that changes a group, and the answer for each caller (REQ-GR-121)."""

    method: str
    path: str
    expect: Mapping[GroupCaller, int]
    json: dict[str, Any] | None = None


_SETUP = "/api/v1/setups/{setup_id}"
_PART = _SETUP + "/parts/{part_id}"
_MATERIAL = "/api/v1/materials/{material_id}"

ITEM_WRITE_REQUESTS: dict[str, ItemWriteRequest] = {
    "renameSetup": ItemWriteRequest("PATCH", _SETUP, json={"name": "Renamed setup"}),
    "deleteSetup": ItemWriteRequest("DELETE", _SETUP, expect=_owner_only(204)),
    "uploadSetupGeometry": ItemWriteRequest(
        "POST",
        _SETUP + "/geometry",
        params={"replace": "true"},
        upload=True,
        expect=_members_too(202),
    ),
    "dismissGeometryImport": ItemWriteRequest("DELETE", _SETUP + "/geometry-import"),
    "updatePart": ItemWriteRequest("PATCH", _PART, json={"name": "Renamed part"}),
    "assignPartMaterial": ItemWriteRequest(
        "PUT", _PART + "/material", json={"material_id": str(STEEL_ID)}
    ),
    "removePartMaterial": ItemWriteRequest("DELETE", _PART + "/material"),
    "setPartFixation": ItemWriteRequest(
        "PUT", _PART + "/fixation", json={"x": True, "y": False, "z": True}
    ),
    "removePartFixation": ItemWriteRequest("DELETE", _PART + "/fixation"),
    "setPartMovement": ItemWriteRequest(
        "PUT",
        _SETUP + "/parts/{other_part_id}/movement",
        json={"dx_mm": 0, "dy_mm": -3.5, "dz_mm": 0},
    ),
    "removePartMovement": ItemWriteRequest("DELETE", _SETUP + "/parts/{other_part_id}/movement"),
    "setPartForce": ItemWriteRequest(
        "PUT",
        _SETUP + "/parts/{third_part_id}/force",
        json={"fx_n": 0, "fy_n": -2.0, "fz_n": 0},
    ),
    "removePartForce": ItemWriteRequest("DELETE", _SETUP + "/parts/{third_part_id}/force"),
    "createContact": ItemWriteRequest(
        "POST",
        _SETUP + "/contacts",
        json={
            "part_a_id": "{other_part_id}",
            "part_b_id": "{third_part_id}",
            "friction_coefficient": 0.1,
        },
        expect=_members_too(201),
    ),
    "updateContact": ItemWriteRequest(
        "PATCH", _SETUP + "/contacts/{contact_id}", json={"friction_coefficient": 0.2}
    ),
    "deleteContact": ItemWriteRequest(
        "DELETE", _SETUP + "/contacts/{contact_id}", expect=_members_too(204)
    ),
    "startSetupMesh": ItemWriteRequest(
        "POST", _SETUP + "/mesh", needs_version=False, expect=_members_too(202)
    ),
    "deleteSetupMesh": ItemWriteRequest(
        "DELETE", _SETUP + "/mesh", needs_version=False, expect=_members_too(204)
    ),
    "dismissSetupMeshFailure": ItemWriteRequest(
        "DELETE", _SETUP + "/mesh/failure", needs_version=False, expect=_members_too(204)
    ),
    "shareSetup": ItemWriteRequest(
        "PUT", _SETUP + "/shares/{group_id}", needs_version=False, expect=_owner_only(204)
    ),
    "unshareSetup": ItemWriteRequest(
        "DELETE", _SETUP + "/shares/{group_id}", needs_version=False, expect=_owner_only(204)
    ),
    "updateMaterial": ItemWriteRequest(
        "PUT",
        _MATERIAL,
        json={
            "name": "Renamed material",
            "model": "neo_hooke",
            "density_kg_m3": 1250,
            "parameters": {"c10_mpa": 0.92, "bulk_modulus_mpa": 183.0},
        },
        item_kind="material",
        expect=_MATERIAL_OWNER,
    ),
    "deleteMaterial": ItemWriteRequest(
        "DELETE", _MATERIAL, item_kind="material", expect={**_MATERIAL_OWNER, Caller.OWNER: 204}
    ),
}


_GROUP = "/api/v1/groups/{group_id}"


def _managers_only(success: int) -> dict[GroupCaller, int]:
    return {
        GroupCaller.MANAGER: success,
        GroupCaller.MEMBER: 403,
        GroupCaller.NON_MEMBER: 403,
    }


#: Leaving a group is ``removeGroupMember`` with the caller's own ID; every member may do that
#: (REQ-GR-006, tests/integration/test_groups.py).
GROUP_WRITE_REQUESTS: dict[str, GroupWriteRequest] = {
    "renameGroup": GroupWriteRequest(
        "PATCH", _GROUP, _managers_only(200), json={"name": "Renamed team"}
    ),
    "deleteGroup": GroupWriteRequest("DELETE", _GROUP, _managers_only(204)),
    "addGroupMember": GroupWriteRequest(
        "PUT", _GROUP + "/members/{new_member_id}", _managers_only(200)
    ),
    "setGroupManager": GroupWriteRequest(
        "PATCH", _GROUP + "/members/{member_id}", _managers_only(200), json={"manager": True}
    ),
    "removeGroupMember": GroupWriteRequest(
        "DELETE", _GROUP + "/members/{member_id}", _managers_only(204)
    ),
}


def item_writes(item_kind: str) -> list[str]:
    """The operations that change an item of this kind, sorted."""
    return sorted(
        operation_id
        for operation_id, request in ITEM_WRITE_REQUESTS.items()
        if request.item_kind == item_kind
    )


def needing_version(item_kind: str, needs_version: bool = True) -> list[str]:
    """The operations on an item of this kind that do, or do not, name its version, sorted."""
    return [
        operation_id
        for operation_id in item_writes(item_kind)
        if ITEM_WRITE_REQUESTS[operation_id].needs_version is needs_version
    ]


def fill(value: Any, ids: dict[str, str]) -> Any:
    """``value`` with ``{placeholder}`` strings replaced from ``ids``, recursively."""
    if isinstance(value, str):
        return value.format(**ids)
    if isinstance(value, dict):
        return {key: fill(item, ids) for key, item in value.items()}
    return value
