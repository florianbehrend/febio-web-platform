---
status: accepted
date: 2026-12-02
decision-makers: FEBio Web Platform team (5 members)
consulted: Claude Code (drafting agent)
informed: Course supervisors
---

# ADR-011: Server-side sessions in an HttpOnly, SameSite=Strict cookie

## Context and Problem Statement

Spec 004 requires that a signed-in user stays signed in across reloads and browser restarts,
that sign-out and administrator actions end sessions at once (REQ-AU-023, REQ-AU-024), and that
the session secret is not readable by page scripts (REQ-AU-025). The Angular frontend calls
the API on the same origin ([ADR-009](https://github.com/florianbehrend/febio-web-platform/blob/feat/simulation-input-setup/docs/adr/ADR-009-frontend-api-access.md)).
How does the browser prove to the API that the user is signed in?

## Decision Drivers

1. Immediate, exact revocation of a single session or all of an account's sessions.
2. The secret must not be readable by scripts (cross-site scripting).
3. Protection against cross-site request forgery without much frontend code.
4. No new secret in the configuration and no new library.
5. Simple enough for students and agents to keep correct.

## Considered Options

- Opaque server-side session; the secret is in an HttpOnly cookie
- JWT in `localStorage`, sent as an `Authorization: Bearer` header
- JWT in an HttpOnly cookie
- Access token plus refresh token
- Starlette `SessionMiddleware` (signed client-side cookie)

## Decision Outcome

Chosen option: **opaque server-side sessions in an HttpOnly cookie**:

- Secret: 256 random bits (`secrets.token_urlsafe(32)`). The database stores only its SHA-256
  hash (`user_session.token_hash`).
- Cookie: `febio_session`, `HttpOnly`, `SameSite=Strict`, `Path=/api`, `Max-Age` up to the
  session's maximum lifetime, and `Secure` unless `SESSION_COOKIE_SECURE=false` (local plain
  HTTP only).
- Every protected request looks up the session and checks the idle timeout and maximum
  lifetime. Ending a session is a database update.
- Unsafe cross-site requests are also refused by checking the `Origin` and `Sec-Fetch-Site`
  headers (OWASP), so no CSRF token is needed.

### Consequences

- Good, because sign-out, deactivation and password changes take effect on the very next
  request.
- Good, because scripts cannot read the secret, and the browser sends it automatically with
  `HttpClient` calls on the same origin.
- Good, because there is no signing key to generate, store, rotate or leak.
- Bad, because every protected request reads the database. With tens of users this is
  negligible; `last_seen_at` is written at most once a minute per session.
- Bad, because non-browser clients (scripts, agents) must keep the cookie between calls
  (`httpx.Client` does this). A token scheme for machine clients can be added later.
- Neutral, because the API and the frontend must stay on one origin; this is already decided
  in ADR-009.

### Confirmation

- Contract tests check the cookie attributes, the `security` entries in `openapi.json` and the
  set of public operations.
- Integration tests check that ended sessions are refused and that the stored hash is not the
  secret.

## Pros and Cons of the Options

### JWT in `localStorage` with a Bearer header

- Good, because it is stateless and suits machine clients.
- Bad, because any script on the page can read it, and revocation needs a server-side deny-list.

### JWT in an HttpOnly cookie

- Good, because scripts cannot read it.
- Bad, because revocation still needs server-side state, and it requires a signing key.

### Access and refresh tokens

- Bad, because they solve multi-service and offline problems we do not have and double the
  moving parts.

### Starlette `SessionMiddleware`

- Bad, because it needs a signing key, stores data client-side and cannot revoke one session.

## More Information

- Spec: [specs/004-user-auth](../../specs/004-user-auth/spec.md); research R1, R2 and R7.
- OWASP Session Management and CSRF Prevention Cheat Sheets.
