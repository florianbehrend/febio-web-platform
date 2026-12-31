# Feature Specification: User Authentication

**Feature Branch**: `004-user-auth`

**Created**: 2026-12-02

**Status**: Approved (2026-12-02)

**Input**: User description: "User authentication for the FEBio web platform. Builds on the backend foundation (spec 001) and the frontend foundation (spec 002); spec 003 (simulation input setup) assumes "no authentication yet" and defers ownership to this feature. Users are product designers at the project partner, not simulation experts. Scope: a user signs in before using the platform, stays signed in across page reloads and browser restarts until the session expires, and can sign out. Every /api/v1 endpoint requires an authenticated user, except the health endpoint and the API description. Unauthenticated requests get an RFC 9457 problem response; the frontend redirects to a sign-in screen and back to the requested page after sign-in. Failed sign-ins show a clear, non-revealing message (do not reveal whether the account exists), and repeated failures are rate-limited. Sign-in, sign-out and failed attempts are logged as structured events without secrets. An administrator can create user accounts without a UI (for example a CLI command), because there is no self-registration. Non-functional: no secrets in the repo; config only from environment variables; works the same in Docker Compose and CI. Out of scope: self-registration, password reset by email, roles and permissions beyond "signed in", ownership of setups and materials, multi-factor authentication, AI features."

## Clarifications

### Session 2026-12-02

- Q: How long can a user stay signed in (idle timeout and maximum session lifetime)? → A: A session ends after 8 hours without activity, and at the latest 7 days after sign-in. Both values are configurable.
- Q: Can a signed-in user change their own password? → A: Yes. A signed-in user changes it by entering the current and a new password; their other sessions end, the current one stays.

## User Scenarios & Testing *(mandatory)*

The users of this feature are product designers at the project partner ("user" below) and the team
member who runs the platform and manages accounts ("administrator" below). Developers and CI
are users too: they need accounts for local work and automated tests.

### User Story 1 - Sign in before using the platform (Priority: P1)

A product designer opens the platform. Because they are not signed in, they see a sign-in
screen instead of the platform. They enter their sign-in name and password and land on the
page they originally asked for. If they type the password wrong, they see a clear message that
does not reveal whether the account exists, and they can try again.

**Why this priority**: Without sign-in nothing else in this feature works, and the platform
cannot be offered beyond the team's own machines. This story alone is a viable increment: a
gate in front of the platform.

**Independent Test**: With one account created by the administrator, open a deep link to a
platform page while signed out, check that the sign-in screen appears, sign in, and check that
the requested page is shown. Repeat with a wrong password and with an unknown sign-in name and
check that both show the same message.

**Acceptance Scenarios**:

1. **Given** a user who is not signed in, **When** they open any platform page, **Then** the
   sign-in screen is shown instead of the page.
2. **Given** the sign-in screen opened from a requested page, **When** the user signs in with
   a valid sign-in name and password, **Then** the requested page is shown.
3. **Given** the sign-in screen opened directly, **When** the user signs in successfully,
   **Then** the platform's start page is shown.
4. **Given** the sign-in screen, **When** the user enters a wrong password for an existing
   account, **Then** a message says the sign-in name or password is incorrect, and the user
   stays on the sign-in screen.
5. **Given** the sign-in screen, **When** the user enters a sign-in name that has no account,
   **Then** exactly the same message as in scenario 4 is shown.
6. **Given** a deactivated account, **When** its user signs in with the correct password,
   **Then** exactly the same message as in scenario 4 is shown.

---

### User Story 2 - The API refuses requests without a signed-in user (Priority: P1)

Any client (the frontend, a script, a later agent) that calls the platform API without a valid
session gets a clear "not authenticated" error in the platform's standard error format. Only
the health endpoint and the API description stay open, so that monitoring, container health
checks and client generation keep working.

**Why this priority**: The sign-in screen alone protects nothing; the protection must be in the
API. Today anyone who can reach the API can read and change data and queue jobs (spec 001
assumptions; spec 003 assumptions).

**Independent Test**: With the stack running, call every endpoint in the API description
without a session and check that all except health and the API description answer "not
authenticated"; repeat with a valid session and check that they behave as before.

**Acceptance Scenarios**:

