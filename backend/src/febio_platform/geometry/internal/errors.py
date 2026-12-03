"""Exceptions of the geometry module (re-exported publicly)."""


class GeometryError(Exception):
    """Base class; the message is readable and safe to show to the user."""


class UnsupportedFormat(GeometryError):
    """The file extension is not a supported format (REQ-SI-011)."""


class ContentMismatch(GeometryError):
    """The file content does not match the format of its extension (REQ-SI-012)."""


class FileTooLarge(GeometryError):
    """The file is larger than the limit (REQ-SI-013)."""

    def __init__(self, max_bytes: int) -> None:
        super().__init__(f"The file is larger than the limit of {max_bytes} bytes.")
        self.max_bytes = max_bytes


class EmptyFile(GeometryError):
    """The file has no content (REQ-SI-013)."""

    def __init__(self) -> None:
        super().__init__("The file is empty.")


class GeometryNotFound(LookupError):
    """No geometry with this ID exists, or it is not ready."""


class GeometryInUse(GeometryError):
    """A setup still references the geometry, so it was not deleted."""


class GeometryImportError(GeometryError):
    """Reading the file failed; the message says why in plain words (REQ-SI-016)."""
