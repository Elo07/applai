"""
src/web/routes/session.py
Session state summary endpoint.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from src.web.state import SessionState, require_auth

router = APIRouter(prefix="/api", tags=["session"])


@router.get("/session")
async def get_session(state: SessionState = Depends(require_auth)) -> dict:
    """Return a summary of what's ready in the current session."""
    return {
        "has_market": state.has_market,
        "has_resume": state.has_resume,
        "has_gap": state.has_gap,
        "posting_slugs": list(state.postings.keys()),
        "report_slugs": list(state.app_reports.keys()),
        "ats_slugs": list(state.ats_scores.keys()),
        "postings": [
            {
                "slug": slug,
                "job_title": p.job_title,
                "company_name": p.company_name,
                "seniority_level": p.seniority_level,
                "location": p.location,
                "required_skills": p.required_skills[:6],
            }
            for slug, p in state.postings.items()
        ],
    }
