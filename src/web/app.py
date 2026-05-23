"""
src/web/app.py
FastAPI application factory.
"""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from src.web.auth import router as auth_router
from src.web.routes.conversation import router as conversation_router
from src.web.routes.phase1 import router as phase1_router
from src.web.routes.phase2 import router as phase2_router
from src.web.routes.phase3 import router as phase3_router
from src.web.routes.session import router as session_router


def create_app() -> FastAPI:
    app = FastAPI(title="Job Search Assistant", version="1.0.0")

    # ── CORS ──────────────────────────────────────────────────────────────────
    # In dev, the Next.js dev server runs on :3000 while FastAPI is on :8000.
    # Allow localhost:3000 so cookies and credentials work during development.
    # In production, frontend is served by FastAPI on the same origin — CORS not needed,
    # but we still configure it here so nothing breaks if origins are added.
    allowed_origins = ["http://localhost:3000", "http://127.0.0.1:3000"]
    extra = os.environ.get("ALLOWED_ORIGINS", "")
    if extra:
        allowed_origins.extend(o.strip() for o in extra.split(",") if o.strip())

    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── API routers ────────────────────────────────────────────────────────────
    app.include_router(auth_router)
    app.include_router(session_router)
    app.include_router(phase1_router)
    app.include_router(phase2_router)
    app.include_router(phase3_router)
    app.include_router(conversation_router)

    # ── Serve built Next.js static files ─────────────────────────────────────
    # In production (Railway), Next.js is built to frontend/out/ via `next build`.
    # In development, the Next.js dev server runs separately on :3000.
    base = Path(__file__).parent.parent.parent
    frontend_out = base / "frontend" / "out"
    if frontend_out.exists():
        app.mount("/", StaticFiles(directory=str(frontend_out), html=True), name="frontend")

    return app
