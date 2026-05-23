# Multi-stage Dockerfile for Railway
# Stage 1: Build Next.js frontend
# Stage 2: Python runtime that serves both API and static files

# ── Stage 1: Node build ───────────────────────────────────────────────────────
FROM node:20-slim AS frontend-build

WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci

COPY frontend/ ./
RUN npm run build
# Output: /app/frontend/out/

# ── Stage 2: Python runtime ───────────────────────────────────────────────────
FROM python:3.11-slim

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

# Copy Python project files
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

# Copy source code
COPY src/ ./src/

# Copy built frontend from Stage 1
COPY --from=frontend-build /app/frontend/out/ ./frontend/out/

# Create tmp directory for session files
RUN mkdir -p tmp/sessions

# Expose port
EXPOSE 8000

# Start the server
CMD ["uv", "run", "uvicorn", "src.web.main:app", "--host", "0.0.0.0", "--port", "8000"]
