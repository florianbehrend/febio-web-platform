"""Hand-built model descriptions for the writer tests (no CAD, no mesher)."""

from febio_platform import solver_adapter as sa

CUBE_NODES: tuple[sa.Vec3, ...] = (
    (0.0, 0.0, 0.0),
    (1.0, 0.0, 0.0),
    (1.0, 1.0, 0.0),
    (0.0, 1.0, 0.0),
    (0.0, 0.0, 1.0),
    (1.0, 0.0, 1.0),
    (1.0, 1.0, 1.0),
    (0.0, 1.0, 1.0),
)
YEOH = sa.Material.from_stored(
    "yeoh",
    1400.0,
    {"c10_mpa": 0.3901, "c20_mpa": -0.0048, "c30_mpa": 0.0015, "bulk_modulus_mpa": 2000.0},
)


def contact_model(*, friction_curve: bool = True) -> sa.ModelDescription:
    """One hex8 block pressed by a rigid plate that then slides over it."""
    block = sa.DeformablePart(
        part_id="block",
        name="Block",
        nodes=CUBE_NODES,
        elements=(sa.ElementBlock("hex8", ((0, 1, 2, 3, 4, 5, 6, 7),)),),
        material=YEOH,
    )
    plate = sa.RigidPart(
        part_id="plate",
        name="Plate",
        nodes=((-1.0, 1.0, -1.0), (2.0, 1.0, -1.0), (2.0, 1.0, 2.0), (-1.0, 1.0, 2.0)),
        facets=((0, 3, 2, 1),),
        centre_of_mass=(0.5, 1.5, 0.5),
        density_kg_m3=7850.0,
    )
    curves = [
        sa.LoadCurve("travel", ((0.0, 0.0), (1.0, 0.0), (2.0, 1.0))),
        sa.LoadCurve("press", ((0.0, 0.0), (1.0, 1.0), (2.0, 1.0))),
    ]
    if friction_curve:
        curves.append(
            sa.LoadCurve("friction", ((0.0, 0.01), (1.0, 0.01), (1.3, 0.05), (2.0, 0.05)))
        )
    return sa.ModelDescription(
        title="contact test",
        deformable_parts=(block,),
        rigid_parts=(plate,),
        surfaces=(
            sa.Surface("block_top", "block", ((3, 7, 6, 2),)),
            sa.Surface("plate_surface", "plate", ((0, 3, 2, 1),)),
        ),
        symmetry_planes=(
            sa.SymmetryPlane("block_z0", "block", (0, 1, 2, 3), ((0, 3, 2, 1),), (0.0, 0.0, -1.0)),
            sa.SymmetryPlane(
                "block_tilted", "block", (4, 5, 6, 7), ((4, 5, 6, 7),), (0.0, 0.6, 0.8)
            ),
        ),
        fixations=(sa.Fixation("plate", True, True, True),),
        rigid_motions=(
            sa.RigidMotion("plate_press", "plate", (0.0, -0.05, 0.0), "press"),
            sa.RigidMotion("plate_travel", "plate", (0.5, 0.0, 0.0), "travel"),
        ),
        nodal_displacements=(
            sa.NodalDisplacement("block_seat", "block", (0, 1), (0.0, 0.0, 0.0), "press", step=1),
        ),
        springs=(
            sa.GroundedSprings(
                "block_springs",
                "block",
                (0, 1),
                (0.0, -5.0, 0.0),
                0.003,
                (0.0, -0.01, 0.0),
                "press",
            ),
        ),
        forces=(sa.Force("plate_force", "plate", (0.0, 0.0, 0.1), "travel"),),
        contacts=(
            sa.ContactDescription(
                name="block_plate",
                primary="block_top",
                secondary="plate_surface",
                friction=0.05,
                friction_curve="friction" if friction_curve else None,
                penalty=500.0,
                two_pass=False,
            ),
        ),
        load_curves=tuple(curves),
        steps=(
            sa.Step("fit_and_seat", 1.0, 40, 0.025, 0.025, plot_stride=1),
            sa.Step("movement", 1.0, 10, 0.1, 0.1, plot_stride=1),
        ),
        settings=sa.SolverSettings(),
        outputs=sa.OutputRequests.default(("plate",), contact_gap_surfaces=("block_top",)),
    )
