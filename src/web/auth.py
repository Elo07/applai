"""
src/web/auth.py
Simple shared-password authentication.
APP_PASSWORD env var gates access. One password for all users.

Privacy guarantee: every login creates a brand-new session ID and discards
any previous session data, so no information leaks between users.
"""
from __future__ import annotations

import os
import uuid

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from pydantic import BaseModel

from src.web.state import SessionState, _sessions, get_or_create_session, require_auth

router = APIRouter(prefix="/api/auth", tags=["auth"])

_PASSWORD = os.environ.get("APP_PASSWORD", "changeme")

_COOKIE_OPTS = dict(
    key="session_id",
    httponly=True,
    samesite="lax",
    max_age=60 * 60 * 24 * 7,  # 7 days
)


class LoginRequest(BaseModel):
    password: str


@router.post("/login")
async def login(
    body: LoginRequest,
    response: Response,
    old_session_id: str | None = Cookie(default=None, alias="session_id"),
) -> dict:
    if body.password != _PASSWORD:
        raise HTTPException(status_code=401, detail="Wrong password")

    # Discard any existing session so previous user's data is not reused
    if old_session_id and old_session_id in _sessions:
        del _sessions[old_session_id]

    # Always start with a fresh session on login
    new_session_id = str(uuid.uuid4())
    state = get_or_create_session(new_session_id)
    state.authed = True

    response.set_cookie(value=new_session_id, **_COOKIE_OPTS)
    return {"ok": True}


@router.post("/logout")
async def logout(
    response: Response,
    state: SessionState = Depends(require_auth),
) -> dict:
    # Delete session data from memory immediately
    _sessions.pop(state.session_id, None)
    response.delete_cookie("session_id")
    return {"ok": True}


@router.get("/check")
async def check_auth(
    session_id: str | None = Cookie(default=None),
) -> dict:
    """Returns whether the current session is authenticated."""
    state = _sessions.get(session_id or "")
    return {"authed": bool(state and state.authed)}
