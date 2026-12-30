# Solver spike 3: an open-source linear solver instead of Skyline (#122)

**Date**: 2026-12-29 · **FEBio**: 4.13, built from source · **Machine**: laptop, Docker,
2 threads unless stated

## Question

FEBio's default linear solver in our image is Skyline. Is it good enough for the platform, or do
we need another open-source solver that may be used commercially?

## Answer

Skyline is only usable for the smallest model. **SuperLU_MT** (BSD-3-Clause) gives the same
forces, is about 20 times faster at 8,000 equations and finishes a model that Skyline does not
finish at 22,000 equations. Recommendation: build FEBio with SuperLU_MT and make it the default
linear solver with 2 threads, in an ADR that amends ADR-015. One problem has to be solved first
or accepted with a limit: memory grows with every factorisation (see "Memory").

## What was measured

The reference O-ring model as a 3° sector, generated with
`spikes/042-mesher-idealisation/build_feb.py` (the models stay local and are not in git). Three
mesh sizes; the same input file for both solvers, the solver is chosen in FEBio's configuration
file (`-cnf`).

| Model | Elements | Equations |
|-------|----------|-----------|
| s | 252 hex8 | 1,520 |
| m | 1,344 hex8 | 8,143 |
| l | 3,680 hex8 | 22,047 |

"Step 1" is the first of the two load steps (seating the ring); "full" is both steps, 4 mm of
travel.

### Time

| Run | Solver | Steps | Factorisations | Linear solver | Wall time | Linear time per factorisation |
|-----|--------|-------|----------------|---------------|-----------|-------------------|
| s full, friction 0.01 | Skyline | 196 | 1,438 | 25.3 s | 0:34 | 17.6 ms |
| s full, friction 0.01 | SuperLU_MT | 199 | 1,573 | 20.4 s | 0:32 | 12.9 ms |
| s full, friction 0.01 | SuperLU_MT, 1 thread | 206 | 1,581 | 30.7 s | 0:50 | 19.4 ms |
| s full, friction 0.05 | Skyline | 305 | 2,805 | 66.4 s | 1:28 | 23.7 ms |
| s full, friction 0.05 | SuperLU_MT | 198 | 1,577 | 19.0 s | 0:30 | 12.1 ms |
| m step 1 | Skyline | 43 | 171 | 550 s | 9:18 | 3,219 ms |
| m step 1 | SuperLU_MT | 43 | 163 | 22.9 s | 0:27 | 141 ms |
| m full, friction 0.01 | SuperLU_MT | 242 | 1,984 | 327 s | 6:31 | 165 ms |
| l step 1 | Skyline | stopped at 54 % | 42 | — | over 40:00 | — |
| l step 1 | SuperLU_MT | 49 | 203 | 117 s | 2:12 | 577 ms |
| l step 1 | SuperLU_MT, 4 threads | 49 | 203 | 94.5 s | 1:47 | 466 ms |

- The last column is FEBio's whole "time in linear solver" divided by the number of
  factorisations. It includes the back-substitutions of the iterations in between, so it is an
  upper bound for one factorisation, not its cost.
- With Skyline this value grows from 18 ms to 3.2 s between 1,520 and 8,143 equations (about
  180 times for 5.4 times the equations). With SuperLU_MT it grows about 11 times.
- Threads: 2 instead of 1 saves about a third on the small model; 4 instead of 2 saves a fifth
  on the large one. 2 threads is a reasonable default for a worker.
- The setting for a non-symmetric stiffness matrix made no measurable difference with
  SuperLU_MT (friction 0.01: 0:33; friction 0.05: 0:29).

### Forces

Reference values of the project partner for the full ring: peak 3.893 N (friction 0.01) and
5.177 N (friction 0.05), as in `spikes/042-mesher-idealisation/curve.py`.

| Run | Solver | Peak force | At travel | Against the reference |
|-----|--------|-----------|-----------|-----------------------|
| s, friction 0.01 | Skyline | 3.890 N | 2.49 mm | −0.1 % |
| s, friction 0.01 | SuperLU_MT | 3.898 N | 2.46 mm | +0.1 % |
| m, friction 0.01 | SuperLU_MT | 3.919 N | 2.47 mm | +0.7 % |
| s, friction 0.05 | Skyline | 5.027 N | 2.63 mm | −2.9 % |
| s, friction 0.05 | SuperLU_MT | 5.038 N | 2.52 mm | −2.7 % |

The two solvers agree within 0.3 % in the peak force (0.21 % at friction 0.01, 0.22 % at
friction 0.05). The 3 % gap at friction 0.05 is the same
for both, so it comes from the model, not from the linear solver.

At friction 0.05 Skyline needed 305 steps and SuperLU_MT 198. The log shows why the count
differs: Skyline had 140 failed steps that were retried with a smaller step, SuperLU_MT 34. Why
Skyline's steps fail more often was not investigated; at friction 0.01 both had 44 retries.

### Memory

