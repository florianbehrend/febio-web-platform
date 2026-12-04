# Research: User Authentication

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) | **Date**: 2026-12-02

Each entry records the decision, why it was chosen and what else was considered. The entries
resolve every open technical question from the plan's Technical Context.

## R1. Session mechanism: server-side sessions in an HttpOnly cookie

**Decision**: After sign-in, the backend creates a random session secret (256 bits from
`secrets.token_urlsafe(32)`), stores only its SHA-256 hash in a `user_session` row, and sends
the secret to the browser in one cookie:

```text
Set-Cookie: febio_session=<secret>; HttpOnly; Secure; SameSite=Strict; Path=/api; Max-Age=<seconds until expires_at>
```

`Secure` is controlled by `SESSION_COOKIE_SECURE` (default `true`; `.env.example` sets `false`
for plain-HTTP local development). Every protected request looks the session up by the hash of
the cookie value. Sign-out, deactivation and password changes end sessions by setting
`ended_at` on the row, so a copied secret stops working on the next request (REQ-AU-023,
REQ-AU-024, SC-004).

**Rationale**:

- The frontend reaches the API on the same origin (ADR-009), so cookies need no CORS setup
  and are sent automatically by `HttpClient`.
- `HttpOnly` keeps the secret away from page scripts, so a cross-site-scripting bug cannot
  steal it (REQ-AU-025). A token in `localStorage` is readable by any script on the page.
- Server-side state makes sign-out and revocation immediate and exact. Self-contained signed
  tokens (JWT) stay valid until they expire unless a deny-list is added, which is a server-side
  session store with extra steps.
- No signing key is needed, so the feature adds no secret to the configuration
  (REQ-AU-070).
- A random 256-bit secret cannot be guessed, so a fast hash (SHA-256) is enough to protect the
  stored copy (REQ-AU-026). Slow password hashing (R3) is only needed for low-entropy secrets.
- `SameSite=Strict` is possible because the single-page app loads its HTML without the
  cookie (`Path=/api`). All API calls come from the app's own pages, which are same-site, so
  the cookie is always sent with them. A deep link from an e-mail loads the app and then calls
  the API same-site, so Strict does not break deep links.

**Alternatives considered**:

| Option | Why not |
|---|---|
| JWT access token in `localStorage` + `Authorization` header | Readable by scripts (XSS); revocation needs a deny-list; key management adds a secret |
| JWT in an HttpOnly cookie | Same revocation problem; no advantage over an opaque secret for a single backend |
| Short access token + refresh token | Solves a multi-service problem we do not have; doubles the moving parts |
| Starlette `SessionMiddleware` (signed client-side cookie) | Needs a signing key; cannot revoke one session; data lives in the cookie |
| `SameSite=Lax` | Also blocks cross-site POSTs, but Strict costs nothing here (see above) |

## R2. Cross-site request protection (REQ-AU-014)

**Decision**: Two layers, no CSRF token:

1. `SameSite=Strict` on the session cookie (R1). Browsers do not send it on requests that
   another site starts.
2. For every request with an unsafe method (`POST`, `PUT`, `PATCH`, `DELETE`), including
   sign-in, the backend rejects it with `403` if the `Sec-Fetch-Site` header is present and is
   not `same-origin` or `none`, or if an `Origin` header is present and its host and port differ
   from the request's `Host`. Requests with neither header (curl, scripts, tests) are allowed:
   they cannot be forged by a browser.

This is the "verify origin with standard headers" and "Fetch Metadata" defence from the OWASP
CSRF Prevention Cheat Sheet. It runs as a small pure-ASGI middleware in `identity`, before any
endpoint.

