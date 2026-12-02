"""Session secrets and the session cookie (ADR-011, research R1, REQ-AU-005, REQ-AU-025).

The secret is 256 random bits. Only its SHA-256 digest is stored (REQ-AU-026); a fast hash is
enough because the secret cannot be guessed.
"""

import hashlib
import secrets
from http.cookies import SimpleCookie

from starlette.responses import Response

COOKIE_NAME = "febio_session"
COOKIE_PATH = "/api"


def new_secret() -> str:
    """Return a new random session secret (43 URL-safe characters)."""
    return secrets.token_urlsafe(32)


def hash_secret(secret: str) -> bytes:
    """Return the 32-byte SHA-256 digest stored in ``user_session.token_hash``."""
    return hashlib.sha256(secret.encode()).digest()


def set_session_cookie(response: Response, secret: str, max_age: int, secure: bool) -> None:
    """Send the secret in an HttpOnly, SameSite=Strict cookie for ``/api``."""
    response.set_cookie(
        COOKIE_NAME,
        secret,
        max_age=max_age,
        path=COOKIE_PATH,
        secure=secure,
        httponly=True,
        samesite="strict",
    )


def clear_session_cookie(response: Response, secure: bool) -> None:
    """Tell the browser to drop the session cookie."""
    response.set_cookie(
        COOKIE_NAME,
        "",
        max_age=0,
        path=COOKIE_PATH,
        secure=secure,
        httponly=True,
        samesite="strict",
    )


def clear_cookie_header(secure: bool) -> str:
    """``Set-Cookie`` header value that drops the cookie, for ``ProblemError(headers=...)``."""
    cookie: SimpleCookie = SimpleCookie()
    cookie[COOKIE_NAME] = ""
    morsel = cookie[COOKIE_NAME]
    morsel["max-age"] = 0
    morsel["path"] = COOKIE_PATH
    morsel["httponly"] = True
    morsel["samesite"] = "strict"
    if secure:
        morsel["secure"] = True
    return morsel.OutputString()
