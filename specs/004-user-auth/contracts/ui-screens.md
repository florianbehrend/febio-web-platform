# Contract: Frontend Screens and Behaviour

**Requirements**: REQ-AU-030 to REQ-AU-037, REQ-FE-* (theme, contrast) | **Research**: R10

## Routes

| Path | Guard | Shows |
|---|---|---|
| `/sign-in` | `guestGuard`: a signed-in user is sent to `/` (REQ-AU-035) | Sign-in screen |
| `/account/password` | `authGuard` | Change-password screen (REQ-AU-037) |
| `/` and every other existing route, including `**` (not found) | `authGuard` | As before |

`authGuard`: if the account is not known yet, call `GET /api/v1/auth/session` once. On `200`,
allow. On `401`, redirect to `/sign-in?returnUrl=<encoded current URL>` (REQ-AU-030). On any
other error, allow the route and let the page show its own error.

## Return URL (REQ-AU-031)

Accepted only if it starts with exactly one `/`, does not start with `//` or `/\`, contains no
scheme, and parses as a router URL. Otherwise the app uses `/`. This applies to the query
parameter whatever its source.

## Interceptor (REQ-AU-032)

For every `HttpClient` response with status `401`, except the response to
`POST /api/v1/auth/session`: clear the stored account and navigate to
`/sign-in?returnUrl=<current router URL>`. It never retries the request. Other statuses pass
through unchanged.

## Sign-in screen

| Element | Behaviour |
|---|---|
| Sign-in name field | `autocomplete="username"`, required, max 254 |
| Password field | `type="password"`, `autocomplete="current-password"`, required, show/hide toggle with an accessible label |
| "Sign in" button | Disabled while the request runs; a progress indicator is shown |
| Message area (`role="alert"`) | `401`: "The sign-in name or password is incorrect." · `429`: "Too many failed attempts. Try again in N minutes." (from `Retry-After`, rounded up) · `503` / network error: "The service is temporarily unavailable. Try again later." · `403`: "The request was blocked. Reload the page and try again." |
| After success | Navigate to the validated `returnUrl` (REQ-AU-031) |

The password field is cleared after a failed attempt; the name is kept.

## Toolbar (REQ-AU-033)

While signed in, the toolbar shows the display name as a `mat-menu` trigger next to the theme
toggle. The menu has "Change password" (→ `/account/password`) and "Sign out". Sign out calls
`DELETE /api/v1/auth/session`, clears the account and navigates to `/sign-in` whatever the
response (REQ-AU-034). While signed out (on `/sign-in`), only the title and theme toggle are
shown.

## Change-password screen (REQ-AU-037)

Fields: current password (`autocomplete="current-password"`), new password and repeat new
password (`autocomplete="new-password"`). The client checks only "the passwords do not match"
and "required"; the server checks the rules.

| Server answer | Message |
|---|---|
| `204` | "Your password has been changed. You stay signed in here; other devices have been signed out." (form is reset) |
| `403` | "The current password is incorrect." |
| `422` | The `errors[].message` for `new_password`, shown under the field |
| `429` | As on the sign-in screen |

## Accessibility and theme

Both screens use the Angular Material components and design tokens from spec 002, follow the
user's theme, meet WCAG 2.1 AA contrast in both themes (checked by the existing axe e2e
test), label every field and announce messages through `role="alert"` (REQ-AU-036).
