"""Exceptions of the simulation_setup module."""


class SetupNotFound(LookupError):
    """No setup with this ID exists."""


class PartNotFound(LookupError):
    """The setup has no part with this ID."""


class UploadConflict(Exception):
    """The upload is refused in the setup's current state (REQ-SI-018). Readable message."""


class PartNameTaken(ValueError):
    """Another part of the setup already has this name (REQ-SI-023)."""


class MaterialUnknown(LookupError):
    """The material to assign is not in the library (REQ-SI-045)."""
