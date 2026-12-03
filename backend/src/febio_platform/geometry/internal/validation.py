"""Upload checks that need no parsing (REQ-SI-010 to REQ-SI-012, REQ-SI-017; research R4)."""

import re
from pathlib import PurePosixPath

from febio_platform.geometry.internal.errors import UnsupportedFormat
from febio_platform.geometry.schemas import GeometryFormat

SUPPORTED_EXTENSIONS: dict[str, GeometryFormat] = {
    ".stp": GeometryFormat.STEP,
    ".step": GeometryFormat.STEP,
    ".igs": GeometryFormat.IGES,
    ".iges": GeometryFormat.IGES,
}

#: How many leading bytes :func:`sniff_format` needs.
SNIFF_BYTES = 512

FORMAT_LABELS = {GeometryFormat.STEP: "STEP", GeometryFormat.IGES: "IGES"}
SUPPORTED_FORMATS_TEXT = "STEP (.stp, .step) and IGES (.igs, .iges)"

MAX_DISPLAY_FILENAME_LENGTH = 255

_STEP_SIGNATURE = b"ISO-10303-21;"
_UTF8_BOM = b"\xef\xbb\xbf"
_CONTROL_CHARACTERS = re.compile(r"[\x00-\x1f\x7f-\x9f]")


def format_for_filename(name: str) -> GeometryFormat:
    """Return the format the extension stands for, in any letter case (REQ-SI-010)."""
    suffix = PurePosixPath(name.replace("\\", "/")).suffix.lower()
    try:
        return SUPPORTED_EXTENSIONS[suffix]
    except KeyError:
        raise UnsupportedFormat(
            f"This file type is not supported. Supported formats are {SUPPORTED_FORMATS_TEXT}. "
            "Export the model as STEP from your CAD program."
        ) from None


def sniff_format(first_bytes: bytes) -> GeometryFormat | None:
    """Recognise STEP or IGES from the start of a file without parsing it (REQ-SI-012)."""
    head = first_bytes.removeprefix(_UTF8_BOM).lstrip()
    if head.startswith(_STEP_SIGNATURE):
        return GeometryFormat.STEP
    # IGES: fixed 80-column records; column 73 of the first one is the section letter "S".
    first_line = first_bytes.split(b"\n", 1)[0].rstrip(b"\r")
    if len(first_line) == 80 and first_line[72:73] == b"S":
        return GeometryFormat.IGES
    return None


def display_filename(name: str) -> str:
    """The uploaded name as plain display text: no path, no control characters (REQ-SI-017)."""
    base = name.replace("\\", "/").rsplit("/", 1)[-1]
    cleaned = _CONTROL_CHARACTERS.sub("", base).strip()
    return cleaned[:MAX_DISPLAY_FILENAME_LENGTH] or "unnamed"
