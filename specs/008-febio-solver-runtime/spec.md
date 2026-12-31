# Feature Specification: FEBio Solver Runtime

**Feature Branch**: `008-febio-solver-runtime`

**Created**: 2026-12-16

**Status**: Draft

**Input**: User description: "FEBio solver runtime (issue #43, spec 008, short name febio-solver-runtime). FEBio runs inside the stack so a worker can run simulations through the solver adapter. Scope: (1) FEBio is available to the solver worker in every environment (local docker compose, CI, staging), pinned to one version, and its licence is shipped with it; (2) the solver adapter can run a FEBio model to completion and report success, failure, progress (simulation time) and a log excerpt; replace the stub as the configured adapter where FEBio is available; (3) simulations run only in a dedicated solver worker on their own queue, one at a time, with configurable CPU, memory and thread limits; other jobs (geometry import) never wait behind a simulation; (4) a run that exceeds its time limit, whose job fails, or whose worker stops, leaves no solver process behind; (5) per-run time limit: submit_job accepts an optional max runtime per job, rejected if above the job type's ceiling or not positive; (6) stall timeout: a run whose time steps stop converging for a configurable time is stopped and the job fails with a clear message; (7) the health endpoint reports the solver worker separately (informational, like workers), and the solver worker has a container healthcheck; (8) CI runs a tiny smoke model (one hex8 element, 1% compression) through the adapter and fails if FEBio is missing or does not terminate normally, or the reaction force deviates more than 2% from E·A·ε; (9) configuration via environment variables (solver threads, memory limit, CPU limit, stall timeout) documented in Settings, .env.example and the configuration contract. Out of scope: generating FEBio input from a setup and the run-time estimator (#45), the reference-case validation test (#76), alternative linear solvers (#122), a per-run sandbox container. Design decisions are in ADR-015 (PR #123, proposed); requirements must not depend on its choices (build method, linear solver, image layout). REQ-ID prefix: REQ-SR."

## User Scenarios & Testing *(mandatory)*

This feature has no screen. Its users are:

