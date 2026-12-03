# Geometry test files

The tests do not use committed CAD files. `generate.py` builds them with the CAD kernel at
the start of a test session:

| File | Content |
|------|---------|
| `assembly.step` | Three solids (two rings and a torus) with the bounding boxes of the provided O-ring assembly; solids are named `Assembly`, `Assembly.2`, `Assembly.3`. |
| `assembly.iges` | The same faces without solids; sewing gives three closed parts. |
| `open_surfaces.igs` | As above with one face removed, so one part does not close. |
| `face_only.step` | One planar face, no solid. |
| `not_step_content.stp` | Text that is not STEP. |
| `parasolid.x_t` | A Parasolid text header (unsupported format). |

## The models provided by Freudenberg

Whether these files may be stored in the GitHub repository is an open question for the team
(spec 003, research R17), so they are **not committed**; `reference/` is git-ignored. To run
the tests that check them (`test_cad_kernel.py`, marked "provided model"), copy the files
into `reference/` with these names:

`CAD_oring_assembly.step`, `CAD_oring_assembly.iges`, `CAD_oring_assembly.stp`,
`3D-Model-circular.stp`, `3D-Model-circular.igs`

Without them those tests are skipped.
