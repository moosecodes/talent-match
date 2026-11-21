"""Build Resume: fact checks, safe URL fetching, rendering and the API (fake model, no network)."""

from __future__ import annotations

import io
import socket
import time
import zipfile

import httpx
import pytest
from fastapi.testclient import TestClient

from talent_match.builder import fetch as fetcher
from talent_match.builder.builder import ResumeBuilder, check_against_sources
from talent_match.builder.render import docx_bytes, pdf_bytes, plain_text, resume_filename
from talent_match.builder.schemas import CandidateProfile, ResumeContent
from talent_match.core import CandidateScreener
from talent_match.web.app import create_app
from tests.docgen import make_docx
from tests.fakes import CANNED_REQUIREMENTS, FakeLLM
from tests.test_web import CODE, settings

PROFILE = {
    "name": "Dana Reyes",
    "contact": {"email": "dana@example.com", "phone": "(555) 555-0100", "location": "Austin, TX", "links": []},
    "current_title": "Backend Engineer",
    "positions": [{
        "title": "Backend Engineer", "company": "Acme Freight", "location": "Austin, TX",
        "start": "2021", "end": "Present",
        "facts": ["Built Python FastAPI services", "Cut API latency by 40%", "Prototyped a LangChain support bot"],
    }],
    "education": [{"degree": "BS Computer Science", "school": "University of Texas at Austin", "year": "2020"}],
    "projects": [],
    "skills": ["Python", "FastAPI", "LangChain", "PostgreSQL"],
    "certifications": ["AWS Certified Developer"],
    "other_facts": [],
}

TAILORED = {
    "resume": {
        "headline": "Backend Engineer, LLM applications",
        "summary": "Backend engineer building Python services and LLM features.",
        "experience": [
            {"title": "Backend Engineer", "company": "Acme Freight", "location": "Austin, TX", "start": "2021",
             "end": "Present", "bullets": ["Cut API latency by 40% across FastAPI services",
                                           "Grew revenue by 75% with a LangChain bot"]},
            {"title": "AI Lead", "company": "Invented Labs", "start": "2019", "end": "2020",
             "bullets": ["Led AI strategy"]},
        ],
        "projects": [],
        "education": [{"degree": "BS Computer Science", "school": "University of Texas at Austin", "year": "2020"},
                      {"degree": "PhD Machine Learning", "school": "Stanford University", "year": "2023"}],
        "skills": [{"category": "Languages", "items": ["Python"]}],
        "certifications": ["AWS Certified Developer", "Google Cloud Professional ML Engineer"],
        "work_authorization": None,
    },
    "changes": ["Moved LLM work to the top"],
    "gaps": [{"requirement": "Vector databases", "suggestion": "Add a bullet if you've used one."}],
}


def responder(schema, messages):
    name = schema.__name__
    user = messages[-1].content
    if name == "JobRequirements":
        return schema.model_validate(CANNED_REQUIREMENTS)
    if name == "CandidateProfile":
        return schema.model_validate(PROFILE)
    if name == "TailoredResume":
        return schema.model_validate(TAILORED)
    if name == "CandidateEvaluation":
        tailored = "SUMMARY" in user  # plain_text() layout of the tailored resume
        return schema.model_validate({
            "candidate_name": "Dana Reyes", "overall_fit_score": 82 if tailored else 61,
            "strong_matches": ["Python"], "gaps": [], "red_flags": [], "rationale": "ok",
            "recommendation": "Yes" if tailored else "Maybe",
        })
    raise AssertionError(name)


def make_client(tmp_path, fake=None, **overrides):
    static = tmp_path / "static"
    static.mkdir(exist_ok=True)
    (static / "index.html").write_text("<!doctype html>")
    fake = fake or FakeLLM(responder)
    screener = lambda: CandidateScreener(llm=fake, retry_delay=0)  # noqa: E731
    app = create_app(
        settings(**overrides), screener_factory=screener, static_dir=static,
        builder_factory=lambda: ResumeBuilder(screener=screener(), writer=screener(), writer_model="fake-writer"),
    )
    return TestClient(app), fake


