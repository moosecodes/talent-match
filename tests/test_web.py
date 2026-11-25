"""Web API tests (fake model, no network)."""

from __future__ import annotations

import io
import json
import time
from urllib.parse import unquote
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from langchain_core.exceptions import OutputParserException

from talent_match.config import Settings
from talent_match.core import CandidateEvaluation, CandidateScreener
from talent_match.web.app import create_app
from talent_match.web.limits import DailyCounter, SlidingWindow, code_is_valid
from talent_match.web.uploads import unique_names
from tests.docgen import RESUMES, build_dataset
from tests.fakes import FakeLLM

CODE = "let-me-in"


def settings(**overrides) -> Settings:
    base = dict(_env_file=None, openai_api_key="sk-test", access_codes=CODE, workers_per_screening=2)
    base.update(overrides)
    return Settings(**base)


@pytest.fixture
def data(tmp_path):
    job, resumes = build_dataset(tmp_path)
    return job, resumes


def make_client(tmp_path, fake=None, **overrides):
    static = tmp_path / "static"
    (static / "assets").mkdir(parents=True)
    (static / "index.html").write_text("<!doctype html><title>Talent Match</title>")
    (static / "assets" / "app.js").write_text("console.log(1)")
    fake = fake or FakeLLM()
    app = create_app(settings(**overrides), screener_factory=lambda: CandidateScreener(llm=fake, retry_delay=0),
                     static_dir=static)
    return TestClient(app)


def upload_files(job: Path, resumes: Path, names=None):
    files = [("job_description", (job.name, job.read_bytes(), "application/pdf"))]
    for name in names or sorted(RESUMES):
        files.append(("resumes", (name, (resumes / name).read_bytes(), "application/octet-stream")))
    return files


def wait_done(client, job_id, timeout=10):
    deadline = time.time() + timeout
    while time.time() < deadline:
        body = client.get(f"/api/screenings/{job_id}").json()
        if body["status"] in ("done", "failed"):
            return body
        time.sleep(0.05)
    raise AssertionError("screening did not finish")


def read_events(client, job_id) -> list[tuple[str, dict]]:
    events = []
    with client.stream("GET", f"/api/screenings/{job_id}/events") as r:
        kind = None
        for line in r.iter_lines():
            if line.startswith("event: "):
                kind = line[7:]
            elif line.startswith("data: "):
                events.append((kind, json.loads(line[6:])))
    return events


# ---------------------------------------------------------------- meta / static
def test_health_and_config(tmp_path):
    with make_client(tmp_path) as c:
        assert c.get("/api/health").json()["status"] == "ok"
        cfg = c.get("/api/config").json()
        assert cfg["live_enabled"] is True and cfg["model"] == "gpt-5.4-mini"
        assert "sk-test" not in json.dumps(cfg)


def test_security_headers_and_spa_fallback(tmp_path):
    with make_client(tmp_path) as c:
        r = c.get("/results/abc")
        assert r.status_code == 200 and "Talent Match" in r.text
        assert r.headers["x-frame-options"] == "DENY"
        assert "default-src 'self'" in r.headers["content-security-policy"]
        assert "immutable" in c.get("/assets/app.js").headers["cache-control"]
        assert c.get("/api/nope").status_code == 404
        assert c.get("/../../etc/passwd").text.startswith("<!doctype html>")


# ------------------------------------------------------------------ access codes
def test_access_code_check(tmp_path):
    with make_client(tmp_path) as c:
        assert c.post("/api/access", json={"code": CODE}).status_code == 200
        assert c.post("/api/access", json={"code": "wrong"}).status_code == 401


def test_access_code_lockout(tmp_path):
    with make_client(tmp_path, access_attempts_per_ip=2) as c:
        for _ in range(2):
            assert c.post("/api/access", json={"code": "x"}).status_code == 401
        r = c.post("/api/access", json={"code": CODE})
        assert r.status_code == 429 and "Retry-After" in r.headers


