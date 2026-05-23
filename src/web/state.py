"""
src/web/state.py
Per-session state management. One SessionState per user, keyed by cookie UUID.
In-memory only — restarting the server clears all sessions.
"""
from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fastapi import Cookie, HTTPException, Response

from src.shared.schema import (
    ApplicationReport,
    ATSScore,
    GapAnalysis,
    JobPosting,
    Resume,
)

# ── Session state ─────────────────────────────────────────────────────────────

@dataclass
class SessionState:
    session_id: str
    authed: bool = False
    tmp_dir: Path = field(default_factory=lambda: Path("/tmp/sessions/default"))

    # Phase 1
    postings: dict[str, JobPosting] = field(default_factory=dict)
    market_report: str | None = None

    # Phase 2
    resume: Resume | None = None
    gap_analysis: GapAnalysis | None = None
    gap_report_md: str | None = None

    # Phase 3
    app_reports: dict[str, ApplicationReport] = field(default_factory=dict)
    ats_scores: dict[str, ATSScore] = field(default_factory=dict)

    # Conversation (lazy — created on first ask)
    conversations: dict[str, Any] = field(default_factory=dict)

    # SSE queue for active background task
    task_queue: asyncio.Queue | None = None

    def setup_dirs(self) -> None:
        """Create the per-session temp directory tree."""
        for sub in [
            "raw/jobs",
            "jobs",
            "analysis",
            "resume",
            "reports/advisor",
        ]:
            (self.tmp_dir / sub).mkdir(parents=True, exist_ok=True)

    @property
    def has_market(self) -> bool:
        return self.market_report is not None

    @property
    def has_resume(self) -> bool:
        return self.resume is not None

    @property
    def has_gap(self) -> bool:
        return self.gap_analysis is not None


# ── Session store ─────────────────────────────────────────────────────────────

_sessions: dict[str, SessionState] = {}
_TMP_ROOT = Path("tmp/sessions")


def get_or_create_session(session_id: str) -> SessionState:
    if session_id not in _sessions:
        tmp = _TMP_ROOT / session_id
        state = SessionState(session_id=session_id, tmp_dir=tmp)
        state.setup_dirs()
        _sessions[session_id] = state
    return _sessions[session_id]


# ── FastAPI dependencies ──────────────────────────────────────────────────────

def session_cookie(response: Response, session_id: str | None = Cookie(default=None)) -> str:
    """Return existing session_id cookie or create a new one."""
    if not session_id:
        session_id = str(uuid.uuid4())
        response.set_cookie(
            key="session_id",
            value=session_id,
            httponly=True,
            samesite="lax",
            max_age=60 * 60 * 24 * 7,  # 7 days
        )
    get_or_create_session(session_id)
    return session_id


def require_auth(session_id: str | None = Cookie(default=None)) -> SessionState:
    """FastAPI dependency: require an authenticated session."""
    if not session_id or session_id not in _sessions:
        raise HTTPException(status_code=401, detail="Not authenticated")
    state = _sessions[session_id]
    if not state.authed:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return state