def wait(client, build_id, timeout=10):
    deadline = time.time() + timeout
    while time.time() < deadline:
        body = client.get(f"/api/builds/{build_id}").json()
        if body["status"] in ("done", "failed"):
            return body
        time.sleep(0.05)
    raise AssertionError("build did not finish")


def resume_docx(tmp_path):
    return make_docx(tmp_path / "dana.docx", ["Dana Reyes", "Backend Engineer at Acme Freight",
                                              "Built Python FastAPI services. Cut API latency by 40%."]).read_bytes()


# ----------------------------------------------------------- fact checks
def test_fact_check_drops_unsupported_entries_and_flags_numbers():
    profile = CandidateProfile.model_validate(PROFILE)
    resume = ResumeContent.model_validate(TAILORED["resume"])
    source = "Dana Reyes. Cut API latency by 40%. AWS Certified Developer."
    checked, warnings = check_against_sources(resume, profile, source)

    assert [j.company for j in checked.experience] == ["Acme Freight"]
    assert [e.school for e in checked.education] == ["University of Texas at Austin"]
    assert checked.certifications == ["AWS Certified Developer"]
    text = " ".join(warnings)
    assert "Invented Labs" in text and "Stanford" in text and "Google Cloud" in text
    assert "75%" not in text  # the bullet's role was kept, so its number is checked...
    assert "75" in text  # ...and flagged
    assert "40" not in text.split("documents:")[-1]


# ------------------------------------------------------------- fetching
@pytest.mark.parametrize("url, message", [
    ("ftp://example.com/job", "https://"),
    ("example.com/job", "https://"),
    ("http://user:pw@example.com/", "username"),
    ("http://example.com:8080/", "standard web ports"),
    ("http://127.0.0.1/", "public"),
    ("http://localhost/", "public"),
    ("http://169.254.169.254/latest/meta-data", "public"),
    ("http://10.0.0.5/", "public"),
    ("http://[::1]/", "public"),
])
def test_check_url_rejects_unsafe_urls(url, message):
    with pytest.raises(fetcher.FetchError, match=message):
        fetcher.check_url(url)


def fake_dns(monkeypatch, table):
    def getaddrinfo(host, port, *a, **k):
        if host not in table:
            raise socket.gaierror("unknown")
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (table[host], port))]
    monkeypatch.setattr(fetcher.socket, "getaddrinfo", getaddrinfo)


def fake_http(monkeypatch, handler):
    real = httpx.Client
    monkeypatch.setattr(fetcher.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))


JOB_PAGE = """<!doctype html><html><head><title>Careers</title>
<script type="application/ld+json">{"@context": "https://schema.org", "@type": "JobPosting",
 "title": "ML Engineer", "hiringOrganization": {"@type": "Organization", "name": "Example Co"},
 "description": "<p>We build models.</p><ul><li>Python and PyTorch</li><li>3+ years of ML</li></ul>%s"}</script>
</head><body><nav>Home Jobs</nav><main><h1>ML Engineer</h1><p>Apply now</p></main>
<script>var tracking = 1;</script></body></html>""" % ("<p>More detail.</p>" * 30)


def test_fetch_job_prefers_structured_job_posting(monkeypatch):
    fake_dns(monkeypatch, {"jobs.example.com": "93.184.216.34"})
    fake_http(monkeypatch, lambda req: httpx.Response(200, html=JOB_PAGE))
    job = fetcher.fetch_job("https://jobs.example.com/ml")
    assert job["name"] == "ML Engineer"
    assert job["text"].startswith("Job Title: ML Engineer\nCompany: Example Co")
    assert "• Python and PyTorch" in job["text"]
    assert "tracking" not in job["text"] and "Home Jobs" not in job["text"]