**Rationale**: SameSite alone depends on browser behaviour, so the header check is a second
layer. Both together need no token round-trip, no frontend code and no secret. Checking
sign-in too prevents "login CSRF" (signing a victim into the attacker's account).

**Alternatives considered**: Double-submit cookie with Angular's built-in XSRF support works,
but needs an extra readable cookie, a header on every request and a signing secret to be
robust. The header check gives the same protection for same-origin apps with less code.

The development proxy (`ng serve` with `proxy.conf.json`) must keep the browser's `Host`
header (`changeOrigin: false`), and nginx must pass `Host $host`, so that `Origin` and `Host`
match. Both are part of the frontend tasks.

## R3. Password hashing: Argon2id with argon2-cffi

**Decision**: Hash passwords with Argon2id using **argon2-cffi** (MIT) and its default
parameters (RFC 9106 "second recommended option": time cost 3, memory 64 MiB, parallelism 4).
On sign-in, call `check_needs_rehash` and store a new hash when the parameters have changed.
Recorded in [ADR-010](../../docs/adr/ADR-010-password-hashing.md).

**Rationale**: Argon2id is the first recommendation of the OWASP Password Storage Cheat
Sheet and RFC 9106. argon2-cffi is the reference Python binding, maintained by the
`attrs`/`structlog` author, ships wheels for Python 3.13 on Linux, and has a small API
(`hash`, `verify`, `check_needs_rehash`). About 50 ms per hash on a laptop keeps sign-in fast
and guessing slow.

**Alternatives considered**:

| Option | Why not |
|---|---|
| `hashlib.scrypt` (standard library) | No dependency, acceptable per OWASP, but we would write our own encoding, parameter storage and rehash logic: more security-critical code of our own |
| bcrypt (`bcrypt`, Apache-2.0) | Silently uses only the first 72 bytes; our maximum is 128 characters (REQ-AU-052) |
| passlib | Unmaintained; breaks on Python 3.13 (removed `crypt` module) |
| pwdlib (MIT) | A wrapper around argon2-cffi; adds a layer without adding value for one algorithm |

## R4. Equal responses and timing for failed sign-ins (REQ-AU-002, REQ-AU-003, SC-003)

**Decision**: One code path for every failure. If the sign-in name is unknown, the backend
verifies the password against a fixed dummy Argon2id hash computed once at start-up and then
refuses. If the account is deactivated, the backend verifies the real hash and then refuses.
All three cases return the same `401` problem (`title` "Sign-in failed", `detail` "The
sign-in name or password is incorrect.") and the same headers.

**Rationale**: Argon2 verification dominates the response time (≈ 50 ms versus ≈ 1 ms for the
database lookup), so always doing exactly one verification makes the timings indistinguishable
within SC-003's 20 % tolerance.

**Alternatives considered**: Adding a random delay hides less and slows everyone down.
Skipping the dummy verification is the classic user-enumeration leak.

## R5. Rate limiting: sliding window counted in PostgreSQL

**Decision**: Store each failed sign-in (and each wrong current password on password change,
REQ-AU-029) as a row in `sign_in_failure` with a `name_key` (SHA-256 of the normalised sign-in
name), the client address and the time. Before checking a password, count the rows for the
name key and for the address within the window; refuse with `429` and a `Retry-After` header
when either count reaches its limit (5 per name, 20 per address, 15 minutes, all configurable).
Refused attempts are not counted, so the window always runs out (REQ-AU-040). Successful
sign-ins do not delete earlier failures. Each insert also deletes rows older than the window,
so the table stays small without a scheduled job.

**Rationale**:

- PostgreSQL is shared by all API processes, so the limits hold across processes
  (REQ-AU-044) without new infrastructure.
- Sign-in traffic is tiny (tens of users), so two indexed `COUNT` queries per attempt cost
  nothing.
- Hashing the name key means a password typed into the name field is never stored in clear
  text, and unknown names behave exactly like known ones (REQ-AU-042).
- It is testable with the existing integration database.

**Parallel attempts**: `check_limits` first takes a PostgreSQL advisory lock on the name key
(`pg_advisory_xact_lock`), held until the attempt's transaction ends. Parallel attempts for one
name therefore count and record one after the other, and the per-name limit holds exactly.
**Known limitation**: the per-address limit takes no lock (a lock per address would serialise
every sign-in behind one NAT or proxy), so parallel attempts for different names from one
address can exceed it by at most the number of parallel requests. This is accepted; the limit
is a slowdown, not a lockout (spec assumptions).

**Alternatives considered**:

| Option | Why not |
|---|---|
| Counters in Valkey | Fast and atomic, but Valkey is the job queue's broker, owned by `jobs`. Using it from `identity` couples two modules to one infrastructure detail and loses data on broker restart |
| slowapi / limits library | Per-route request limits, not "failures per sign-in name"; a new dependency for less than we need |
| In-process memory | Does not hold across API processes (REQ-AU-044) |
| Account lockout | Lets an attacker lock out a genuine user (spec assumptions) |

**Client address**: `request.client.host`. Uvicorn is started with `--proxy-headers`, and
`FORWARDED_ALLOW_IPS` (read by Uvicorn itself, default `127.0.0.1`) says which proxies may set
`X-Forwarded-For`. While the API is reached directly (port 8000), the address is the real
client. Behind the nginx frontend proxy, `FORWARDED_ALLOW_IPS` must name the proxy; otherwise
every user shares the proxy's address and the per-address limit (20) applies to all of them
together. Compose therefore gives the default network a fixed subnet (`STACK_SUBNET`, default
`10.231.250.0/24`, outside Docker's default address pools so it does not collide with networks
of other projects), pins the `frontend` service to `PROXY_ADDRESS` (default `10.231.250.10`)
and sets `FORWARDED_ALLOW_IPS` to the same address for `api`. Other containers get addresses
only from `STACK_IP_RANGE` (default `10.231.250.128/25`), so none of them can take the proxy's
address. All three can be changed in `.env`. nginx replaces `X-Forwarded-For` with its own `$remote_addr`, so a browser cannot
choose its address. `*` is not used: port 8000 is published, and direct callers could then
send their own `X-Forwarded-For` and evade the per-address limit. An e2e test signs in through
the proxy and checks the logged `client_address`.

**Staging deployment (spec 005, research R3)**: on the staging VM, Caddy terminates HTTPS in
front of nginx, so the chain is browser → Caddy → nginx → Uvicorn. Caddy ignores
`X-Forwarded-*` headers from browsers and sets `X-Forwarded-For` to the address it sees. nginx
takes the client address from that header only for requests from Caddy's fixed address
(`set_real_ip_from ${TRUSTED_PROXY_ADDRESS}`, default `10.231.250.11`, outside
`STACK_IP_RANGE`) and then still replaces `X-Forwarded-For` with `$remote_addr`.
`FORWARDED_ALLOW_IPS` stays `PROXY_ADDRESS`. Each hop trusts exactly one fixed address; locally
no container has Caddy's address, so local behaviour is unchanged. The e2e test
`test_deploy_proxy.py` checks the chain, including a forged header (REQ-DP-010, REQ-DP-011).

## R6. Secure by default: how endpoints become protected (REQ-AU-010 to REQ-AU-013)

**Decision**: Three parts:

1. `identity` exposes a dependency `require_session` that reads the cookie, validates the
   session (R7), stores the account on `request.state` and raises `401` otherwise. Its
   cookie parameter is declared through FastAPI's `APIKeyCookie(name="febio_session",
   auto_error=False)`, so every operation that uses it gets
   `security: [{"sessionCookie": []}]` and the `401` response in the OpenAPI description
   (REQ-AU-013).
2. In `app/main.py`, routers are added only through two helpers: `include_protected(app,
   router)` adds `dependencies=[Depends(require_session)]` and the `401` response;
   `include_public(app, router)` adds neither. Only `health.router` and the sign-in router use
   `include_public`.
3. Two checks reject anything else:
   - At start-up, `create_app` walks `app.routes` and raises if any `APIRoute` neither has the
     `require_session` dependency nor is in the public allow-list (`getHealth`, `signIn`). A
     developer who calls `app.include_router` directly gets an error on the first test run.
   - A contract test (REQ-AU-012) generates the OpenAPI description and asserts that the
     operations without `security` are exactly `getHealth` and `signIn`. The API description
     and the docs page are plain Starlette routes and never carry the dependency.

**Rationale**: Protection is decided in one place (the composition root), is visible in the
OpenAPI description, and is enforced by two independent checks, so a later feature cannot
forget it silently.

**Alternatives considered**:

- **App-wide dependency (`FastAPI(dependencies=...)`) with an opt-out marker**: protects
  everything automatically, but FastAPI then documents `security` on public operations too,
  and the opt-out needs custom OpenAPI post-processing.
- **Path-based ASGI middleware**: works before routing, but cannot use FastAPI dependency
  injection, does not appear in the OpenAPI description, and has to run synchronous database
  access from async code.

**Ordering**: A protected request that is also invalid gets `401`, not `422`. The session
dependency is declared on the router, so FastAPI resolves it before the body, and the
`ProblemError` it raises ends the request. A contract test pins this.

## R7. Session validation, idle timeout and lifetime (REQ-AU-020 to REQ-AU-024)

**Decision**: For every protected request:

1. No cookie → `401`.
2. Look up `user_session` by `token_hash` joined with `account`. If there is no row, the session
   has ended or the account is inactive → `401`.
3. If `now ≥ expires_at`, end the session with reason `max_lifetime` → `401`.
4. If `now − last_seen_at > SESSION_IDLE_TIMEOUT_SECONDS`, end it with reason `idle_timeout` →
   `401`.
5. Otherwise accept. Write `last_seen_at = now` only when the stored value is older than
   60 seconds, so that most requests do not write to the database.

Sessions that end by timeout are therefore ended, and logged (REQ-AU-062), when the browser
next presents them. A session that is never presented again stays `ended_at = NULL`, but steps
3 and 4 refuse it forever. Purging old rows is left to a later retention policy, like job
records (spec 001 assumptions).

The `401` response for a missing or ended session also clears the cookie
(`Max-Age=0`), so the browser stops sending a dead secret.

**Rationale**: It is exact enough (idle timing accurate to 60 s on an 8-hour timeout), keeps
writes low and needs no scheduled job.

**Alternatives considered**: A reconciler job that ends idle sessions on a schedule would log
idle ends closer to real time, but needs a new periodic task in `jobs` and gives users nothing.

## R8. Account administration commands (REQ-AU-050 to REQ-AU-055)

**Decision**: A command-line entry point `python -m febio_platform.app.accounts` with the
sub-commands `create`, `set-password`, `deactivate`, `reactivate` and `list`, built with
`argparse` from the standard library. It lives in `app` (composition root), like
`export_openapi`, and calls only `identity`'s public functions. Passwords come from
`getpass` (hidden prompt) when stdin is a terminal, or from one line of stdin with
`--password-stdin` for scripts and CI. There is no password argument (REQ-AU-053). On the stack
it runs inside the API container:

```bash
docker compose exec api python -m febio_platform.app.accounts create --sign-in-name anna@example.com --display-name "Anna Example"
```

Full command reference: [contracts/account-cli.md](contracts/account-cli.md).

**Rationale**: No new dependency and no HTTP admin surface that would need roles (out of
scope). Anyone who can run commands in the API container already has full access to the
database, so the commands add no new privilege.

**Alternatives considered**: Typer or Click (one more dependency for five sub-commands); an
admin HTTP endpoint protected by a static token (a new secret and a public attack surface).

## R9. Module placement and boundaries

**Decision**: A new module `febio_platform.identity` with the usual public surface
(`__init__.py`, `schemas.py`, `router.py`) and `internal/`. In the import-linter layers
contract, `identity` gets its own layer **below** the feature modules and above `core`:

```text
app
jobs : solver_adapter : projects : geometry : simulation_setup : results
identity
core
```

**Rationale**: The feature modules in the second layer are independent siblings (`:`), so they
may not import each other. The follow-up ownership feature will need "the current account" in
`projects` and `simulation_setup`. A layer of its own lets every feature import `identity`'s
public surface, while `identity` can never import a feature. `core` stays free of
authentication logic.

**Alternatives considered**: Putting authentication in `core` would break "core imports no
feature module" in spirit and grow `core` into a dumping ground. Making `identity` a sibling
feature would block ownership later.

## R10. Frontend structure (REQ-AU-030 to REQ-AU-037)

**Decision**: Following [ADR-009](https://github.com/florianbehrend/febio-web-platform/blob/feat/simulation-input-setup/docs/adr/ADR-009-frontend-api-access.md)
(same-origin `/api`, `HttpClient`, types generated from `backend/openapi.json` with
`openapi-typescript`):

- `core/auth/auth.service.ts`: a signal `account` (`AccountView | null`), `loadSession()`
  (`GET /api/v1/auth/session`), `signIn()`, `signOut()`, `changePassword()`.
- `core/auth/auth.guard.ts`: a functional `CanActivateFn` on every route except
  `/sign-in`. It loads the session once, then allows the route or redirects to
  `/sign-in?returnUrl=<current URL>`.
- `core/auth/guest.guard.ts`: on `/sign-in`, redirects a signed-in user to `/`
  (REQ-AU-035).
- `core/auth/auth.interceptor.ts`: a functional `HttpInterceptorFn`. On a `401` from any
  request except sign-in, it clears `account` and navigates to the sign-in screen with the
  current URL as `returnUrl` (REQ-AU-032). It never stores the secret: the browser handles
  the cookie.
- `core/auth/return-url.ts`: accepts a `returnUrl` only if it starts with a single `/`, does
  not start with `//` or `/\`, and parses as a router URL. Otherwise `/` (REQ-AU-031, open
  redirect edge case).
