"""Exceptions of the materials module (re-exported publicly)."""


class MaterialNotFound(LookupError):
    """No material with this ID exists."""


class MaterialReadOnly(PermissionError):
    """The material is predefined and cannot be changed or deleted (REQ-SI-037)."""


class MaterialNameTaken(ValueError):
    """Another material already has this name, ignoring letter case (REQ-SI-035)."""
