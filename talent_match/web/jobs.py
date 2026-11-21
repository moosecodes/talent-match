"""Background jobs (screenings and resume builds), kept in memory and deleted after a TTL."""

from __future__ import annotations

import asyncio
import logging
import secrets
import time
from dataclasses import dataclass, field
from typing import Callable

from talent_match.core.screener import CandidateScreener, StructuredOutputError
from talent_match.web.pipeline import ResumeInput, run_screening

log = logging.getLogger("talent_match.jobs")

Emit = Callable[[str, dict], None]
Work = Callable[[Emit], dict]



@dataclass
class Job:
    id: str
    kind: str  # "screening" | "build"
    meta: dict
    status: str = "queued"  # queued | running | done | failed
    events: list[dict] = field(default_factory=list)
    result: dict | None = None
    error: str | None = None
    created: float = field(default_factory=time.time)
    finished: float | None = None
    changed: asyncio.Event = field(default_factory=asyncio.Event)

    # Kept for screenings' existing API shape
    @property
    def job_file(self) -> str:
        return self.meta.get("job_file", "")

    @property
    def resume_files(self) -> list[str]:
        return self.meta.get("resume_files", [])

    def add_event(self, kind: str, data: dict) -> None:
        self.events.append({"id": len(self.events), "type": kind, "data": data})
        self.changed.set()

    def public(self) -> dict:
        out = {
            "id": self.id,
            "kind": self.kind,
            "status": self.status,
            **self.meta,
            "error": self.error,
            "created": self.created,
            "finished": self.finished,
        }
        if self.result:
            out.update({k: v for k, v in self.result.items() if k != "csv"})
        return out


class JobStore:
    def __init__(self, ttl_seconds: int, max_concurrent: int, workers: int,
                 screener_factory: Callable[[], CandidateScreener]):
        self.ttl = ttl_seconds
        self.workers = workers
        self.screener_factory = screener_factory
        self.jobs: dict[str, Job] = {}
        self._slots = asyncio.Semaphore(max_concurrent)
        self._tasks: set[asyncio.Task] = set()

    def get(self, job_id: str, kind: str | None = None) -> Job | None:
        self.expire()
        job = self.jobs.get(job_id)
        return job if job and (kind is None or job.kind == kind) else None

    def expire(self) -> None:
        cutoff = time.time() - self.ttl
        for job_id in [j.id for j in self.jobs.values() if j.finished and j.finished < cutoff]:
            del self.jobs[job_id]

    def active_count(self) -> int:
        return sum(1 for j in self.jobs.values() if j.status in ("queued", "running"))

    # ------------------------------------------------------------ starting
    def start(self, job_file: str, job_text: str, resumes: list[ResumeInput]) -> Job:
        """Start a screening."""
        def work(emit: Emit) -> dict:
            return run_screening(self.screener_factory(), job_text, resumes, self.workers, emit)

        return self.start_job(
            "screening",
            {"job_file": job_file, "resume_files": [r.name for r in resumes]},
            work,
            start_event={"status": "running", "total": len(resumes)},
            structured_error="Couldn't extract requirements from the job description.",
            provider_error="The screening failed because of a model provider error. Try again later.",
        )

    def start_job(self, kind: str, meta: dict, work: Work, start_event: dict,
                  structured_error: str, provider_error: str) -> Job:
        self.expire()
        job = Job(id=secrets.token_urlsafe(16), kind=kind, meta=meta)
        self.jobs[job.id] = job
        task = asyncio.create_task(self._run(job, work, start_event, structured_error, provider_error))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return job

    async def _run(self, job: Job, work: Work, start_event: dict, structured_error: str,
                   provider_error: str) -> None:
        loop = asyncio.get_running_loop()

        def on_event(kind: str, data: dict) -> None:
            loop.call_soon_threadsafe(job.add_event, kind, data)

        async with self._slots:
            job.status = "running"
            job.add_event("status", start_event)
            try:
                job.result = await asyncio.to_thread(work, on_event)
                await asyncio.sleep(0)  # let queued events land before "done" status
                job.status = "done"
            except StructuredOutputError:
                job.status, job.error = "failed", structured_error
            except Exception:
                log.exception("%s %s failed", job.kind, job.id)
                job.status, job.error = "failed", provider_error
            finally:
                job.finished = time.time()
                if job.error:
                    job.add_event("failed", {"error": job.error})
                job.changed.set()