- `pages/sign-in/` and `pages/change-password/`: reactive forms with Angular Material
  (`mat-form-field`, `matInput`, `mat-flat-button`, `mat-error`); the password field has a
  show/hide toggle and the `autocomplete` attributes password managers expect
  (`username`, `current-password`, `new-password`).
- The toolbar in `app.html` shows the display name and a `mat-menu` with "Change password"
  and "Sign out" (REQ-AU-033) while signed in.

The not-found route is guarded too, so an unknown URL opened while signed out shows sign-in
first, then not-found (edge case).

**Dependency on spec 003**: the ADR-009 groundwork (the `ApiClient` layer, `proxy.conf.json`,
the nginx `/api/` proxy, generated `schema.d.ts`, the `api:check` script and the `frontend`
service in `compose.yaml`) exists only on the unmerged branch `feat/simulation-input-setup`.
If that branch merges first, this feature reuses it. If this feature merges first, it adds that
groundwork exactly as ADR-009 describes (bringing ADR-009 itself along), and spec 003 rebases
on it. The tasks phase must not build a second, different API layer.

**Alternatives considered**: An app initializer that loads the session before the first route
delays every page. A guard loads it only when a protected route is opened. Storing the account
in `localStorage` would show a stale name after sign-out in another tab.

## R11. Testing strategy