def test_fetch_job_blocks_redirect_to_private_address(monkeypatch):
    fake_dns(monkeypatch, {"jobs.example.com": "93.184.216.34", "internal.example.com": "10.1.2.3"})

    def handler(req):
        if req.url.host == "jobs.example.com":
            return httpx.Response(302, headers={"location": "http://internal.example.com/admin"})
        raise AssertionError("must not connect to the private address")

    fake_http(monkeypatch, handler)
    with pytest.raises(fetcher.FetchError, match="public"):
        fetcher.fetch_job("https://jobs.example.com/ml")


def test_fetch_job_rejects_pages_without_a_job_description(monkeypatch):
    fake_dns(monkeypatch, {"spa.example.com": "93.184.216.34"})
    fake_http(monkeypatch, lambda req: httpx.Response(200, html="<html><body><div id=root></div></body></html>"))
    with pytest.raises(fetcher.FetchError, match="Paste the text"):
        fetcher.fetch_job("https://spa.example.com/job/1")


def test_fetch_job_reports_logins(monkeypatch):
    fake_dns(monkeypatch, {"www.linkedin.com": "93.184.216.34"})
    fake_http(monkeypatch, lambda req: httpx.Response(403))
    with pytest.raises(fetcher.FetchError, match="login"):
        fetcher.fetch_job("https://www.linkedin.com/jobs/view/1")


# ------------------------------------------------------------ rendering
def test_render_formats():
    resume = TAILORED["resume"] | {"experience": TAILORED["resume"]["experience"][:1]}
    info = PROFILE["contact"]
    pdf = pdf_bytes("Dana Reyes", resume, info, "classic")
    assert pdf.startswith(b"%PDF-")
    with zipfile.ZipFile(io.BytesIO(docx_bytes("Dana Reyes", resume, info))) as zf:
        assert "Acme Freight" in zf.read("word/document.xml").decode()
    text = plain_text("Dana Reyes", resume, info)
    assert text.startswith("Dana Reyes\nBackend Engineer, LLM applications\nAustin, TX | (555) 555-0100")
    assert resume_filename("Tomás O'Brien", ".pdf") == "Tomas_OBrien_Resume.pdf"
    assert resume_filename(None, ".docx") == "Tailored_Resume.docx"


# ------------------------------------------------------------------- API
def test_build_end_to_end(tmp_path):
    client, fake = make_client(tmp_path)
    with client as c:
        files = [
            ("resume", ("dana.docx", resume_docx(tmp_path), "application/octet-stream")),
            ("documents", ("notes.txt", b"Also prototyped a LangChain support bot.", "text/plain")),
        ]
        r = c.post("/api/builds", data={"job_text": "We need a Python LLM engineer. " * 10, "notes": "Open to Austin"},
                   files=files, headers={"X-Access-Code": CODE})
        assert r.status_code == 202, r.text
        body = wait(c, r.json()["id"])

        assert body["status"] == "done", body
        assert body["kind"] == "build" and body["sources"] == ["dana.docx", "notes.txt"]
        assert body["before"]["overall_fit_score"] == 61 and body["after"]["overall_fit_score"] == 82
        assert [j["company"] for j in body["resume"]["experience"]] == ["Acme Freight"]
        assert any("Invented Labs" in w for w in body["warnings"])
        assert body["gaps"][0]["requirement"] == "Vector databases"
        assert body["resume_text"].startswith("Dana Reyes")

        # The writer saw the notes and every document; contact details stay out of the tailoring prompt
        prompts = {schema: user for schema, _, user in fake.calls}
        assert "Open to Austin" in prompts["CandidateProfile"] and "LangChain support bot" in prompts["CandidateProfile"]
        assert "dana@example.com" not in prompts["TailoredResume"]

        build_id = r.json()["id"]
        pdf = c.get(f"/api/builds/{build_id}/resume.pdf?style=compact")
        assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-")
        assert 'filename="Dana_Reyes_Resume.pdf"' in pdf.headers["content-disposition"]
        docx = c.get(f"/api/builds/{build_id}/resume.docx")
        assert docx.status_code == 200 and docx.content.startswith(b"PK")
        assert c.get(f"/api/builds/{build_id}/resume.pdf?style=fancy").status_code == 422

        events = c.get(f"/api/builds/{build_id}/events").text
        for stage in ("requirements", "profile", "writing", "scoring"):
            assert f'"stage": "{stage}"' in events
        assert "event: done" in events


