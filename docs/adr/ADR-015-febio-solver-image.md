---
status: accepted
date: 2026-12-16
decision-makers: FEBio Web Platform team (5 members)
consulted: Claude Code (drafting agent, issue #43)
informed: Course supervisors
---

# ADR-015: Build FEBio 4.13 from source into the backend image; run it in its own solver worker

> The linear solver and the build options of "O1" are amended by
> [ADR-017](ADR-017-linear-solver.md) (proposed).

## Context and Problem Statement

The platform must run FEBio to simulate O-ring mounting. Today `solver_adapter` contains only
the stub of spec 001 (REQ-BF-054, REQ-BF-055), and no image in the stack contains FEBio.
Issue #43 has to settle how FEBio gets into the stack before spec #45 ("running a
simulation") can use it.

What is already known:

- **Solver spike 1 (#21)** built FEBio 4.13 from source in a throwaway image
  (`spikes/021-oring-febio/docker/Dockerfile`): no Intel MKL, so the only direct linear solver
  is Skyline. With it, the hand-built O-ring model reproduced the project partner's reference
  forces within +3.5 % (μ 0.01) and +1.1 % (μ 0.05), and within 0.1 % with the partner's
  material (#21, `NOTES.md`). One run took about 2 minutes alone and 13 to 17 minutes when
  two ran side by side on a laptop.
- **The constitution** (technical constraints) allows "only open-source dependencies whose
  licences allow commercial use".
- **ADR-012** deploys the whole stack on one x86_64 VM with 2 vCPU and 8 GB. Its "Bad"
  consequence: nothing reserves cores for the worker, so a long FEBio job can slow down
  requests. The backend is one image for `migrate`, `api`, `worker` and `scheduler`
  (spec 001 research R15). Images go to GHCR, and CI builds them on GitHub-hosted runners.
- **The job system** (ADR-002) runs handlers in a Celery prefork worker with
  `worker_concurrency` 2. A job's soft time limit is its `max_runtime_seconds`. Celery kills
  the pool process 30 s later (`HARD_LIMIT_EXTRA_SECONDS`). Geometry imports run on the same
  worker.
- **Only `solver_adapter` may start processes** (REQ-BF-053).

How do we get FEBio into the stack: which build, which linear solver, which image, which
container, with which limits, and how do we test it in CI?

## Decision Drivers

1. **Licence**: open source and commercial use allowed (constitution); recorded per
   component.
2. **Reproducible and verifiable**: a pinned version that CI can build again and check,
   without manual downloads or accounts.
3. **Proven result**: the build must be the one that matched the reference in #21, or be at
   least as good.
4. **Fits ADR-012**: x86_64 on the 2 vCPU VM, GHCR, CI build time, and also local
   development on Apple Silicon (arm64) laptops.
5. **Isolation of load**: a simulation of minutes to an hour must neither starve the API nor
   block geometry imports.
6. **Clean stop**: a run that exceeds its time limit, or whose job fails, must leave no
   FEBio process behind.
7. **Module rules**: FEBio is reached only through `SolverAdapter`; the image layout must not
   create a second place that starts processes.

## Considered Options

**How FEBio is obtained**

- **O1. Build FEBio 4.13 from source** (tag `v4.13`, commit checked), without MKL, as in the
  spike.
- **O2. Build from source with Intel oneMKL**, for the Pardiso solver.
- **O3. The official pre-compiled Linux build** from the FEBio Studio installer on
  febio.org.
- **O4. Build from source with an open-source sparse solver** (SuperLU_MT or HYPRE) in
  addition to Skyline.

**Where the FEBio binary lives**

- **L1. In the backend image** (one more build stage, copied to `/opt/febio`).
- **L2. A separate solver-worker image**: the backend image plus FEBio, as its own GHCR
  package.
- **L3. A FEBio-only container** that the worker calls over the Docker socket or a small
  HTTP service.

**Which container runs it**

- **W1. The existing `worker`**, with a CPU limit on the whole service.
- **W2. A new `solver-worker` service** from the same image, consuming only a `solver` queue,
  with concurrency 1 and its own CPU and memory limits. The existing `worker` keeps
  geometry imports and all other jobs.

## Decision Outcome

Chosen: **O1 + L1 + W2**: build FEBio 4.13 from source without MKL into the backend image,
and run simulations only in a new `solver-worker` service.

### O1: FEBio 4.13 built from source, Skyline solver

- **Version**: FEBio 4.13.0, tag `v4.13`, commit `32ae206ff4881dfb54f62296cd1558e58ed9fcc6`,
  from <https://github.com/febiosoftware/FEBio>. The build fails if the tag does not point
  to this commit (as in the spike Dockerfile). Upgrading means changing both values in one
  pull request, which reruns the smoke test and the reference test (#76).
- **Build**: the spike's CMake options (`USE_MKL=OFF`, HYPRE, MMG, levmar, NLopt and FFTW
  off, zlib on). OpenMP is linked explicitly with `-fopenmp` linker flags; without them the
  link fails on `GOMP_*` symbols (#21, ADR-012 appendix).
- **Base**: the build stage uses the same Debian base as the backend runtime
  (`python:3.13-slim` plus `build-essential`, `cmake`, `git`, `zlib1g-dev`), so FEBio and
  the runtime share glibc and libgomp. The runtime adds only `libgomp1` and `zlib1g`.
- **Licence**: FEBio is MIT ("Copyright (c) 2020 University of Utah, The Trustees of
  Columbia University in the City of New York, and others"). Its `LICENSE` file is copied
  to `/opt/febio/LICENSE` in the image. The runtime libraries are libgomp (GPL-3.0 with the
  GCC Runtime Library Exception) and zlib (zlib licence). All three allow commercial use and
  redistribution in an image.
- **Linear solver**: Skyline. It handles symmetric matrices only, so contact uses
  `symmetric_stiffness` 1, which converged in #21. For the O-ring wedge (about 2,700
  equations) Skyline factorises in well under 0.1 s, so the run time is in the number of
  solves (cutbacks), not the solver. Skyline becomes slow above roughly 20,000 equations
  (ADR-012 appendix). ADR-014's planned step 3 (the seal's section revolved by 180° or 360°,
  about 15,000 or 30,000 hex8) is several times that size, and ADR-014 already notes that
  Skyline may be too slow there. Solver spike 3 (#122) compares SuperLU_MT, an open-source
  direct solver for non-symmetric matrices, before that step is promised in a spec; see
  "Revisit" below.

### L1: FEBio in the backend image

The backend Dockerfile gets a `febio-build` stage. The runtime stage copies its `bin/` and
`lib/` to `/opt/febio` and puts them on `PATH` and `LD_LIBRARY_PATH`. (Implementation note, review of #145: FEBio's `lib/` is on `LD_LIBRARY_PATH` only in the solver's own environment, not in the image; spec 008 REQ-SR-077.) There is still one
backend image (research R15), so `api`, `migrate` and `scheduler` carry a binary they never
run. FEBio's files are about 30 MB (estimate: the spike's 110 MB runtime image minus the
Ubuntu base; to be measured in #43), against about 400 MB for a pushed backend version
(ADR-012).

The FEBio stage depends only on its two `ARG`s and the apt packages, so the Actions layer
cache (#33) rebuilds it only when the version changes. The compile took about 1.5 minutes on a
laptop. On a 2-core runner, expect several minutes for a cold build (to be measured).

The same Dockerfile builds natively on arm64 laptops: the spike showed that FEBio compiles
and solves there with the same options (ADR-012 appendix). CI and staging stay x86_64 only.
This holds for FEBio, but the backend image as a whole is one image on arm64 only as long as
the mesher of ADR-013 allows it: `netgen-mesher` has no Linux arm64 wheel (#99), and if its
OCCT clashes with `cadquery-ocp`, the mesh job gets its own worker image (#101). Neither
changes where FEBio lives: it stays in the image that runs `solver-worker`. The `queue`
argument below would route a mesh job to such a worker in the same way.

### W2: a `solver-worker` service

- `compose.yaml` gets a service `solver-worker` from the backend image:
  `celery -A febio_platform.app.worker worker -Q solver --concurrency 1 -n solver@%h`. The
  existing `worker` gets `-Q celery -n default@%h` (Celery's default queue), so it never
  takes a simulation. The beat task `jobs.reconcile` stays on the default queue.
- **Health**: `check_workers` today pings with `limit=1` and reports `ok` as soon as any
  worker answers, so `/health` would stay green while `solver-worker` is down. It changes to
  ping with `limit=2` (one per worker service; it stops early when both answer and waits the
  whole timeout only when one is missing) and reports the solver worker as its own
  informational component, `solver_worker`, recognised by the `solver@` name. Like `workers`
  (REQ-BF-014), it does not make `/health` fail.
- **The solver must start, not only the worker** (spec 008, REQ-SR-054). When `solver-worker`
  starts, the adapter runs FEBio once on the smoke model, which is shipped in the image and
  takes about a second. If that fails, the worker exits, so it never answers and Compose
  restarts it. The FEBio version from that run is kept in the worker. `check_workers` asks
  the workers with a small inspect command of the jobs module instead of `ping`. The command
  returns each worker's name and the facts the worker registered: here the solver adapter
  registers the FEBio version, which `/health` shows. The jobs module only passes these
  facts on and does not import the solver adapter. The Compose healthcheck of `solver-worker`
  uses the same command (`-d solver@$$HOSTNAME`). `deploy.sh` already runs
  `docker compose up --wait`, so a staging deployment whose solver does not start fails
  (REQ-SR-064).
- `register_job_type` gets an optional `queue` argument (default: the default queue). The
  simulation job type of #45 registers with `queue="solver"`. This is a change to the job
  module's Celery routing, and this ADR is the ADR that `jobs/internal/celery_app.py`
  requires for it. The reliability settings (late acknowledgement, prefetch 1, visibility
  timeout derived from the largest runtime) stay as they are, and apply to both queues.
- **Limits** (Compose `cpus` and `mem_limit`; values in `.env`, defaults below):
  - local: no CPU limit, `SOLVER_MEMORY_LIMIT` 4g;
  - staging (`deploy/compose.prod.yaml`): `cpus` 1.5 and 3g on the 2 vCPU / 8 GB VM. That
    leaves at least half a core for PostgreSQL, Valkey, the API and Caddy.
  - FEBio's OpenMP threads come from a new `SOLVER_THREADS` setting (default 2). The adapter
    passes it as `OMP_NUM_THREADS`, with `OMP_WAIT_POLICY=passive`, so threads that wait do
    not spin against the CPU quota.
  - All numbers are first guesses. #43 measures the smoke model and the #21 O-ring model on
    the VM and records the values in the spec. It compares 1 and 2 threads under the
    1.5-CPU quota: in #21, two runs side by side took 13 to 17 minutes instead of 2, so
    oversubscription is expensive, and the default may become 1.
- `init: true` on `solver-worker`, so that an orphaned process is reaped by an init process.
- FEBio runs **in the `solver-worker` container**, as a child process of the Celery worker,
  not in a container of its own (L3): the adapter can then read its log, signal it and kill
  it directly, without the Docker socket. Risk accepted: FEBio parses `.feb` files that the
  backend generates from users' setups, so a flaw in its input parser would run inside the
  worker. With tens of signed-in users this is acceptable; the upgrade path, if needed, is a
  throwaway container per run without network, with a read-only root and dropped
  capabilities.

### Stopping a run

- The adapter starts `febio4` in its own process group (`start_new_session=True`), with its
  working directory under the job's run directory on the `filedata` volume. It runs as the
  image's non-root `app` user.
- The command runs under coreutils `timeout --kill-after=30s <max_runtime_seconds>`, so FEBio
  ends even if Celery's hard limit kills the Python process that started it.
- When the handler ends early (Celery's `SoftTimeLimitExceeded`, a failed job, worker
  shutdown), the adapter sends `SIGTERM` to the process group, then `SIGKILL` after a grace
  period shorter than `HARD_LIMIT_EXTRA_SECONDS`.
- When the Python pool process dies without running that code (killed by the memory limit,
  for example), `timeout` alone would keep FEBio alive until `max_runtime_seconds`, next to
  the next job, which `run_job` starts after marking the old one `worker_lost`. Two guards
  close this gap:
  - the adapter starts `timeout` with the parent-death signal set to `SIGTERM`
    (`prctl(PR_SET_PDEATHSIG)` in the child before `exec`). `timeout` passes `SIGTERM` on
    to FEBio and sends `SIGKILL` after 30 s;
  - before it starts a run, the adapter ends any `febio4` process group still left in the
    container. With concurrency 1 there is never a run that should still be going.
- If FEBio ends by `SIGKILL` that the adapter did not send, the job fails with the code
  `solver_killed` and a message that says the solver was killed from outside, most likely
  because the run needed more memory than `SOLVER_MEMORY_LIMIT`. The adapter raises FEBio's
  `oom_score_adj` so that, at the memory limit, the kernel ends FEBio before the Python
  process (REQ-SR-026).
- **Error codes** (spec 008, REQ-SR-037): `JobErrorCode` gains `solver_stalled` and
  `solver_killed`. The jobs module offers handlers a general exception that carries one of
  its documented codes and a detail. A handler that raises anything else still fails with
  `job_error`. This changes the API, so `openapi.json` is regenerated.
- The worker's `stop_grace_period` stays at 30 s. A deployment that restarts
  `solver-worker` therefore ends the running simulation. The reconciler (research R7) marks
  the job as failed. Resuming runs is out of scope.

### Per-run time limit

A fixed limit per job type fits no simulation well: in #21 the same mesh needed far more
steps at μ 0.05 than at μ 0.01, and one run took 2 minutes alone but 13 with a second beside
it. Three layers:

1. **Ceiling per job type** (unchanged): `register_job_type("simulation", …,
   max_runtime_seconds=…)`, at most `JOB_MAX_RUNTIME_LIMIT_SECONDS`. The broker's
   visibility timeout stays derived from that limit, so a running job is never redelivered
   (REQ-BF-047).
2. **Limit per run**: `submit_job` gets an optional `max_runtime_seconds`. A value above the
   job type's ceiling, or not positive, is rejected with `ValueError`, so a caller's bug is
   visible instead of silently clamped; without it, the ceiling applies. The job row already
   stores the value, and the reconciler and the Celery soft and hard limits already read it
   per job, so only the submit path changes. The simulation feature (#45) sets it to
   `clamp(k × estimate, floor, ceiling)` from a run-time estimate; how it estimates is #45's
   decision.
3. **Stall timeout in the adapter**: while FEBio runs, the adapter reads the simulation time
   from its log (`SolverAdapter.progress`). If no time step converges for
   `SOLVER_STALL_TIMEOUT_SECONDS` (default 600, or the run's own value from the calling
   feature), it stops the run as above and the job fails with the code `solver_stalled`. This catches a cutback spiral long before any overall limit.
   The adapter does not stop a run because its progress projects past the limit: progress is
   not linear in time (the contact phase around the peak force is the slow part). The
   projection is only an estimate of the time left, for display.

### CI smoke test

- The backend e2e job already builds the backend image. A new e2e test submits the spike's
  one-element smoke model (`spikes/021-oring-febio/smoke/cube.feb`, made by the team and
  moved to `backend/tests/fixtures/`) through the solver adapter in `solver-worker`.
- Until #45 adds the simulation job type, the test goes through a test-only job type,
  `solver_smoke`, registered on the `solver` queue only when `DUMMY_JOBS_ENABLED` is set,
  as the `dummy` job type is. It runs the fixture through `SolverAdapter` and returns the
  reaction force. Going through the job system rather than `docker compose exec` also tests
  the queue routing, the limits and the stopping code that a real simulation uses.
- It checks that FEBio reports `N O R M A L   T E R M I N A T I O N`, and that the reaction
  force is within 0.5 % of the exact finite-strain value, 0.02481 N (+1.0 % over E·A·ε;
  spec 008, REQ-SR-062). The spike got +1 % over E·A·ε.
- The test fails if FEBio is missing, fails to start, or fails. The partner's reference case
  is a separate, slower test (#76).

### Consequences

- Good, because every component is open source and its licence allows commercial use;
  nothing needs an account, a download behind a login, or a licence key (drivers 1, 2).
- Good, because the build is exactly the one whose results matched the partner's reference
  in #21 (driver 3).
- Good, because the version is pinned by tag and commit and checked at build time, and CI
  rebuilds it from public sources (driver 2).
- Good, because one image keeps the deployment as ADR-012 describes it: one more service,
  no new GHCR package, no new image to clean up (driver 4).
- Good, because simulations run one at a time in a container with a CPU and memory limit,
  and geometry imports keep their own worker (driver 5).
- Good, because only `solver_adapter` starts FEBio, inside the worker's own container; no
  Docker socket and no second service that starts processes (driver 7).
- Bad, because Skyline is slower than Pardiso by one to two orders of magnitude on larger
  models (ADR-012 appendix), and symmetric only. The O-ring wedge has 914 nodes and runs in
  minutes, but finer meshes or full 3D models may not. See "Revisit".
- Bad, because `api`, `migrate` and `scheduler` carry FEBio (about 30 MB) that they never
  run.
- Bad, because a cold build of the backend image gets slower by the FEBio compile (several
  minutes on a 2-core runner, estimated), whenever the layer cache misses.
- Bad, because with `cpus` 1.5 a simulation on staging runs at most 1.5 cores, and a second
  simulation waits in the queue. That is acceptable for tens of users. A larger VM or the
  chair's VM (ADR-012, A2) raises the limit without changing the layout.
- Neutral, because the queue split changes how the job module talks to Celery; it is a small
  change (one routing argument), but it is a change to a file that ADR-002 guards.

### Confirmation

This decision is followed when:

- the backend Dockerfile builds FEBio from tag `v4.13` and fails if the commit differs, and
  the image contains `/opt/febio/LICENSE`;
- `docker compose up` starts `solver-worker`, which consumes only the `solver` queue, with
  concurrency 1, `init: true` and the configured limits; the staging override sets `cpus`
  and `mem_limit`;
- `uv run lint-imports` and the Ruff `banned-api` rule pass: no module except
  `solver_adapter` starts a process (REQ-BF-053);
- the CI e2e job runs the smoke model through the adapter and fails without normal
  termination;
- a test shows that a run past its time limit leaves no `febio4` process in the container,
  and another that killing the pool process during a run ends FEBio before the next job
  starts;
- a test shows that a FEBio process killed from outside fails the job with `solver_killed`
  and the memory-limit message;
- `submit_job` accepts a per-run `max_runtime_seconds` and rejects one above the job type's
  ceiling, and a test shows the stall timeout stops a run whose time steps stop converging;
- `specs/001-backend-foundation/contracts/jobs-module.md` documents the `queue` argument of
  `register_job_type` and the per-run `max_runtime_seconds` of `submit_job`, each with a
  REQ-ID, and spec 001 notes that a job type on a queue other than the default needs a worker
  that consumes it (an exception to REQ-BF-043);
- `/health` reports `solver_worker` separately with the FEBio version, and tests show it is
  `unavailable` while `worker` answers and `solver-worker` does not, and while FEBio cannot
  start in `solver-worker`;
- `compose.yaml`, `deploy/compose.prod.yaml`, `.env.example`,
  `contracts/configuration-and-logs.md` (new `SOLVER_THREADS`, `SOLVER_MEMORY_LIMIT`,
  `SOLVER_CPUS`, `SOLVER_STALL_TIMEOUT_SECONDS`) and the README describe it.

## Pros and Cons of the Options

### O1. Build from source without MKL (chosen)

- Good, because everything is MIT or system libraries with permissive terms. (Driver 1)
- Good, because it is pinned and rebuilt from GitHub. (Driver 2)
- Good, because it is the build that matched the reference in #21. (Driver 3)
- Good, because it builds on x86_64 and arm64 with the same options. (Driver 4)
- Bad, because Skyline is slow on large models and symmetric only.
- Bad, because FEBio's non-MKL Linux build is not part of FEBio's own CI: the OpenMP link
  flags are a workaround, and a future release could break it. The pin and the smoke test
  catch that at upgrade time.

### O2. Build from source with Intel oneMKL (Pardiso)

- Good, because Pardiso is much faster and handles non-symmetric matrices, which suits
  sliding contact with friction.
- Bad, because oneMKL is licensed under the Intel Simplified Software License. It is free of
  charge and allows commercial redistribution. But it is a proprietary licence: binary
  redistribution without modification, and no reverse engineering. So it is not open source,
  and the constitution does not allow it as a dependency. Using it would need a constitution
  amendment first. (Driver 1)
- Bad, because the MKL libraries add several hundred MB to the image, and Intel lists only
  Intel processors in oneMKL's system requirements, so arm64 laptops could not build the same
  image. (Driver 4)

### O3. The official pre-compiled Linux build

- Good, because no compile step in CI.
- Bad, because FEBio's GitHub releases have no binary assets (checked for v4.11 to v4.13).
  Linux builds come only as the FEBio Studio `.run` installer from febio.org, a download that
  community Dockerfiles fetch with session cookies. There is no published checksum and no
  stable URL to pin. (Driver 2)
- Bad, because the official build links Intel MKL (it offers Pardiso), so it brings the same
  licence problem as O2. (Driver 1)
- Bad, because the installer brings FEBio Studio (a GUI) as well, and there is no arm64 Linux
  build. (Driver 4)

### O4. Build with SuperLU_MT or HYPRE

FEBio 4.13's `NumCore/` registers these solvers. Without MKL, only `skyline`,
`superlu_mt` (with SuperLU_MT) and the HYPRE solvers can actually be used: `bicgstab` builds,
but its preconditioners (`ilu0`, `ilut`, `ichol`) need MKL; `pardiso`, `mkl_dss`, `fgmres`
and `cg` need MKL; `pardiso-project` needs Panua's commercial licence; `accelerate` is macOS
only.

- Good, because SuperLU_MT (v4.1.0) has a BSD-style licence from Lawrence Berkeley National
  Laboratory, and HYPRE is Apache-2.0 or MIT; both allow commercial use. FEBio's CMake has
  `USE_SUPERLU_MT` and `USE_HYPRE` switches. (Driver 1)
- Good, because SuperLU_MT is a direct, multithreaded solver for symmetric and
  non-symmetric matrices. It would allow the non-symmetric contact stiffness that FEBio
  recommends for sliding-elastic contact, which may also cut the many time-step cutbacks of
  #21.
- Bad, because neither was tried in #21. SuperLU_MT has to be built from source, and FEBio's
  `BUILD.md` does not cover it; HYPRE needs MPI headers in FEBio's build (a "temp fix" in its
  `CMakeLists.txt`). Neither has been compared with the reference. (Driver 3)
- Bad, because HYPRE is iterative (algebraic multigrid), which converges poorly for nearly
  incompressible rubber with contact penalties.
- Neutral: solver spike 3 (#122) tries SuperLU_MT first, after this image exists.

### L1. FEBio in the backend image (chosen)

- Good, because it is one image, one GHCR package, one cleanup job, as ADR-012 set up.
- Good, because the worker code and FEBio come from the same commit; they cannot be deployed
  in mismatched versions.
- Bad, because services that never run FEBio carry it (about 30 MB).

### L2. A separate solver-worker image

- Good, because `api`, `migrate` and `scheduler` stay without FEBio.
- Bad, because it adds a GHCR package, a second "keep two versions" step and a second push per
  deployment. Most of its layers are the backend's; whether GHCR stores shared layers once
  for both packages is not documented clearly. (Driver 4)
- Bad, because both images must be built from the same commit, or the worker runs other code
  than the API. A multi-target Dockerfile solves this, at the cost of more CI configuration.

### L3. A FEBio-only container called by the worker

- Good, because the FEBio image is tiny and independent of Python.
- Bad, because calling it needs either the Docker socket in the worker, which is root access to
  the host, or a small HTTP service inside the FEBio container that starts processes. That
  is a second place that starts processes, outside `solver_adapter`. (Driver 7)
- Bad, because the model files would have to be shared on the `filedata` volume with a third
  container, and timeouts and cancellation would go over the network. (Driver 6)

### W1. The existing worker with a CPU limit

- Good, because no new service and no queue change.
- Bad, because with concurrency 2, two simulations can run at once on 2 vCPU, or a
  simulation and a geometry import share the limit. A long simulation then delays imports
  that users wait for in the browser. (Driver 5)
- Bad, because a limit on the whole worker also slows geometry imports, which need no limit.

### W2. A `solver-worker` service on its own queue (chosen)

- Good, because simulations run one at a time, within their own limits, and imports never
  wait behind them. (Driver 5)
- Good, because the limits sit on the one container that runs FEBio, as ADR-012 asked for.
- Good, because the `queue` argument also serves a mesher worker, if ADR-013's mesh job needs
  its own image (#101).
- Bad, because the job module gains a queue argument, a change to code that ADR-002 guards.
- Bad, because one more long-running container on the VM (one more Python process, about
  150 MB memory, estimated).

## More Information

Sources (read on 2026-12-16):

- FEBio licence (MIT), `CMakeLists.txt` options (`USE_SUPERLU_MT`, `USE_HYPRE`, MKL libraries)
  and releases, at tag `v4.13`: <https://github.com/febiosoftware/FEBio>
- FEBio downloads (FEBio Studio installer): <https://febio.org/downloads/>; a community
  Dockerfile that fetches the installer with cookies:
  <https://code.rc.uab.edu/rc-data-science/community-containers/febiostudio/-/blame/main/Dockerfile>
- Intel oneMKL licence FAQ (always the Intel Simplified Software License; redistribution
  allowed): <https://www.intel.com/content/www/us/en/developer/articles/tool/onemkl-license-faq.html>;
  licence text:
  <https://www.intel.com/content/dam/develop/external/us/en/documents/pdf/intel-simplified-software-license.pdf>
- FEBio 4.13 linear solvers and their build guards: `NumCore/NumCore.cpp` and the solver
  sources in `NumCore/`; `BUILD.md` (MKL and HYPRE dependencies)
- SuperLU_MT licence (`License.txt`, LBNL BSD-style) and release v4.1.0:
  <https://github.com/xiaoyeli/superlu_mt>; HYPRE (`LICENSE-APACHE`, `LICENSE-MIT`):
  <https://github.com/hypre-space/hypre>
- Solver spike 1: `spikes/021-oring-febio/NOTES.md`, issue #21; ADR-012 appendix (FEBio on
  aarch64, Skyline timings).

Not verified: the size of FEBio's files in the backend image and the cold compile time on a
GitHub-hosted runner (both measured in #43); whether the official FEBio Linux build links MKL
statically or ships it as shared libraries; whether FEBio 4.13 builds and runs with
SuperLU_MT v4.1.0 (#122); the memory a simulation of the #21 O-ring model needs (sets
`SOLVER_MEMORY_LIMIT`).

**Revisit this decision** when:

- solver spike 3 (#122) finds that SuperLU_MT is at least as accurate against the reference
  (#76) and faster or more robust than Skyline: amend the build in a follow-up ADR;
- a model of #42 or #45 does not converge with the symmetric stiffness, or takes longer than
  its time limit on staging, before #122 is done;
- ADR-014's step 3 (a revolved 180° or 360° hex8 model, about 15,000 to 30,000 elements) is
  to be promised in a spec: #122 must first show which solver runs that size within the
  limits on staging;
- the mesher of ADR-013 needs its own worker image (#99, #101): then decide whether FEBio
  moves with `solver-worker` into a second image (L2);
- the team wants Pardiso: that needs a constitution amendment for the MKL licence first, then
  a new ADR;
- FEBio publishes a release that changes the build (for example the non-MKL OpenMP link), or
  the project needs a FEBio feature from a newer version;
- the solver moves to another machine than the API (ADR-012 fallback hosts): then `filedata`
  needs shared storage, and L2 becomes more attractive.
