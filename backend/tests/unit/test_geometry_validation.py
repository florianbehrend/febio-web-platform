"""US1 upload checks that need no parsing (REQ-SI-010 to REQ-SI-012, REQ-SI-017)."""

from pathlib import Path

import pytest

from febio_platform.geometry.internal.errors import UnsupportedFormat
from febio_platform.geometry.internal.validation import (
    SNIFF_BYTES,
    display_filename,
    format_for_filename,
    sniff_format,
)
from febio_platform.geometry.schemas import GeometryFormat


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("part.stp", GeometryFormat.STEP),
        ("part.step", GeometryFormat.STEP),
        ("PART.STEP", GeometryFormat.STEP),
        ("part.Stp", GeometryFormat.STEP),
        ("part.igs", GeometryFormat.IGES),
        ("part.iges", GeometryFormat.IGES),
        ("My Part.IGES", GeometryFormat.IGES),
        ("archive.tar.step", GeometryFormat.STEP),
    ],
)
def test_req_si_010_supported_extensions_in_any_letter_case(
    name: str, expected: GeometryFormat
) -> None:
    assert format_for_filename(name) is expected


@pytest.mark.parametrize("name", ["part.x_t", "part.stl", "part", "step", ".step.txt", ""])
def test_req_si_011_other_extensions_are_rejected_naming_the_formats(name: str) -> None:
    with pytest.raises(UnsupportedFormat) as exc:
        format_for_filename(name)
    assert "STEP" in str(exc.value)
    assert "IGES" in str(exc.value)


@pytest.mark.parametrize(
    "head",
    [
        b"ISO-10303-21;\nHEADER;",
        b"\xef\xbb\xbfISO-10303-21;\nHEADER;",
        b"  \r\n\tISO-10303-21;\nHEADER;",
    ],
)
def test_req_si_012_step_signature(head: bytes) -> None:
    assert sniff_format(head) is GeometryFormat.STEP


def test_req_si_012_iges_signature() -> None:
    line = b"start section".ljust(72) + b"S      1\n"
    assert len(line) == 81
    assert sniff_format(line + b"1H,,1H;,".ljust(72) + b"G      1\n") is GeometryFormat.IGES
    assert sniff_format(line.replace(b"\n", b"\r\n")) is GeometryFormat.IGES


@pytest.mark.parametrize(
    "head",
    [
        b"",
        b"hello",
        b"ISO-10303-22;",
        b"start section".ljust(72) + b"G      1\n",  # wrong section letter
        b"start section".ljust(60) + b"S      1\n",  # not an 80-column record
        b"**PARASOLID",
    ],
)
def test_req_si_012_other_content_is_no_known_format(head: bytes) -> None:
    assert sniff_format(head) is None


def test_req_si_012_generated_files_are_recognised(geometry_fixtures: Path) -> None:
    def head(name: str) -> bytes:
        return (geometry_fixtures / name).read_bytes()[:SNIFF_BYTES]

    assert sniff_format(head("assembly.step")) is GeometryFormat.STEP
    assert sniff_format(head("assembly.iges")) is GeometryFormat.IGES
    assert sniff_format(head("not_step_content.stp")) is None
    # STEP content under an IGES name is a mismatch for the caller to report.
    assert sniff_format(head("assembly.step")) is not format_for_filename("renamed.igs")


def test_req_si_017_display_filename_is_plain_text() -> None:
    assert display_filename("../../etc/passwd.step") == "passwd.step"
    assert display_filename("C:\\models\\ring.stp") == "ring.stp"
    assert display_filename("ri\x00ng\n\t.stp") == "ring.stp"
    assert display_filename("  seal v2.step ") == "seal v2.step"
    assert len(display_filename("a" * 300 + ".step")) == 255
    assert display_filename("\x00/") == "unnamed"