def test_live_disabled_without_codes(tmp_path, data):
    with make_client(tmp_path, access_codes="") as c:
        assert c.get("/api/config").json()["live_enabled"] is False
        r = c.post("/api/screenings", files=upload_files(*data), headers={"X-Access-Code": CODE})
        assert r.status_code == 503


def test_screening_requires_code(tmp_path, data):
    with make_client(tmp_path) as c:
        assert c.post("/api/screenings", files=upload_files(*data)).status_code == 401


# --------------------------------------------------------------- full screening
def test_screening_end_to_end(tmp_path, data):
    fake = FakeLLM()
    with make_client(tmp_path, fake) as c:
        r = c.post("/api/screenings", files=upload_files(*data), headers={"X-Access-Code": CODE})
        assert r.status_code == 202, r.text
        job_id = r.json()["id"]
        body = wait_done(c, job_id)

        assert body["status"] == "done"
        assert [x["resume_file"] for x in body["results"]] == ["alice_smith.pdf", "bob_jones.docx", "carol_lee.docx"]
        assert body["results"][0]["strong_matches"] == ["Python", "LangChain", "FastAPI"]
        assert body["requirements"]["title"] == "Artificial Intelligence Engineer"
        assert body["stats"] == {"evaluated": 3, "failed": 0, "top_score": 91, "average_score": 60.3}
        assert body["summary_markdown"].startswith("### Top Pick: Alice Smith")
        assert "csv" not in body

        kinds = [k for k, _ in read_events(c, job_id)]
        assert kinds[:2] == ["status", "requirements"]
        assert kinds.count("candidate") == 3 and kinds[-2:] == ["done", "end"]

        # CSV matches the CLI format exactly
        csv = c.get(f"/api/screenings/{job_id}/csv")
        expected = (Path(__file__).parent / "fixtures" / "v0_0_1" / "candidate_rankings.csv").read_text()
        assert csv.text == expected
        assert csv.headers["content-disposition"].startswith("attachment")

        # The same prompts as the graded code were sent
        fixture = json.loads((Path(__file__).parent / "fixtures" / "v0_0_1" / "calls.json").read_text())
        sent = sorted((s, u) for s, _, u in fake.calls)
        assert sent == sorted((x["schema"], x["user"]) for x in fixture)


def test_events_resume_from_last_event_id(tmp_path, data):
    with make_client(tmp_path) as c:
        job_id = c.post("/api/screenings", files=upload_files(*data), headers={"X-Access-Code": CODE}).json()["id"]
        wait_done(c, job_id)
        with c.stream("GET", f"/api/screenings/{job_id}/events", headers={"Last-Event-ID": "2"}) as r:
            ids = [int(line[4:]) for line in r.iter_lines() if line.startswith("id: ")]
        assert ids[0] == 3


def test_one_bad_resume_is_reported_not_fatal(tmp_path, data):
    def fail_for_bob(schema, messages):
        if schema is CandidateEvaluation and "Bob Jones" in messages[-1].content:
            raise OutputParserException("garbled")
        return FakeLLM().responder(schema, messages)

    with make_client(tmp_path, FakeLLM(fail_for_bob)) as c:
        job_id = c.post("/api/screenings", files=upload_files(*data), headers={"X-Access-Code": CODE}).json()["id"]
        body = wait_done(c, job_id)
        assert body["status"] == "done"
        assert [e["resume_file"] for e in body["errors"]] == ["bob_jones.docx"]
        assert body["stats"]["evaluated"] == 2


def test_provider_error_fails_job_without_leaking_details(tmp_path, data):
    def boom(schema, messages):
        raise RuntimeError("401 invalid key sk-secret")

    with make_client(tmp_path, FakeLLM(boom)) as c:
        job_id = c.post("/api/screenings", files=upload_files(*data), headers={"X-Access-Code": CODE}).json()["id"]
        body = wait_done(c, job_id)
        assert body["status"] == "failed"
        assert "sk-secret" not in json.dumps(body)