- **feature developers**: team members who build features on top of the solver, first
  "running a simulation" (#45);
- **operators**: team members who run the local stack, CI and the staging instance (spec 005).

Product designers at the project partner benefit indirectly: their simulations will run on
this foundation, and a stuck or runaway simulation must not make the platform slow or
unavailable for them.

How the solver gets into the stack (build, version source, image layout, linear solver) is
decided in ADR-015. This spec states what the running system must do, so that it holds
whatever that ADR's review changes.

### User Story 1 - Run a FEBio model through the solver adapter (Priority: P1)

A feature developer has a prepared FEBio model (an input file in a directory). From a job
handler, they ask the solver adapter to run it, follow its progress, and collect the outcome:
whether the run ended normally, which output files it wrote, and an excerpt of the solver's
log. The same code works on the local stack, in CI and on staging, with the same solver
version everywhere.

**Why this priority**: Today the adapter is a stub (REQ-BF-055), so nothing in the platform
can simulate. Every later simulation feature (#45, #76) depends on this story; alone, it is
the minimum useful increment.

**Independent Test**: In the solver worker of the local stack, run the one-element smoke
model through the adapter and check that it reports success, a progress of 100 %, at least
one output file and a log excerpt that contains the solver's normal-termination message.

**Acceptance Scenarios**:

1. **Given** a model directory with a valid input file, **When** a job handler runs it
   through the adapter, **Then** the run ends normally and the adapter reports success, the
   output files written and a log excerpt.
2. **Given** a running model, **When** the job handler asks for progress, **Then** the
   adapter reports the simulation time reached and the fraction of the total simulation time.
3. **Given** an input file that the solver rejects (for example an unknown material), **When**
   it is run, **Then** the adapter reports failure and the log excerpt contains the solver's
   error message.
4. **Given** a model directory without an input file, **When** a job handler prepares it,
   **Then** the adapter raises a solver error naming the problem, and no solver process
   starts.
5. **Given** any environment of the stack (local, CI, staging), **When** an operator asks
   which solver version runs, **Then** the health endpoint shows the same pinned version
   (REQ-SR-054), and its licence text is shipped next to it.

---

### User Story 2 - CI catches a missing or broken solver (Priority: P1)

A team member changes the backend, the container build, or the solver version. CI runs a tiny
model whose answer is known from theory through the adapter, in an image built from the same
container build and commit as the one that is deployed. If the solver is missing, does not start, does not end normally, or gives a wrong
answer, CI fails before the change can be merged and deployed.

**Why this priority**: Without this check, a broken solver is found only when a user's
simulation fails on staging. It is also the constitution's requirement that simulation
features compare against a reference with a stated tolerance (Principle II).

**Independent Test**: In a branch, remove or break the solver in the image and push; the
smoke test job fails and names the reason. Restore it; the job passes.

**Acceptance Scenarios**:

1. **Given** a pull request that changes backend code, **When** CI runs, **Then** it runs the
   smoke model through the adapter in an image built the way the deployed one is.
2. **Given** a working solver, **When** the smoke model runs, **Then** it ends normally and
   the reaction force on the compressed face is within 0.5 % of the exact value for the smoke
   model (REQ-SR-062).
3. **Given** an image without the solver, or with a solver that does not end normally, **When**
   CI runs, **Then** the job fails and its log names which of the two happened.
4. **Given** a staging deployment whose solver does not start, **When** the deployment
   finishes, **Then** it fails (REQ-SR-064).

---

### User Story 3 - No run outlives its limits (Priority: P1)

A simulation runs longer than its time limit, stops making progress, or its job fails for
another reason, or the solver worker is restarted by a deployment. In every case the solver
process ends, no solver process is left running, and the job is marked failed with a reason
that a person can read. A feature developer can set a shorter time limit for a single run
than the job type allows.

**Why this priority**: On the 2-vCPU staging server, one leftover solver process would slow
everything down until someone notices and kills it by hand. Spike #21 showed runs that cut
their time step hundreds of times; such a run must not hold the solver for hours.

**Independent Test**: Run a model that takes longer than a short per-run limit; check that
the job fails with a timeout reason and that no solver process remains in the solver worker.
Repeat with a model that stops converging (stall), and with a restart of the solver worker
during a run.

**Acceptance Scenarios**:

1. **Given** a job submitted with a per-run time limit of 60 seconds and a model that needs
   longer, **When** the limit passes, **Then** the solver process ends, the job is `failed`
   with a timeout reason, and no solver process remains.
2. **Given** a running model whose time steps stop converging, **When** no time step has
   converged for the configured stall timeout, **Then** the run is stopped and the job is
   `failed` with the error code for a stalled solver and a message that says the simulation
   time it reached (REQ-SR-034, REQ-SR-037).
3. **Given** a running model that needs longer than the worker's stop grace period, **When**
   the solver worker is stopped (for example by a deployment), **Then** the solver process
   ends with it, and the job is `failed` as "worker lost" (REQ-BF-044). Every deployment to
   staging does this to a running simulation; see Assumptions.
4. **Given** a job type with a ceiling of one hour, **When** a feature developer submits a
   job of that type with a per-run limit of two hours, or of zero, **Then** the submission is
   rejected with an error, and no job record is left behind.
5. **Given** a job submitted without a per-run limit, **When** it runs, **Then** the job
   type's ceiling applies, as today.

---

### User Story 4 - Simulations do not slow down the rest of the platform (Priority: P2)

While a long simulation runs, a product designer uploads a geometry file and keeps working.
The geometry import starts at once and finishes as fast as when no simulation runs, and the
platform's pages stay responsive. A second simulation waits until the first one is done
instead of competing with it.

**Why this priority**: Simulations take minutes to an hour (spike #21: 2 to 17 minutes for
the first O-ring model). Without separation, they would block imports and starve the web
server on the shared 2-vCPU server (ADR-012). It matters as soon as simulations are offered
to users (#45), not before.

**Independent Test**: Start a long simulation, then submit a geometry import; measure that
the import starts within seconds and takes about as long as without the simulation. Submit a
second simulation and check that it stays `queued` until the first ends.

**Acceptance Scenarios**:

1. **Given** a simulation running in the solver worker, **When** a geometry import is
   submitted, **Then** another worker starts it within 10 seconds.
2. **Given** a simulation running, **When** a second simulation is submitted, **Then** it
   stays `queued` until the first one has finished, and then starts.
3. **Given** the configured CPU and memory limits for the solver worker, **When** a
   simulation runs, **Then** the solver worker uses no more than those limits.
4. **Given** a simulation that needs more memory than the solver worker's limit, **When** it
   runs, **Then** it ends, its job is `failed` with the error code for a killed solver and a
   reason that names the memory limit (REQ-SR-024, REQ-SR-026, REQ-SR-037), or as `worker lost` if the system ended the worker process
   itself (REQ-SR-036, REQ-BF-044), and the rest of the platform keeps working.

---

### User Story 5 - Operators see whether simulations can run (Priority: P2)

An operator opens the health endpoint, or looks at the container status on the server, and
sees separately whether the general worker and the solver worker are available, and which
solver version runs. The solver worker counts as available only if the solver itself starts.
When the solver worker is down or its solver is broken, the platform is still reported as up,
but the solver worker is marked unavailable.

**Why this priority**: With a separate solver worker, the existing worker check (REQ-BF-014)
would report "ok" while simulations cannot run. Operators need to see the difference, but a
missing solver worker must not take the whole platform down in monitoring.

**Independent Test**: Stop only the solver worker; the health endpoint still answers with
success, shows the general worker available and the solver worker unavailable, and the
container status shows the solver worker as not running or unhealthy.

**Acceptance Scenarios**:

1. **Given** all services running, **When** a client requests the health endpoint, **Then**
   it reports the general worker and the solver worker as available, each on its own.
2. **Given** the solver worker stopped and everything else running, **When** a client requests
   the health endpoint, **Then** it responds with success within 2 seconds (REQ-BF-013) and
   marks the solver worker unavailable.
3. **Given** the solver worker process hangs or stops answering, **When** the container
   runtime checks it, **Then** the solver worker is reported unhealthy.
4. **Given** a solver worker that answers but whose solver is missing or does not start,
   **When** a client requests the health endpoint, **Then** the solver worker is marked
   unavailable (REQ-SR-054).

---

### Edge Cases

- **Solver writes huge output**: a model that writes very large result files fills the
  shared file volume. The run's output stays inside its own run directory; limits on output
  size belong to #45, which decides what is stored. This feature logs the size of the output
  at the end of a run.
- **Two runs of the same job**: a job delivered twice (REQ-BF-041) must not start the solver
  twice in the same run directory; the second delivery finds the job already started and does
  not run it.
- **Time limit and stall at the same moment**: whichever is reached first stops the run; the
  job's reason names that one.
- **Solver ends normally but writes no output file**: the adapter reports success with an
  empty list of output files and the log excerpt; it is up to the calling feature to treat
  that as an error.
- **Solver prints a normal-termination line but exits with an error code**, or the other way
  round: the run counts as successful only if both say so.
- **Model directory path with unusual characters**: the adapter never passes user-supplied
  names to the solver; directories are created by the platform (AGENTS.md, uploaded files are
  untrusted).
- **Solver not installed** (for example a developer's own image without it): the adapter
  reports a clear solver error when a run is started, and the health endpoint still answers;
  the stub stays available for tests that do not need the solver.
- **Thread setting larger than the CPU limit**: the run still works; the solver is not given
  more threads than configured.
- **Clock change or suspend on a laptop** during a run: limits are measured in elapsed
  run time on the worker, not wall-clock dates.
- **One honest time step takes longer than the stall timeout** (a large model, for example
  ADR-014's revolved model with a slow linear solver): the default stall timeout would stop a
  run that is still working. The calling feature can set a longer stall timeout for such a
  run (REQ-SR-043).
- **Solver worker down when a simulation is submitted**: the job stays `queued` until the
  solver worker is back, then starts; it does not fail, because only running jobs are
  checked for overrun (REQ-BF-044). The health endpoint shows why it waits (REQ-SR-050), and
  #45 decides what the designer sees.

## Requirements *(mandatory)*

### Functional Requirements

**Solver availability**

- **REQ-SR-001**: The solver worker shall have the FEBio solver available in every
  environment of the stack: the local stack, CI and the staging instance.
- **REQ-SR-002**: The system shall use one pinned FEBio version in all environments; when the
  solver is built or fetched, the build shall fail if the obtained source or binary differs
  from the pinned one.
- **REQ-SR-003**: The deployed artefact shall contain the licence text of the solver and of
  every library shipped with it.
- **REQ-SR-004**: The solver and every library shipped with it shall be open source under a
  licence that allows commercial use (constitution, technical constraints); the licences shall
  be recorded in an ADR.

**Running a model through the solver adapter**

- **REQ-SR-010**: When a job handler prepares a model directory that contains exactly one
  solver input file, the solver adapter shall accept it; if the directory does not exist,
  contains no input file or more than one, then the adapter shall raise a solver error that
  names the problem, without starting the solver.
- **REQ-SR-011**: When a job handler runs a prepared model, the solver adapter shall start the
  solver on it as a separate process, with its working files inside the run's own directory,
  and return a handle to the run.
- **REQ-SR-012**: While a run is active, the solver adapter shall report progress as the
  simulation time reached, the fraction of the model's total simulation time, and the latest
  message from the solver's log. The message shall be at most 500 characters, with the
  characters of REQ-SR-014 replaced, and the memory the adapter uses to follow the log shall
  not depend on the size of the log or the length of its lines. One report of progress shall
  read at most 4 MiB of the log, so that a large or fast-growing log does not delay the
  checks of REQ-SR-030 to REQ-SR-034 and a stop; the next report carries on where it ended.
  Reading the log for a progress report and for a stop at the same time shall neither lose a
  line nor read one twice.
  *(Limits after the review of #155, issue #159; read limit and concurrent reading after the
  review of #162, issue #168.)*
- **REQ-SR-013**: When a run has ended, the solver adapter shall report it as successful only
  if the solver reported normal termination and exited without an error; otherwise as failed.
- **REQ-SR-014**: When a run has ended, the solver adapter shall report the output files the
  run wrote and an excerpt of the solver's log (at most 100 lines of at most 500 characters
  each, read from the last 64 KiB), which includes the solver's final status message or error.
  The read limit counts bytes, so lines of multi-byte characters can give fewer than 100
  lines. In this excerpt and in the error output of REQ-SR-078, the adapter shall drop a
  first line only when the read limit cut it, and shall replace control characters other
  than the tab, Unicode line and paragraph separators and bidirectional control characters.
  *(Limits on size and control characters after the review of #153, issue #154.)*
- **REQ-SR-015**: If a run is collected before it has ended, then the solver adapter shall
  raise a solver error (as the stub does, spec 001 contract).
- **REQ-SR-016**: The configured solver adapter shall be the FEBio adapter in every
  environment of the stack; the stub (REQ-BF-055) shall be used only when a test selects it
  explicitly, and shall never be selected because the solver is missing.
- **REQ-SR-017**: If a run is started where the solver is not installed or cannot be
  executed, then the solver adapter shall raise a solver error that says so.
- **REQ-SR-018**: The solver adapter shall start the solver with the configured number of
  threads.
- **REQ-SR-019**: Only the solver adapter shall start the solver or any other process
  (REQ-BF-053, unchanged).
- **REQ-SR-077**: The solver adapter shall start the solver with only the environment it needs
  to run (search path, home directory, locale, time zone, temporary directory, the solver's
  library path and its thread settings), and never with the backend's database or broker
  address or its secrets. *(Added after the review of #145.)*
- **REQ-SR-078**: When a run has ended, the solver adapter shall report the solver's exit code
  and the last lines of its error output (at most 20 lines of at most 500 characters each, read
  from the last 16 KiB), also when it reports the run as
  stalled, timed out or killed (REQ-SR-024, REQ-SR-030, REQ-SR-034), and shall log that error
  output with the run's end event (REQ-SR-072) when the run did not succeed. If the startup
  check (REQ-SR-054) fails because the solver did not end the smoke model normally, or
  stalled, timed out or was killed, then the reason it reports shall include both. If a
  signal ended the solver, directly or through the time-limit wrapper, then the solver
  adapter shall report that signal by name, not only as an exit code, in the run's end
  event, the startup check's reason and the smoke job's error.
  *(Added after the reviews of #145 and #146; limits on size and signals by name after the
  review of #146.)*

**Separate solver worker**

- **REQ-SR-020**: The solver worker shall run only jobs of solver job types, and no other
  worker shall run them. A job type registered without a queue shall run on the general worker
  (REQ-SR-025).
- **REQ-SR-021**: The solver worker shall run at most one job at a time; further solver jobs
  shall stay `queued` until it is free.
- **REQ-SR-022**: While a simulation runs, the general worker shall start other submitted jobs
  as if no simulation were running.
- **REQ-SR-023**: The solver worker shall be limited to a configured amount of CPU and memory.
- **REQ-SR-024**: If the solver process is killed from outside the adapter (as when the
  solver worker reaches its memory limit), then the system shall set the job's status to
  `failed` with the error code for a killed solver (REQ-SR-037) and a reason that says the
  solver was killed and names the memory limit as the likely cause.
- **REQ-SR-025**: When a feature registers a job type, it shall be able to name the worker
  queue its jobs run on; a job type registered without one shall run on the general worker,
  as today.
- **REQ-SR-026**: When the solver worker reaches its memory limit while a run is active, the
  solver process shall be the first process ended, before the worker process that started it.
- **REQ-SR-027**: The solver process shall run without root rights.

**Stopping runs**

- **REQ-SR-030**: If a run is still active when its job's maximum run time is reached, then
  the system shall end the solver process and every process it started within 60 seconds,
  and set the job's status to `failed` with a timeout reason (REQ-BF-040).
- **REQ-SR-031**: If the job handler ends for any reason while a run is active (an error, a
  stall), then the solver adapter shall end the solver process and every
  process it started before the handler returns.
- **REQ-SR-032**: When the solver worker is stopped while a run is active, the solver process
  shall end no later than the worker itself. If the run does not end within the worker's stop
  grace period, then the job shall be `failed` as "worker lost" (REQ-BF-044); a run that ends
  within it keeps its normal result.
- **REQ-SR-033**: After any of the cases in REQ-SR-030 to REQ-SR-032 and REQ-SR-036, no
  process started for that run shall remain in the solver worker.
- **REQ-SR-034**: If no time step of a run has converged for the configured stall timeout,
  then the solver adapter shall stop the run, and the system shall set the job's status to
  `failed` with the error code for a stalled solver (REQ-SR-037) and a message that says for
  how long it stalled and the simulation time it reached. While the adapter has not yet read
  the log up to its end (the read limit of REQ-SR-012), that time shall not count towards
  the stall timeout, so that a run whose log grows faster than it is read is not stopped as
  stalled. *(Review of #169.)*
- **REQ-SR-035**: The solver adapter shall not stop a run because its progress suggests it
  will exceed its time limit; only the limit itself (REQ-SR-030) and the stall timeout
  (REQ-SR-034) stop a run.
- **REQ-SR-036**: If the worker process that started a run ends unexpectedly while the solver
  worker keeps running (for example, killed by the memory limit), then the solver process
  shall end within 60 seconds, and in any case before the solver worker starts another run.
- **REQ-SR-037**: A job whose solver stalled (REQ-SR-034) or was killed from outside
  (REQ-SR-024) shall fail with its own machine-readable error code, `solver_stalled` or
  `solver_killed`, next to the existing `job_error`, `timeout` and `worker_lost`
  (REQ-BF-040, REQ-BF-044). The jobs module shall offer job handlers a general way to fail
  with one of its documented error codes; it shall not know about the solver.

**Per-run time limit**

- **REQ-SR-040**: When a job is submitted with a maximum run time, the system shall use that
  value instead of the job type's maximum run time for that job, everywhere the job's run time
  is enforced (REQ-BF-040, REQ-SR-030).
- **REQ-SR-041**: If a job is submitted with a maximum run time that is not positive or is
  above its job type's maximum run time, then the system shall reject the submission with an
  error that names the allowed range, and shall not leave a job record behind.
- **REQ-SR-042**: When a job is submitted without a maximum run time, the system shall use the
  job type's maximum run time, as today.
- **REQ-SR-043**: When a run is started with its own stall timeout, the solver adapter shall
  use it instead of the configured default; if it is not positive, the adapter shall raise a
  solver error without starting the solver.

**Health**

- **REQ-SR-050**: When a client requests the health endpoint, the backend shall report the
  availability of the general worker and of each worker that has its own queue (today the
  solver worker) separately, all as information only (as REQ-BF-014).
- **REQ-SR-051**: If the solver worker is unavailable but the backend, database and job queue
  are reachable, then the health endpoint shall still respond with a success status and mark
  the solver worker as unavailable (as REQ-BF-015).
- **REQ-SR-052**: The health endpoint shall keep responding within 2 seconds (REQ-BF-013)
  when one or both workers do not answer.
- **REQ-SR-053**: The container stack shall check the solver worker's health and report it
  as unhealthy when it does not answer or its solver does not start.
- **REQ-SR-054**: The solver worker shall be reported as available only if the pinned solver
  starts in it and reports its version; the health endpoint shall report that version.

**CI smoke test**

- **REQ-SR-060**: When CI runs for a change to the backend or its container build, CI shall
  run the smoke model through the solver adapter in the solver worker, in an image built from
  the same container build and commit as the image that is deployed.
- **REQ-SR-061**: If the solver is missing, does not start, or does not report normal
  termination for the smoke model, then CI shall fail and name which of these happened.
- **REQ-SR-062**: If the smoke model's reaction force on its compressed face deviates by more
  than 0.5 % from the exact value 0.02481 N, then CI shall fail and report both values.
  The smoke model is one 1 mm × 1 mm × 1 mm hex8 element of neo-Hookean rubber
  (E = 2.456 MPa, ν = 0.495; spec 003 research R12), compressed by 1 % (0.01 mm) on its top
  face. The bottom face and two adjacent side faces are on rollers (symmetry planes); the
  other two side faces are free. This is uniaxial stress, so E·A·ε = 2.456 MPa × 1 mm² ×
  0.01 = 0.0246 N. The compared value is the total reaction force normal to the top face.
  For a nearly incompressible neo-Hookean solid at 1 % compression, the nominal stress is
  (E/3)(λ⁻² − λ) ≈ 1.010·E·ε, so the exact solution is 0.02481 N, +1.0 % from E·A·ε.
  One linear hex8 element represents this homogeneous deformation exactly, so the 0.5 %
  covers only the solver's convergence tolerance. (A check of ±2 % around E·A·ε would be
  −3 % to +1 % around the exact value, so it would let larger errors pass.)
- **REQ-SR-063**: The smoke model shall be made by the team, committed in the repository, and
  documented with its material, size, load and expected result; it shall contain nothing
  provided by the project partner.
- **REQ-SR-064**: When a staging deployment finishes, it shall fail if the solver worker is
  not available (REQ-SR-054).

**Configuration, logging and documentation**

- **REQ-SR-070**: The system shall read the solver's thread count, the solver worker's CPU
  limit and memory limit, and the stall timeout from environment variables, with documented
  defaults; each shall be listed in `.env.example` and in the configuration contract of
  spec 001.
- **REQ-SR-071**: The staging instance shall set the solver worker's CPU and memory limits
  so that at least half a CPU and 2 GB of memory remain for the other services on the 2-vCPU,
  8 GB server (ADR-012).
- **REQ-SR-072**: When a run starts and ends, the solver adapter shall log one structured
  event each, with the job and run identifiers, the solver version, the thread count, and at
  the end the outcome, the reason if stopped, the run time, the simulation time reached and
  the size of the output (ADR-004); it shall never log the contents of model or result files.
- **REQ-SR-073**: The README shall describe the solver worker, its limits and how to run the
  smoke model locally.
- **REQ-SR-074**: The jobs module's public contract in spec 001 shall document the queue of a
  job type (REQ-SR-025) and the per-run maximum run time (REQ-SR-040 to REQ-SR-042), and
  spec 001 shall note that a job type on another queue needs a worker that consumes it, as an
  amendment to REQ-BF-043. It shall also document the new error codes and how a handler fails
  with one (REQ-SR-037).
- **REQ-SR-075**: After the health response (REQ-SR-050, REQ-SR-054) and the job error codes
  (REQ-SR-037) change, the committed API description shall be regenerated (AGENTS.md).
- **REQ-SR-076**: The solver adapter interface in spec 001 (REQ-BF-054,
  `contracts/solver-adapter.md`) shall gain an operation that stops an active run, and the
  outcome of a run shall state why it was stopped (time limit, stall, killed from outside,
  worker shutdown). `run` shall return once the solver has started, instead of possibly
  blocking until it ends, so that progress and the stall timeout work. These amendments land
  in this feature's pull request.

### Key Entities

- **Solver run**: one execution of the solver on one model directory for one job. Has a run
  identifier, its job, its working directory, its start and end time, the simulation time
  reached, its outcome (succeeded, failed, stopped for timeout, stall, memory or worker
  shutdown), its output files and a log excerpt.
- **Solver worker**: the one worker that runs solver jobs, one at a time, within its CPU and
  memory limits. Has an availability shown on the health endpoint.
- **Job (extended)**: the existing job record (spec 001); its maximum run time can now be set
  per job at submission, within the job type's maximum.
- **Smoke model**: the team-made one-element model with a known small-strain answer, used by
  CI to check the solver.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Every merged backend change has passed the smoke model check in an image built
  from the same container build and commit as the deployed one; the check takes under 2 minutes of CI time once the image is built.
- **SC-002**: In repeated tests of each stopping case (time limit, stall, job error, worker
  stop, worker process killed; at least 5 runs each), no solver process is left behind in any run, and every job
  ends `failed` with the matching reason.
- **SC-003**: A geometry import submitted while a simulation runs starts within 10 seconds
  and finishes within 20 % of its time without a simulation running.
- **SC-004**: While a simulation runs on the staging instance, the platform's health endpoint
  responds within 0.5 seconds, and sign-in completes within 1 second. Sign-in
  gets an absolute bound because its password check is CPU-bound (about 50 ms with both
  vCPUs, ADR-010) and shares the CPU left beside the solver worker.
- **SC-005**: An operator can tell from the health endpoint, in one request taking under 2
  seconds, whether simulations can currently run.
- **SC-006**: A team member who did not build this feature runs the smoke model on the local
  stack by following only the README, in under 15 minutes after the stack has started.

## Assumptions

- The design choices (building the solver, the linear solver used, the container image
  layout, worker queue names, default limit values) are proposed in ADR-015 (PR #123). This
  spec does not depend on them; the plan of this feature records them once the ADR is
  accepted.
- FEBio 4.13 is the solver version found to work in solver spike 1 (#21), where it matched the
  project partner's reference within a few percent. The pinned version is the plan's
  decision.
- No user-facing screen or new API operation is part of this feature; the API changes are the
  health response (REQ-SR-050, REQ-SR-054) and two new job error codes (REQ-SR-037). Running a simulation from a setup, generating the solver
  input, estimating run times and storing or showing results are #45.
- The reference case against the project partner's values (#76), other linear solvers (#122)
  and running each simulation in its own throwaway container are out of scope.
- Cancelling a job is out of scope, as in spec 001. A later feature that cancels a simulation
  would use the adapter's stop operation (REQ-SR-076). Until then, a run started by mistake
  holds the solver worker until its time limit.
- **Accepted limit: every deployment to staging ends a running simulation.** Each merge to
  `main` deploys a new image, which recreates every backend container, also for changes to
  documents only. A running simulation that does not end within the worker's stop grace period
  then fails as "worker lost" (REQ-SR-032) and has to be started again; #45 tells the designer
  so. Waiting longer for running simulations during a deployment is left out until users run
  simulations often enough for this to matter.
- Removing the run directories of finished, failed and stopped runs belongs to #45 or the
  results feature, which decide what is kept; this feature only keeps each run inside its own
  directory.
- The staging server is the 2-vCPU, 8 GB x86_64 VM of ADR-012; developers may also run the
  stack on arm64 laptops. Default limits are first estimates and are measured on staging
  during implementation.
- "No solver process remains" is checked inside the solver worker's container; processes
  outside the stack are not the platform's concern.
- The stall timeout has a default of 10 minutes; the per-run time limit is chosen by the
  calling feature (#45), within the job type's maximum.
- This feature amends spec 001 (jobs-module contract, solver-adapter contract, REQ-BF-043,
  health, job error codes) in the same pull request (AGENTS.md, workflow step 5).