1. **Given** no valid session, **When** a client calls any API endpoint other than health or
   the API description, **Then** the API answers with a "not authenticated" error in the
   standard error format and performs no action.
2. **Given** no valid session, **When** a client calls the health endpoint or requests the API
   description or docs page, **Then** it gets the same answer as before this feature.
3. **Given** a valid session, **When** the client calls a protected endpoint, **Then** the
   endpoint behaves as specified by its own feature.
4. **Given** a developer adds a new API endpoint in a later feature without marking it public,
   **When** a client calls it without a session, **Then** it answers "not authenticated".
5. **Given** a change that makes an endpoint other than health or the API description public,
   **When** CI runs, **Then** CI fails and names the endpoint.

---

### User Story 3 - Stay signed in, sign out and change password (Priority: P1)

A signed-in user reloads the page, opens a second tab or closes and reopens the browser and is
still signed in, until their session expires. The platform shows who is signed in. When the
user signs out, they return to the sign-in screen, and their session can no longer be used,
even by someone who copied it.

**Why this priority**: Users who must sign in on every reload will not accept the platform.
Signing out is essential on shared machines.

**Independent Test**: Sign in, reload, open a new tab, restart the browser: still signed in.
Sign out: sign-in screen shown, and a request replaying the old session is refused.

**Acceptance Scenarios**:

1. **Given** a signed-in user, **When** they reload the page or open the platform in a new
   tab, **Then** they are still signed in.
2. **Given** a signed-in user, **When** they close and reopen the browser before the session
   expires, **Then** they are still signed in.
3. **Given** a signed-in user, **When** they look at any platform page, **Then** they see
   which account is signed in and a sign-out control.
4. **Given** a signed-in user, **When** they sign out, **Then** the sign-in screen is shown
   and the previous session is refused by the API from then on.
5. **Given** a session that has expired, **When** the user does anything that needs the
   API, **Then** they are taken to the sign-in screen and, after signing in, back to the page
   they were on.
6. **Given** a signed-in user, **When** they change their password by entering the current
   password and a new password that meets the password rules, **Then** they stay signed in,
   their sessions on other browsers end, and only the new password works from then on.
7. **Given** a signed-in user, **When** they try to change their password with a wrong current
   password or a new password that breaks the password rules, **Then** the password is not
   changed and a message names the problem.

---

### User Story 4 - Administrator manages accounts without a UI (Priority: P2)

There is no self-registration. The administrator creates an account for a designer with a
command run against the deployed stack, giving a sign-in name, a display name and an initial
password. The administrator can also set a new password, deactivate and reactivate an
account, and list accounts.

**Why this priority**: Users can only sign in once accounts exist, but for the very first
increment a developer could seed one account. A full set of account commands is needed before
real users are invited.

**Independent Test**: Run the create command, sign in with the new account; run the deactivate
command and check that the account's open sessions stop working and sign-in is refused; run
reactivate and set-password and check sign-in works with the new password only.

**Acceptance Scenarios**:

1. **Given** the stack is running, **When** the administrator runs the create-account command
   with a new sign-in name, a display name and a password, **Then** the account exists and
   the user can sign in.
2. **Given** an existing sign-in name, **When** the administrator tries to create another
   account with the same name (in any letter case), **Then** the command fails with a clear
   message and changes nothing.
3. **Given** a password that does not meet the password rules, **When** the administrator
   uses it, **Then** the command fails and names the rule that was not met.
4. **Given** an account with open sessions, **When** the administrator deactivates it,
   **Then** its open sessions are refused from the next request on, and sign-in is refused.
5. **Given** an account with open sessions, **When** the administrator sets a new password,
   **Then** its open sessions are refused from the next request on, and only the new password
   works.
6. **Given** any account command, **When** it is entered, **Then** the password is never
   shown on screen, never accepted as a plain command-line argument, and never written to the
   logs.

---

### User Story 5 - Repeated failed sign-ins are slowed down (Priority: P2)

Someone tries many passwords for one account, or many accounts from one place. After a few
failures, further attempts are refused for a while with a message to try again later. The
message is the same whether or not the account exists, and the genuine user can still sign in
from elsewhere once the waiting period is over.

