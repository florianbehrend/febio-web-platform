"""Exceptions of the geometry module.

The ``GeometryError`` classes are re-exported publicly. The ``KernelError`` classes are raised
by ``cad_kernel`` and stay inside the module; they live here so that code and tests can name
them without loading the CAD kernel.
"""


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


# ------------------------------------------------------------ raised by the CAD kernel


class KernelError(Exception):
    """The file cannot be imported. The message is readable; ``reason`` is a log code."""

    reason = "internal"


class UnreadableFileError(KernelError):
    """The kernel could not read the file at all (REQ-SI-016)."""

    reason = "unreadable"

    def __init__(self, format_label: str) -> None:
        super().__init__(
            f"The file could not be read as a {format_label} file. "
            "Export the model again from your CAD program and upload it."
        )


class NoSolidsError(KernelError):
    """The file holds no solid body (REQ-SI-016)."""

    reason = "no_solids"

    def __init__(self) -> None:
        super().__init__(
            "The file contains no solid parts. Export the model as solid bodies, "
            "not as single surfaces, and upload it again."
        )


class OpenSurfacesError(KernelError):
    """Some surfaces belong to no closed part, so a part would be lost (REQ-SI-028)."""

    reason = "open_surfaces"

    def __init__(self) -> None:
        super().__init__(
            "The file contains surfaces that do not form a closed part. Export the model "
            "as solid bodies, preferably as a STEP file, and upload it again."
        )


class NoDisplayMeshError(KernelError):
    """A part could not be triangulated for the preview."""

    def __init__(self) -> None:
        super().__init__("A part of the model could not be prepared for display.")


class AnalysisFailed(KernelError):
    """Revolution analysis could not finish; this is not a finding about the part."""

    reason = "analysis_failed"


class DegeneratePartError(KernelError):
    """A solid in the file encloses no volume, so it cannot be a part."""

    reason = "degenerate_part"

    def __init__(self) -> None:
        super().__init__(
            "A part in the file has no volume. Check the model in your CAD program, "
            "export it again and upload it."
        )
