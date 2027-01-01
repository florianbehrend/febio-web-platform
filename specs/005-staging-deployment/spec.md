# Feature Specification: Staging Deployment

**Feature Branch**: `005-staging-deployment`

**Created**: 2026-12-03

**Status**: Approved (2026-12-03)

**Input**: User description: "Staging deployment of the current stack (GitHub issue #23; host decided in ADR-012, PR #31). The current stack (sign-in, setups, geometry upload and preview, materials) runs on one x86_64 VM on Google Cloud (Free Trial, started 2026-12-03, ends 2027-03-03) with the existing compose.yaml plus a production override, reachable over HTTPS on one origin, so the mid-term demo on 2026-12-16 runs on the deployed system. Acceptance from the issue: the app is reachable over HTTPS on one origin and sign-in works with the secure session cookie; migrations run on deploy; PostgreSQL and filedata are on durable storage and survive a restart; worker and scheduler run and a geometry upload is processed; configuration comes only from environment variables or the platform's secret store, no secrets in the repo, .env.example and configuration contracts updated for new variables; an admin account can be created with the existing CLI; README documents how to deploy and how to reach the staging instance. From ADR-012 "Required changes": Caddy in front of the nginx frontend obtains Let's Encrypt certificates; api and frontend ports are not published, only Caddy on 80/443; SESSION_COOKIE_SECURE=true and dummy jobs off; the per-address sign-in limit must still see the real browser address behind Caddy and nginx (nginx trusts only Caddy's fixed address via real-IP, FORWARDED_ALLOW_IPS unchanged; this changes spec 004 research R5); images built in CI and deployed to the VM (registry vs build on VM is open); nightly backups of the database and filedata kept 7 days and copied off the VM, with one tested restore (needed anyway to move to the follow-up host before the trial ends); a health check over HTTPS that alerts the team; access for team members via their own accounts and SSH keys, never shared passwords; the Google trial must never be upgraded to a paid account. Out of scope: release v0.1.0 and changelog (#24), FEBio (#21), a second environment."

## User Scenarios & Testing *(mandatory)*

The users of this feature are product designers at the project partner and the course supervisors, who
use the deployed platform ("user" below), and the team members who deploy and run it
("operator" below). The deployment target, one virtual machine running the documented
container stack behind a reverse proxy, is decided in ADR-012; this spec states what the
deployed system must do, not how.

### User Story 1 - Use the platform on the internet over HTTPS (Priority: P1)

A product designer or supervisor opens the staging address in a browser, anywhere on the
internet. The connection is encrypted and the browser shows no certificate warning. They sign
in with the account an operator created for them and use the platform as it works locally:
create a setup, upload a geometry file, see its preview, assign materials. The mid-term
presentation on 2026-12-16 is given on this instance.

**Why this priority**: The course requires "a running and deployed system whose structure
matches the documentation", and the mid-term demo depends on it. This story alone is the
minimum viable deployment.

**Independent Test**: From a machine outside the team's networks, open the staging address,
check the certificate, sign in with a test account, create a setup, upload a small STEP file
and wait for its preview.

**Acceptance Scenarios**:

1. **Given** the deployed instance, **When** a user opens the staging address over HTTPS,
   **Then** the sign-in screen appears and the browser reports a valid certificate for that
   address.
2. **Given** the deployed instance, **When** a user opens the staging address over plain
   HTTP, **Then** they are redirected to the HTTPS address.
3. **Given** a user account, **When** the user signs in on the staging address, **Then** they
   stay signed in across page reloads, and the session cookie is only ever sent over HTTPS.
4. **Given** a signed-in user, **When** they upload a geometry file to a setup, **Then** the
   import runs in the background and the preview appears as it does locally.
5. **Given** the deployed instance, **When** anyone tries to reach the backend, the database or
   the message broker directly instead of through the HTTPS address, **Then** the connection
   is refused.

---

### User Story 2 - Deploy a new version without manual steps on the server (Priority: P1)

An operator merges a change to the main branch, or starts a deployment of a chosen version.
The new version is built by CI and rolled out to the staging instance; database migrations run
before the new version serves requests. If the migration fails, the deployment stops and the
team sees that it failed.

**Why this priority**: The course requires CI/CD, and without automated deployment the
instance drifts away from the repository within days.

