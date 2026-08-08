"""Staff authentication.

Staff sign in with a username/password and receive a signed, expiring session
cookie; every mutating API also accepts an `X-API-Key` for machine clients
(duty devices, HIS callbacks). Credentials come from `STAFF_USERS`
(`user:password:role,...`) and fall back to a demo account in development.
"""

from __future__ import annotations

import hmac
import os

from fastapi import Cookie, Depends, Header, HTTPException, status
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from pydantic import BaseModel

COOKIE_NAME = "atithi_session"
SESSION_MAX_AGE_SECONDS = 8 * 60 * 60
_DEFAULT_USERS = "admin:atithi-dev:admin"


class StaffUser(BaseModel):
    username: str
    role: str


def _serializer() -> URLSafeTimedSerializer:
    secret = os.environ.get("SESSION_SECRET", "dev-insecure-secret")
    return URLSafeTimedSerializer(secret, salt="atithi-staff-session")


def _registry() -> dict[str, tuple[str, str]]:
    """username -> (password, role)."""
    raw = os.environ.get("STAFF_USERS", _DEFAULT_USERS)
    users: dict[str, tuple[str, str]] = {}
    for entry in raw.split(","):
        parts = entry.strip().split(":")
        if len(parts) >= 2 and parts[0]:
            users[parts[0]] = (parts[1], parts[2] if len(parts) > 2 else "staff")
    return users


def authenticate(username: str, password: str) -> StaffUser | None:
    record = _registry().get(username)
    if record is None:
        return None
    expected, role = record
    if not hmac.compare_digest(expected, password):
        return None
    return StaffUser(username=username, role=role)


def issue_session(user: StaffUser) -> str:
    return _serializer().dumps({"u": user.username, "r": user.role})


def read_session(token: str) -> StaffUser | None:
    try:
        data = _serializer().loads(token, max_age=SESSION_MAX_AGE_SECONDS)
    except (BadSignature, SignatureExpired):
        return None
    return StaffUser(username=data["u"], role=data.get("r", "staff"))


def auth_required() -> bool:
    """Auth is enforced unless explicitly disabled for local demos."""
    return os.environ.get("STAFF_AUTH_DISABLED", "0") != "1"


async def current_staff(
    session_cookie: str | None = Cookie(default=None, alias=COOKIE_NAME),
    x_api_key: str | None = Header(default=None),
) -> StaffUser:
    if not auth_required():
        return StaffUser(username="demo", role="admin")

    api_key = os.environ.get("STAFF_API_KEY")
    if api_key and x_api_key and hmac.compare_digest(api_key, x_api_key):
        return StaffUser(username="api-client", role="service")

    user = read_session(session_cookie) if session_cookie else None
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Staff login required"
        )
    return user


require_staff = Depends(current_staff)
