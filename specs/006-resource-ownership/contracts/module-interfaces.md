# Module Interfaces: Resource Ownership

**Feature**: [../spec.md](../spec.md) | **Plan**: [../plan.md](../plan.md)

Changes to the public surface (`__init__.py`, `schemas.py`, `router.py`) of the backend
modules. Everything else stays in `internal/` (ADR-006). The layers do not change:
`simulation_setup` and `materials` already sit above `identity` and may import its public
surface.

## `identity` (PR 1)

New public functions, exported from `febio_platform/identity/__init__.py`:

```python
def display_names(account_ids: Collection[UUID]) -> dict[UUID, str]:
    """Display names of the given accounts, active or not. Unknown IDs are absent.
    One query. Used by features to show an owner (REQ-OW-013)."""

class AccountRef(BaseModel):  # frozen, like CurrentAccount
    account_id: UUID
    is_active: bool

def find_account(sign_in_name: str) -> AccountRef:
    """The account with this sign-in name, normalised as for sign-in (spec 004).
    Raises AccountNotFound. Used by the transfer command (REQ-OW-040, REQ-OW-042)."""
```

`AccountRef` is in `identity/schemas.py`. Neither function returns a sign-in name.

## `simulation_setup`

### Service functions (PR 1)

Every public service function that **changes** a setup gains a keyword-only `actor: UUID`
and raises `NotSetupOwner` after `SetupNotFound`, `PartNotFound` and `ContactNotFound`, and
before any other error:

`rename_setup`, `delete_setup`, `start_geometry_upload`, `dismiss_failed_import`,
`update_part`, `assign_material`, `remove_material`, `set_fixation`, `remove_fixation`,
`set_movement`, `remove_movement`, `set_force`, `remove_force`, `create_contact`,
`update_contact`, `delete_contact`.

`create_setup(name, *, actor)` and `duplicate_setup(setup_id, name, *, actor)` record `actor`
as the owner of the new setup. They never raise `NotSetupOwner`.

`get_setup(setup_id, *, viewer)`, `list_setups(*, viewer)` and
`get_readiness(setup_id, *, viewer)` take the signed-in account only to compute `may_change`.

New error in `simulation_setup/internal/errors.py`, mapped to 403 in `router.py`:

```python
class NotSetupOwner(Exception):
    """The actor does not own the setup (REQ-OW-021, REQ-OW-022)."""
```

### Repository (internal)

```python
def lock_setup_for_change(session: Session, setup_id: UUID, actor: UUID) -> Setup:
    """Lock the row (REQ-SI-096); raise SetupNotFound, then NotSetupOwner (REQ-OW-024).
    Functions that change a part or contact look the part or contact up between
    lock_setup and check_owner, so that "not found" comes first (REQ-OW-023)."""
```

It is built from `lock_setup` (unchanged, still used by duplicate and the import job) and
`check_owner(setup, actor)`, which logs `ownership_refused` and raises.

### Transfer (PR 1, used only by `app.ownership`)

```python
def transfer_setups(
    *, session: Session, to: UUID, source: OwnerSource
) -> int:
    """Set owner_id = to on the selected setups and return how many changed."""
```

`OwnerSource` is defined in `core` (`core/ownership.py`), because both feature modules and
`app` use it and no feature may import another's types:

```python
@dataclass(frozen=True)
class FromAccount:  account_id: UUID
@dataclass(frozen=True)
class Unowned: ...
@dataclass(frozen=True)
class SingleItem:   item_id: UUID
OwnerSource = FromAccount | Unowned | SingleItem
```

For `SingleItem`, `transfer_setups` returns 0 when the ID is not a setup.

### Schemas (PR 1)

`SetupSummary` and `SetupDetail` gain `owner_display_name: str | None` and
`may_change: bool` ([openapi.yaml](openapi.yaml), `OwnershipFields`).

## `materials` (PR 2)

The same pattern as `simulation_setup`:

- `update_material(material_id, data, *, actor)` and `delete_material(material_id, *, actor)`
  raise `NotMaterialOwner` after `MaterialNotFound` and `MaterialReadOnly`. A predefined
  material keeps answering with the read-only message of REQ-SI-037 (acceptance scenario 1.6).
- `create_material(data, *, actor)` and `copy_material(material_id, *, actor)` record the
  owner.
- `list_materials(*, viewer)` and `get_material(material_id, *, viewer)` compute `may_change`.
- `transfer_materials(*, session, to, source) -> int`: excludes predefined materials. Raises
  `MaterialReadOnly` when a `SingleItem` names one (REQ-OW-043).
- `MaterialView` gains `owner_display_name` and `may_change`.
- New exports: `NotMaterialOwner`, `transfer_materials`.

`material_versions` is unchanged: assigning someone else's material to your own setup is
allowed (REQ-OW-012).

## `app`

- `app/ownership.py` (new, PR 1): the transfer command, see
  [ownership-cli.md](ownership-cli.md).
- No change to `create_app`: no router is added.

## Import-linter and architecture tests

- `core/ownership.py` imports nothing from features (layers contract, unchanged).
- No new module, so `MODULES` and the `forbidden` contracts are unchanged.
