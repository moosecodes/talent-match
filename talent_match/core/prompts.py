"""Prompts sent to the model. The wording is unchanged from v0.0.1.

tests/test_v001_compat.py checks every rendered prompt against the text the
original script produced, so edits here will fail the test suite on purpose.
"""

from talent_match.core.schemas import JobRequirements

JOB_SYSTEM_PROMPT = (
    "You extract job requirements from job descriptions. "
    "Be strict and evidence-based. "
    "Prefer fewer, higher-confidence items over speculation. "
    "Do not hallucinate requirements."
)

CANDIDATE_SYSTEM_PROMPT = (
    "You evaluate a candidate against job requirements. "
    "Score consistently. "
    "Only claim matches supported by the resume text. "
    "If uncertain, treat as a gap/unknown."
)

RETRY_SUFFIX = (
    "\n\nIMPORTANT: Your previous output failed schema validation. "
    "Return ONLY valid JSON that matches the schema exactly. "
    "No markdown fences. No extra keys."
)


def job_extraction_prompt(job_text: str) -> str:
    return f"""
Job Description:
{job_text}

Return a JobRequirements object.

Rules:
- Extract only essential, non-optional skills required for the role.
- Normalize skill names (industry-standard wording). Deduplicate aggressively.
- For each core skill, include tightly-related additional skills/tools when relevant.
- If there are hard constraints (e.g., clearance, location, degree, years, work auth),
  include them in must_have_constraints.
- No prose. No markdown fences. Output must validate against the schema.
"""


def candidate_evaluation_prompt(job_requirements: JobRequirements, resume_text: str) -> str:
    return f"""
Job Requirements (JSON):
{job_requirements.model_dump_json(indent=2)}

Candidate Resume:
{resume_text}

Return a CandidateEvaluation object.

Scoring guidance:
- 90-100: meets core requirements strongly with clear evidence
- 70-89: meets most core requirements with minor gaps
- 50-69: partial match with significant gaps
- <50: poor match

Rules:
- Only claim matches supported by the resume text.
- If uncertain, list as a gap or unknown.
- rationale: 2-5 sentences, concise.
"""