**Independent Test**: Start a deployment of a version that contains a new migration and check
that the migration was applied, the new version answers, and the deployment run reports
success. Start one with a deliberately failing migration and check that the deployment run
fails and names the failure.

**Acceptance Scenarios**:

1. **Given** a change merged to the main branch, **When** CI has passed, **Then** the change is
   deployed to the staging instance without anyone logging in to the server.
2. **Given** a version with a new database migration, **When** it is deployed, **Then** the
   migration is applied before the new version handles requests.
3. **Given** a version whose migration fails, **When** it is deployed, **Then** the deployment
   run fails visibly, and the instance does not run the new version against a half-migrated
   database.
4. **Given** a deployment, **When** an operator looks at it later, **Then** they can tell which
   commit is running on the instance.

---

### User Story 3 - Data survives restarts and can be restored (Priority: P1)

Setups, materials, accounts and uploaded geometry files stay after the stack or the whole
server restarts. Every night a backup of the database and the uploaded files is taken, kept
for 7 days and stored outside the server. An operator can restore a backup onto a fresh
server, for example if the server breaks or the free trial becomes unusable before the final
presentation.

**Why this priority**: Losing the demo data the night before a presentation, or at the end of
the trial, would undo the team's work. A tested restore is the only proof that the backups
work.

**Independent Test**: Create a setup with an uploaded geometry, restart the server, check that
both are still there. Restore last night's backup onto an empty server and check that the
setup, its geometry file and its preview are there and the user can sign in.

**Acceptance Scenarios**:

1. **Given** stored setups and geometry files, **When** the stack or the server restarts,
   **Then** all of them are still available.
2. **Given** the instance runs, **When** a day passes, **Then** a new backup of the database
   and the uploaded files exists outside the server, and backups older than 7 days are
   removed.
3. **Given** a backup, **When** an operator restores it onto a new server following the
   documented steps, **Then** the platform on the new server shows the same accounts, setups,
   materials and geometry files as at backup time.
4. **Given** a backup fails, **When** the night has passed, **Then** the team is notified.

---

### User Story 4 - The team notices when the instance is down (Priority: P2)

The instance is checked from outside at regular intervals. When it does not answer, or answers
that it is unhealthy, the team is notified without anyone having to look.

**Why this priority**: Supervisors may open the instance at any time; the team should hear
about an outage before they do. It is P2 because the platform works without it.

**Independent Test**: Stop the backend on the instance and check that the team receives a
notification within the check interval; start it again and check that the next check passes.

**Acceptance Scenarios**:

1. **Given** the instance is healthy, **When** the periodic check runs, **Then** it passes and
   nobody is notified.
2. **Given** the backend or the database is down, **When** the periodic check runs, **Then**
   the check fails and the team is notified.

---

### User Story 5 - Operators work with their own access (Priority: P2)

Each operator reaches the server and the cloud project with their own identity. Nobody shares
a password or a personal account. Secrets (database password, signing keys, deployment keys)
live only on the server or in the CI secret store, never in the repository. An administrator
creates user accounts on the instance with the existing account command.

**Why this priority**: Several team members must be able to fix the instance before a
presentation; shared credentials are a security and traceability problem. It is P2 because one
operator can run the first deployment.

**Independent Test**: A second team member connects to the server with their own key and
creates a user account with the account command; the repository's secret scan finds nothing.

**Acceptance Scenarios**:

1. **Given** a team member who was granted access, **When** they connect to the server, **Then**
   they use their own key or account, and their access can be revoked without affecting
   others.
2. **Given** an operator on the server, **When** they run the existing account command, **Then**
   a user account is created on the staging instance.
3. **Given** the repository, **When** the secret scan runs in CI, **Then** it finds no secrets
   of the staging instance.

---

### Edge Cases

- The certificate cannot be obtained (address not yet pointing to the server, rate limit): the
  instance does not fall back to plain HTTP for signed-in pages, and the operator sees why in
  the logs.
- The server's disk fills up (uploaded files, logs, backups, old images): logs are rotated and
  old images and backups are removed, so that the platform keeps running. If something else
  fills the disk, a deployment stops with a clear message and changes nothing (REQ-DP-054).
- A deployment starts while another is still running: the second waits or is refused; two
  deployments never run at the same time.
- A geometry import or a later long job is running when a deployment restarts the worker: the
  job ends as failed or lost according to the existing job rules (spec 001), not silently.
