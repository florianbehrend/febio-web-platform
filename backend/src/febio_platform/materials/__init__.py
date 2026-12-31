"""Materials: the material library (spec 003, user story 2; ownership spec 006).

Public API (``specs/003-simulation-input-setup/contracts/module-interfaces.md``):

- :func:`list_materials`, :func:`get_material`, :func:`create_material`,
  :func:`update_material`, :func:`delete_material`, :func:`copy_material`;
- every user reads and copies every material; only the owner changes or deletes a user
  material (``NotMaterialOwner``); predefined materials have no owner (spec 006);
- :func:`transfer_materials` gives user materials another owner inside the caller's
  transaction;
- :func:`material_versions` tells callers whether a copy they hold is older than the library;
- :func:`estimate_neo_hooke_from_shore_a`, the fixed hardness formula of research R12;
- :func:`material_warnings`, the warnings about valid values worth a second look (REQ-SI-108);
- ``STEEL_ID`` and ``RUBBER_50_SHORE_A_ID``, the fixed IDs of the predefined materials;
- ``router`` serves ``/api/v1/materials``.

The schemas are in :mod:`febio_platform.materials.schemas`. This module imports no other
feature module. Everything in ``internal/`` is private (ADR-006).
"""

from febio_platform.materials.internal.errors import (
    MaterialNameTaken,
    MaterialNotFound,
    MaterialReadOnly,
    NotMaterialOwner,
)
from febio_platform.materials.internal.hardness import estimate_neo_hooke_from_shore_a
from febio_platform.materials.internal.models import RUBBER_50_SHORE_A_ID, STEEL_ID
from febio_platform.materials.internal.service import (
    copy_material,
    count_materials,
    create_material,
    delete_material,
    get_material,
    list_materials,
    material_owner_counts,
    material_owner_state,
    material_versions,
    transfer_materials,
    update_material,
)
from febio_platform.materials.internal.warnings import material_warnings
from febio_platform.materials.router import router

__all__ = [
    "RUBBER_50_SHORE_A_ID",
    "STEEL_ID",
    "MaterialNameTaken",
    "MaterialNotFound",
    "MaterialReadOnly",
    "NotMaterialOwner",
    "copy_material",
    "create_material",
    "delete_material",
    "estimate_neo_hooke_from_shore_a",
    "get_material",
    "list_materials",
    "material_versions",
    "material_warnings",
    "router",
    "transfer_materials",
    "count_materials",
    "material_owner_counts",
    "material_owner_state",
    "update_material",
]
