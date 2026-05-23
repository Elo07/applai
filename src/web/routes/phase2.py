"""
src/web/routes/phase2.py
Phase 2 routes: upload resume PDF, stream gap analysis, retrieve results.
"""
from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from sse_starlette.sse import EventSourceResponse

from src.web.state import SessionState, require_auth

router = APIRouter(prefix="/api/phase2", tags=["phase2"])


@router.post("/upload")
async def upload_resume(
    file: UploadFile,
    state: SessionState = Depends(require_auth),
) -> dict:
    """Save uploaded resume PDF."""
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Must be a PDF file")
    dest = state.tmp_dir / "raw" / "resume.pdf"
    content = await file.read()
    dest.write_bytes(content)
    return {"ok": True, "saved": file.filename}


@router.get("/stream")
async def stream_phase2(state: SessionState = Depends(require_auth)) -> EventSourceResponse:
    """Start Phase 2 (resume + gap analysis) and stream SSE progress."""
    from src.web.tasks.phase2_task import run_phase2_task

    queue: asyncio.Queue = asyncio.Queue()
    state.task_queue = queue

    asyncio.create_task(run_phase2_task(state))

    async def event_generator():
        while True:
            item = await queue.get()
            if item is None:
                break
            yield {"event": item["event"], "data": json.dumps(item["data"])}

    return EventSourceResponse(event_generator())


@router.get("/resume")
async def get_resume(state: SessionState = Depends(require_auth)) -> dict:
    if not state.has_resume:
        raise HTTPException(status_code=404, detail="Resume not ready. Run Phase 2 first.")
    return state.resume.model_dump()  # type: ignore[union-attr]


@router.get("/gap-analysis")
async def get_gap_analysis(state: SessionState = Depends(require_auth)) -> dict:
    if not state.has_gap:
        raise HTTPException(status_code=404, detail="Gap analysis not ready. Run Phase 2 first.")
    return {
        "gap": state.gap_analysis.model_dump(),  # type: ignore[union-attr]
        "report_md": state.gap_report_md,
    }
