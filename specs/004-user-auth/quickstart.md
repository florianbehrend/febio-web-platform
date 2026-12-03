# Quickstart: Validate User Authentication

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md)

This guide proves the feature works end to end. Interfaces are defined in
[contracts/](contracts/); this guide only uses them.

## Prerequisites

- Everything from [spec 001's quickstart](../001-backend-foundation/quickstart.md) (Docker with
  Compose, git; `uv` for tests).
- Node and npm as in spec 002 for the frontend checks.
- A fresh `.env` from `.env.example`. It sets `SESSION_COOKIE_SECURE=false` so that the cookie
  works over plain HTTP on `localhost`.

```bash
cp .env.example .env
docker compose up --build -d
```

## 1. First account on a fresh stack (REQ-AU-050, REQ-AU-072, SC-009)

```bash
docker compose exec api python -m febio_platform.app.accounts create \
  --sign-in-name anna@example.com --display-name "Anna Example"
# hidden prompt twice: enter a password with at least 12 characters
docker compose exec api python -m febio_platform.app.accounts list
```

**Expected**: one line for `anna@example.com`, status `active`, last sign-in `never`. Using a
password shorter than 12 characters fails with exit code 1 and the rule message.

## 2. The API is closed without a session (REQ-AU-010, SC-002)

```bash
curl -s -o /dev/null -w '%{http_code}\n' http://localhost:8000/api/v1/health          # 200
curl -s -o /dev/null -w '%{http_code}\n' http://localhost:8000/api/v1/openapi.json    # 200
curl -s -i http://localhost:8000/api/v1/jobs/00000000-0000-0000-0000-000000000000 | head -n 1   # 401
curl -s -X POST http://localhost:8000/api/v1/jobs/dummy -H 'Content-Type: application/json' -d '{}'
```

**Expected**: health and the description answer as before. The job endpoints answer `401`
with `"title":"Not authenticated"` in `application/problem+json`.

## 3. Sign in, use the API, sign out (REQ-AU-001, REQ-AU-023, SC-004)

```bash
curl -s -c jar.txt -X POST http://localhost:8000/api/v1/auth/session \
  -H 'Content-Type: application/json' \
  -d '{"sign_in_name":" Anna@Example.com ","password":"<the password>"}'
curl -s -b jar.txt http://localhost:8000/api/v1/auth/session
curl -s -b jar.txt -X POST http://localhost:8000/api/v1/jobs/dummy -H 'Content-Type: application/json' -d '{"duration_seconds":1}'
cp jar.txt stolen.txt
curl -s -b jar.txt -X DELETE -o /dev/null -w '%{http_code}\n' http://localhost:8000/api/v1/auth/session   # 204
curl -s -b stolen.txt -o /dev/null -w '%{http_code}\n' http://localhost:8000/api/v1/auth/session          # 401
```

**Expected**: sign-in returns the session with `display_name` "Anna Example" (the name with
different case and spaces works, REQ-AU-004). The response's `Set-Cookie` has `HttpOnly`,
`SameSite=Strict` and `Path=/api`. The dummy job is accepted with `202`. After sign-out, the
copied cookie is refused.

## 4. Identical failures and rate limiting (REQ-AU-002, REQ-AU-040, REQ-AU-042, SC-005)

```bash
for name in anna@example.com nobody@example.com; do
  for i in 1 2 3 4 5 6; do
    curl -s -o /dev/null -w "$name $i %{http_code}\n" -X POST http://localhost:8000/api/v1/auth/session \
      -H 'Content-Type: application/json' -d "{\"sign_in_name\":\"$name\",\"password\":\"wrong-password-123\"}"
  done
done
```

**Expected**: for both names, attempts 1–5 answer `401` with identical bodies (apart from
`request_id` and `instance`), and attempt 6 answers `429` with a `Retry-After` header. The
correct password for `anna@example.com` is also refused with `429` until the window has passed
(lower `SIGN_IN_FAILURE_WINDOW_SECONDS` in `.env` to test this quickly).

## 5. Administrator actions end sessions (REQ-AU-024)

Sign in as in step 3, then run:

```bash
docker compose exec api python -m febio_platform.app.accounts deactivate --sign-in-name anna@example.com
curl -s -b jar.txt -o /dev/null -w '%{http_code}\n' http://localhost:8000/api/v1/auth/session   # 401
docker compose exec api python -m febio_platform.app.accounts reactivate --sign-in-name anna@example.com
```

**Expected**: the command reports `1 session ended`; the old cookie is refused; signing in
works again after reactivation.

## 6. Cross-site requests are refused (REQ-AU-014)

```bash
curl -s -o /dev/null -w '%{http_code}\n' -X POST http://localhost:8000/api/v1/auth/session \
  -H 'Origin: https://evil.example' -H 'Content-Type: application/json' \
  -d '{"sign_in_name":"anna@example.com","password":"x"}'   # 403
```

## 7. Logs contain events, not secrets (REQ-AU-060 to REQ-AU-064, SC-007)

```bash
docker compose logs api | grep -E '"event": "(sign_in_attempt|session_ended|cross_site_request_refused)"'
docker compose logs api | grep -c 'wrong-password-123'   # 0
docker compose logs api | grep -c 'nobody@example.com'   # 0
```

## 8. Browser walk-through (US1, US3, SC-001, SC-006)

Run the frontend against the stack, either as the `frontend` Compose service (once ADR-009's
groundwork is on `main`) or with `npm start` in `frontend/` (proxying `/api` to
`localhost:8000`). Then:

1. Open `http://localhost:4200/some/deep/link` while signed out: the sign-in screen appears.
2. Sign in: the deep link (here: the not-found view) appears.
3. Reload 10 times, close and reopen the browser: still signed in, display name in the toolbar.
4. Switch the theme on the sign-in screen and on a signed-in page: both follow the choice.
5. Toolbar menu → "Change password": change it. A second browser signed in as the same user is
   sent to sign-in on its next action. The first browser stays signed in.
6. Sign out: the sign-in screen appears.
7. Open `http://localhost:4200/sign-in?returnUrl=//evil.example` and sign in: you land on
   the start page.

## 9. Automated checks

```bash
cd backend
uv sync
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run lint-imports
uv run pytest --cov                                  # unit, contract, architecture
docker compose up -d db broker && uv run alembic upgrade head && uv run alembic check
uv run pytest -m integration                         # sign-in, sessions, limits, CLI, timing, redaction
uv run python -m febio_platform.app.export_openapi > openapi.json && git diff --exit-code openapi.json
cd ../frontend
npm run check                                        # lint, styles, format, types, unit tests ≥ 70 %
npm run e2e                                          # sign-in flows (API stubbed), axe contrast
```

Reset everything with `docker compose down -v`.