**Why this priority**: The platform will be reachable over a network; password guessing is the
most likely attack on a password sign-in. It is not needed for the first increment that runs
only locally.

**Independent Test**: Send failed sign-ins for one sign-in name until the limit is reached,
check that the next attempt is refused with "try again later" even with the right password,
wait out the period, and check that sign-in works again. Repeat with an unknown sign-in name
and check the behaviour is identical.

**Acceptance Scenarios**:

1. **Given** a sign-in name with 5 failed attempts in the last 15 minutes, **When** another
   attempt for that sign-in name arrives, **Then** it is refused with a "too many attempts,
   try again later" message, without checking the password.
2. **Given** the waiting period has passed, **When** the user signs in with the correct
   password, **Then** sign-in succeeds.
3. **Given** an unknown sign-in name, **When** the attempts in scenario 1 are repeated,
   **Then** the responses are identical to those for an existing account.
4. **Given** one client address with 20 failed attempts across any sign-in names in the last
   15 minutes, **When** it attempts another sign-in, **Then** the attempt is refused in the
   same way.

---

### User Story 6 - Security events are traceable (Priority: P3)

A team member investigating a suspected misuse reads the logs and finds each successful
sign-in, failed sign-in, refused (rate-limited) attempt, sign-out, expired session and
account change as one structured entry, with the account (where known), the client address,
the time and the outcome, but never a password or session secret.

**Why this priority**: Needed to detect and investigate attacks, but the platform works
without it.

**Independent Test**: Perform each kind of event, collect the API and command logs, and check
that each event appears once with the listed fields and that a search for the test password
and the session secret finds nothing.

**Acceptance Scenarios**:

1. **Given** any sign-in attempt, **When** it completes, **Then** one structured log entry
   records the outcome (succeeded, failed, refused), the account if it exists, the client
   address and the request identifier.
2. **Given** a failed attempt with an unknown sign-in name, **When** it is logged, **Then**
   the entry marks the account as unknown and does not contain the submitted sign-in name.
3. **Given** any account command, **When** it completes, **Then** one structured log entry
   records the action and the affected account.
4. **Given** all logs written during a test run, **When** they are searched for the
   passwords and session secrets used in the run, **Then** none are found.

---

### Edge Cases

- The user's session expires while they fill in a form: their next action that needs the API
  takes them to the sign-in screen and back to the same page afterwards. Unsaved input on that
  page may be lost; this is accepted for this feature.
- The sign-in screen is reached with a "return to" address that points outside the platform
  (for example a link sent by an attacker): after sign-in, the user lands on the start page,
  not on the outside address.
- A signed-in user opens the sign-in screen directly: they are taken to the start page.
- A user signs out in one tab while another tab is open: the other tab shows the sign-in
  screen at the latest on its next action that needs the API.
- A user is signed in on two devices: both sessions work independently; signing out on one
  does not end the other.
- The account is deactivated or its password is changed while the user is working: their next
  action that needs the API takes them to the sign-in screen.
- A sign-in request has missing or over-long fields: the API rejects it with a validation
  error and counts it as a failed attempt only if a sign-in name was given.
- Sign-in names differ only in letter case or surrounding spaces (" Anna@Example.com "): they
  are treated as the same name.
- The database is unreachable during sign-in: the user sees a "service temporarily
  unavailable" message, not "incorrect password", and the attempt is not counted as failed.
- An API request comes from another web site using the user's browser session (cross-site
  request): any request that changes data is refused.
- An unknown platform URL is opened while signed out: the sign-in screen is shown first, then
  the not-found view.
- The theme preference (spec 002) works on the sign-in screen the same way as on every other
  screen, before and after sign-in.
- No account exists yet on a fresh stack: the sign-in screen is shown and no one can sign in
  until the administrator creates an account; the documentation says how.

## Requirements *(mandatory)*

Requirements use EARS notation. REQ-IDs have the form `REQ-AU-NNN` (AU = Authentication) and
MUST be referenced by commits, tests and pull requests (Principle I).

### Functional Requirements

**Sign-in**

- **REQ-AU-001**: When a user submits a sign-in name and password that match an active
  account, the system shall start a new session for that account and treat the user as
  signed in.
- **REQ-AU-002**: If the submitted sign-in name has no account, the password is wrong or the
  account is deactivated, then the system shall refuse the sign-in with one identical message
  and one identical error response that do not reveal which of these was the case.
