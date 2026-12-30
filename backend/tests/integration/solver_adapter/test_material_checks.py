"""REQ-RN-002: the meaning of FEBio's material parameters, checked in FEBio (research R11).

One hex8 unit cube, stretched along x with symmetry on three faces (uniaxial stress), written
with ``write_model`` and solved with ``FebioSolverAdapter``. The nominal stress P = J·σx/λ is
compared with the analytical response of an incompressible material,
P = 2 (λ − λ⁻²) (∂W/∂I1 + ∂W/∂I2 / λ), within 1 %. The bulk modulus is large enough that
compressibility changes P by far less than that. Linear elastic is checked at 0.1 % strain,
because FEBio treats it as Saint Venant–Kirchhoff at large strains (``materials.py``).

Needs FEBio: runs in the solver image (``tests/solver/run_in_solver_image.sh``), skipped
elsewhere.
"""

from __future__ import annotations

import os
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from febio_platform import solver_adapter as sa
from febio_platform.core.config import Settings

pytestmark = [pytest.mark.integration, pytest.mark.solver]

CUBE: tuple[sa.Vec3, ...] = (
    (0.0, 0.0, 0.0),
    (1.0, 0.0, 0.0),
    (1.0, 1.0, 0.0),
    (0.0, 1.0, 0.0),
    (0.0, 0.0, 1.0),
    (1.0, 0.0, 1.0),
    (1.0, 1.0, 1.0),
    (0.0, 1.0, 1.0),
)


def _settings() -> Settings:
    return Settings(solver_threads=1)  # type: ignore[call-arg]


@pytest.fixture(autouse=True)
def _needs_febio() -> None:
    if shutil.which(_settings().solver_executable) is None:
        if os.environ.get("SOLVER_TESTS_REQUIRED"):  # set by run_in_solver_image.sh
            pytest.fail("FEBio is not on PATH in the solver image")
        pytest.skip("FEBio is not installed here; run in the solver image")


def _faces(axis: int, value: float) -> tuple[int, ...]:
    return tuple(i for i, p in enumerate(CUBE) if p[axis] == value)


def _model(material: sa.Material, stretch: float) -> sa.ModelDescription:
    normals = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
    return sa.ModelDescription(
        title="material check",
        deformable_parts=(
            sa.DeformablePart(
                "cube",
                "cube",
                CUBE,
                (sa.ElementBlock("hex8", ((0, 1, 2, 3, 4, 5, 6, 7),)),),
                material,
            ),
        ),
        rigid_parts=(),
        symmetry_planes=tuple(
            sa.SymmetryPlane(f"sym_{'xyz'[k]}", "cube", _faces(k, 0.0), (), normals[k])
            for k in range(3)
        ),
        nodal_displacements=(
            sa.NodalDisplacement("pull", "cube", _faces(0, 1.0), (stretch - 1, 0.0, 0.0), "ramp"),
        ),
        load_curves=(sa.LoadCurve("ramp", ((0.0, 0.0), (1.0, 1.0))),),
        steps=(sa.Step("stretch", 1.0, 10, 0.1, 0.1),),
        settings=sa.SolverSettings(),
        outputs=sa.OutputRequests.default(()),
    )


def _solve(model: sa.ModelDescription, model_dir: Path) -> tuple[float, float]:
    """σx and J of the element at the end of the run."""
    adapter = sa.FebioSolverAdapter(_settings())
    adapter.write_model(model, model_dir)
    # the check also logs the element's stress; the product's outputs are those of REQ-RN-066
    path = model_dir / "model.feb"
    root = ET.fromstring(path.read_bytes())  # noqa: S314 - our own output
    logfile = root.find("Output/logfile")
    assert logfile is not None
    ET.SubElement(logfile, "element_data", {"data": "sx;J", "file": "sx.txt", "delim": ","})
    path.write_bytes(ET.tostring(root, encoding="utf-8", xml_declaration=True))
    solver_input = adapter.prepare(model_dir, {"max_runtime_seconds": 120})
    result = adapter.wait(adapter.run(solver_input), poll_seconds=0.2)
    assert result.succeeded, result.log_excerpt
    last = (model_dir / "sx.txt").read_text().strip().splitlines()[-1]
    _, sx, j = last.split(",")
    return float(sx), float(j)


def _nominal(sx: float, j: float, stretch: float) -> float:
    return j * sx / stretch


def _incompressible(stretch: float, w1: float, w2: float = 0.0) -> float:
    return 2 * (stretch - stretch**-2) * (w1 + w2 / stretch)


def test_req_rn_002_single_element_linear_elastic(tmp_path: Path) -> None:
    stretch = 1.001
    material = sa.Material.from_stored(
        "linear_elastic", 7850, {"youngs_modulus_mpa": 1000.0, "poissons_ratio": 0.3}
    )
    sx, j = _solve(_model(material, stretch), tmp_path)
    assert _nominal(sx, j, stretch) == pytest.approx(1000.0 * (stretch - 1), rel=0.01)


def test_req_rn_002_single_element_neo_hooke(tmp_path: Path) -> None:
    stretch = 1.1
    c10 = 0.409
    material = sa.Material.from_stored(
        "neo_hooke", 1250, {"c10_mpa": c10, "bulk_modulus_mpa": 2000.0}
    )
    sx, j = _solve(_model(material, stretch), tmp_path)
    assert _nominal(sx, j, stretch) == pytest.approx(_incompressible(stretch, c10), rel=0.01)


def test_req_rn_002_single_element_mooney_rivlin(tmp_path: Path) -> None:
    stretch = 1.1
    c10, c01 = 0.3, 0.1
    material = sa.Material.from_stored(
        "mooney_rivlin", 1250, {"c10_mpa": c10, "c01_mpa": c01, "bulk_modulus_mpa": 2000.0}
    )
    sx, j = _solve(_model(material, stretch), tmp_path)
    assert _nominal(sx, j, stretch) == pytest.approx(_incompressible(stretch, c10, c01), rel=0.01)


def test_req_rn_002_single_element_yeoh(tmp_path: Path) -> None:
    stretch = 1.1
    c10, c20, c30 = 0.3901, -0.0048, 0.0015
    material = sa.Material.from_stored(
        "yeoh",
        1400,
        {"c10_mpa": c10, "c20_mpa": c20, "c30_mpa": c30, "bulk_modulus_mpa": 2000.0},
    )
    sx, j = _solve(_model(material, stretch), tmp_path)
    i1 = stretch**2 + 2 / stretch
    w1 = c10 + 2 * c20 * (i1 - 3) + 3 * c30 * (i1 - 3) ** 2
    assert _nominal(sx, j, stretch) == pytest.approx(_incompressible(stretch, w1), rel=0.01)
