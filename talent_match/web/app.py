"""FastAPI app: JSON API under /api, the React build served for everything else."""

from __future__ import annotations

import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Callable

from fastapi import FastAPI, File, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from pydantic import BaseModel

from talent_match import __version__
from talent_match.config import Settings, build_llm, get_settings
from talent_match.core.screener import CandidateScreener
from talent_match.web import uploads
from talent_match.web.demo import demo_index, load_demos
from talent_match.web.jobs import JobStore
from talent_match.web.limits import DailyCounter, SlidingWindow, code_is_valid
from talent_match.web.pipeline import ResumeInput, truncate

log = logging.getLogger("talent_match.web")

DEFAULT_STATIC = Path(__file__).parent / "static"

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
        "script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    ),
}


class AccessRequest(BaseModel):
    code: str


def create_app(
    settings: Settings | None = None,
    screener_factory: Callable[[], CandidateScreener] | None = None,
    static_dir: Path | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    static_dir = Path(os.environ.get("TALENT_STATIC_DIR", static_dir or DEFAULT_STATIC))

    if screener_factory is None:
        def screener_factory() -> CandidateScreener:
            return CandidateScreener(llm=build_llm(settings))

    live_enabled = bool(settings.access_code_list)
    max_bytes = int(settings.max_file_mb * 1024 * 1024)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.jobs = JobStore(
            ttl_seconds=settings.result_ttl_minutes * 60,
            max_concurrent=settings.max_concurrent_screenings,
            workers=settings.workers_per_screening,
            screener_factory=screener_factory,
        )

        async def janitor():
            while True:
                await asyncio.sleep(60)
                app.state.jobs.expire()

        task = asyncio.create_task(janitor())
        yield
        task.cancel()

    app = FastAPI(title="Talent Match", version=__version__, lifespan=lifespan,
                  docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)

    per_ip = SlidingWindow(settings.screenings_per_ip_per_hour, 3600)
    bad_codes = SlidingWindow(settings.access_attempts_per_ip, 15 * 60)
    daily = DailyCounter(settings.screenings_per_day)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        for k, v in SECURITY_HEADERS.items():
            if k == "Content-Security-Policy" and request.url.path == "/api/docs":
                continue  # Swagger UI loads its assets from a CDN
            response.headers.setdefault(k, v)
        return response

    def client_ip(request: Request) -> str:
        return request.client.host if request.client else "unknown"

    def require_code(request: Request, code: str | None) -> None:
        ip = client_ip(request)
        if not live_enabled:
            raise HTTPException(503, "Live screening is turned off. Try the demo instead.")
        if not bad_codes.allowed(ip):
            raise HTTPException(429, "Too many wrong access codes. Try again in 15 minutes.",
                                headers={"Retry-After": str(bad_codes.retry_after(ip))})
        if not code_is_valid(code, settings.access_code_list):
            bad_codes.hit(ip)
            raise HTTPException(401, "That access code isn't valid.")

    # ------------------------------------------------------------------ meta
    @app.get("/api/health")
    def health():
        return {"status": "ok", "version": __version__}

    @app.get("/api/config")
    def config():
        return {
            "version": __version__,
            "live_enabled": live_enabled,
            "provider": settings.llm_provider,
            "model": settings.model_name,
            "max_resumes": settings.max_resumes,
            "max_file_mb": settings.max_file_mb,
            "result_ttl_minutes": settings.result_ttl_minutes,
            "screenings_left_today": daily.remaining(),
        }

    @app.post("/api/access")
    def check_access(body: AccessRequest, request: Request):
        require_code(request, body.code)
        return {"ok": True}

    # ------------------------------------------------------------------ demo
    @app.get("/api/demo")
    def demos():
        return demo_index()

    def get_demo(demo_id: str) -> dict:
        demo = load_demos().get(demo_id)
        if not demo:
            raise HTTPException(404, "Demo not found.")
        return demo

    @app.get("/api/demo/{demo_id}")
    def demo(demo_id: str):
        return {k: v for k, v in get_demo(demo_id).items() if k != "csv"}

    @app.get("/api/demo/{demo_id}/csv")
    def demo_csv(demo_id: str):
        return csv_response(get_demo(demo_id)["csv"], f"talent-match-demo-{demo_id}.csv")

    # ------------------------------------------------------------ screenings
    @app.post("/api/screenings", status_code=202)
    async def create_screening(
        request: Request,
        job_description: UploadFile = File(...),
        resumes: list[UploadFile] = File(...),
        x_access_code: str | None = Header(None),
    ):
        require_code(request, x_access_code)
        ip = client_ip(request)
        if not per_ip.allowed(ip):
            raise HTTPException(429, "You've hit the hourly screening limit. Try again later.",
                                headers={"Retry-After": str(per_ip.retry_after(ip))})
        if not resumes:
            raise HTTPException(422, "Add at least one resume.")
        if len(resumes) > settings.max_resumes:
            raise HTTPException(422, f"Upload at most {settings.max_resumes} resumes at a time.")

        try:
            job_name = uploads.display_name(job_description)
            job_bytes = await uploads.read_limited(job_description, max_bytes)
            if uploads.detect_kind(job_bytes, job_name) != "pdf":
                raise uploads.UploadError("The job description must be a PDF.")
            job_text = await asyncio.to_thread(uploads.extract_text, job_bytes, "pdf", job_name)
            job_text, _ = truncate(job_text, settings.max_job_chars)

            names = uploads.unique_names([uploads.display_name(r) for r in resumes])
            parsed: list[ResumeInput] = []
            for upload, name in zip(resumes, names):
                data = await uploads.read_limited(upload, max_bytes)
                kind = uploads.detect_kind(data, name)
                text = await asyncio.to_thread(uploads.extract_text, data, kind, name)
                text, cut = truncate(text, settings.max_resume_chars)
                parsed.append(ResumeInput(name=name, text=text, truncated=cut))
        except uploads.UploadError as e:
            raise HTTPException(422, str(e)) from e

        if request.app.state.jobs.active_count() >= settings.max_concurrent_screenings * 3:
            raise HTTPException(503, "The server is busy. Try again in a few minutes.")
        if not daily.take():
            raise HTTPException(429, "Today's screening budget is used up. Try the demo, or come back tomorrow.")
        per_ip.hit(ip)

        job = request.app.state.jobs.start(job_name, job_text, parsed)
        log.info("screening %s started: %d resumes", job.id, len(parsed))
        return {"id": job.id, "status": job.status}

    def get_job(request: Request, job_id: str):
        job = request.app.state.jobs.get(job_id)
        if not job:
            raise HTTPException(404, "This screening doesn't exist or has expired.")
        return job

    @app.get("/api/screenings/{job_id}")
    def screening(job_id: str, request: Request):
        return get_job(request, job_id).public()

    @app.get("/api/screenings/{job_id}/csv")
    def screening_csv(job_id: str, request: Request):
        job = get_job(request, job_id)
        if not job.result:
            raise HTTPException(409, "Results aren't ready yet.")
        return csv_response(job.result["csv"], f"talent-match-{job_id[:8]}.csv")

    @app.get("/api/screenings/{job_id}/events")
    async def screening_events(job_id: str, request: Request):
        job = get_job(request, job_id)
        try:
            start = int(request.headers.get("last-event-id", -1)) + 1
        except ValueError:
            start = 0

        async def stream():
            sent = start
            while True:
                while sent < len(job.events):
                    event = job.events[sent]
                    yield f"id: {event['id']}\nevent: {event['type']}\ndata: {json.dumps(event['data'])}\n\n"
                    sent += 1
                if job.finished and sent >= len(job.events):
                    yield "event: end\ndata: {}\n\n"
                    return
                if await request.is_disconnected():
                    return
                job.changed.clear()
                try:
                    await asyncio.wait_for(job.changed.wait(), timeout=15)
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"

        return StreamingResponse(stream(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    # --------------------------------------------------------------- front end
    @app.api_route("/api/{rest:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
    def api_not_found(rest: str):
        raise HTTPException(404, "Not found.")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        index = static_dir / "index.html"
        if not index.is_file():
            return JSONResponse({"detail": "Front end not built. Run `npm run build` in frontend/."}, 404)
        candidate = (static_dir / path).resolve()
        if path and candidate.is_file() and static_dir.resolve() in candidate.parents:
            cache = "public, max-age=31536000, immutable" if "/assets/" in f"/{path}" else "no-cache"
            return FileResponse(candidate, headers={"Cache-Control": cache})
        return FileResponse(index, headers={"Cache-Control": "no-cache"})

    return app


def csv_response(text: str, filename: str) -> Response:
    return Response(text, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def app_factory() -> FastAPI:
    """Entry point for uvicorn: `uvicorn talent_match.web.app:app_factory --factory`."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    return create_app()
