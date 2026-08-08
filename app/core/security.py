"""Webhook authentication.

Twilio signs each request with an HMAC-SHA1 of the URL plus sorted form
parameters. Verification is enforced whenever `TWILIO_AUTH_TOKEN` is set, and
skipped locally so the MVP can be exercised without Twilio credentials.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os

from fastapi import Depends, HTTPException, Request, status

AUTH_TOKEN_ENV = "TWILIO_AUTH_TOKEN"


def expected_signature(auth_token: str, url: str, params: dict[str, str]) -> str:
    payload = url + "".join(f"{key}{params[key]}" for key in sorted(params))
    digest = hmac.new(
        auth_token.encode("utf-8"), payload.encode("utf-8"), hashlib.sha1
    ).digest()
    return base64.b64encode(digest).decode("utf-8")


async def require_valid_signature(request: Request) -> None:
    auth_token = os.environ.get(AUTH_TOKEN_ENV)
    if not auth_token:
        return  # unsigned local/dev mode
    form = await request.form()
    params = {key: str(value) for key, value in form.items()}
    provided = request.headers.get("X-Twilio-Signature", "")
    if not hmac.compare_digest(
        provided, expected_signature(auth_token, str(request.url), params)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid Twilio signature",
        )


verify_twilio_signature = Depends(require_valid_signature)