- The free trial's credit runs low before 2027-03-03: the team is warned in time to move to
  the follow-up host with a backup.
- A user's browser sends its own forwarding header to fake its address: the sign-in limit per
  client address still counts the real address.
- The server is replaced (new IP address): the staging address is moved to the new server
  without changing the application.

## Requirements *(mandatory)*

### Functional Requirements

**Reachability and HTTPS**

- **REQ-DP-001**: The staging instance shall serve the whole platform (frontend and API) under
  one public HTTPS address (one origin).
- **REQ-DP-002**: The staging instance shall present a certificate for that address that
  current browsers accept without a warning, and shall renew it before it expires without
  operator action.
- **REQ-DP-003**: When a request arrives over plain HTTP, the staging instance shall redirect
  it to the same path over HTTPS.
- **REQ-DP-004**: The staging instance shall accept connections from the internet only on the
  HTTP and HTTPS ports of its reverse proxy and on the operators' remote-access port; the
  backend, frontend server, database and message broker shall not be reachable from outside
  the server.
- **REQ-DP-005**: The staging instance shall run with secure session cookies enabled
  (REQ-AU-025, ADR-011) and with the dummy job endpoint disabled (REQ-BF-045).

**Client address behind the proxies**

- **REQ-DP-010**: While requests pass through the reverse proxy and the frontend proxy, the
  backend shall record the address of the browser that sent the request as the client address,
  for the per-address sign-in limit (REQ-AU-041) and the security event logs.
- **REQ-DP-011**: The frontend proxy shall accept a forwarded client address only from the
  reverse proxy's fixed address, and the backend shall accept it only from the frontend proxy's
  fixed address (spec 004 research R5); a forwarded address sent by any other sender shall be
  ignored.

**Same stack as documented**

- **REQ-DP-020**: The staging instance shall run the services, volumes and network defined in
  the repository's container stack definition, plus the reverse proxy, with
  deployment-specific settings kept in a separate override file in the repository.
- **REQ-DP-021**: The staging instance shall run the background worker and the scheduler, so
  that geometry imports are processed and lost or overdue jobs are marked failed as locally.

**Deployment**

- **REQ-DP-030**: When a change is merged to the main branch and its CI checks have passed, the
  CI system shall deploy that commit to the staging instance without manual steps on the
  server.
- **REQ-DP-031**: An operator shall be able to start a deployment of a given commit or tag from
  the CI system by hand.
- **REQ-DP-032**: When a deployment starts the new version, the system shall apply all pending
  database migrations before the API, worker and scheduler of the new version start
  (REQ-BF-022).
- **REQ-DP-033**: If a migration fails during a deployment, then the deployment run shall fail
  and report the failure, and the API, worker and scheduler shall not start against the
  partly migrated database (REQ-BF-023).
- **REQ-DP-034**: While one deployment runs, the CI system shall not start a second deployment
  to the same instance.
- **REQ-DP-035**: The staging instance shall show which commit it runs, to operators, without
  requiring a sign-in to the platform (for example in the deployment run and on the server).
- **REQ-DP-036**: When a deployment has finished, the CI system shall check over HTTPS that the
  instance answers as healthy and shall fail the deployment run if it does not within 5
  minutes.

**Data and backups**

- **REQ-DP-040**: The staging instance shall keep the database and the uploaded files on
  storage that survives a restart of the containers and of the server.
- **REQ-DP-041**: Once per day, the staging instance shall create a backup of the database and
  the uploaded files that reflect the same point in time, and store it outside the server.
- **REQ-DP-042**: The system shall keep the daily backups of the last 7 days and remove older
  ones.
- **REQ-DP-043**: If a daily backup fails, then the team shall be notified the same day.
- **REQ-DP-044**: The repository shall document how to restore a backup onto a new server, and
  the team shall have performed that restore once before the mid-term presentation
  (2026-12-16).

**Monitoring and operations**

- **REQ-DP-050**: The system shall check the health of the staging instance over its public
  HTTPS address at least every 15 minutes from outside the server.
- **REQ-DP-051**: If the health check fails, then the team shall be notified.
- **REQ-DP-052**: The staging instance shall limit the disk space used by container logs. When a
  deployment starts, the system shall remove all container images except those in use and those
  of the last deployed version before it downloads the new ones, so that logs and old versions
  cannot fill the disk, however many deployments a day has. (Changed on 2026-12-31, issue 189:
  the clean-up ran only after a successful deployment and kept every image for 7 days.)
