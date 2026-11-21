# --- Stage 1: build the React front end --------------------------------------
FROM node:22-alpine AS web
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
# vite.config.ts writes the build to ../talent_match/web/static
RUN npm run build

# --- Stage 2: Python API that also serves the built front end ----------------
FROM python:3.11-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
RUN useradd --create-home --uid 10001 app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY talent_match/ talent_match/
COPY sample_data/pdf/ sample_data/pdf/
COPY --from=web /build/talent_match/web/static talent_match/web/static

USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3)"

# One worker on purpose: screenings and rate limits live in process memory.
# --proxy-headers trusts X-Forwarded-For from Caddy; the port is only
# reachable through Caddy (see deploy/compose.production.yaml).
CMD ["uvicorn", "talent_match.web.app:app_factory", "--factory", \
     "--host", "0.0.0.0", "--port", "8000", "--workers", "1", \
     "--proxy-headers", "--forwarded-allow-ips", "*"]
