# Solver spike 2 (#42): mesher, idealisation and interference fit

Time-boxed spike on 2026-12-16, outside the product code. Goal: turn the hand-built model of
spike 1 (`spikes/021-oring-febio/`) into decisions the product can automate.

**Result:**

- The whole model of spike 1 can be **generated from the STEP file**: axis of revolution,
  sections, interference (0.120 mm), seating move, rigid surfaces. Nothing is entered by
  hand, and the generated model reproduces the project partner's reference.
- **Mesher: Netgen** (LGPL-2.1) for the seal's section, revolved into hexahedra
  ([ADR-013](../../docs/adr/ADR-013-mesher.md)). Gmsh is as good technically but GPL.
- **Idealisation: a 3° wedge** of bodies of revolution with rigid steel parts
  ([ADR-014](../../docs/adr/ADR-014-idealisation-and-model-generation.md)).
- The element type matters more than the mesher: hexahedra are within 3 % of the
  reference, linear tetrahedra are 75 to 79 % too stiff.

Both ADRs are proposals; the team decides.

## What is here

| File | What |
|---|---|
| `idealise.py` | STEP file → axis, sections, roles, interference, seating move; writes `local/case.json` and BREP shapes |
| `meshers.py` | meshes the seal with Gmsh, Netgen and the O-grid of spike 1; counts, quality, time |
| `build_feb.py` | FEBio input from `case.json` and any of the meshes (2D section or 3D wedge) |
| `curve.py` | peak force of each run against the reference |
| `run.sh` | builds and runs one case in the FEBio image of spike 1 |

`local/` and `runs/` are git-ignored: they hold geometry taken from the project partner's
CAD files (AGENTS.md rule 8). The CAD files themselves are not in the repository.

### Reproduce

```bash
docker build -t febio-spike:4.13 spikes/021-oring-febio/docker
cd spikes/042-mesher-idealisation
uv venv --python 3.13 .venv && uv pip install --python .venv/bin/python cadquery-ocp gmsh netgen-mesher numpy
.venv/bin/python -I idealise.py /path/to/CAD_oring_assembly.step
.venv/bin/python -I meshers.py --h 0.1            # add --full for the full 3D ring
./run.sh netgen_trisplit_mu0.01 --mesh netgen_trisplit_h0.1 --mu 0.01
python3 curve.py runs/*
```