- **REQ-AU-003**: The system shall take a similar time to refuse a sign-in for an unknown
  sign-in name as for a wrong password, so that the response time does not reveal whether
  the account exists.
- **REQ-AU-004**: The system shall treat sign-in names case-insensitively and ignore leading
  and trailing spaces.
- **REQ-AU-005**: When a sign-in succeeds, the system shall issue a new session secret and
  shall not reuse any session secret that existed before the sign-in.
- **REQ-AU-006**: If the account store is unreachable during sign-in, then the system shall
  answer with a "service unavailable" error and shall not count the attempt as failed.

**Protected API**

- **REQ-AU-010**: If a request to any API endpoint other than the health endpoint, the API
  description, the docs page and the sign-in endpoint arrives without a valid session, then
  the backend shall respond with a "not authenticated" error in the standard error format
  (REQ-BF-005) and shall not perform the requested action.
- **REQ-AU-011**: The backend shall treat every API endpoint as protected unless it is
  explicitly marked public, so that endpoints added by later features are protected by
  default.
- **REQ-AU-012**: When CI runs and the set of public endpoints differs from health, the API
  description, the docs page and the sign-in endpoint, CI shall fail and name the
  difference.
- **REQ-AU-013**: The API description shall document which endpoints require a session and
  the "not authenticated" error response for each of them.
- **REQ-AU-014**: If a request that changes data arrives with a valid session but originates
  from another web site, then the backend shall refuse it.
- **REQ-AU-015**: When a client with a valid session asks who is signed in, the backend shall
  return the account's sign-in name and display name and no secret data. *Amended by spec
  013: the answer also states whether the account is an administrator and whether it must
  change its password (REQ-AD-008).*

**Sessions**

- **REQ-AU-020**: While a session is valid, the system shall accept it on page reloads, in
  other tabs of the same browser and after the browser is closed and reopened.
- **REQ-AU-021**: When a session has been idle (no API request) for longer than the idle
  timeout (default 8 hours), the system shall end it.
- **REQ-AU-022**: When a session reaches its maximum lifetime (default 7 days after
  sign-in), the system shall end it, even if it is in use.
- **REQ-AU-023**: When a user signs out, the system shall end that session on the server, so
  that the session secret is refused from then on, and shall not end the account's other
  sessions.
- **REQ-AU-024**: When an account is deactivated or the administrator sets its password, the
  system shall end all of that account's sessions. *Amended by spec 013: this holds for the
  commands and for an administrator's actions in the app (REQ-AD-012, REQ-AD-013), and a
  deactivation also takes the administrator role away (REQ-AD-005).*
- **REQ-AU-028**: When a signed-in user submits their current password and a new password
  that meets the password rules (REQ-AU-052), the system shall replace the password, end all
  of that account's other sessions and keep the current session valid. *Amended by spec 013:
  for an account marked "must change password" the change removes the mark, and the new
  password must differ from the temporary one (REQ-AD-022).*
- **REQ-AU-029**: If the submitted current password is wrong or the new password breaks a
  password rule, then the system shall not change the password, shall name the problem, and
  shall count a wrong current password as a failed sign-in attempt for REQ-AU-040.
- **REQ-AU-025**: The session secret shall not be readable by scripts running in the page,
  and outside local development it shall only be sent over encrypted connections.
- **REQ-AU-026**: The system shall store session secrets and passwords only in a form from
  which they cannot be recovered.
- **REQ-AU-027**: The idle timeout and maximum session lifetime shall be configurable through
  environment variables.

**Frontend**

- **REQ-AU-030**: While the user is not signed in, when they open any platform page other
  than the sign-in screen, the app shall show the sign-in screen and remember the requested
  page.
- **REQ-AU-031**: When sign-in succeeds, the app shall show the remembered page if it is a
  page of this platform, and the start page otherwise.
- **REQ-AU-032**: When any API request answers "not authenticated", the app shall show the
  sign-in screen and remember the current page.
- **REQ-AU-033**: While the user is signed in, the app shall show the signed-in account's
  display name and a sign-out control on every platform page.
- **REQ-AU-034**: When the user signs out, the app shall end the session and show the
  sign-in screen.
