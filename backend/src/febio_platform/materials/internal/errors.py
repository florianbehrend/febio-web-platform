"""Exceptions of the materials module (re-exported publicly)."""

READ_ONLY_MESSAGE = (
    "Predefined materials cannot be changed or deleted. Make a copy and change the copy."
)


class MaterialNotFound(LookupError):
    """No material with this ID exists."""


class MaterialReadOnly(PermissionError):
    """The material is predefined and cannot be changed or deleted (REQ-SI-037)."""


class MaterialNameTaken(ValueError):
    """Another material already has this name, ignoring letter case (REQ-SI-035)."""


class NotMaterialOwner(Exception):
    """The actor does not own the material (REQ-OW-020, REQ-OW-022)."""
