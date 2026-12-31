"""Writes the model of the contact fixture (spec 010, T031): no partner geometry.

A Yeoh block (1 × 1 × 1 mm, 2 × 2 × 2 hex8) pressed 0.05 mm by a rigid plate in step 1,
the plate then sliding 0.3 mm in step 2, friction 0.05. The plate's facet faces the block.
The output files next to this script come from running the written ``model.feb`` in the
solver image:

    python -m tests.fixtures.febio.contact.make_model OUT_DIR
    (cd OUT_DIR && febio4 -i model.feb -silent)
"""

import sys
from pathlib import Path

from febio_platform import solver_adapter as sa
from febio_platform.solver_adapter.internal.febio import writer


def _block() -> sa.DeformablePart:
    n = 3  # nodes per edge
    nodes = tuple((x / 2, y / 2, z / 2) for z in range(n) for y in range(n) for x in range(n))

    def node(x: int, y: int, z: int) -> int:
        return z * n * n + y * n + x

    hexes = tuple(
        (
            node(x, y, z),
            node(x + 1, y, z),
            node(x + 1, y + 1, z),
            node(x, y + 1, z),
            node(x, y, z + 1),
            node(x + 1, y, z + 1),
            node(x + 1, y + 1, z + 1),
            node(x, y + 1, z + 1),
        )
        for z in range(2)
        for y in range(2)
        for x in range(2)
    )
    material = sa.Material.from_stored(
        "yeoh",
        1400,
        {"c10_mpa": 0.3901, "c20_mpa": -0.0048, "c30_mpa": 0.0015, "bulk_modulus_mpa": 2000.0},
    )
    return sa.DeformablePart("block", "Block", nodes, (sa.ElementBlock("hex8", hexes),), material)


def contact_fixture_model() -> sa.ModelDescription:
    block = _block()
    n = 3
    top = tuple(
        (
            z * n * n + 2 * n + x,
            (z + 1) * n * n + 2 * n + x,
            (z + 1) * n * n + 2 * n + x + 1,
            z * n * n + 2 * n + x + 1,
        )
        for z in range(2)
        for x in range(2)
    )
    bottom = tuple(i for i, p in enumerate(block.nodes) if p[1] == 0.0)
    plate = sa.RigidPart(
        part_id="plate",
        name="Plate",
        nodes=((-1.0, 1.0, -1.0), (2.0, 1.0, -1.0), (2.0, 1.0, 2.0), (-1.0, 1.0, 2.0)),
        facets=((0, 1, 2, 3),),  # normal -y, towards the block
        centre_of_mass=(0.5, 1.5, 0.5),
        density_kg_m3=7850.0,
    )
    return sa.ModelDescription(
        title="contact fixture",
        deformable_parts=(block,),
        rigid_parts=(plate,),
        surfaces=(
            sa.Surface("block_top", "block", top),
            sa.Surface("plate_surface", "plate", plate.facets),
        ),
        symmetry_planes=(sa.SymmetryPlane("block_bottom", "block", bottom, (), (0.0, 1.0, 0.0)),),
        fixations=(sa.Fixation("plate", True, True, True),),
        rigid_motions=(
            sa.RigidMotion("plate_press", "plate", (0.0, -0.05, 0.0), "press"),
            sa.RigidMotion("plate_slide", "plate", (0.3, 0.0, 0.0), "slide"),
        ),
        nodal_displacements=(
            sa.NodalDisplacement("block_hold", "block", (0,), (0.0, 0.0, 0.0), "press"),
        ),
        contacts=(
            sa.ContactDescription(
                name="block_plate",
                primary="block_top",
                secondary="plate_surface",
                friction=0.05,
                friction_curve=None,
                penalty=500.0,
                two_pass=False,
            ),
        ),
        load_curves=(
            sa.LoadCurve("press", ((0.0, 0.0), (1.0, 1.0), (2.0, 1.0))),
            sa.LoadCurve("slide", ((0.0, 0.0), (1.0, 0.0), (2.0, 1.0))),
        ),
        steps=(
            sa.Step("press", 1.0, 5, 0.2, 0.2),
            sa.Step("slide", 1.0, 5, 0.2, 0.2),
        ),
        settings=sa.SolverSettings(),
        outputs=sa.OutputRequests.default(("plate",), contact_gap_surfaces=("block_top",)),
    )


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    (out / writer.INPUT_FILE).write_bytes(writer.feb_bytes(contact_fixture_model()))
