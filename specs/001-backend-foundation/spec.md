# Feature Specification: Backend Foundation

**Feature Branch**: `feat/backend-foundation`

**Created**: 2026-11-30

**Status**: Approved (2026-11-30); amended 2026-12-01 after the PR #7 review (REQ-BF-045, REQ-BF-047, REQ-BF-063)


**Input**: User description: "Backend foundation for the simulation platform. This feature provides the base that later features (projects, geometry upload, simulation setup, jobs, results) build on. It contains no simulation logic yet. Scope: documented HTTP API with machine-readable API description and browsable docs page; health endpoint reporting backend, database and job queue reachability; relational database with versioned, automatically applied schema changes; long-running work only via a job queue and separate worker, with job status (queued, running, succeeded, failed) queryable through the API, proven by a dummy job; modular monolith with separate modules for later features plus a solver adapter interface (no FEBio implementation); whole backend stack starts locally with one command; configuration from environment variables, no secrets in the repository; structured logging for API requests and job execution. Out of scope: authentication, real simulation features, FEBio integration, frontend. Users of this feature are the other developers on the team and CI."

## Clarifications

### Session 2026-11-30

- Q: When a worker crashes or is stopped while a job is running, what should happen to that job? → A: Mark the job `failed` with reason "worker lost"; no automatic retry. The user resubmits if wanted.
- Q: Should the health endpoint also report whether at least one worker is running and taking jobs? → A: Yes, as information only: worker availability is reported, but a missing worker alone does not make overall health "not OK".
- Q: Should the endpoint for submitting a dummy job always be available, or only when a setting turns it on? → A: Controlled by a setting, on by default; when off, the endpoint is not offered and does not appear in the API description.
- Amendment 2026-12-01 (PR #7 review, approved by the author): the dummy-job setting is now **off by default**, because there is no authentication yet and anyone who can reach the API could queue jobs. Local development (`.env.example`) and CI turn it on. This replaces "on by default" in the answer above.
- Amendment 2026-12-02 (spec 004): every endpoint except health and the API description now requires sign-in (REQ-AU-010).

## User Scenarios & Testing *(mandatory)*

The users of this feature are the developers on the team (and the AI agents working for them)
and the CI pipeline. "Developer" below covers both.

### User Story 1 - Start the backend stack locally with one command (Priority: P1)

A developer clones the repository, provides local configuration from the documented example,
and starts the whole backend stack (API, database, job queue, worker) with a single command.
They open the health endpoint and see that every part is reachable.

**Why this priority**: Every other story and every later feature depends on developers being
able to run the stack. Without it, five people cannot work in parallel.

**Independent Test**: On a machine with only the documented prerequisites installed, clone the
repository, copy the example configuration, run the start command, and call the health
endpoint. It reports the backend, database and job queue as reachable.

**Acceptance Scenarios**:

1. **Given** a fresh clone and the example configuration, **When** the developer runs the
   documented start command, **Then** the API, database, job queue and worker all start
   without further manual steps.
2. **Given** the stack is running, **When** the developer calls the health endpoint,
   **Then** it reports the backend, database and job queue as reachable, the worker as
   available, and signals overall health as OK.
3. **Given** the stack is running and the database is stopped, **When** the developer calls
   the health endpoint, **Then** it reports the database as unreachable, the other parts as
   reachable, and signals overall health as not OK.
4. **Given** the stack is running, **When** the developer runs the documented stop command,
   **Then** all parts stop and persisted data is kept for the next start.

---

### User Story 2 - Submit a job and follow its status (Priority: P1)

A developer submits a dummy job through the API. The API answers at once with a job
identifier. A separate worker picks the job up, runs it for a few seconds and stores a fixed
result. The developer queries the job and sees it move from queued to running to succeeded,
and then reads the result.

**Why this priority**: The constitution forbids running simulations inside a web request.
This story proves the queue-and-worker mechanism that all simulation features will reuse.

**Independent Test**: With the stack running, submit a dummy job, poll its status until it
finishes, and check that the status sequence and the result match the spec.

**Acceptance Scenarios**:

1. **Given** the stack is running, **When** the developer submits a dummy job, **Then** the
   API responds within 1 second with a job identifier and the status `queued`, without
   waiting for the job to run.
2. **Given** a submitted dummy job, **When** a worker starts it, **Then** querying the job
   returns status `running`.
3. **Given** a running dummy job, **When** it completes, **Then** querying the job returns
   status `succeeded` and the fixed result.
4. **Given** a dummy job submitted with a request to fail, **When** the worker runs it,
   **Then** querying the job returns status `failed` and a readable error message.
5. **Given** no job with a given identifier exists, **When** the developer queries it,
   **Then** the API answers with a "not found" error.
6. **Given** a job was submitted, **When** the API and worker are restarted, **Then** the
   job and its last status can still be queried.

---

### User Story 3 - Discover and use the documented API (Priority: P2)

A frontend developer or an agent opens the browsable API docs page, sees every endpoint with
its inputs and outputs, and downloads the machine-readable API description to generate a
client. CI checks that the committed API description matches the running code.

**Why this priority**: The constitution makes the backend API-first. Frontend and agents
must be able to build against the API without reading backend code.

**Independent Test**: With the stack running, open the docs page and fetch the API
description; check that every endpoint in this feature is listed with request and response
shapes. Change an endpoint without updating the committed description and check that CI
fails.

**Acceptance Scenarios**:

1. **Given** the stack is running, **When** a developer opens the docs page, **Then** every
   endpoint of this feature (health, job submission, job status) is listed with its inputs,
   outputs and error responses.
2. **Given** the stack is running, **When** a developer requests the machine-readable API
   description, **Then** it is returned in a standard format that client generators accept.
3. **Given** a change that adds or alters an endpoint, **When** CI runs and the committed API
   description has not been updated, **Then** CI fails and names the difference.

---

### User Story 4 - Add a feature module with clear boundaries (Priority: P2)

A developer starting a later feature (for example projects or geometry upload) finds an
empty module prepared for it, knows where code goes, and gets a CI failure if their module
reaches into another module's internals or touches the solver directly instead of going
through the solver adapter interface.

**Why this priority**: Five people and several agents will work in parallel. Clear module
boundaries prevent conflicts and keep the solver swappable (Principle V).

**Independent Test**: Add an import from one module's internals into another module, and an
import of the solver adapter's internals from a non-adapter module; check that CI fails for
both. Remove them and check that CI passes.

**Acceptance Scenarios**:

1. **Given** the repository, **When** a developer looks at the backend layout, **Then**
   separate modules exist for projects, geometry, simulation setup, jobs, results and the
   solver adapter, each with a documented public interface.
2. **Given** a module imports another module's internal code, **When** CI runs, **Then** the
   boundary check fails and names the offending import.
3. **Given** the solver adapter interface, **When** a developer reads it, **Then** it defines
   the operations later features need (prepare, run, report progress, collect results) and
   has no real solver implementation; a stub implementation exists for tests.

---

### User Story 5 - Diagnose behaviour from structured logs (Priority: P3)

A developer investigating a problem reads the logs of the API and the worker. Each API
request and each job state change appears as one structured entry with a timestamp, level,
module and a correlation identifier, so they can follow one request or job across the API
and the worker.

**Why this priority**: Useful from the first day of debugging and needed later for
token-usage logging of AI features (Principle IV), but the stack works without it.

**Independent Test**: Submit a dummy job, collect the logs of API and worker, and filter by
the job identifier; every state change of that job and the submitting request appear as
parseable structured entries.

**Acceptance Scenarios**:

1. **Given** the stack is running, **When** any API request completes, **Then** one
   structured log entry records the method, path, response status, duration and a request
   identifier.
2. **Given** a dummy job runs, **When** it changes state, **Then** one structured log entry
   records the job identifier, the old and new state and the time.
3. **Given** a request that submits a job, **When** a developer filters logs by its request
   identifier or job identifier, **Then** they find the entries from both the API and the
   worker.

---

### User Story 6 - Configure the stack without secrets in the repository (Priority: P3)

A developer or CI configures database location, queue location, log level and similar
settings through environment variables. The repository contains only an example
configuration with placeholder values.

**Why this priority**: Needed for CI and for any deployment, and required to keep secrets out
of the repository, but the default example values already make local development work.

**Independent Test**: Start the stack with a different database location through environment
variables only and check it is used; start it with a required setting missing and check it
refuses to start with a clear message; run the secret scan on the repository.

**Acceptance Scenarios**:

1. **Given** a required setting is missing, **When** the API or worker starts, **Then** it
   exits with an error message naming the missing setting.
2. **Given** environment variables that differ from the example, **When** the stack starts,
   **Then** the API and worker use the values from the environment.
3. **Given** the repository, **When** CI runs the secret scan, **Then** no credentials or
   real connection secrets are found.

---

### Edge Cases

- The job queue is unreachable when a developer submits a job: the API rejects the
  submission with a "service unavailable" error and does not record a job that will never
  run.
- No worker is running: submitted jobs stay `queued` and are picked up when a worker starts.
  The health endpoint shows the worker as unavailable while overall health stays OK.
- A worker crashes or is stopped while a job is `running`: the job is not retried
  automatically. It is marked `failed` with the reason "worker lost" as soon as the loss is
  detected, and at the latest when it exceeds its maximum run time. The user resubmits if
  they want to.
- The same job is delivered twice to workers (for example after a restart): it is executed
  at most once to completion and its stored result is not duplicated.
- The database is unreachable at startup: the API and worker wait and retry for a bounded
  time, then exit with a clear error; the health endpoint reports the database as
  unreachable while it is down.
- A pending schema change fails to apply: the backend does not start serving requests on a
  half-migrated database and logs the failure.
- The dummy-job setting is disabled and a client tries to submit a dummy job: the API
  answers "not found", as for any endpoint that does not exist.
- A dummy job request contains invalid input (for example a negative duration): the API
  rejects it with a validation error listing the invalid fields.
- Many dummy jobs are submitted at once: the API stays responsive and jobs are processed as
  workers become free.

## Requirements *(mandatory)*

Requirements use EARS notation. REQ-IDs have the form `REQ-BF-NNN` (BF = Backend Foundation)
and MUST be referenced by commits, tests and pull requests (Principle I).

### Functional Requirements

**API documentation**

- **REQ-BF-001**: The backend shall describe every HTTP endpoint, including request inputs,
  response outputs and error responses, in a machine-readable API description in a standard
  format.
- **REQ-BF-002**: The backend shall serve a browsable documentation page generated from the
  API description.
- **REQ-BF-003**: The repository shall contain a committed copy of the API description,
  generated with default settings, and when CI runs and the committed copy differs from the
  description generated from the code with default settings, CI shall fail.
- **REQ-BF-004**: When a request fails input validation, the backend shall respond with a
  client error that lists each invalid field and the reason.
- **REQ-BF-005**: The backend shall return all error responses in one consistent,
  documented structure.

**Health**

- **REQ-BF-010**: When a client requests the health endpoint, the backend shall report the
  reachability of the backend, the database and the job queue individually.
- **REQ-BF-011**: When all checked components are reachable, the health endpoint shall
  respond with a success status.
- **REQ-BF-012**: If any checked component is unreachable, then the health endpoint shall
  respond with a "service unavailable" status and name the unreachable component.
- **REQ-BF-013**: The health endpoint shall respond within 2 seconds, even when a checked
  component does not answer.
- **REQ-BF-014**: The health endpoint shall report whether at least one worker is available
  to take jobs, as information only. (Spec 008 reports the solver worker as its own
  component, REQ-SR-050.)
- **REQ-BF-015**: If no worker is available but the backend, database and job queue are
  reachable, then the health endpoint shall still respond with a success status and mark
  the worker as unavailable.

**Persistence**

- **REQ-BF-020**: The backend shall store persistent data, including job records, in a
  relational database.
- **REQ-BF-021**: The backend shall keep every database schema change as a versioned,
  ordered migration in the repository.
- **REQ-BF-022**: When the stack starts, the system shall apply all pending migrations
  before the API accepts requests.
- **REQ-BF-023**: If a migration fails, then the system shall not serve requests and shall
  log the failing migration.
- **REQ-BF-024**: The system shall keep persisted data across restarts of the stack.

**Jobs**

- **REQ-BF-030**: The backend shall never execute job work inside the handling of an HTTP
  request; all job work shall be executed by a separate worker process.
- **REQ-BF-031**: When a client submits a dummy job, the backend shall record the job with
  status `queued`, place it on the job queue, and respond with the job identifier and
  status within 1 second.
- **REQ-BF-032**: When a worker starts a job, the system shall set the job's status to
  `running` and record the start time.
- **REQ-BF-033**: When a job completes, the system shall set its status to `succeeded`,
  record the end time and store its result.
- **REQ-BF-034**: If a job raises an error, then the system shall set its status to
  `failed`, record the end time and store a readable error message.
- **REQ-BF-035**: When a client requests a job by identifier, the backend shall return its
  status, timestamps and, if finished, its result or error message.
- **REQ-BF-036**: If a client requests a job identifier that does not exist, then the
  backend shall respond with a "not found" error.
- **REQ-BF-037**: If the job queue is unreachable when a client submits a job, then the
  backend shall respond with a "service unavailable" error and shall not leave a `queued`
  job record behind.
- **REQ-BF-038**: The dummy job shall wait for a configurable number of seconds (default 5,
  maximum 60) and then return a fixed, documented result.
- **REQ-BF-039**: Where a dummy job is submitted with the option to fail, the dummy job
  shall fail with a fixed, documented error message.
- **REQ-BF-040**: If a job stays `running` longer than its maximum run time, then the system
  shall stop treating it as running and set its status to `failed` with a timeout reason.
- **REQ-BF-041**: If the same job is delivered to a worker more than once, then the system
  shall execute it to completion at most once and store at most one result.
- **REQ-BF-044**: If the worker running a job crashes or is stopped before the job
  finishes, then the system shall set the job's status to `failed` with the reason
  "worker lost" and shall not retry the job automatically.
- **REQ-BF-045**: The system shall offer the dummy job submission endpoint only while the
  dummy-job setting is enabled; the setting shall be disabled by default, and the example
  configuration for local development and CI shall enable it.
- **REQ-BF-046**: While the dummy-job setting is disabled, the backend shall not offer the
  dummy job submission endpoint and shall omit it from the API description; job status
  queries shall remain available.
- **REQ-BF-047**: If a job type is registered with a maximum run time above the configured
  maximum run time limit, then the system shall reject the registration; the job queue shall
  not hand a job to a second worker before that job's run time limit has passed.
- **REQ-BF-042**: The job status shall only move forward along `queued` → `running` →
  `succeeded` or `failed`; finished jobs shall not change status.
- **REQ-BF-043**: The jobs module shall be generic, so that later features can register new
  job types without changing the queueing and status-tracking mechanism. (Amended by spec
  008: a job type that names a queue other than the default also needs a worker service that
  consumes that queue, REQ-SR-025, REQ-SR-074.)

**Modular structure and solver adapter**

- **REQ-BF-050**: The backend shall be organised as one deployable application with
  separate modules for projects, geometry, simulation setup, jobs, results and the solver
  adapter, plus shared core functionality.
- **REQ-BF-051**: Each module shall expose a documented public interface, and other modules
  shall use only that interface.
- **REQ-BF-052**: When CI runs and a module uses another module's internal code, CI shall
  fail and name the violation.
- **REQ-BF-053**: When CI runs and any module other than the solver adapter refers to a
  solver directly, CI shall fail and name the violation.
- **REQ-BF-054**: The solver adapter shall define an interface with operations to prepare a
  simulation input, run it, report progress and collect results, without a real solver
  implementation. (Spec 008 adds the FEBio implementation and the operations `wait`,
  `started` and `stop`, REQ-SR-076.)
- **REQ-BF-055**: The solver adapter shall include a stub implementation that returns
  fixed results, for use in tests.

**Local stack and configuration**

- **REQ-BF-060**: When a developer runs the documented start command, the system shall start
  the API, database, job queue and worker together.
- **REQ-BF-061**: The system shall run every component in containers, as required by the
  constitution.
- **REQ-BF-062**: The system shall read all configuration, including database location,
  queue location and log level, from environment variables.
- **REQ-BF-063**: If a required configuration value is missing, empty or invalid (for example
  a database or queue location that is not a valid URL of the expected kind) at startup, then
  the API or worker shall exit with an error message naming the value, without printing it.
- **REQ-BF-064**: The repository shall contain an example configuration file with
  placeholder values and no real secrets, and the real configuration file shall be excluded
  from version control.
- **REQ-BF-065**: When CI runs, it shall scan the repository for secrets and fail if any are
  found.
- **REQ-BF-066**: The repository shall document the prerequisites and the commands to start,
  stop and reset the local stack.

**Logging**

- **REQ-BF-070**: The API and worker shall write logs as structured entries, one entry per
  line, each with a timestamp, level, module and message.
- **REQ-BF-071**: When an API request completes, the backend shall log one entry with the
  method, path, response status, duration and a request identifier.
- **REQ-BF-072**: When a job changes status, the system shall log one entry with the job
  identifier, job type, previous status, new status and, for submissions, the request
  identifier.
- **REQ-BF-073**: The system shall not write configuration secrets to the logs.
- **REQ-BF-074**: The system shall set the log level from configuration.

**Quality gates**

- **REQ-BF-080**: When CI runs, it shall run linting, type checks and the test suite, and
  fail if test coverage is below 70%, as required by the constitution.

### Key Entities

- **Job**: A unit of long-running work executed by a worker. Attributes: identifier, job
  type (for now only "dummy"), status (`queued`, `running`, `succeeded`, `failed`),
  input parameters, result (when succeeded), error message (when failed), created, started
  and finished timestamps. Later features (simulation runs) reuse this entity.
- **Health report**: The answer of the health endpoint. Attributes: overall status and one
  entry per component (backend, database, job queue, worker) with its reachability and, if
  unreachable, a short reason. Only backend, database and job queue affect the overall
  status; the worker entry is informational.
- **Module**: A part of the backend with its own responsibility and a public interface.
  Planned modules: projects, geometry, simulation setup, jobs, results, solver adapter,
  shared core.
- **Solver adapter interface**: The contract through which simulation modules will use a
  solver. Defines prepare, run, report progress and collect results; has only a stub
  implementation in this feature.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A team member with only the documented prerequisites installed goes from a
  fresh clone to a fully healthy local stack in under 10 minutes, using one start command
  and no manual steps beyond copying the example configuration (excluding first-time
  download time).
- **SC-002**: 100% of the endpoints in this feature appear in the API description and the
  docs page, and CI detects 100% of mismatches between code and the committed description.
- **SC-003**: Job submission answers within 1 second in 100% of cases, and a 5-second dummy
  job reaches `succeeded` within 10 seconds of submission when a worker is free.
- **SC-004**: With 20 dummy jobs submitted at the same time, the health endpoint keeps
  answering within 1 second and all 20 jobs eventually reach `succeeded`.
- **SC-005**: After stopping and restarting the stack, 100% of previously recorded jobs can
  still be queried with their last status.
- **SC-006**: CI fails for 100% of seeded boundary violations (cross-module internal access,
  direct solver access outside the adapter) in a test run.
- **SC-007**: For any dummy job, a developer can find every log entry for that job across
  API and worker by filtering on a single identifier.
- **SC-008**: The secret scan reports zero secrets in the repository, and test coverage is at
  or above 70%.
- **SC-009**: At least one other team member, who did not build this feature, confirms they
  started the stack and ran a dummy job using only the documentation.

## Assumptions

- The backend web framework is FastAPI ([ADR-001](../../docs/adr/ADR-001-backend-framework.md))
  and the job queue is Celery with a Redis-compatible broker
  ([ADR-002](../../docs/adr/ADR-002-job-queue.md)). The specific relational database,
  migration tool and logging library are chosen in the plan phase and recorded as ADRs.
- Developers have Docker (with Compose) and git installed; no other local installs are needed
  to run the stack.
- The dummy-job setting is off by default; local development and CI enable it through the
  example configuration. Real deployments leave it off.
- The maximum run time limit for any job type defaults to 6 hours and is configurable; real
  FEBio job types must stay within it.
- Authentication is specified in [spec 004](../004-user-auth/spec.md): every endpoint except
  health and the API description requires sign-in (REQ-AU-010).
- Jobs are not cancellable in this feature, and there is no endpoint to list all jobs; both
  can be added by the later jobs feature.
- Job records are kept indefinitely; a retention policy is decided when real simulation
  results make storage size relevant.
- The default maximum run time for a job is 10 minutes, configurable; real simulation jobs
  will set their own limits.
- One worker process is enough for local development; scaling workers is supported by the
  design but not tested beyond SC-004.
- The empty modules for later features contain only their structure and public interface
  placeholders, not behaviour.
- The API is versioned under a common path prefix (for example `/api/v1`) so that later
  breaking changes can be introduced without affecting existing clients.
