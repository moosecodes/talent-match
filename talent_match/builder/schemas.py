"""Structured outputs for Build Resume."""

from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field


# ------------------------------------------------- facts from the documents
class ContactInfo(BaseModel):
    email: Optional[str] = None
    phone: Optional[str] = None
    location: Optional[str] = None
    links: List[str] = Field(default_factory=list, description="LinkedIn, GitHub, portfolio URLs")


class ProfilePosition(BaseModel):
    title: str
    company: str
    location: Optional[str] = None
    start: Optional[str] = None
    end: Optional[str] = None
    facts: List[str] = Field(
        default_factory=list,
        description="Every responsibility, accomplishment, tool and number stated for this role, close to the source wording",
    )


class ProfileEducation(BaseModel):
    degree: str
    school: str
    year: Optional[str] = None
    details: Optional[str] = None


class ProfileProject(BaseModel):
    name: str
    facts: List[str] = Field(default_factory=list)


class CandidateProfile(BaseModel):
    """Everything the documents say about the candidate, and nothing else."""

    name: Optional[str] = None
    contact: ContactInfo = Field(default_factory=ContactInfo)
    current_title: Optional[str] = None
    positions: List[ProfilePosition] = Field(default_factory=list)
    education: List[ProfileEducation] = Field(default_factory=list)
    projects: List[ProfileProject] = Field(default_factory=list)
    skills: List[str] = Field(default_factory=list)
    certifications: List[str] = Field(default_factory=list)
    other_facts: List[str] = Field(
        default_factory=list,
        description="Awards, publications, languages, volunteering, work authorization, clearances, etc.",
    )


# ------------------------------------------------------- the tailored resume
class Position(BaseModel):
    title: str
    company: str
    location: Optional[str] = None
    start: Optional[str] = None
    end: Optional[str] = None
    bullets: List[str] = Field(..., min_length=1, max_length=6)


class Education(BaseModel):
    degree: str
    school: str
    year: Optional[str] = None
    details: Optional[str] = None


class SkillCategory(BaseModel):
    category: str
    items: List[str]


class Project(BaseModel):
    name: str
    description: str


class ResumeContent(BaseModel):
    """The resume body. Same shape the demo resume generator uses."""

    headline: str = Field(..., description="Short professional title under the name")
    summary: str = Field(..., description="2-3 sentences, no first person")
    experience: List[Position] = Field(default_factory=list)
    projects: List[Project] = Field(default_factory=list)
    education: List[Education] = Field(default_factory=list)
    skills: List[SkillCategory] = Field(default_factory=list)
    certifications: List[str] = Field(default_factory=list)
    work_authorization: Optional[str] = None


class Gap(BaseModel):
    requirement: str = Field(..., description="Something the job asks for that the documents don't show")
    suggestion: str = Field(..., description="What to add, and where, if it's true for the candidate")


class TailoredResume(BaseModel):
    resume: ResumeContent
    changes: List[str] = Field(..., description="3-6 short notes on what was emphasized, reordered or reworded, and why")
    gaps: List[Gap] = Field(default_factory=list)