- **REQ-DP-053**: The staging instance shall keep the structured JSON logs of all services
  (ADR-004) readable by operators on the server.
- **REQ-DP-054**: If less than 5 GiB of disk space is free after the removal of REQ-DP-052, then
  the deployment shall stop before it downloads images, leave the running version unchanged, and
  state how much space is free and how much is needed. This also applies when the images are
  already on the server, because the database and the backup need room on the same disk.

**Access and secrets**

- **REQ-DP-060**: The staging instance shall read its configuration and secrets only from
  environment variables and the CI system's secret store; the repository shall contain no
  secret of the instance.
- **REQ-DP-061**: Every operator shall access the server and the cloud project with their own
  key or account; the instance shall not have shared passwords for operators.
- **REQ-DP-062**: An operator on the server shall be able to create, deactivate and list user
  accounts with the existing account commands (REQ-AU-050 to REQ-AU-054).
- **REQ-DP-063**: When the remaining free-trial credit falls below a set threshold, the account
  owner shall be warned by the cloud provider's budget alert; the cloud account shall not be
  upgraded to a paid account.

**Documentation**

- **REQ-DP-070**: The README shall state the staging address, how a user gets an account, how
  to deploy, how to restore a backup and how to reach the server, and shall describe the
  deployed structure so that it matches what runs.
- **REQ-DP-071**: Every new configuration variable shall be listed in `.env.example` and in the
  configuration contract of spec 001, with its purpose and default.

### Key Entities

- **Staging instance**: the one deployed copy of the platform. Has a public address, the
  commit it runs, its configuration and its stored data.
- **Deployment**: one run of the CI system that brings a commit to the staging instance. Has a
  commit, a start and end time and a result (succeeded or failed, with the reason).
- **Backup**: a copy of the database and the uploaded files at one point in time, stored
  outside the server. Has a time, a size and a location; kept for 7 days.
- **Operator**: a team member with access to the server and the cloud project under their own
  identity.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On 2026-12-16 the mid-term demo is given on the staging instance, from sign-in to
  a geometry preview, without falling back to a local stack.
- **SC-002**: From a merge to the main branch, the change is live on the staging instance
  within 20 minutes without anyone logging in to the server.
- **SC-003**: A browser from outside the team's networks reaches the sign-in screen over HTTPS
  with no certificate warning, and no other service of the stack answers from outside.
- **SC-004**: A restore from a nightly backup onto a fresh server, following only the README,
  is completed by a team member who did not write the instructions, in under 1 hour.
- **SC-005**: An outage of the instance is reported to the team within 30 minutes.
- **SC-006**: The deployment costs the team nothing: no charge on any personal payment card
  until the trial ends (2027-03-03 at the latest).

## Assumptions

- The host is a single x86_64 VM (2 vCPU, 8 GB) in europe-west3 (Frankfurt) in a Google Cloud
  Free Trial (ADR-012), started on 2026-12-03 and ending on 2027-03-03 at the latest. The
  instance ends with the trial; no follow-up host is planned. Should the trial become unusable
  earlier, the backup and restore of User Story 3 move the platform to a fallback host.
- One environment ("staging") is enough for the course; the v0.1.0 release (#24) is deployed
  to the same instance. Release tags, the changelog and published images are part of #24.
- The staging address is a free domain from the GitHub Student Developer Pack (.tech or .me),
  owned by a team member (ADR-012).
- CI builds the images and stores them as private packages in the repository's container
  registry, keeping the last two versions besides released ones (changed by spec 007,
  REQ-RL-030); exceeding the registry quota must block, not charge (ADR-012).
- The instance is open to the internet; the platform's sign-in (spec 004) is the access
  control. There is no extra network restriction for users.
- "The team is notified" means a notification that reaches every team member without them
  checking, for example a failed CI run that sends e-mail to the repository's watchers.
- Backups stored "outside the server" may stay in the same cloud project (separate storage), as
  long as they survive the loss of the server.
- FEBio (#21) and long simulation jobs are not deployed yet; sizing for them is decided when
  they exist.
- This feature changes spec 004 research R5 (the client address passes two proxies); spec 004's
  research is updated in the same pull request.
