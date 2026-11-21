"""FastAPI app: JSON API under /api, the React build served for everything else."""

from __future__ import annotations

import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from fastapi import FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from pydantic import BaseModel

from talent_match import __version__
from talent_match.builder import fetch as fetcher
from talent_match.builder.builder import ResumeBuilder, SourceDoc, run_build
from talent_match.builder.render import STYLES, docx_bytes, pdf_bytes, resume_filename
from talent_match.config import Settings, build_llm, get_settings
from talent_match.core.screener import CandidateScreener
from talent_match.web import uploads
from talent_match.web.codes import CodeError, CodeStore
from talent_match.web import demo as demo_files
from talent_match.web.demo import demo_index, example_index, load_demos, load_examples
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


class NewCode(BaseModel):
    note: str
    code: str | None = None


class CodeUpdate(BaseModel):
    note: str | None = None
    active: bool | None = None


@dataclass
class Access:
    admin: bool
    code_id: int | None = None  # recruiter code id; None for admin codes


def create_app(
    settings: Settings | None = None,
    screener_factory: Callable[[], CandidateScreener] | None = None,
    static_dir: Path | None = None,
    builder_factory: Callable[[], ResumeBuilder] | None = None,
    code_store: CodeStore | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    static_dir = Path(os.environ.get("TALENT_STATIC_DIR", static_dir or DEFAULT_STATIC))

    if screener_factory is None:
        def screener_factory() -> CandidateScreener:
            return CandidateScreener(llm=build_llm(settings))

    if builder_factory is None:
        def builder_factory() -> ResumeBuilder:
            writer = build_llm(settings, model=settings.builder_model_name, temperature=settings.builder_temperature)
            return ResumeBuilder(screener=screener_factory(), writer=CandidateScreener(llm=writer),
                                 writer_model=settings.builder_model_name)

    # Admin codes come from ACCESS_CODES; recruiter codes from the database.
    live_enabled = bool(settings.access_code_list)
    if code_store is None:
        db = Path(settings.data_dir) / "talent-match.db" if settings.data_dir else None
        code_store = CodeStore(db)
        if not db:
            log.warning("DATA_DIR isn't set: recruiter codes are kept in memory and lost on restart.")
    codes = code_store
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

    def require_code(request: Request, code: str | None) -> Access:
        ip = client_ip(request)
        if not live_enabled:
            raise HTTPException(503, "Live screening is turned off. Try the demo instead.")
        if not bad_codes.allowed(ip):
            raise HTTPException(429, "Too many wrong access codes. Try again in 15 minutes.",
                                headers={"Retry-After": str(bad_codes.retry_after(ip))})
        if code_is_valid(code, settings.access_code_list):
            return Access(admin=True)
        code_id = codes.find_active(code)
        if code_id is None:
            bad_codes.hit(ip)
            raise HTTPException(401, "That access code isn't valid.")
        return Access(admin=False, code_id=code_id)

    def require_admin(request: Request, code: str | None) -> None:
        if not require_code(request, code).admin:
            raise HTTPException(403, "Only the admin code can do that.")

    def log_use(request: Request, access: Access, event: str) -> None:
        if access.code_id is not None:
            codes.record(access.code_id, event, client_ip(request), request.headers.get("user-agent"))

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
            "builder_model": settings.builder_model_name,
            "max_build_documents": settings.max_build_documents,
            "max_notes_chars": settings.max_notes_chars,
        }

    @app.post("/api/access")
    def check_access(body: AccessRequest, request: Request):
        access = require_code(request, body.code)
        log_use(request, access, "visit")
        return {"ok": True, "admin": access.admin}

    # ----------------------------------------------------------------- admin
    @app.post("/api/admin/check")
    def admin_check(request: Request, x_access_code: str | None = Header(None)):
        require_admin(request, x_access_code)
        return {"ok": True, "persistent": codes.persistent}

    @app.get("/api/admin/codes")
    def admin_codes(request: Request, x_access_code: str | None = Header(None)):
        require_admin(request, x_access_code)
        return {"codes": codes.list(), "persistent": codes.persistent}

    @app.post("/api/admin/codes", status_code=201)
    def admin_create_code(body: NewCode, request: Request, x_access_code: str | None = Header(None)):
        require_admin(request, x_access_code)
        try:
            created = codes.create(body.note, body.code, reserved=settings.access_code_list)
        except CodeError as e:
            raise HTTPException(422, str(e)) from e
        log.info("recruiter code %s created", created["id"])
        return created

    def admin_code_or_404(code_id: int) -> dict:
        found = codes.get(code_id)
        if not found:
            raise HTTPException(404, "Code not found.")
        return found

    @app.get("/api/admin/codes/{code_id}")
    def admin_code(code_id: int, request: Request, x_access_code: str | None = Header(None)):
        require_admin(request, x_access_code)
        return admin_code_or_404(code_id)

    @app.patch("/api/admin/codes/{code_id}")
    def admin_update_code(code_id: int, body: CodeUpdate, request: Request,
                          x_access_code: str | None = Header(None)):
        require_admin(request, x_access_code)
        admin_code_or_404(code_id)
        try:
            return codes.update(code_id, note=body.note, active=body.active)
        except CodeError as e:
            raise HTTPException(422, str(e)) from e

    @app.delete("/api/admin/codes/{code_id}", status_code=204)
    def admin_delete_code(code_id: int, request: Request, x_access_code: str | None = Header(None)):
        require_admin(request, x_access_code)
        if not codes.delete(code_id):
            raise HTTPException(404, "Code not found.")
        return Response(status_code=204)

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
        # The CSV and the source documents have their own endpoints
        return {k: v for k, v in get_demo(demo_id).items() if k not in ("csv", "job_text", "resume_texts")}

    @app.get("/api/demo/{demo_id}/job")
    def demo_job(demo_id: str):
        demo = get_demo(demo_id)
        if "job_text" not in demo:
            raise HTTPException(404, "This demo has no job description text.")
        return {"id": demo["id"], "title": demo["title"], "job_file": demo["job_file"], "text": demo["job_text"]}

    @app.get("/api/demo/{demo_id}/resumes/{resume_file}")
    def demo_resume(demo_id: str, resume_file: str):
        text = get_demo(demo_id).get("resume_texts", {}).get(resume_file)
        if text is None:
            raise HTTPException(404, "Resume not found.")
        return {"resume_file": resume_file, "text": text}

    @app.get("/api/demo/{demo_id}/resumes/{resume_file}/pdf")
    def demo_resume_pdf(demo_id: str, resume_file: str):
        # Only resumes that belong to this demo, looked up by name: no paths
        if resume_file not in get_demo(demo_id).get("resume_texts", {}):
            raise HTTPException(404, "Resume not found.")
        pdf_name = Path(resume_file).stem + ".pdf"
        path = demo_files.DEMO_PDF_DIR / pdf_name
        if not path.is_file():
            raise HTTPException(404, "No PDF for this resume.")
        return FileResponse(path, media_type="application/pdf", filename=pdf_name,
                            headers={"Cache-Control": "public, max-age=86400"})

    @app.get("/api/demo/{demo_id}/csv")
    def demo_csv(demo_id: str):
        return csv_response(get_demo(demo_id)["csv"], f"talent-match-demo-{demo_id}.csv")

    # ------------------------------------------------- Build Resume examples
    @app.get("/api/examples")
    def examples():
        return example_index()

    def get_example(example_id: str) -> dict:
        example = load_examples().get(example_id)
        if not example:
            raise HTTPException(404, "Example not found.")
        return example

    @app.get("/api/examples/{example_id}")
    def example(example_id: str):
        return get_example(example_id)

    @app.get("/api/examples/{example_id}/resume.pdf")
    async def example_pdf(example_id: str, style: str = "modern"):
        if style not in STYLES:
            raise HTTPException(422, f"Style must be one of: {', '.join(STYLES)}.")
        r = get_example(example_id)
        data = await asyncio.to_thread(pdf_bytes, r["name"], r["resume"], r["contact"], style)
        return download(data, "application/pdf", resume_filename(r["name"], ".pdf"))

    @app.get("/api/examples/{example_id}/resume.docx")
    def example_docx(example_id: str):
        r = get_example(example_id)
        return download(docx_bytes(r["name"], r["resume"], r["contact"]),
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        resume_filename(r["name"], ".docx"))

    # ------------------------------------------------------------ screenings
    @app.post("/api/screenings", status_code=202)
    async def create_screening(
        request: Request,
        job_description: UploadFile = File(...),
        resumes: list[UploadFile] = File(...),
        x_access_code: str | None = Header(None),
    ):
        access = require_code(request, x_access_code)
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
        log_use(request, access, "screening")
        return {"id": job.id, "status": job.status}

    def get_job(request: Request, job_id: str):
        job = request.app.state.jobs.get(job_id, "screening")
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
        return event_stream(get_job(request, job_id), request)

    # ---------------------------------------------------------------- builds
    @app.post("/api/builds", status_code=202)
    async def create_build(
        request: Request,
        job_url: str | None = Form(None),
        job_text: str | None = Form(None),
        job_file: UploadFile | None = File(None),
        resume: UploadFile | None = File(None),
        documents: list[UploadFile] | None = File(None),
        notes: str | None = Form(None),
        x_access_code: str | None = Header(None),
    ):
        access = require_code(request, x_access_code)
        ip = client_ip(request)
        if not per_ip.allowed(ip):
            raise HTTPException(429, "You've hit the hourly limit. Try again later.",
                                headers={"Retry-After": str(per_ip.retry_after(ip))})

        job_url, job_text = (job_url or "").strip(), (job_text or "").strip()
        has_file = bool(job_file and job_file.filename)
        if sum([bool(job_url), bool(job_text), has_file]) != 1:
            raise HTTPException(422, "Give the job description one way: a link, a file or pasted text.")
        resume = resume if resume and resume.filename else None
        documents = [d for d in documents or [] if d.filename]
        if not resume and not documents:
            raise HTTPException(422, "Add your resume or at least one document about your experience.")
        if len(documents) > settings.max_build_documents:
            raise HTTPException(422, f"Add at most {settings.max_build_documents} extra documents.")
        notes = (notes or "").strip() or None
        if notes and len(notes) > settings.max_notes_chars:
            raise HTTPException(422, f"Keep the notes under {settings.max_notes_chars} characters.")
        if request.app.state.jobs.active_count() >= settings.max_concurrent_screenings * 3:
            raise HTTPException(503, "The server is busy. Try again in a few minutes.")

        try:
            # ---- the job description
            if job_url:
                per_ip.hit(ip)  # fetching costs something even if the build never starts
                fetched = await asyncio.to_thread(fetcher.fetch_job, job_url, settings.fetch_timeout_seconds)
                job_name = fetched["name"]
                text = fetched.get("text") or await asyncio.to_thread(
                    uploads.extract_text, fetched["pdf"], "pdf", job_name)
            elif has_file:
                job_name = uploads.display_name(job_file)
                data = await uploads.read_limited(job_file, max_bytes)
                kind = uploads.detect_kind(data, job_name, allow_text=True)
                text = await asyncio.to_thread(uploads.extract_text, data, kind, job_name)
            else:
                job_name, text = "Pasted job description", job_text
            text, _ = truncate(text, settings.max_job_chars)

            # ---- the candidate's documents
            files = ([resume] if resume else []) + documents
            names = uploads.unique_names([uploads.display_name(f) for f in files])
            sources: list[SourceDoc] = []
            for i, (upload, name) in enumerate(zip(files, names)):
                data = await uploads.read_limited(upload, max_bytes)
                kind = uploads.detect_kind(data, name, allow_text=True)
                doc_text = await asyncio.to_thread(uploads.extract_text, data, kind, name)
                doc_text, _ = truncate(doc_text, settings.max_resume_chars)
                sources.append(SourceDoc(name=name, text=doc_text, is_resume=bool(resume) and i == 0))
        except (uploads.UploadError, fetcher.FetchError) as e:
            raise HTTPException(422, str(e)) from e

        if sum(len(s.text) for s in sources) + len(notes or "") > settings.max_build_chars:
            raise HTTPException(422, "Your documents are too long together. Remove one or trim them.")
        if not daily.take():
            raise HTTPException(429, "Today's budget is used up. Come back tomorrow.")
        if not job_url:
            per_ip.hit(ip)

        def work(emit):
            return run_build(builder_factory(), text, sources, notes, emit)

        job = request.app.state.jobs.start_job(
            "build",
            {"job_source": job_name, "sources": [s.name for s in sources]},
            work,
            start_event={"status": "running"},
            structured_error="Couldn't read the job description or your documents well enough. Try again, "
                             "or paste the job text.",
            provider_error="The build failed because of a model provider error. Try again later.",
        )
        log.info("build %s started: %d documents", job.id, len(sources))
        log_use(request, access, "build")
        return {"id": job.id, "status": job.status}

    def get_build(request: Request, build_id: str):
        job = request.app.state.jobs.get(build_id, "build")
        if not job:
            raise HTTPException(404, "This resume build doesn't exist or has expired.")
        return job

    def finished_build(request: Request, build_id: str) -> dict:
        job = get_build(request, build_id)
        if not job.result:
            raise HTTPException(409, "The resume isn't ready yet.")
        return job.result

    @app.get("/api/builds/{build_id}")
    def build(build_id: str, request: Request):
        return get_build(request, build_id).public()

    @app.get("/api/builds/{build_id}/events")
    async def build_events(build_id: str, request: Request):
        return event_stream(get_build(request, build_id), request)

    @app.get("/api/builds/{build_id}/resume.pdf")
    async def build_pdf(build_id: str, request: Request, style: str = "modern"):
        if style not in STYLES:
            raise HTTPException(422, f"Style must be one of: {', '.join(STYLES)}.")
        r = finished_build(request, build_id)
        data = await asyncio.to_thread(pdf_bytes, r["name"], r["resume"], r["contact"], style)
        return download(data, "application/pdf", resume_filename(r["name"], ".pdf"))

    @app.get("/api/builds/{build_id}/resume.docx")
    async def build_docx(build_id: str, request: Request):
        r = finished_build(request, build_id)
        data = docx_bytes(r["name"], r["resume"], r["contact"])
        return download(data, "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        resume_filename(r["name"], ".docx"))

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


def event_stream(job, request: Request) -> StreamingResponse:
    """Server-Sent Events for a job's progress; resumes from Last-Event-ID."""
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


def download(data: bytes, media_type: str, filename: str) -> Response:
    return Response(data, media_type=media_type,
                    headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"})


def csv_response(text: str, filename: str) -> Response:
    return Response(text, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def app_factory() -> FastAPI:
    """Entry point for uvicorn: `uvicorn talent_match.web.app:app_factory --factory`."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    return create_app()
