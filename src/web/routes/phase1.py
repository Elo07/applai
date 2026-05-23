"""
src/web/routes/phase1.py
Phase 1 routes: upload job PDFs, stream extraction progress, retrieve results.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from sse_starlette.sse import EventSourceResponse

from src.web.state import SessionState, require_auth

router = APIRouter(prefix="/api/phase1", tags=["phase1"])


@router.post("/upload")
async def upload_job_pdfs(
    files: list[UploadFile],
    state: SessionState = Depends(require_auth),
) -> dict:
    """Save uploaded job posting PDFs to the session temp directory."""
    saved = []
    dest_dir = state.tmp_dir / "raw" / "jobs"
    dest_dir.mkdir(parents=True, exist_ok=True)

    for file in files:
        if not file.filename or not file.filename.lower().endswith(".pdf"):
            continue
        dest = dest_dir / file.filename
        content = await file.read()
        dest.write_bytes(content)
        saved.append(file.filename)

    return {"ok": True, "saved": saved}


@router.get("/stream")
async def stream_phase1(state: SessionState = Depends(require_auth)) -> EventSourceResponse:
    """Start Phase 1 extraction and stream SSE progress events."""
    from src.web.tasks.phase1_task import run_phase1_task

    queue: asyncio.Queue = asyncio.Queue()
    state.task_queue = queue

    asyncio.create_task(run_phase1_task(state))

    async def event_generator():
        while True:
            item = await queue.get()
            if item is None:
                break
            yield {"event": item["event"], "data": json.dumps(item["data"])}

    return EventSourceResponse(event_generator())


@router.get("/postings")
async def get_postings(state: SessionState = Depends(require_auth)) -> list[dict]:
    """Return summary of all extracted job postings."""
    return [
        {
            "slug": slug,
            "job_title": p.job_title,
            "company_name": p.company_name,
            "seniority_level": p.seniority_level,
            "location": p.location,
            "required_skills": p.required_skills[:6],
        }
        for slug, p in state.postings.items()
    ]


@router.get("/posting/{slug}")
async def get_posting(slug: str, state: SessionState = Depends(require_auth)) -> dict:
    """Return full JobPosting JSON for a slug."""
    if slug not in state.postings:
        raise HTTPException(status_code=404, detail="Posting not found")
    return state.postings[slug].model_dump()


@router.get("/market-report")
async def get_market_report(state: SessionState = Depends(require_auth)) -> dict:
    """Return the market analysis Markdown."""
    if not state.has_market:
        raise HTTPException(status_code=404, detail="Market report not ready. Run Phase 1 first.")
    return {"markdown": state.market_report}
