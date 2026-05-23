"""
src/web/routes/conversation.py
Conversation mode routes: ask questions about a generated application report.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from src.web.state import SessionState, require_auth

router = APIRouter(prefix="/api/conversation", tags=["conversation"])


class AskRequest(BaseModel):
    question: str


@router.post("/{slug}/ask")
async def ask(
    slug: str,
    body: AskRequest,
    state: SessionState = Depends(require_auth),
) -> dict:
    """Ask a follow-up question about a generated report."""
    if slug not in state.app_reports:
        raise HTTPException(status_code=404, detail="Report not found. Run Phase 3 first.")

    # Lazily create conversation session on first ask
    if slug not in state.conversations:
        from src.advisor.conversation import ConversationSession
        state.conversations[slug] = ConversationSession(
            report=state.app_reports[slug],
            posting=state.postings[slug],
            resume=state.resume,
            gap_analysis=state.gap_analysis,
            market_report=state.market_report or "",
        )

    session = state.conversations[slug]
    answer = await session.ask(body.question)
    return {"answer": answer}


@router.post("/{slug}/reset")
async def reset(slug: str, state: SessionState = Depends(require_auth)) -> dict:
    """Clear conversation history for a posting."""
    if slug in state.conversations:
        state.conversations[slug].reset()
    return {"ok": True}


@router.get("/{slug}/history")
async def get_history(slug: str, state: SessionState = Depends(require_auth)) -> dict:
    """Return conversation history for a posting."""
    if slug not in state.conversations:
        return {"history": []}
    session = state.conversations[slug]
    # Return turns after the system prompt
    history = [
        {"role": m["role"], "content": m["content"]}
        for m in session._history
        if m["role"] in ("user", "assistant")
    ]
    return {"history": history}
