"""US1 initial part names (REQ-SI-020, REQ-SI-021, REQ-SI-023)."""

import pytest

from febio_platform.simulation_setup.internal.naming import (
    copy_name,
    format_limit_mm,
    initial_part_names,
    normalise_name,
)


def test_req_si_021_initial_names_are_distinct() -> None:
    names = initial_part_names(["Assembly", "Assembly", None, ""])
    assert names == ["Assembly", "Assembly (2)", "Part 3", "Part 4"]


def test_req_si_021_names_differ_ignoring_letter_case() -> None:
    names = initial_part_names(["Ring", "ring", "RING", "ring (2)"])
    assert len({name.lower() for name in names}) == 4
    assert names[0] == "Ring"


def test_req_si_021_names_from_the_provided_assembly() -> None:
    assert initial_part_names(["Assembly", "Assembly.2", "Assembly.3"]) == [
        "Assembly",
        "Assembly.2",
        "Assembly.3",
    ]


def test_req_si_021_long_and_untidy_source_names_fit_the_rules() -> None:
    names = initial_part_names(["  padded  ", "x" * 150, "x" * 150])
    assert names[0] == "padded"
    assert all(1 <= len(name) <= 100 for name in names)
    assert names[1] != names[2]


def test_req_si_023_normalise_name_trims_and_checks_length() -> None:
    assert normalise_name("  O-Ring ") == "O-Ring"
    assert normalise_name("x" * 100) == "x" * 100
    for bad in ("", "   ", "x" * 101):
        with pytest.raises(ValueError):
            normalise_name(bad)


def test_req_si_006_default_name_of_a_copy() -> None:
    assert copy_name("O-ring reference") == "O-ring reference copy"
    assert copy_name("O-ring reference copy") == "O-ring reference copy copy"


def test_req_si_006_a_copy_gets_a_name_that_is_not_in_use() -> None:
    taken = {"Seal", "Seal copy"}
    assert copy_name("Seal", taken) == "Seal copy 2"
    assert copy_name("Seal", {*taken, "Seal copy 2"}) == "Seal copy 3"
    assert copy_name("Other", taken) == "Other copy"
    long = copy_name("n" * 100, {"n" * 95 + " copy"})
    assert long == "n" * 93 + " copy 2" and len(long) == 100


def test_req_si_006_default_name_of_a_copy_is_always_a_valid_name() -> None:
    long = copy_name("n" * 100)
    assert long == "n" * 95 + " copy" and normalise_name(long) == long
    # No double space where the name is cut at a space.
    assert copy_name("n" * 94 + " tail") == "n" * 94 + " copy"


@pytest.mark.parametrize(
    ("extent", "shown"),
    [
        (17.9, "17.9"),
        (21.84, "21.84"),
        (4.0, "4"),
        # Never rounded up: the stated value must itself be accepted (review of pull request 37).
        (12.3456789, "12.3456"),
        (0.99999, "0.9999"),
        (1234.56789, "1234.5678"),
        # Smaller than the last shown digit: stated in full rather than as 0.
        (0.00004, "4e-05"),
    ],
)
def test_req_si_072_the_stated_mesh_limit_is_never_above_the_real_limit(
    extent: float, shown: str
) -> None:
    assert format_limit_mm(extent) == shown
    assert float(format_limit_mm(extent)) <= extent