- **REQ-AU-035**: While the user is signed in, when they open the sign-in screen, the app
  shall show the start page instead.
- **REQ-AU-036**: The sign-in screen shall show the reason for a refused sign-in (incorrect
  sign-in name or password, too many attempts, service unavailable) in plain language, and
  shall meet the accessibility and theming requirements of spec 002.
- **REQ-AU-037**: While the user is signed in, the app shall offer a screen to change their
  own password by entering the current password, the new password and the new password again,
  and shall show the outcome (changed, wrong current password, rule not met, passwords do not
  match) in plain language.

**Rate limiting**

- **REQ-AU-040**: If a sign-in name has 5 or more failed sign-in attempts in the last 15
  minutes, then the system shall refuse further attempts for that sign-in name with a "too
  many attempts" error until fewer than 5 failures fall within the last 15 minutes, without
  checking the password.
- **REQ-AU-041**: If a client address has 20 or more failed sign-in attempts in the last 15
  minutes, then the system shall refuse further sign-in attempts from that address in the
  same way.
- **REQ-AU-042**: The system shall apply REQ-AU-040 identically to sign-in names that have no
  account.
- **REQ-AU-043**: The rate limits and the time window shall be configurable through
  environment variables, with the values above as defaults.
- **REQ-AU-044**: While the stack runs more than one API process, the system shall apply the
  rate limits across all of them.

**Account administration**

- **REQ-AU-050**: The system shall provide commands, runnable against the running stack
  without a UI, to create an account, set an account's password, deactivate and reactivate
  an account, and list accounts. *Amended by spec 013: two more commands give and take back
  the administrator role (REQ-AD-002); no command leaves the platform without an active
  administrator (REQ-AD-004); a password set by the command is not temporary (REQ-AD-024);
  every change is written to the administration record (REQ-AD-065).*
- **REQ-AU-051**: When the administrator creates an account, the system shall require a
  unique sign-in name (per REQ-AU-004), a display name and a password that meets the password
  rules.
- **REQ-AU-052**: If a password is shorter than 12 characters, longer than 128 characters, or
  equal to the sign-in name, then the system shall reject it and name the rule that was not
  met.
- **REQ-AU-053**: The account commands shall read passwords only from a hidden prompt or
  standard input, never from a command-line argument, and shall never display them.
- **REQ-AU-054**: The list command shall show sign-in name, display name, active or
  deactivated, created time and last sign-in time, and no password data. *Amended by spec
  013: it also shows which accounts are administrators (REQ-AD-002).*
- **REQ-AU-055**: The system shall not provide any way for users to create accounts
  themselves. *Kept by spec 013: only an administrator creates accounts in the app
  (REQ-AD-011, REQ-AD-015).*

**Logging**

- **REQ-AU-060**: When a sign-in attempt completes, the system shall log one structured entry
  with the outcome (succeeded, failed, refused by rate limit, service unavailable), the
  account identifier if the account exists, the client address and the request identifier.
- **REQ-AU-061**: If a failed sign-in names an unknown account, then the log entry shall mark
  the account as unknown and shall not contain the submitted sign-in name.
- **REQ-AU-062**: When a user signs out or a session ends because of the idle timeout, the
  maximum lifetime, deactivation or a password change, the system shall log one structured
  entry with the account identifier and the reason.
- **REQ-AU-065**: When a signed-in user attempts to change their own password, the system
  shall log one structured entry with the account identifier and the outcome.
- **REQ-AU-063**: When an account command completes, the system shall log one structured
  entry with the action, the affected account and the outcome.
- **REQ-AU-064**: The system shall never write passwords, password hashes or session secrets
  to logs, error responses or the API description.

**Configuration and environments**

- **REQ-AU-070**: The system shall read all authentication settings from environment
  variables, and the repository shall contain only placeholder values for them
  (REQ-BF-062, REQ-BF-064).
- **REQ-AU-071**: The system shall behave the same in the local container stack and in CI;
  automated tests shall create their own accounts and shall not depend on accounts or
  passwords stored in the repository.
- **REQ-AU-072**: The repository documentation shall describe how to create the first account
  on a fresh stack.

**Quality gates**

