"""Materials: the shared material library (predefined and user-defined materials).

Planned public API (spec 003, ``contracts/module-interfaces.md``): ``list_materials``,
``get_material``, ``create_material``, ``update_material``, ``delete_material``,
``copy_material``, ``material_versions``, ``estimate_neo_hooke_from_shore_a`` and ``router``
(``/api/v1/materials``).

No behaviour yet: this package reserves the module and its boundary; the library arrives with
user story 2 of spec 003. Public code goes in this package's `__init__.py`, `schemas.py` and
`router.py`; everything else goes in `internal/`, which other modules must not import
(ADR-006).
"""
