# FEBio output of a small contact model (spec 010, T031)

Synthetic, no geometry from the project partner: a Yeoh block (1 × 1 × 1 mm, 2 × 2 × 2 hex8)
pressed 0.05 mm by a rigid plate in step 1, the plate then sliding 0.3 mm in step 2, friction
0.05. `make_model.py` writes the input with the platform's FEBio writer.

Run with FEBio 4.13.0 (`32ae206ff`, Skyline solver) in the solver image, normal termination:

| File | Content |
|------|---------|
| `model.log` | FEBio's log |
| `gap_block_top.txt` | `face_data` "contact gap" of the block's top facets for every converged step. FEBio's sign: **positive where the block penetrates the plate** |
| `rigid_Plate.txt` | `rigid_body_data` "Fx;Fy;Fz" of the plate |

The binary plot file (`model.xplt`) is not kept; no test reads it.
