"""
src/web/routes/phase3.py
Phase 3 routes: run application advisor, stream progress, retrieve reports.
"""
from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from src.web.state import SessionState, require_auth

router = APIRouter(prefix="/api/phase3", tags=["phase3"])


class RunRequest(BaseModel):
    include_cover_letter: bool = True
    include_rewrite: bool = True


@router.post("/run/{slug}")
async def run_phase3(
    slug: str,
    body: RunRequest,
    state: SessionState = Depends(require_auth),
) -> dict:
    """Kick off Phase 3 advisor for a posting slug. Connect to /stream/{slug} for progress."""
    if slug not in state.postings:
        raise HTTPException(status_code=404, detail="Posting not found. Run Phase 1 first.")
    if not state.has_resume or not state.has_gap:
        raise HTTPException(status_code=400, detail="Resume and gap analysis required. Run Phase 2 first.")

    from src.web.tasks.phase3_task import run_phase3_task

    queue: asyncio.Queue = asyncio.Queue()
    state.task_queue = queue

    asyncio.create_task(
        run_phase3_task(
            state,
            slug,
            include_cover_letter=body.include_cover_letter,
            include_rewrite=body.include_rewrite,
        )
    )
    return {"ok": True}


@router.get("/stream/{slug}")
async def stream_phase3(slug: str, state: SessionState = Depends(require_auth)) -> EventSourceResponse:
    """Stream SSE progress events for the currently running Phase 3 task."""
    if state.task_queue is None:
        raise HTTPException(status_code=400, detail="No active task. Call POST /run/{slug} first.")

    queue = state.task_queue

    async def event_generator():
        while True:
            item = await queue.get()
            if item is None:
                break
            yield {"event": item["event"], "data": json.dumps(item["data"])}

    return EventSourceResponse(event_generator())


@router.get("/ats/{slug}")
async def get_ats_score(slug: str, state: SessionState = Depends(require_auth)) -> dict:
    if slug not in state.ats_scores:
        raise HTTPException(status_code=404, detail="ATS score not ready.")
    return state.ats_scores[slug].model_dump()


@router.get("/report/{slug}")
async def get_report(slug: str, state: SessionState = Depends(require_auth)) -> dict:
    if slug not in state.app_reports:
        raise HTTPException(status_code=404, detail="Report not ready.")
    return state.app_reports[slug].model_dump()


@router.get("/report/{slug}/html", response_class=HTMLResponse)
async def get_report_html(slug: str, state: SessionState = Depends(require_auth)) -> HTMLResponse:
    html_path = state.tmp_dir / "reports" / "advisor" / f"{slug}_report.html"
    if not html_path.exists():
        raise HTTPException(status_code=404, detail="HTML report not ready.")
    return HTMLResponse(content=html_path.read_text())
