"""Exceptions of the simulation_setup module."""


class SetupNotFound(LookupError):
    """No setup with this ID exists."""


class PartNotFound(LookupError):
    """The setup has no part with this ID."""


class UploadConflict(Exception):
    """The upload is refused in the setup's current state (REQ-SI-018). Readable message."""


class DuplicateConflict(Exception):
    """The setup cannot be duplicated in its current state (REQ-SI-008). Readable message."""


class DismissConflict(Exception):
    """The upload cannot be dismissed while it is processed (REQ-SI-106). Readable message."""


class PartNameTaken(ValueError):
    """Another part of the setup already has this name (REQ-SI-023)."""


class MeshSizeTooLarge(ValueError):
    """The mesh size is larger than the part's largest dimension (REQ-SI-072). Readable message."""


class MaterialUnknown(LookupError):
    """The material to assign is not in the library (REQ-SI-045)."""


class LoadConflict(Exception):
    """A direction would be both fixed and moved (REQ-SI-054). Readable message."""


class ContactNotFound(LookupError):
    """The setup has no contact with this ID."""


class ContactExists(Exception):
    """The two parts already have a contact (REQ-SI-061)."""


class ContactPartUnknown(LookupError):
    """A part of a new contact does not belong to the setup (REQ-SI-061)."""

    def __init__(self, fields: list[str]) -> None:
        super().__init__(", ".join(fields))
        #: The input fields that name a part of another setup or no part at all.
        self.fields = fields


class NotSetupOwner(Exception):
    """The actor may not change the setup (REQ-OW-021, REQ-OW-022).

    For someone who is neither the owner nor a member of a group the setup is shared with
    (spec 011, REQ-GR-033). A member who tries what only the owner may do gets
    ``core.ownership.OwnerOnlyAction``.
    """


class NotOwnersGroup(Exception):
    """The owner is not a member of the group to share with (REQ-GR-021)."""


class ShareNeedsOwner(Exception):
    """A setup without an owner cannot be shared (REQ-GR-023)."""