def test_unknown_screening_404(tmp_path):
    with make_client(tmp_path) as c:
        assert c.get("/api/screenings/nope").status_code == 404
        assert c.get("/api/screenings/nope/csv").status_code == 404


# -------------------------------------------------------------- upload checks
def test_rejects_too_many_resumes(tmp_path, data):
    job, resumes = data
    with make_client(tmp_path, max_resumes=2) as c:
        r = c.post("/api/screenings", files=upload_files(job, resumes), headers={"X-Access-Code": CODE})
        assert r.status_code == 422 and "at most 2" in r.json()["detail"]


@pytest.mark.parametrize("name,content,message", [
    ("fake.pdf", b"not a pdf", "isn't a valid PDF or DOCX"),
    ("old.doc", b"\xd0\xcf\x11\xe0", ".doc files aren't supported"),
    ("broken.docx", b"PK\x03\x04junk", "isn't a valid PDF or DOCX"),
])
def test_rejects_bad_files(tmp_path, data, name, content, message):
    job, _ = data
    files = [("job_description", (job.name, job.read_bytes(), "application/pdf")),
             ("resumes", (name, content, "application/octet-stream"))]
    with make_client(tmp_path) as c:
        r = c.post("/api/screenings", files=files, headers={"X-Access-Code": CODE})
        assert r.status_code == 422 and message in r.json()["detail"]


def test_rejects_large_files(tmp_path, data):
    job, _ = data
    big = b"%PDF-" + b"0" * (1024 * 1024 + 10)
    files = [("job_description", (job.name, job.read_bytes(), "application/pdf")),
             ("resumes", ("big.pdf", big, "application/pdf"))]
    with make_client(tmp_path, max_file_mb=1) as c:
        r = c.post("/api/screenings", files=files, headers={"X-Access-Code": CODE})
        assert r.status_code == 422 and "larger than 1 MB" in r.json()["detail"]


def test_job_description_must_be_pdf(tmp_path, data):
    _, resumes = data
    docx = (resumes / "bob_jones.docx").read_bytes()
    files = [("job_description", ("jd.docx", docx, "application/octet-stream")),
             ("resumes", ("bob_jones.docx", docx, "application/octet-stream"))]
    with make_client(tmp_path) as c:
        r = c.post("/api/screenings", files=files, headers={"X-Access-Code": CODE})
        assert r.status_code == 422 and "must be a PDF" in r.json()["detail"]


def test_path_in_filename_is_stripped(tmp_path, data):
    job, resumes = data
    files = [("job_description", (job.name, job.read_bytes(), "application/pdf")),
             ("resumes", ("../../etc/alice_smith.pdf", (resumes / "alice_smith.pdf").read_bytes(), "application/pdf"))]
    with make_client(tmp_path) as c:
        job_id = c.post("/api/screenings", files=files, headers={"X-Access-Code": CODE}).json()["id"]
        assert wait_done(c, job_id)["resume_files"] == ["alice_smith.pdf"]


def test_long_resumes_are_truncated(tmp_path, data):
    job, resumes = data
    with make_client(tmp_path, max_resume_chars=1000) as c:
        long_pdf = tmp_path / "long.pdf"
        from tests.docgen import make_pdf
        make_pdf(long_pdf, [["Alice Smith"] + ["filler text " * 8] * 40])
        files = [("job_description", (job.name, job.read_bytes(), "application/pdf")),
                 ("resumes", ("long.pdf", long_pdf.read_bytes(), "application/pdf"))]
        job_id = c.post("/api/screenings", files=files, headers={"X-Access-Code": CODE}).json()["id"]
        assert wait_done(c, job_id)["results"][0]["truncated"] is True


# ------------------------------------------------------------------- limits
def test_hourly_limit_per_ip(tmp_path, data):
    with make_client(tmp_path, screenings_per_ip_per_hour=1) as c:
        h = {"X-Access-Code": CODE}
        assert c.post("/api/screenings", files=upload_files(*data), headers=h).status_code == 202
        assert c.post("/api/screenings", files=upload_files(*data), headers=h).status_code == 429