`gmsh` and `netgen-mesher` have no Linux arm64 wheels, so the environment is created on the
host (macOS or x86-64 Linux), not in the backend container (#99).

## 1. Idealisation from the CAD file (`idealise.py`)

Run on both example assemblies (the O-ring assembly and the "circular" model). Each takes
about 5 s.

| Step | How | Result (both models) |
|---|---|---|
| Axis of revolution | rotate about 40 surface points per solid about each global axis through the bounding-box centre by three angles; largest distance to the surface | axis y; 0.003 mm and 0.0001 mm |
| Sections | common of each solid with a half-plane face | one planar face per solid |
| Roles | smallest section = seal; the part it overlaps = seat; the other = moving part | correct for both |
| Interference | move the seat's section inward until the overlap with the seal is zero (bisection) | 0.120 mm; overlap volume 3.4 mm³ |
| Seating move | move the stretched seal along the travel direction until it touches the seat | 0.307 mm |
| Seal section | distance of the outline from the centroid | circle, radius 0.75 mm at r = 8.2 mm |

What did not work:

1. **Reading the axis from surface types.** Every face of the example solids is a B-spline
   surface: there are no cylinders, cones or tori to take an axis from.
2. **Comparing sections at several angles.** The boolean section of the housing with a
   half-plane returned an empty result at two of four angles, and the seating's section
   area varied by 0.2 % with the angle. Booleans on these B-spline solids are not reliable
   enough for a yes/no test. The point test above is.
3. **The section at θ = 0 works** for all solids of both models. The product should still
   treat an empty or multi-face section as a readable failure.

## 2. Meshers (`meshers.py`)

Mesh size 0.1 mm, the value of the reference setup for the O-ring.

| Mesh of | Tool | Elements | Worst / mean quality | Time |
|---|---|---|---|---:|
| Section | own O-grid | 336 quad4 | 0.71 / 0.96 | < 0.01 s |
| Section | Gmsh, recombined quads | 219 quad4 | 0.68 / 0.95 | 0.3 s |
| Section | Netgen, quad-dominated | 296 quad4 + 12 tri3 | 0.75 / 0.96 | 0.5 s |
| Section | Netgen, triangles split into quads | 252 quad4 | 0.65 / 0.80 | 0.1 s |
| Section | Gmsh / Netgen triangles | 454 / 368 tri3 | 0.87 / 0.83 worst | < 0.1 s |
| 3° wedge solid | Gmsh / Netgen | 4,092 / 3,261 tet4 | 0.30 / 0.38 worst | 0.2 / 0.5 s |
| Full ring, revolved section | Gmsh / Netgen | 420,894 / 362,205 tet4 | 0.21 / 0.23 worst | 28 / 24 s |
| Full ring, CAD solid | Gmsh / Netgen | 421,489 / 359,527 tet4 | 0.24 / 0.22 worst | 16 / 25 s |

Quality is the scaled Jacobian for quadrilaterals and the normalised inradius to
circumradius ratio for triangles and tetrahedra (1 is ideal).

- Both tools read the CAD kernel's BREP files, including the partner's B-spline solid.
- Both load next to `cadquery-ocp` in one Python process.
- **Netgen's parameter is `quad_dominated`.** With the misspelt `quad_dominant` Netgen
  returns triangles and no error. This cost an hour in the spike.
- **Packaging:** no Linux arm64 wheels for either tool (#99). Licences are in ADR-013.

## 3. Results in FEBio (`build_feb.py`, `run.sh`)

The generated model with the partner's Yeoh material (K = 2000 MPa), 3° wedge, friction
ramped in after seating. Reference peaks: 3.893 N (friction 0.01), 5.177 N (friction 0.05).

| Seal mesh | Elements | Friction 0.01 | Friction 0.05 |
|---|---|---:|---:|
| Netgen triangles split into quads | 252 hex8 | 3.889 N (−0.1 %) | 5.136 N (−0.8 %) |
| Netgen quad-dominated | 296 hex8 + 12 penta6 | 3.909 N (+0.4 %) | 5.027 N (−2.9 %) |
| Gmsh quads | 219 hex8 | 3.901 N (+0.2 %) | 5.049 N (−2.5 %) |
| Gmsh triangles split into quads | 366 hex8 | 3.887 N (−0.2 %) | not run |
| Own O-grid | 336 hex8 | 3.994 N (+2.6 %) | 5.098 N (−1.5 %) |
| Gmsh triangles | 454 penta6 | 4.099 N (+5.3 %) | not run |
| Netgen triangles | 368 penta6 | stopped at 2.2 mm | not run |
| Gmsh tetrahedra | 4,092 tet4 | 6.976 N (+79 %) | not run |
| Netgen tetrahedra | 3,261 tet4 | 6.814 N (+75 %) | not run |
| Gmsh quadratic tetrahedra | 639 tet10 | not finished in the time box | not run |
| Netgen quadratic tetrahedra | 421 tet10 | 4.104 N (+5.4 %) | not run |

All runs with a force in the table reach the full 4.0 mm with normal termination. The two
tet10 runs were queued behind the others and were at 1.9 and 2.2 mm travel when the time
box ended. The Gmsh one was stopped there. The Netgen one was left running and finished:
peak 4.104 N at 2.48 mm (+5.4 %), 25 minutes of solver time.
So tet10 does not lock like tet4, but it is much slower than the hexahedral meshes. Its
elements are 0.2 mm (`2 * h` in `meshers.py`, like the triangles that are split into
quadrilaterals), so the accuracy is not compared like for like.

### Wedge angle (own O-grid, friction 0.01)

| Wedge angle | Peak | vs reference |
|---:|---:|---:|
| 1° | 4.055 N | +4.2 % |
| 3° | 3.994 N | +2.6 % |
| 6° | 3.914 N | +0.5 % |
| 12° | 3.864 N | −0.7 % (stopped at 2.6 mm, after the peak) |

The force falls as the angle grows. The seal has one element through the wedge and the
rigid surfaces one facet per wedge angle, so both are chords of the true circles: at 12° a
chord at r = 8 mm lies 0.04 mm inside the arc, at 3° 0.003 mm. This is the circumferential
study that spike 1 left open. It means the wedge angle is part of the validated
configuration (ADR-014) and should stay small.

### Mesh refinement

Runs at 0.05 mm (1,344 hex8 O-grid, 822 hex8 from Gmsh) were started but did not finish in
the time box: after more than an hour they were at 1.7 mm travel. Spike 1 covers the
question for the O-grid: 1,200 instead of 432 hex8 changed the peak by less than 0.3 %.
A refinement study of the Netgen mesh is still open.

### Other designs: the second example model

The "circular" model has the same seal and seat and a housing with a single chamfer that
ends in a **sharp edge**. Its idealisation works (section 1). The run does not: it stops at
1.7 mm travel, when the seal first touches the housing, on two different meshes. Spike 1
saw the same model stop at 2.1 mm.

Tried: rounding sharp corners of the rigid profiles with a 0.1 mm radius in the generator
(`--fillet 0.1 --hmax 0.05`).

| Model | Friction | Without rounding | With 0.1 mm rounding |
|---|---:|---|---|
| Reference assembly | 0.01 | 3.901 N (+0.2 %), finished | 3.887 N (−0.2 %), finished |
| Second model | 0.01 | stopped at 1.7 mm | stalled at 2.1 mm (4.3 N) |
| Second model | 0.05 | stopped at 1.7 mm | stopped at 2.1 mm (4.2 N) |

Rounding does not disturb the reference result and moves the failure from first contact to
2.1 mm, but it does not solve it. The second model has no reference values, so its forces
cannot be judged. The follow-up study (#117) below found settings with which it finishes.

### Follow-up: sharp corners (#117)

Time-boxed study on 2026-12-16 with the second model, rebuilt from the IGES export by
revolving the meridians stored in the file (the export lacks the seat's bore surface, so it
does not sew into solids).

**Cause.** The corner is sharp, and it also lands on the seal. Stretched over the seat, the
seal is 0.13 mm larger in radius than the mouth of the housing. The reference housing has a
lead-in that opens to the seal's radius, so the seal meets a gentle slope instead. The runs
end with negative Jacobians.

**What works.** "Sharp-corner settings" below means all of these together:

```bash
python build_feb.py --mesh netgen_trisplit_h0.1 --mu 0.05 --out runs/x \
  --fillet 0.1 --hmax 0.03 --two-pass --penalty 100
```

Second model with the sharp-corner settings (no reference values exist for it):

| Seal mesh (Netgen) | Elements | Friction 0.01 | Friction 0.05 |
|---|---|---|---|
| Split triangles, 0.1 mm | 270 hex8 | finished, 5.90 N | finished, 7.07 N |
| Quad-dominated, 0.1 mm | 229 hex8 + 27 penta6 | finished, 5.85 N | finished, 7.04 N |
| Split triangles, 0.07 mm | 558 hex8 | finished, 5.74 N | finished, 6.98 N |

Leaving out one setting at a time (split triangles, 0.1 mm) shows that **the rounding and
the softer penalty do the work**. Two-pass contact and the fine segments are not needed on
this mesh; they were kept because the three meshes above were run with them.

| Left out | Friction 0.01 | Friction 0.05 |
|---|---|---|
| Rounding | finished, 5.80 N | stopped at 2.1 mm |
| Penalty 100 (500 instead) | finished, 6.19 N | stopped at 1.9 mm |
| Two-pass contact | finished, 5.53 N | finished, 6.76 N |
| Segments of 0.03 mm (0.05 mm instead) | finished, 5.78 N | finished, 7.09 N |
| Everything except the penalty | stopped at 1.8 mm | stopped at 1.8 mm |

Other runs that were tried:

| Change against the sharp-corner settings | Friction | Result |
|---|---:|---|
| No rounding, penalty 500 | 0.01 | stopped at 1.7 mm |
| Single-pass contact, penalty 500 | 0.01 | stopped at 1.8 mm |
| Penalty 500, quad-dominated mesh | 0.01 | stopped at 2.9 mm |
| Penalty 200 | 0.05 | stopped at 2.1 mm |
| Penalty 500, segments 0.05 mm | 0.01 | stopped at 2.9 mm; finished with steps of 0.0125 mm, 6.17 N |
| As above, radius 0.2 mm | 0.01 | stopped at 2.9 mm, after the same peak (6.18 N) |
| As above, radius 0.3 mm | 0.01 | stopped at 2.2 mm |
| Augmented Lagrangian, penalty 100, segments 0.05 mm | 0.01 | stopped at 1.9 mm (single-pass), 2.5 mm (two-pass) |

The peak does not depend on the step size, the segment length or a radius of 0.1 or 0.2 mm
(6.17 to 6.19 N, penalty 500). The contact settings matter: penalty 100 instead of 500 lowers
it by about 5 %. At penalty 100, single-pass instead of two-pass lowers it by another 4 to
6 % on this model; on the reference the same change is 2.8 % at penalty 100 (table below)
and about 0.8 % at penalty 500 (3.924 N against 3.891 N, a comparison that also differs in
rounding and segment length). So two-pass
contact and the fine segments are not needed for the run to finish, but two-pass contact
does change the force.

**Penetration.** Largest penetration of the seal into a rigid surface at the peak, from the
contact gap of `seal_outer` (friction 0.01, split triangles, 0.1 mm, rounding, 0.03 mm
segments):

| Contact | Reference: gap, peak | Second model: gap, peak |
|---|---|---|
| Two-pass, penalty 500 | 0.8 µm, 3.924 N | 0.8 µm, 6.166 N |
| Two-pass, penalty 100 | 3.7 µm, 3.823 N | 3.8 µm, 5.897 N |
| Single-pass, penalty 100 | 7.1 µm, 3.717 N | not run |

The lower force goes with a larger penetration. On the reference, 2.9 µm more penetration is
2.4 % of the 0.120 mm interference and the peak drops by 2.6 %; 6.3 µm more (5.3 %) goes
with a drop of 5.3 %. So on the reference the lower force is a softer contact that lets the
seal squeeze less, not a different solution. On the second model the same 3.0 µm (2.5 %)
goes with a drop of 4.4 %, so its contact at the corner reacts more to the penalty. These
gaps were first logged with an entry added to the model by hand. `build_feb.py` now always
writes the contact gap of the seal (`gap.txt`), and `curve.py` reports the largest
penetration at the peak (column `gap um`).

Reference assembly, split triangles, 0.1 mm:

| Settings | Friction 0.01 | Friction 0.05 |
|---|---:|---:|
| Defaults (this machine) | 3.891 N (0.0 %) | 5.024 N (−2.9 %) |
| Rounding, 0.03 mm segments, two-pass, penalty 500 | 3.921 N (+0.7 %) | 5.059 N (−2.3 %) |
| Sharp-corner settings (penalty 100) | 3.821 N (−1.8 %) | 4.922 N (−4.9 %) |

Percentages are against the partner's peaks, from the unrounded forces (5.0243 N is
−2.95 %). Against the default run on this machine, the sharp-corner settings move the peaks
by −1.8 % and −2.0 %.

**The default run at friction 0.05 differs from section 3.** It gave 5.024 N here and
5.136 N in spike 2, for the same mesher, mesh type, element count (252 hex8) and settings;
at friction 0.01 the two agree (3.891 N and 3.889 N).

Runs of the same input on this machine, friction 0.05:

| OpenMP threads | Runs | Peak | Output |
|---:|---:|---|---|
| 1 | 4 | 5.024 N at 2.65 mm, every run | byte-identical (three runs compared) |
| 2 | 6 | 5.024 to 5.044 N, at 2.51 to 2.64 mm | different in every run |
| 4 | 1 | 5.047 N at 2.66 mm | |

With one thread FEBio gives the same result every time. With two threads the runs take 291
to 312 steps, so the time stepper cuts back at different places; probably the order of the
parallel sums changes from run to run. So the scatter is about 0.5 % across thread counts, and a fixed
thread count above one does not remove it. One thread was barely slower here (76 s against
70 s). This explains only part of the 2.2 %. The rest is unknown. The likeliest cause is the input: this study used another
copy of the reference STEP file (see the side finding below), so the sections and the mesh
may differ slightly. The original input was not available to check. The SHA-256 checksums
of both files used here are kept in `local/SOURCE.txt` (git-ignored, rule 8). Either way, a
difference of about 2 % between runs that should match uses up part of the tolerance by
itself.

The sharp-corner settings use up nearly all of the proposed 5 % tolerance, so they are a
retry and not the default.

**Warning before the run.** `build_feb.py` now reports a sharp convex corner of the moving
part that lies in the stretched seal's path, with the missing lead-in. It fires for the
second model (0.130 mm) and not for the reference. The margin there is only 3 µm, so the
product should state a tolerance for this check. `curve.py` marks a run that stops early as
incomplete and does not compare its highest force with the reference.

**Limits.** One geometry with a sharp corner and one corner angle were tried. The forces of
the second model are unvalidated. `curve.py` prints a deviation from the reference for every
finished run; ignore it for the second model.

**Side finding for #100.** With one copy of the reference STEP file and `cadquery-ocp`
8.0.1.1.0, the axis check measured 0.024 mm instead of 0.003 mm and refused the model. The
deviation is on the bore of the seat, far from the seal. The study ran with the tolerance
raised to 0.03 mm. The product check should not depend on which surface points the
triangulation yields, and should say where the deviation is.

### Run times

Single run, two OpenMP threads, 10-core laptop, Docker Desktop: 51 s (Netgen split mesh,
friction 0.01) to 2 min 47 s (O-grid, friction 0.01). Most runs of this spike ran four to
eight at a time on ten cores and took 3 to 18 minutes; those times are not representative.
Nearly all of the time is the Skyline linear solver (149 s of 167 s in one run).

## What did not work in the model generator (and the fix)

1. **Tetrahedra failed in the first iteration** with negative Jacobians. The cause was in
   the generator, not in the meshes: the boundary faces of the tetrahedra were written
   with inward normals, so the contact saw the seal inside-out. Fix: outward face order.
2. **A closed rigid outline** includes the edge on the axis (r = 0), which revolves into
   degenerate quadrilaterals. Fix: use only the part of each outline within reach of the
   seal (four section radii for the seat, plus the travel for the moving part).
3. **Springs on the mid-line nodes** (spike 1) need a structured mesh. Fix: springs on all
   core nodes, with the same total stiffness.
4. **The first seating distance** came out as 2.97 mm instead of 0.31 mm: the search
   started from touching parts and ran through the seat. Fix: start with a 5 µm radial gap
   and stop at first contact.

## Inputs the meshing spec (#44) must contain

- The check that all parts are bodies of revolution about one axis, its tolerance
  (proposed 0.01 mm) and the finding shown when it fails (#97).
- The second check of that shape: the volume of each solid against the volume of its
  revolved section, with a tolerance that allows for the 0.2 % by which a section area
  varied with the angle (#100).
- What is meshed: the seal's section, with `max_mesh_size_mm` as the in-plane size (#98).
  The triangles are made at twice that size and then split, so that the quadrilaterals
  come out at about the size asked for (ADR-013).
  Steel parts are outlines, subdivided to at most 0.2 mm; their mesh size has no effect on
  the wedge model, and the spec should say what the designer sees for them.
- The mesher behind one internal function (ADR-013); the requirement that the mesh contains
  only the element types asked for, and a failure when it does not.
- The stored mesh: nodes, hex8 elements, the contact surface of the seal, the two symmetry
  surfaces, the core node set, and the wedge angle it was built with.
- Statistics for the designer: elements, nodes, worst element quality, and a limit below
  which the mesh is refused.
- Time limit for the mesh job (meshing took under 1 s; idealisation about 5 s).
- Where the mesher runs given the missing arm64 wheels (#99), and the check in the Linux
  x86-64 backend image that the two OCCT versions (netgen-occt 7.8.1, cadquery-ocp 8.0)
  work in one process (#101).

## Inputs the simulation spec (#45) must contain

- The roles of the parts taken from the setup (soft part = seal, fixed part = seat, part
  with the prescribed movement = moving part) and what happens with more than three parts.
- The material mapping, including the Yeoh model (#93) and the bulk modulus.
- The generated steps (ADR-014): interference pull-back with a 0.02 mm clearance, seating
  with 5 µm overclosure, friction at most 0.01 while seating and ramped in over 0.3 of
  step 2, then the travel.
- Solver defaults (ADR-014) and which of them a user may never change.
- Force scaling from the wedge to the full ring (360° / wedge angle) and the wedge angle
  as a fixed default.
- The warning for a sharp corner in the seal's path, the retry with the sharp-corner settings
  (#117), and the note in the result that they were used.
- Readable failures: not a body of revolution, no interference or no contact found,
  no convergence (with the travel reached), time limit.
- A run-time expectation for the reference case on the staging VM (#94, #92).
- The tolerance of the validation test (#76): not below 5 % on the peak until the spread
  between meshes and wedge angles is understood.
- For #76: run FEBio with one thread (`OMP_NUM_THREADS=1`), so that the result is
  reproducible, or give a tolerance that covers about 0.5 % of scatter. The team agrees
  which copy of the reference STEP file is the input, by a checksum kept locally with the
  file (rule 8); this study and spike 2 may have used different copies (#117).
- The generated model always logs the contact gap of the seal, and the result reports the
  largest penetration, at least for runs with the sharp-corner settings (#117).

## Open points

- The spread of about 5 % between hexahedral meshes and wedge angles is not explained.
  Spike 1's O-grid model is within +0.1 % with the same material; the generated model with
  an O-grid is at +2.6 %. Differences: the rigid outline (complete here, selected
  stretches there), the springs (all core nodes here) and the mesh density.
- Sharp corners on rigid profiles: solved for the second example model (#117), but tried on
  one corner only, and its forces have no reference.
- Contact pressure was not compared: the partner's results do not include it (#75).
- Only one seal shape (circular section) and one fit (radial, seal on a piston) were tried.
- Non-symmetric contact stiffness needs a solver other than Skyline. FEBio without Intel
  MKL has none that is known to work; MKL is free of charge but not open source and has no
  arm64 build. Belongs to #43.
