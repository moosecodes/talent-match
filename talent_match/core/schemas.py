"""Pydantic schemas for structured LLM output (unchanged from v0.0.1)."""

from typing import List, Literal, Optional

from pydantic import BaseModel, Field, conint, constr


class SkillGroup(BaseModel):
    """Represents a core skill with associated supplementary skills."""
    core_skill: constr(strip_whitespace=True, min_length=1) = Field(
        ...,
        description="Primary required skill"
    )
    additional_skills: List[constr(strip_whitespace=True, min_length=1)] = Field(
        default_factory=list,
        description="Supplementary skills/tools strongly associated with the core skill",
    )


class JobRequirements(BaseModel):
    """Structured representation of job requirements extracted from job description."""
    title: Optional[str] = Field(None, description="Role title if inferable")
    seniority: Optional[Literal["Intern", "Junior", "Mid", "Senior", "Staff", "Principal", "Unknown"]] = "Unknown"
    core_skills: List[SkillGroup] = Field(..., min_length=1)
    nice_to_have: List[str] = Field(default_factory=list)
    must_have_constraints: List[str] = Field(default_factory=list)


class CandidateEvaluation(BaseModel):
    """Structured evaluation of a candidate against job requirements."""
    candidate_name: Optional[str] = None
    overall_fit_score: conint(ge=0, le=100) = Field(
        ...,
        description="Overall fit score 0-100"
    )
    strong_matches: List[str] = Field(default_factory=list)
    gaps: List[str] = Field(default_factory=list)
    red_flags: List[str] = Field(default_factory=list)
    rationale: str = Field(..., description="Concise justification")
    recommendation: Literal["Strong Yes", "Yes", "Maybe", "No"] = Field(...)
