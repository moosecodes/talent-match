"""Prompts for Build Resume.

The rule throughout: the resume may only contain facts from the candidate's
own documents. The model chooses, orders and words those facts for the job;
it never adds new ones. Missing requirements go in `gaps`, not the resume.
"""

from __future__ import annotations

from talent_match.builder.schemas import CandidateProfile
from talent_match.core.schemas import JobRequirements

PROFILE_SYSTEM_PROMPT = (
    "You extract a job candidate's career facts from their documents. "
    "Record only what the documents state. Do not infer, generalize or embellish. "
    "Keep numbers, dates, employers, titles and tool names exactly as written. "
    "If documents disagree, prefer the most recent or most detailed one."
)

TAILOR_SYSTEM_PROMPT = (
    "You are an expert resume writer. You tailor a candidate's resume to one job, "
    "using only facts from the candidate profile you are given. You never invent or "
    "upgrade employers, job titles, dates, degrees, schools, certifications, skills, "
    "tools, responsibilities or numbers. A truthful resume that shows a gap is better "
    "than a strong one that misleads an employer."
)


def profile_prompt(documents: list[tuple[str, str]], notes: str | None) -> str:
    parts = [f"Document: {name}\n---\n{text}\n---" for name, text in documents]
    if notes:
        parts.append(f"Notes from the candidate\n---\n{notes}\n---")
    joined = "\n\n".join(parts)
    return f"""
{joined}

Return a CandidateProfile object with everything these documents say about the candidate.

Rules:
- One entry per position, project and degree. Merge duplicates that appear in more than one document.
- For each position, list every fact stated about it: responsibilities, accomplishments,
  tools, team sizes and numbers. Keep the source's numbers exactly.
- skills: every skill, language, framework and tool mentioned anywhere.
- Leave fields empty when the documents don't say. Never guess.
"""


def tailor_prompt(requirements: JobRequirements, job_text: str, profile: CandidateProfile) -> str:
    return f"""
Job requirements (JSON):
{requirements.model_dump_json(indent=2)}

Job description:
{job_text}

Candidate profile (JSON, the ONLY source of facts):
{profile.model_dump_json(indent=2, exclude={"name", "contact"})}

Return a TailoredResume object: the strongest honest resume for this job.

How to tailor:
- Lead with what the job values most. Order skills, bullets and projects by relevance to the
  core skills, and give the most relevant roles the most bullets.
- Use the job's terminology where the candidate's facts genuinely support it (for example,
  "RAG pipelines" if the profile describes building retrieval-augmented generation).
- Write bullets as action + what + result. Keep every number exactly as in the profile;
  don't add numbers that aren't there.
- headline: the candidate's real professional identity, phrased for this job's field.
  Don't give them a title they haven't held.
- summary: 2-3 sentences, no first person, only claims the profile supports.
- Keep every position's company, title and dates unchanged. Shorten less relevant roles to
  1-2 bullets; leave out only roles that are both old and irrelevant.
- skills: only skills in the profile, grouped into 2-5 categories, most relevant first.
- Keep education and certifications exactly as in the profile.
- Aim for one page for under about 8 years of experience, at most two pages otherwise.

changes: 3-6 short notes for the candidate on what you emphasized, reordered or reworded.
gaps: core skills, constraints or important nice-to-haves the profile doesn't show. For each,
say what to add and where IF it is true for them. Never put gap items into the resume.
"""
