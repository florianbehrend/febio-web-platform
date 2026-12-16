---
status: proposed
date: 2026-12-16
decision-makers: FEBio Web Platform team (5 members)
consulted: Claude Code (drafting agent)
informed: Course supervisors, project partner
---

# ADR-014: Simulate bodies of revolution as a generated wedge model

## Context and Problem Statement

A designer uploads a 3D assembly (spec 003) and expects a mounting-force curve. Solver spike 1
(#21) showed that FEBio reproduces the project partner's reference case, but with a model
whose profiles, interference ramp and seating move were entered by hand. The product has to
build that model from the setup alone. How is the uploaded geometry idealised, and how are
the interference fit and the solver settings generated?

Spec 003 excludes "automatic or manual use of symmetries". This ADR proposes to lift that
exclusion for the solver path (#97).

## Decision Drivers

1. Reproduces the project partner's reference within a tolerance (constitution Principle II).
2. Needs no simulation knowledge from the designer: nothing beyond the inputs of spec 003.
3. Runs on the staging VM (2 vCPU, 8 GB, ADR-012) in minutes, not hours.
4. Can be generated automatically for other seal designs, not only the reference O-ring.

## Considered Options

- **A. Generated wedge model**: detect the axis of revolution, take the half-plane section
  of every part, mesh the seal's section and revolve it by a small angle; steel parts become
  rigid surfaces on their section outlines.
- **B. Full 3D model** of the uploaded solids.
- **C. Half-model (180°)** with one symmetry plane, as in the project partner's reference.
- **D. 2D axisymmetric elements.**

## Decision Outcome

Chosen option: **A, the generated wedge model**, for assemblies whose parts are bodies of
revolution about one common axis. Other assemblies get a readable finding ("this geometry
cannot be simulated yet") instead of a run.

Measured in solver spike 2 (#42, `spikes/042-mesher-idealisation/`) on 2026-12-16:

- **Axis.** Both example assemblies consist of B-spline faces only, so the axis cannot be
  read from cylinders or tori. Rotating sampled surface points about each global axis
  through the bounding-box centre and measuring their distance to the surface finds it: the
  largest deviation is 0.003 mm and 0.0001 mm for the two models. Proposed tolerance:
  0.01 mm, the sewing tolerance of spec 003 research R2.
- **Sections and roles.** The half-plane section of each solid is one planar face. The seal
  is the part with the smallest section; the part it overlaps is its seat; the third part
  is the one that moves. In the product the roles come from the setup instead: materials,
  the fixation and the prescribed movement.
- **Interference.** The seal and its seat overlap by 3.4 mm³. Moving the seat's section
  radially inward until the overlap disappears gives the interference: **0.120 mm** for
  both models, the value the partner's model has. The same search along the travel
  direction gives the axial play to the flank (0.307 mm).
- **Result.** The model generated from the STEP file alone, with the partner's Yeoh
  material, reaches the full 4.0 mm travel for both friction values. With hexahedral seal
  meshes the peak mounting force is within −0.2 % to +2.6 % (friction 0.01) and −2.9 % to
  −0.8 % (friction 0.05) of the reference, depending on the mesh (ADR-013).
- **Time.** Detection, sections and interference take about 5 s. One run takes about 1 to
  5 minutes on a laptop with two threads.

### The generated model

1. **Seal**: its section mesh (ADR-013) revolved by the wedge angle into one layer of
   elements. Symmetry on both cut planes: zero normal displacement on the plane θ = 0 and a
   symmetry-plane constraint on the plane θ = α. Forces are scaled by 360° / α.
2. **Stiff parts**: parts that are orders of magnitude stiffer than the seal (steel against
   rubber) become rigid bodies, meshed as shells on the part of their section outline that
   the seal can reach. The partner models steel as elastic; rigid parts give the same curve
   (#21).
3. **Interference fit**: the seat starts moved inward by the interference plus 0.02 mm and
   moves out to its true position in the first half of step 1. In a wedge a translation
   along the bisector equals a radial expansion to within cos(α/2).
4. **Seating**: in the second half of step 1 the seal's core is moved, displacement
   controlled, onto the flank the moving part will push it to. Weak springs keep it there
   in step 2. Without this a static solve cannot follow the seal sliding in its groove (#21).
5. **Friction**: at most 0.01 while the seal is seated, ramped to the setup's value before
   the moving part reaches the seal. With the partner's nearly incompressible material the
   run fails without this ramp (#21).
6. **Solver defaults**: static analysis, full Newton, displacement tolerance 0.001, energy
   tolerance 0.01, minimum residual 1e-6 N, time stepper with halving cutbacks and a largest
   step of 0.05 mm travel; `sliding-elastic` contact with a fixed penalty. Skyline solver
   (FEBio built without Intel MKL: MKL is free of charge but not open source).

### Consequences

- Good: the reference case is reproduced from the uploaded file and the setup, with a few
  hundred elements instead of several hundred thousand.
- Good: the designer enters nothing new. The wedge angle, the interference ramp, the
  seating move and the solver settings are defaults of the generator.
- **Spec first (Principle I).** Spec 003 lists "automatic or manual use of symmetries" as
  out of scope. While this ADR is proposed, the spec stays as it is. The pull request that
  accepts this ADR, or the specs of #44 and #45, must amend that exclusion in spec 003 or
  state the scope in the new spec, so that the specs do not contradict the ADR (#97).
- Bad: only bodies of revolution with axisymmetric loading. A seal with a non-round
  housing, a tilted mounting or a cut ring cannot be simulated.
- Bad: the result for display is a wedge. The results view (#46) has to show the section
  or revolve the wedge for display.
- Bad: "maximum mesh size" keeps its meaning only in the section plane. Along the
  circumference there is one element whose length follows from the wedge angle (#98).
- **Wedge angle.** Proposed default **3°**, the value of spike 1. The peak force changes
  with the angle: +4.2 % at 1°, +2.6 % at 3°, +0.5 % at 6° on the same structured mesh
  (friction 0.01). The rigid surfaces and the seal are faceted along the circumference, so
  a larger angle makes the contact slightly looser. The angle is therefore a fixed default
  and part of the validated configuration, not a user input.
- **Tolerance for the validation test (#76).** The hexahedral meshes and wedge angles tried
  here spread over about 5 % at the peak. Until that spread is understood, a tolerance
  below 5 % on the peak force would make the test depend on the mesher's version.
- Risk: **sharp corners on a rigid profile.** The second example model has a housing with a
  sharp chamfer edge. The run stops when the seal first touches it (at 1.7 mm travel;
  spike 1 saw 2.1 mm). Rounding sharp corners of the rigid profiles by 0.1 mm leaves the
  reference result unchanged but only moves the failure to 2.1 mm (see the spike notes).
  Until this is solved, it is the main limit for "other designs".
- Risk: role detection assumes one seal, one seat and one moving part. More parts, or a
  seal that is not the softest part, need rules in the simulation spec (#45).
- Risk: the interference search assumes a radial fit. An axial or face seal needs another
  direction; the search itself is the same.

## Pros and Cons of the Other Options

- **B. Full 3D model**: no restriction to bodies of revolution. But the O-ring alone at the
  specified 0.1 mm has about 360,000 to 420,000 tetrahedra (ADR-013), linear tetrahedra
  overestimate the force by 75 to 79 %, and the only direct solver in our FEBio build is
  Skyline, which the FEBio manual does not recommend for large problems. The interference
  can no longer be resolved by a rigid translation. Out of reach for the final
  presentation and for a 2-vCPU VM.
- **C. Half-model**: what the partner uses, so the comparison would be like for like. It
  has the cost of B divided by two and none of the wedge's simplicity. The wedge matches
  the partner's half-model result, so the extra cost buys nothing for axisymmetric cases.
- **D. 2D axisymmetric elements**: the natural formulation, and the cheapest. To our knowledge FEBio has no
  axisymmetric solid element; a one-element-thick wedge with symmetry constraints is how
  axisymmetry is modelled in FEBio.
