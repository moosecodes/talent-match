"""A fake chat model that records prompts and returns canned structured output.

It mimics the small slice of the LangChain interface the screener uses:
``llm.with_structured_output(schema).invoke(messages)``.
"""

from __future__ import annotations

from typing import Any, Callable

CANNED_REQUIREMENTS = {
    "title": "Artificial Intelligence Engineer",
    "seniority": "Senior",
    "core_skills": [
        {"core_skill": "Python", "additional_skills": ["FastAPI", "REST APIs"]},
        {"core_skill": "LLM Application Development", "additional_skills": ["LangChain", "Prompt Engineering"]},
        {"core_skill": "Software Engineering", "additional_skills": []},
    ],
    "nice_to_have": ["Vector Databases", "Docker"],
    "must_have_constraints": ["US Work Authorization"],
}

# Keyed by a marker that appears in the resume text
CANNED_EVALUATIONS = {
    "Alice Smith": {
        "candidate_name": "Alice Smith",
        "overall_fit_score": 91,
        "strong_matches": ["Python", "LangChain", "FastAPI"],
        "gaps": [],
        "red_flags": [],
        "rationale": "Strong evidence across all core skills. Meets the work authorization constraint.",
        "recommendation": "Strong Yes",
    },
    "Bob Jones": {
        "candidate_name": "Bob Jones",
        "overall_fit_score": 68,
        "strong_matches": ["Python", "REST APIs"],
        "gaps": ["LangChain", "Work authorization not stated"],
        "red_flags": [],
        "rationale": "Solid backend skills. Limited LLM experience.",
        "recommendation": "Maybe",
    },
    "Carol Lee": {
        "candidate_name": None,
        "overall_fit_score": 22,
        "strong_matches": [],
        "gaps": ["Python", "LLM Application Development"],
        "red_flags": ["No software engineering experience"],
        "rationale": "Analytics background without the required engineering skills.",
        "recommendation": "No",
    },
}


def default_responder(schema: type, messages: list) -> Any:
    name = schema.__name__
    user = messages[-1].content
    if name == "JobRequirements":
        return schema.model_validate(CANNED_REQUIREMENTS)
    if name == "CandidateEvaluation":
        for marker, payload in CANNED_EVALUATIONS.items():
            if marker in user:
                return schema.model_validate(payload)
        raise AssertionError("No canned evaluation for this resume")
    raise AssertionError(f"Unexpected schema {name}")


class FakeLLM:
    """Records every call as (schema_name, system_text, user_text)."""

    def __init__(self, responder: Callable[[type, list], Any] = default_responder):
        self.responder = responder
        self.calls: list[tuple[str, str, str]] = []

    def with_structured_output(self, schema: type, **_: Any) -> "_Bound":
        return _Bound(self, schema)


class _Bound:
    def __init__(self, parent: FakeLLM, schema: type):
        self.parent = parent
        self.schema = schema

    def invoke(self, messages: list) -> Any:
        self.parent.calls.append((self.schema.__name__, messages[0].content, messages[-1].content))
        return self.parent.responder(self.schema, messages)
