"""Staff login/logout."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, HTTPException, Response, status

from app.core.auth import (
    COOKIE_NAME,
    SESSION_MAX_AGE_SECONDS,
    StaffUser,
    authenticate,
    current_staff,
    issue_session,
)
from app.core.store import store

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login")
async def login(
    response: Response, username: str = Form(...), password: str = Form(...)
) -> dict:
    user = authenticate(username, password)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials"
        )
    response.set_cookie(
        COOKIE_NAME,
        issue_session(user),
        max_age=SESSION_MAX_AGE_SECONDS,
        httponly=True,
        samesite="lax",
    )
    store.record_audit(user.username, "login")
    return {"username": user.username, "role": user.role}


@router.post("/logout")
async def logout(response: Response) -> dict:
    response.delete_cookie(COOKIE_NAME)
    return {"status": "logged_out"}


@router.get("/me")
async def me(staff: StaffUser = Depends(current_staff)) -> StaffUser:
    return staff