def test_daily_budget(tmp_path, data):
    with make_client(tmp_path, screenings_per_day=1, screenings_per_ip_per_hour=10) as c:
        h = {"X-Access-Code": CODE}
        assert c.post("/api/screenings", files=upload_files(*data), headers=h).status_code == 202
        r = c.post("/api/screenings", files=upload_files(*data), headers=h)
        assert r.status_code == 429 and "budget" in r.json()["detail"]
        assert c.get("/api/config").json()["screenings_left_today"] == 0


def test_sliding_window_and_daily_counter_units():
    now = [0.0]
    w = SlidingWindow(2, 10, clock=lambda: now[0])
    w.hit("a"); w.hit("a")
    assert not w.allowed("a") and w.allowed("b")
    now[0] = 10.5
    assert w.allowed("a")

    day = ["d1"]
    d = DailyCounter(1, today=lambda: day[0])
    assert d.take() and not d.take()
    day[0] = "d2"
    assert d.take()


def test_code_is_valid():
    assert code_is_valid(" abc ", ["x", "abc"])
    assert not code_is_valid("ab", ["abc"])
    assert not code_is_valid("", ["abc"])
    assert not code_is_valid("abc", [])


def test_unique_names():
    assert unique_names(["a.pdf", "A.pdf", "b.docx", "a.pdf"]) == ["a.pdf", "A (2).pdf", "b.docx", "a (3).pdf"]


# --------------------------------------------------------------------- demo
def test_demo_endpoints(tmp_path, monkeypatch):
    import talent_match.web.demo as demo

    demo_dir = tmp_path / "demo"
    demo_dir.mkdir()
    (demo_dir / "x.json").write_text(json.dumps({
        "id": "x", "title": "X", "job_file": "x.pdf", "model": "m", "generated_at": "2026-01-01",
        "stats": {"evaluated": 1, "failed": 0, "top_score": 90, "average_score": 90.0},
        "requirements": {}, "results": [], "errors": [], "summary_markdown": "", "csv": "a,b\n",
        "job_text": "Build things.", "resume_texts": {"Ann Lee (1).pdf": "Ann Lee\nEngineer"},
    }))
    monkeypatch.setattr(demo, "DEMO_DIR", demo_dir)
    demo.load_demos.cache_clear()
    try:
        with make_client(tmp_path) as c:
            assert c.get("/api/demo").json()[0]["id"] == "x"
            assert "csv" not in c.get("/api/demo/x").json()
            assert c.get("/api/demo/x/csv").text == "a,b\n"
            assert c.get("/api/demo/missing").status_code == 404

            body = c.get("/api/demo/x").json()
            assert "job_text" not in body and "resume_texts" not in body
            assert c.get("/api/demo/x/job").json() == {
                "id": "x", "title": "X", "job_file": "x.pdf", "text": "Build things.",
            }
            assert c.get("/api/demo/x/resumes/Ann%20Lee%20(1).pdf").json()["text"] == "Ann Lee\nEngineer"
            assert c.get("/api/demo/x/resumes/other.pdf").status_code == 404

            pdfs = tmp_path / "pdf"
            pdfs.mkdir()
            (pdfs / "Ann Lee (1).pdf").write_bytes(b"%PDF-1.4 test")
            monkeypatch.setattr(demo, "DEMO_PDF_DIR", pdfs)
            r = c.get("/api/demo/x/resumes/Ann%20Lee%20(1).pdf/pdf")
            assert r.status_code == 200 and r.content == b"%PDF-1.4 test"
            assert r.headers["content-type"] == "application/pdf"
            disposition = unquote(r.headers["content-disposition"])
            assert disposition.startswith("attachment;") and "Ann Lee (1).pdf" in disposition
            assert c.get("/api/demo/x/resumes/other.pdf/pdf").status_code == 404
            assert c.get("/api/demo/x/resumes/..%2F..%2Fapp.py/pdf").status_code == 404
            assert c.get("/api/demo/missing/job").status_code == 404
    finally:
        demo.load_demos.cache_clear()