**Decision**:

- **Backend unit and contract tests** (no services): the dependency, the cookie attributes,
  the origin check, the problem shapes, the public-endpoint set, `401` before `422`, the
  OpenAPI security entries and the password rules. They use a fake account store through
  FastAPI `dependency_overrides`.
- **Backend integration tests** (real PostgreSQL): sign-in, session expiry by manipulated
  timestamps, revocation, rate limits, the CLI commands, timing equality (SC-003, 50 attempts
  each, median within 20 %) and log redaction (SC-007).
- **Existing tests**: tests that call `/api/v1/jobs/...` get an `authenticated_client` fixture
  that overrides `require_session`; integration tests that need a real session create an
  account through the public functions. Spec 001 e2e tests create an account with
  `docker compose exec -T api python -m febio_platform.app.accounts create ... --password-stdin`
  and sign in with `httpx` before calling jobs.
- **Frontend unit tests** (Vitest): service, guards, interceptor, `returnUrl` validation and both
  pages, with `HttpTestingController`.
- **Frontend e2e** (Playwright against the static build, as today): redirect to sign-in, return
  to the deep link, error messages, sign-out and change password, with the API stubbed by
  `page.route`. A full-stack browser test is not added because the frontend is not yet in the
  Compose stack. The backend e2e covers the real API, and the quickstart includes a manual
  full-stack walk-through (SC-001, SC-009).

**Rationale**: Each requirement is tested at the cheapest layer that can prove it. Only real
cookies, real Argon2 and real database timing need integration tests.
