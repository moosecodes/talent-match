"""Build Resume: tailor a candidate's resume to a job, using only their own facts.

1. Extract the job's requirements (the graded screener's Stage 1)
2. Extract the candidate's facts from all their documents
3. Write the tailored resume from those facts
4. Check the result against the sources in code (employers, schools,
   certifications, numbers), dropping or flagging anything unsupported
5. Score the original and tailored resumes with the graded evaluator
"""

from __future__ import annotations

import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Callable, Optional

from talent_match.builder import prompts
from talent_match.builder.render import plain_text
from talent_match.builder.schemas import CandidateProfile, ResumeContent, TailoredResume
from talent_match.core.schemas import CandidateEvaluation, JobRequirements
from talent_match.core.screener import CandidateScreener, StructuredOutputError

Event = Callable[[str, dict], None]


@dataclass
class SourceDoc:
    name: str
    text: str
    is_resume: bool = False  # the candidate's current resume, scored for "before"

    def __post_init__(self) -> None:
        # PDFs often store "fi"/"fl" as ligature characters; use plain letters
        self.text = unicodedata.normalize("NFKC", self.text)


class ResumeBuilder:
    def __init__(self, screener: CandidateScreener, writer: CandidateScreener, writer_model: str = ""):
        self.screener = screener  # graded model + prompts: requirements and scoring
        self.writer = writer  # writes the profile and the tailored resume
        self.writer_model = writer_model

    def extract_profile(self, sources: list[SourceDoc], notes: str | None) -> CandidateProfile:
        return self.writer.call_structured(
            schema=CandidateProfile,
            system_prompt=prompts.PROFILE_SYSTEM_PROMPT,
            user_prompt=prompts.profile_prompt([(s.name, s.text) for s in sources], notes),
        )

    def tailor(self, requirements: JobRequirements, job_text: str, profile: CandidateProfile) -> TailoredResume:
        return self.writer.call_structured(
            schema=TailoredResume,
            system_prompt=prompts.TAILOR_SYSTEM_PROMPT,
            user_prompt=prompts.tailor_prompt(requirements, job_text, profile),
        )

    def score(self, resume_text: str, requirements: JobRequirements) -> Optional[CandidateEvaluation]:
        try:
            return self.screener.evaluate_resume_text(resume_text, requirements)
        except StructuredOutputError:
            return None


# ------------------------------------------------------------- fact checks
def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _supported(value: str, known: list[str]) -> bool:
    v = _norm(value)
    return bool(v) and any(k and (v in k or k in v) for k in map(_norm, known))


# Numbers worth checking: anything with 2+ digits, or with %, $, x, k, M, B or +
_NUMBER = re.compile(r"\$?\d[\d,]*(?:\.\d+)?\s?(?:%|x|k|m|b|\+)?", re.IGNORECASE)


def _numbers(text: str) -> set[str]:
    found = set()
    for match in _NUMBER.finditer(text):
        token = match.group().strip()
        digits = re.sub(r"[^\d.]", "", token).strip(".")
        if len(re.sub(r"\D", "", digits)) >= 2 or token != digits:
            found.add(digits)
    return found


def check_against_sources(
    resume: ResumeContent, profile: CandidateProfile, source_text: str
) -> tuple[ResumeContent, list[str]]:
    """Drop entries the documents don't support; flag numbers they don't contain."""
    warnings: list[str] = []
    data = resume.model_dump()

    companies = [p.company for p in profile.positions]
    kept = [job for job in data["experience"] if _supported(job["company"], companies)]
    for job in data["experience"]:
        if job not in kept:
            warnings.append(f"Removed a role at “{job['company']}”: it isn't in your documents.")
    data["experience"] = kept

    schools = [e.school for e in profile.education]
    kept = [ed for ed in data["education"] if _supported(ed["school"], schools)]
    for ed in data["education"]:
        if ed not in kept:
            warnings.append(f"Removed “{ed['degree']}, {ed['school']}”: it isn't in your documents.")
    data["education"] = kept

    normalized_source = _norm(source_text)
    kept = [
        c for c in data["certifications"]
        if _supported(c, profile.certifications) or _norm(c) in normalized_source
    ]
    for cert in data["certifications"]:
        if cert not in kept:
            warnings.append(f"Removed the certification “{cert}”: it isn't in your documents.")
    data["certifications"] = kept

    written = " ".join(
        [data["summary"]]
        + [b for job in data["experience"] for b in job["bullets"]]
        + [p["description"] for p in data["projects"]]
    )
    source_numbers = {n.replace(",", "") for n in _numbers(source_text)}
    unsupported = sorted(n for n in _numbers(written) if n.replace(",", "") not in source_numbers)
    if unsupported:
        warnings.append(
            "Check these numbers; they don't appear in your documents: " + ", ".join(unsupported) + "."
        )
    return ResumeContent.model_validate(data), warnings


# --------------------------------------------------------------- pipeline
def run_build(
    builder: ResumeBuilder,
    job_text: str,
    sources: list[SourceDoc],
    notes: str | None = None,
    on_event: Event | None = None,
) -> dict:
    emit = on_event or (lambda kind, data: None)

    emit("stage", {"stage": "requirements"})
    requirements = builder.screener.extract_requirements_from_text(job_text)
    emit("requirements", requirements.model_dump())

    emit("stage", {"stage": "profile"})
    profile = builder.extract_profile(sources, notes)

    emit("stage", {"stage": "writing"})
    tailored = builder.tailor(requirements, job_text, profile)
    source_text = "\n".join([s.text for s in sources] + [notes or ""])
    resume, warnings = check_against_sources(tailored.resume, profile, source_text)

    name = profile.name or "Your Name"
    contact = profile.contact.model_dump()
    resume_text = plain_text(name, resume.model_dump(), contact)

    emit("stage", {"stage": "scoring"})
    original = next((s for s in sources if s.is_resume), None)
    with ThreadPoolExecutor(max_workers=2) as pool:
        before = pool.submit(builder.score, original.text, requirements) if original else None
        after = pool.submit(builder.score, resume_text, requirements)
        before_eval = before.result() if before else None
        after_eval = after.result()

    result = {
        "requirements": requirements.model_dump(),
        "name": name,
        "contact": contact,
        "resume": resume.model_dump(),
        "resume_text": resume_text,
        "changes": tailored.changes,
        "gaps": [g.model_dump() for g in tailored.gaps],
        "warnings": warnings,
        "before": before_eval.model_dump() if before_eval else None,
        "after": after_eval.model_dump() if after_eval else None,
        "original_resume": original.name if original else None,
        "sources": [s.name for s in sources],
        "writer_model": builder.writer_model,
    }
    emit("done", result)
    return result
