"""Background screening jobs, kept in memory and deleted after a TTL."""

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


@dataclass
class Job:
    id: str
    job_file: str
    resume_files: list[str]
    status: str = "queued"  # queued | running | done | failed
    events: list[dict] = field(default_factory=list)
    result: dict | None = None
    error: str | None = None
    created: float = field(default_factory=time.time)
    finished: float | None = None
    changed: asyncio.Event = field(default_factory=asyncio.Event)

    def add_event(self, kind: str, data: dict) -> None:
        self.events.append({"id": len(self.events), "type": kind, "data": data})
        self.changed.set()

    def public(self) -> dict:
        out = {
            "id": self.id,
            "status": self.status,
            "job_file": self.job_file,
            "resume_files": self.resume_files,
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

    def get(self, job_id: str) -> Job | None:
        self.expire()
        return self.jobs.get(job_id)

    def expire(self) -> None:
        cutoff = time.time() - self.ttl
        for job_id in [j.id for j in self.jobs.values() if j.finished and j.finished < cutoff]:
            del self.jobs[job_id]

    def active_count(self) -> int:
        return sum(1 for j in self.jobs.values() if j.status in ("queued", "running"))

    def start(self, job_file: str, job_text: str, resumes: list[ResumeInput]) -> Job:
        self.expire()
        job = Job(id=secrets.token_urlsafe(16), job_file=job_file, resume_files=[r.name for r in resumes])
        self.jobs[job.id] = job
        task = asyncio.create_task(self._run(job, job_text, resumes))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return job

    async def _run(self, job: Job, job_text: str, resumes: list[ResumeInput]) -> None:
        loop = asyncio.get_running_loop()

        def on_event(kind: str, data: dict) -> None:
            loop.call_soon_threadsafe(job.add_event, kind, data)

        async with self._slots:
            job.status = "running"
            job.add_event("status", {"status": "running", "total": len(resumes)})
            try:
                screener = self.screener_factory()
                job.result = await asyncio.to_thread(
                    run_screening, screener, job_text, resumes, self.workers, on_event
                )
                await asyncio.sleep(0)  # let queued events land before "done" status
                job.status = "done"
            except StructuredOutputError:
                job.status, job.error = "failed", "Couldn't extract requirements from the job description."
            except Exception:
                log.exception("screening %s failed", job.id)
                job.status, job.error = "failed", "The screening failed because of a model provider error. Try again later."
            finally:
                job.finished = time.time()
                if job.error:
                    job.add_event("failed", {"error": job.error})
                job.changed.set()