@pytest.mark.parametrize("data, files, message", [
    ({}, [("resume", ("r.txt", b"Dana", "text/plain"))], "one way"),
    ({"job_text": "x" * 300, "job_url": "https://example.com"}, [("resume", ("r.txt", b"Dana", "text/plain"))], "one way"),
    ({"job_text": "x" * 300}, [], "Add your resume"),
    ({"job_text": "x" * 300}, [("resume", ("r.exe", b"MZ", "application/octet-stream"))], "PDF, DOCX or TXT"),
    ({"job_text": "x" * 300, "job_url": ""}, [("documents", ("a.txt", b"a", "text/plain"))] * 3, "at most 2"),
    ({"job_text": "x" * 300, "notes": "n" * 101}, [("resume", ("r.txt", b"Dana", "text/plain"))], "notes"),
])
def test_build_validation(tmp_path, data, files, message):
    client, _ = make_client(tmp_path, max_build_documents=2, max_notes_chars=100)
    with client as c:
        r = c.post("/api/builds", data=data, files=files or None, headers={"X-Access-Code": CODE})
        assert r.status_code == 422 and message in r.json()["detail"], r.text


def test_build_requires_code_and_url_must_be_public(tmp_path):
    client, _ = make_client(tmp_path)
    with client as c:
        files = [("resume", ("r.txt", b"Dana Reyes, engineer", "text/plain"))]
        assert c.post("/api/builds", data={"job_text": "x" * 300}, files=files).status_code == 401
        r = c.post("/api/builds", data={"job_url": "http://127.0.0.1/admin"}, files=files,
                   headers={"X-Access-Code": CODE})
        assert r.status_code == 422 and "public" in r.json()["detail"]


def test_builds_and_screenings_are_separate(tmp_path):
    client, _ = make_client(tmp_path)
    with client as c:
        files = [("resume", ("r.txt", b"Dana Reyes, engineer", "text/plain"))]
        build_id = c.post("/api/builds", data={"job_text": "x" * 300}, files=files,
                          headers={"X-Access-Code": CODE}).json()["id"]
        wait(c, build_id)
        assert c.get(f"/api/screenings/{build_id}").status_code == 404
        assert c.get("/api/builds/nope").status_code == 404
        assert c.get("/api/builds/nope/resume.pdf").status_code == 404


def test_example_endpoints(tmp_path, monkeypatch):
    import json as _json

    import talent_match.web.demo as demo

    examples = tmp_path / "builds"
    examples.mkdir()
    (examples / "x.json").write_text(_json.dumps({
        "id": "x", "name": "Dana Reyes", "job_title": "AI Engineer", "blurb": "b", "contact": PROFILE["contact"],
        "resume": TAILORED["resume"], "before": None, "after": {"overall_fit_score": 80},
    }))
    monkeypatch.setattr(demo, "EXAMPLES_DIR", examples)
    demo.load_examples.cache_clear()
    try:
        client, _ = make_client(tmp_path)
        with client as c:
            assert c.get("/api/examples").json() == [
                {"id": "x", "name": "Dana Reyes", "job_title": "AI Engineer", "blurb": "b", "before": None, "after": 80}]
            assert c.get("/api/examples/x").json()["name"] == "Dana Reyes"
            assert c.get("/api/examples/x/resume.pdf?style=classic").content.startswith(b"%PDF-")
            assert c.get("/api/examples/x/resume.docx").content.startswith(b"PK")
            assert c.get("/api/examples/nope").status_code == 404
    finally:
        demo.load_examples.cache_clear()