| Run | Factorisations | Peak memory, Skyline | Peak memory, SuperLU_MT |
|-----|----------------|----------------------|-------------------------|
| s full | about 1,500 | 36 MB | 152 MB |
| m step 1 | about 165 | 129 MB | 131 MB |
| m full | 1,984 | — | 569 MB |
| l step 1 | 203 (Skyline: 42) | 600 MB | 361 MB |

With SuperLU_MT the peak memory grows with the number of factorisations: the medium model needs
131 MB after 163 factorisations and 569 MB after 1,984, about 0.24 MB each. The small model
shows the same pattern (about 0.07 MB each). A likely cause is in FEBio's wrapper
(`NumCore/SuperLU_MT.cpp`): it allocates SuperLU's statistics structure in every factorisation
and the call that frees it is commented out. **This was not confirmed** by a patched build.

What it means: a full run of the large model (about 2,000 factorisations) would need roughly
1.5 GB on this estimate. That fits a worker, but it has to be known when the worker's memory
limit is set (#94).

## A model of 15,000 elements (ADR-014, step 3)

ADR-014 asks what a model of 15,000 to 30,000 elements costs. The generator got an option
`--layers` for this: the same cross-section mesh as model s, as a 30° sector with 60 layers of
elements around the axis instead of one. This is **not** the half or full 3D model of
ADR-014: it has the element count, but a sixth of the half ring's angle, and the layers are
0.5° thick. With one layer the generator's output is unchanged (byte for byte).

| Run | Elements | Equations | Steps | Factorisations | Linear solver | Wall time | Linear time per factorisation | Peak memory |
|-----|----------|-----------|-------|----------------|---------------|-----------|-------------------|-------------|
| 6 layers (30° sector), stopped after 15:00 at 3.14 mm | 1,512 hex8 | 6,005 | 144 | 1,304 | — | 15:00 | — | 434 MB |
| 60 layers (30° sector), step 1 | 15,120 hex8 | 54,443 | 42 | 173 | 2,689 s | 45:44 | 15.5 s | 2,258 MB |

SuperLU_MT with 2 threads, one run each. The stopped run has no linear solver time in its
log; its wall time gives about 0.7 s per factorisation, which includes everything else.

- The 6-layer run reached its peak before it was stopped: 3.910 N at 2.49 mm for the full
  ring, +0.4 % against the reference 3.893 N; the one-layer model s, which has the same
  cross-section mesh, gave 3.898 N. Layers around the axis do not change the
  result of this axisymmetric case; they only cost time.
- One factorisation costs 15.5 s with 54,443 equations, against 0.58 s with 22,047 in the
  one-layer model l: 27 times the time for 2.5 times the equations. A 3D matrix has a much
  wider band than a one-layer sector, so the one-layer numbers above cannot be scaled up by
  the number of equations.
- A full run was not made. The medium model needed 12 times as many factorisations for the
  full run as for step 1; with the same ratio this model would need about 2,000
  factorisations, roughly 9 hours. This is an estimate from one ratio, not a measurement.
- Memory: 2.3 GB after 173 factorisations. How it grows over a full run (see "Memory") was
  not measured at this size.

What it means for ADR-014: a full 3D run of this size is possible with SuperLU_MT but takes
hours, not minutes, and needs a worker with several GB. Skyline was not tried at this size;
it did not finish step 1 of the 22,047-equation model in 40 minutes.

## Build

`docker/Dockerfile` builds SuperLU_MT 4.1.0 (pinned commit, OpenMP, its own BLAS, shared
library) and FEBio 4.13 with `USE_SUPERLU_MT=ON`. The image grows from 179 MB to 181 MB. FEBio's
build option expects one library file in `SUPERLU_MT_LIB`.

Licence: SuperLU_MT is BSD-3-Clause (Lawrence Berkeley National Laboratory), which allows
commercial use. The licence file is copied into the image.

## Not done

- HYPRE and other iterative solvers were not tried.
- The memory growth was measured, its cause not proven, and no fix was tried.
- Full runs of the large model and of the medium model with Skyline were not made (too slow
  with Skyline; the large model only for step 1).
- The 15,120-element model was run for step 1 only, as a 30° sector; a half or full 3D model
  was not built.
- One machine, one run per case: times are indications, not benchmarks.

## Follow-up

1. ADR amending ADR-015: SuperLU_MT as the default linear solver, 2 threads, with the build
   steps of `docker/Dockerfile` moved into the solver image.
2. Confirm the memory growth with a patched wrapper; if it is the cause, carry the patch in the
   image build and report it to the FEBio project.
3. Use the medium mesh for the reference-case validation (#76): 6.5 minutes with SuperLU_MT.

## How to repeat

```sh
docker build -t febio-spike:4.13-slu docker/
./run.sh <name> <model.feb> <skyline|superlu_mt> [threads] [time limit in s]
```

`run.sh` prints one row per run (`read_timing.py`); the runs are written to `runs/`, which is
not in git.