- **REQ-AU-080**: When CI runs, the tests for this feature shall run with the existing gates
  (lint, type checks, boundary checks, coverage at or above 70%) for backend and frontend.

### Key Entities

- **User account**: A person who may sign in. Attributes: identifier, sign-in name (unique,
  case-insensitive), display name, protected password (not recoverable), active or
  deactivated, created time, last sign-in time. Has many sessions. Later features attach
  ownership of setups and materials to it.
- **Session**: Proof that a user signed in on one browser. Attributes: identifier, account,
  protected session secret (not recoverable), created time, last activity time, expiry time,
  ended time and end reason (signed out, idle, maximum lifetime, deactivated, password
  changed). An ended session is never valid again.
- **Sign-in attempt record**: What the rate limiter counts. Attributes: normalised sign-in
  name, client address, time, outcome. Kept only as long as the rate-limit window needs.
- **Public endpoint list**: The fixed set of endpoints that do not need a session: health,
  API description, docs page, sign-in.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A product designer with an account goes from opening a deep link to seeing the
  requested page in under 30 seconds, without help.
- **SC-002**: 100% of API endpoints other than the public endpoint list refuse requests
  without a valid session, verified automatically against the full API description in CI.
- **SC-003**: The sign-in screen and API responses for "unknown account", "wrong password"
  and "deactivated account" are identical in content, and their median response times differ
  by less than 20% over 50 attempts each.
- **SC-004**: After sign-out, deactivation or a password change, 100% of requests with the
  ended session are refused, starting with the next request.
- **SC-005**: After 5 failed attempts for one sign-in name within 15 minutes, 100% of further
  attempts in that window are refused, and the correct password works again after the window.
- **SC-006**: A signed-in user stays signed in across 10 consecutive reloads and a browser
  restart within the session lifetime without being asked to sign in again.
- **SC-007**: A search of all logs from the test run finds 0 occurrences of test passwords or
  session secrets.
- **SC-008**: Test coverage for backend and frontend stays at or above 70%.
- **SC-009**: A team member who did not build this feature creates an account on a fresh stack
  and signs in using only the documentation, in under 10 minutes.

## Assumptions

- **Local accounts with passwords.** Users sign in with a sign-in name and password managed
  by this platform, as the feature description asks (administrator commands, rate limiting,
  non-revealing messages). Signing in through the project partner's company identity system is not
  part of this feature and can be added later as an alternative way to sign in.
- **Sign-in name** is the user's e-mail address or another unique name chosen by the
  administrator. The platform sends no e-mails.
- **One kind of user.** Every signed-in user may do everything the API offers, except where
  spec 006 limits changes to the owner. The administrator role exists only as access to the
  account commands on the server, not as a role in the app. Roles and permissions are out of
  scope. *Amended by spec 013: accounts can have the administrator role in the app, and a
  password set by an administrator in the app is temporary (REQ-AD-001, REQ-AD-020).*
- **Ownership** (replaced by spec 006 for setups and materials): every signed-in user sees
  all setups and materials, but only the owner may change or delete them. Jobs stay visible
  to every signed-in user.
- **Rate limiting slows down rather than locks.** Accounts are never locked permanently by
  failed attempts, so an attacker cannot lock out a genuine user for longer than the window.
- **Password rules** follow current guidance for user-chosen passwords: a minimum length and
  no composition rules or forced periodic changes.
- **Users cannot reset forgotten passwords themselves.** They ask the administrator, who sets
  a new password with the account command. Signed-in users can change their own password
  (REQ-AU-028), for example to replace the initial password the administrator chose; they are
  not forced to.
- **The dummy-job endpoint** (REQ-BF-045) is protected like every other endpoint. Its
  default setting (off) is unchanged by this feature.
- **The browsable docs page and the API description stay public**, as the description asks,
  because they contain no data and client generation needs them.
- **Deployment over encrypted connections** is assumed outside local development; local
  development and CI may use plain connections.
- **Existing data** (jobs from spec 001) needs no migration to accounts, because there is no
  ownership.
- **Specs 001 and 003**: their assumption "no authentication: all endpoints are open" is
  replaced by this feature. Spec 003 is not merged yet; whichever feature merges second
  updates its spec and tests so that its endpoints are protected (REQ-AU-011).
