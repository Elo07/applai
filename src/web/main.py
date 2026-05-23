"""
src/web/main.py
Entry point for the web server.

Usage:
    uv run python -m src.web.main
    # or
    uvicorn src.web.app:create_app --factory --host 0.0.0.0 --port 8000
"""
import uvicorn

from src.web.app import create_app

app = create_app()

if __name__ == "__main__":
    uvicorn.run(
        "src.web.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
    )
