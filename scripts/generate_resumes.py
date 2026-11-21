"""Generate 200 fictional resumes (junior, mid-level and senior) for the demo.

50 people are written out below; 150 more come from scripts/resume_specs.py.
Every person has a unique first and last name. The model writes each resume's
content, and this script lays it out as a PDF (three visual styles) or DOCX.
Contact details are added here, not by the model: example.com emails and
555 phone numbers, so nothing points at a real person.

    python scripts/generate_resumes.py           # generate missing content, then render
    python scripts/generate_resumes.py --render  # re-render from saved content (no API calls)
    python scripts/generate_resumes.py --force   # regenerate all content
    python scripts/generate_resumes.py --pdf-copies  # only sample_data/pdf/ (no API calls)

Content is saved to sample_data/generated_resumes.json and the files to
sample_data/resumes/. Needs OPENAI_API_KEY (or HF settings) in .env.
"""

from __future__ import annotations

import html
import io
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import List, Optional

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from talent_match.builder.render import (  # noqa: E402
    _contact_parts, _education_tail, _job_meta, ascii_slug, docx_bytes, resume_filename,
)
from talent_match.config import build_llm, get_settings  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
from resume_specs import more_people  # noqa: E402

DATA_DIR = ROOT / "sample_data"
CONTENT_FILE = DATA_DIR / "generated_resumes.json"
OUT_DIR = DATA_DIR / "resumes"
PDF_DIR = DATA_DIR / "pdf"  # a PDF of every resume, for "Download PDF" in the demo
GENERATION_MODEL = "gpt-4o"

# (name, level, role, years of experience, location, traits for the writer)
HANDWRITTEN = [
    # ------------------------------------------------------------------ junior
    ("Maya Patel", "Junior", "Machine Learning Engineer", 1, "Austin, TX",
     "MS in Computer Science (2025). One year at a startup building PyTorch image classifiers. Kaggle competition medals."),
    ("Ethan Walsh", "Junior", "Data Analyst", 2, "Columbus, OH",
     "SQL, Tableau and Excel reporting. Some Python scripting. No machine learning in production."),
    ("Lucia Romero", "Junior", "AI Engineer", 1, "San Diego, CA",
     "Built a RAG chatbot with LangChain and the OpenAI API during an internship, then joined full time. Strong Python."),
    ("Kwame Mensah", "Junior", "Computer Vision Engineer", 1.5, "Boston, MA",
     "BS in Biomedical Engineering. Research assistant segmenting knee MRI with U-Net and MONAI."),
    ("Sophie Laurent", "Junior", "Frontend Developer", 2, "Portland, OR",
     "React and TypeScript web apps, accessibility, design systems. No ML experience."),
    ("Ryan O'Connell", "Junior", "Backend Developer", 1, "Chicago, IL",
     "Java and Spring Boot APIs, PostgreSQL, Docker. First job after a CS degree."),
    ("Mei Lin", "Junior", "Data Scientist", 2, "Seattle, WA",
     "A/B testing, scikit-learn and XGBoost churn models for a subscription business."),
    ("Carlos Mendoza", "Junior", "Software Engineer", 0.5, "Phoenix, AZ",
     "Career changer: retail store manager 2017-2025, coding bootcamp in 2025, first developer job since late 2025. JavaScript and Node.js."),
    ("Fatima Al-Sayed", "Junior", "NLP Engineer", 1, "Denver, CO (remote)",
     "Fine-tuned BERT models to classify invoices and receipts at a fintech startup. Hugging Face Transformers."),
    ("Noah Fischer", "Junior", "QA Engineer", 2, "Raleigh, NC",
     "Selenium and Cypress test automation. Recently started testing an ML-powered search feature."),
    ("Aaliyah Johnson", "Junior", "Machine Learning Engineer", 0.5, "Atlanta, GA",
     "BS in Mathematics (2025). Two ML internships; capstone project evaluating LLM outputs."),
    ("Jonah Weiss", "Junior", "DevOps Engineer", 2, "Salt Lake City, UT",
     "AWS, Terraform, GitHub Actions and Kubernetes for a SaaS company."),
    ("Ananya Iyer", "Junior", "Research Assistant, Medical Imaging", 1, "Baltimore, MD",
     "MS in Biomedical Engineering. CT and MRI preprocessing, radiomics features, PyTorch. Academic lab only, no industry experience."),
    ("Tomás Herrera", "Junior", "Full-Stack Developer", 1.5, "Miami, FL",
     "Django and React. Shipped one feature that calls the OpenAI API to summarize support tickets."),
    ("Chloe Bennett", "Junior", "Business Analyst", 2, "Charlotte, NC",
     "Finance operations and accounts payable process automation. Excel, Power BI and SQL; no programming beyond SQL."),
    ("Daniel Cho", "Junior", "Data Engineer", 1.5, "San Jose, CA",
     "Airflow, dbt and Snowflake pipelines in Python."),
    ("Isabela Costa", "Junior", "Mobile Developer", 2, "Lisbon, Portugal",
     "Kotlin and Swift apps. Would need US visa sponsorship to relocate."),
    # --------------------------------------------------------------------- mid
    ("Arjun Mehta", "Mid", "Machine Learning Engineer", 5, "New York, NY",
     "Deep learning for medical imaging at a health-tech company: MRI segmentation, PyTorch, AWS SageMaker, model validation with radiologists."),
    ("Olivia Grant", "Mid", "AI Engineer", 4, "San Francisco, CA",
     "LLM applications in production: RAG, agents built with LangGraph, evaluation pipelines and token cost monitoring."),
    ("Hiroshi Tanaka", "Mid", "Computer Vision Engineer", 6, "Pittsburgh, PA",
     "Perception for autonomous vehicles: 3D object detection, CUDA optimization. No medical imaging."),
    ("Rebecca Moss", "Mid", "Data Scientist", 5, "Chicago, IL",
     "Fintech fraud models and invoice anomaly detection. Python, Spark, gradient boosting."),
    ("Samuel Adeyemi", "Mid", "Backend Engineer", 6, "Dallas, TX",
     "Go and gRPC microservices on AWS; built a payments platform. No ML."),
    ("Nina Kowalski", "Mid", "MLOps Engineer", 4, "Minneapolis, MN (remote)",
     "Kubeflow, MLflow, Docker, GCP Vertex AI, model monitoring and drift alerts."),
    ("Liam Doherty", "Mid", "Full-Stack Engineer", 5, "Denver, CO",
     "TypeScript, Next.js, Node.js and Postgres. Shipped several LLM-powered product features."),
    ("Zara Hussain", "Mid", "NLP Engineer", 4, "New York, NY",
     "Document AI at a fintech: OCR, LayoutLM, invoice field extraction and payment reconciliation."),
    ("Ben Carter", "Mid", "Data Engineer", 5, "Atlanta, GA",
     "Spark, Kafka and Databricks pipelines that feed ML models."),
    ("Elif Demir", "Mid", "Medical Imaging Scientist", 4, "Cleveland, OH",
     "Quantitative imaging biomarkers from spine MRI. Left a PhD program for industry; contributed to an FDA submission."),
    ("Marco Bianchi", "Mid", "Software Engineer", 7, "Toronto, Canada",
     "C++ and Python, computer architecture, GPU performance tuning. Five employers in seven years."),
    ("Jasmine Wright", "Mid", "Product Manager, AI", 5, "Seattle, WA",
     "Product manager for ML features. No hands-on coding."),
    ("Pavel Novak", "Mid", "Machine Learning Engineer", 4, "Austin, TX",
     "Recommendation systems in TensorFlow. No job from Jul 2023 to Dec 2024 (family caregiving), shown in the dates; back at work since Jan 2025."),
    ("Hana Yoshida", "Mid", "AI Engineer", 3, "Los Angeles, CA",
     "Proptech startup: LLM extraction from commercial real estate leases, agent workflows, AWS."),
    ("Kevin Osei", "Mid", "Site Reliability Engineer", 6, "Seattle, WA",
     "Kubernetes, observability and cloud cost optimization (FinOps)."),
    ("Laura Jensen", "Mid", "Healthcare Data Analyst", 5, "Minneapolis, MN",
     "Hospital data, SQL and R; radiology department dashboards. No deep learning."),
    ("Adrian Silva", "Mid", "Data Scientist", 3, "Boston, MA",
     "Left a statistics PhD after three years; Bayesian modeling, two publications, little production experience."),
    # ------------------------------------------------------------------ senior
    ("Catherine Wu", "Senior", "Staff Machine Learning Engineer", 11, "New York, NY",
     "Built production document AI for accounts payable at a fintech; leads a team; agent-based workflows; AWS; MS in CS; open-source contributor."),
    ("David Reyes", "Senior", "Principal AI Engineer", 14, "San Francisco, CA",
     "LLM platform and agentic systems, evaluation and QA for AI, AI cost governance (FinOps); most recently at a commercial real estate tech company."),
    ("Meera Krishnan", "Senior", "Senior Computer Vision Scientist", 9, "New York, NY",
     "PhD. Deep learning on musculoskeletal MRI, quantitative imaging biomarkers, peer-reviewed publications, FDA 510(k) experience."),
    ("Robert Hughes", "Senior", "Senior Software Engineer", 15, "Columbus, OH",
     "Enterprise Java systems. No ML; says he wants to move into AI."),
    ("Ingrid Larsen", "Senior", "Head of Data Science", 12, "Oslo, Norway",
     "Leadership-heavy, less hands-on in recent years. Would need to relocate."),
    ("Michael Torres", "Senior", "Lead AI Developer", 10, "Phoenix, AZ",
     "Production LLM systems with LangChain and agent frameworks, data pipelines, Azure. References available."),
    ("Yusuf Kaya", "Senior", "Senior Machine Learning Engineer", 8, "Chicago, IL",
     "Ad-tech ML at scale with Spark and TensorFlow. No LLM work."),
    ("Emily Sanders", "Senior", "Engineering Manager", 13, "Austin, TX",
     "Managed 20 engineers. Last hands-on coding role ended five years ago."),
    ("Andre Baptiste", "Senior", "Senior Data Engineer", 10, "Miami, FL",
     "Data pipelines for financial reconciliation with Airflow and Snowflake; some ML."),
    ("Sarah Goldberg", "Senior", "Senior AI Engineer", 7, "Portland, OR (remote)",
     "Fine-tuned LLMs, RAG, evaluation harnesses and guardrails. Short stints at three startups that shut down."),
    ("Wei Zhang", "Senior", "Staff Software Engineer", 12, "Mountain View, CA",
     "Distributed systems and Kubernetes; ML infrastructure for training clusters."),
    ("Natalia Ivanova", "Senior", "Senior Research Scientist", 10, "Boston, MA",
     "NLP research with 20+ publications; limited production engineering."),
    ("Thomas Becker", "Senior", "Senior Solutions Architect", 14, "Dallas, TX",
     "AWS and Azure cloud architecture, pre-sales; light ML."),
    ("Leila Nazari", "Senior", "Senior Machine Learning Engineer, Medical Imaging", 8, "San Diego, CA",
     "CT and MRI segmentation with MONAI, cloud ML pipelines on GCP, regulatory documentation."),
    ("Gregory Payne", "Senior", "Senior Financial Analyst", 12, "Houston, TX",
     "FP&A and finance operations. No programming beyond Excel VBA."),
    ("Amara Okonkwo", "Senior", "Senior AI/ML Engineer", 9, "Washington, DC",
     "Government contractor with a security clearance; NLP and agent systems on AWS GovCloud."),
]
PEOPLE = HANDWRITTEN + more_people(HANDWRITTEN)

AREA_CODES = {
    "Austin": "512", "Columbus": "614", "San Diego": "619", "Boston": "617", "Portland": "503",
    "Chicago": "312", "Seattle": "206", "Phoenix": "602", "Denver": "303", "Raleigh": "919",
    "Atlanta": "404", "Salt Lake City": "801", "Baltimore": "410", "Miami": "305", "Charlotte": "704",
    "San Jose": "408", "New York": "212", "San Francisco": "415", "Pittsburgh": "412", "Dallas": "214",
    "Minneapolis": "612", "Cleveland": "216", "Toronto": "416", "Los Angeles": "213",
    "Mountain View": "650", "Houston": "713", "Washington": "202", "Philadelphia": "215",
    "Nashville": "615", "Detroit": "313", "Sacramento": "916", "Madison": "608", "Kansas City": "816",
    "Boise": "208", "Burlington": "802", "Tucson": "520",
}


# ---------------------------------------------------------------- content
class Position(BaseModel):
    title: str
    company: str = Field(..., description="A fictional company name")
    location: str
    start: str = Field(..., description="e.g. 'Mar 2021'")
    end: str = Field(..., description="e.g. 'Present' or 'Jun 2023'")
    bullets: List[str] = Field(..., min_length=2, max_length=6)


class Education(BaseModel):
    degree: str
    school: str
    year: str
    details: Optional[str] = None


class SkillCategory(BaseModel):
    category: str
    items: List[str]


class Project(BaseModel):
    name: str
    description: str


class ResumeContent(BaseModel):
    headline: str = Field(..., description="Job title shown under the name")
    summary: str = Field(..., description="2-4 sentences")
    experience: List[Position] = Field(..., min_length=1)
    education: List[Education] = Field(..., min_length=1)
    skills: List[SkillCategory] = Field(..., min_length=2)
    projects: List[Project] = Field(default_factory=list)
    certifications: List[str] = Field(default_factory=list)
    work_authorization: Optional[str] = Field(None, description="Only if relevant, e.g. needs sponsorship")


SYSTEM = (
    "You write realistic, varied resumes for fictional people, used as test data for a "
    "resume screening tool. Write like a real candidate would: specific, concrete, with "
    "believable metrics. Use fictional company names (never real companies) that sound like real, "
    "distinctive businesses in the right industry; avoid generic tech-sounding names such as "
    "'TechWave', 'Innovations', 'Solutions' or 'Dynamics'. Universities may be real."
)


def prompt_for(name, level, role, years, location, traits) -> str:
    return f"""Write the resume content for this fictional person.

Name: {name}
Level: {level}
Current or target role: {role}
Years of professional experience: {years}
Location: {location}
Background and traits to reflect: {traits}

Rules:
- The current year is 2026. Dates must add up to about {years} years of experience, with
  any gaps or short stints the traits mention visible in the dates.
- Junior: 1-2 roles or internships plus 1-2 projects, short enough for one page.
  Mid: 2-3 roles. Senior: 3-5 roles, at most two pages.
- 3-5 bullets per recent role, 1-2 for older ones. Vary the wording and structure;
  avoid filler like "collaborated with cross-functional teams".
- Only claim skills that fit the background. Don't make the person stronger than the traits say.
- Don't include contact details. Don't mention that the person is fictional.
"""


def generate(force: bool) -> dict:
    saved = json.loads(CONTENT_FILE.read_text()) if CONTENT_FILE.exists() and not force else {}
    todo = [p for p in PEOPLE if p[0] not in saved]
    if not todo:
        return saved
    settings = get_settings()
    # A stronger model than the screener's default follows the traits more closely
    model = GENERATION_MODEL if settings.llm_provider == "openai" else None
    llm = build_llm(settings, model=model, temperature=0.8).with_structured_output(ResumeContent)

    def write(person):
        content = llm.invoke([SystemMessage(content=SYSTEM), HumanMessage(content=prompt_for(*person))])
        print(f"  wrote {person[0]}")
        return person[0], content.model_dump()

    print(f"Generating {len(todo)} resumes with {model or settings.model_name} ...")
    with ThreadPoolExecutor(max_workers=6) as pool:
        for name, content in pool.map(write, todo):
            saved[name] = content
    DATA_DIR.mkdir(exist_ok=True)
    ordered = {p[0]: saved[p[0]] for p in PEOPLE if p[0] in saved}
    CONTENT_FILE.write_text(json.dumps(ordered, indent=2, ensure_ascii=False) + "\n")
    return ordered


# -------------------------------------------------------------- rendering
def contact(index: int, name: str, location: str) -> dict:
    first, last = ascii_slug(name).lower().replace("'", "").split(" ", 1)
    city = location.removeprefix("Remote (").split(",")[0]
    return {
        "email": f"{first}.{last.replace(' ', '')}@example.com",
        # 555-0100 to 555-0199 are reserved for fiction
        "phone": f"({AREA_CODES.get(city, '555')}) 555-{100 + index % 100:04d}",
        "location": location,
    }


# PDFs here use PyMuPDF's HTML layout. It's AGPL-licensed, which is fine for a
# script run locally; the web app renders PDFs with ReportLab instead.
STYLES = {
    "classic": """
        body { font-family: serif; font-size: 10pt; color: #222; }
        h1 { font-size: 21pt; text-align: center; margin: 0; }
        .headline { text-align: center; font-size: 11.5pt; margin: 2pt 0; }
        .contact { text-align: center; font-size: 9.5pt; color: #444; margin-bottom: 8pt; }
        h2 { font-size: 10.5pt; text-transform: uppercase; margin: 10pt 0 3pt; border-bottom: 1px solid #222; }
    """,
    "modern": """
        body { font-family: sans-serif; font-size: 9.8pt; color: #2b2b2b; }
        h1 { font-size: 24pt; color: #1f5f8b; margin: 0; }
        .headline { font-size: 12pt; color: #555; margin: 2pt 0; }
        .contact { font-size: 9pt; color: #666; margin-bottom: 8pt; }
        h2 { font-size: 11pt; color: #1f5f8b; margin: 12pt 0 4pt; }
    """,
    "compact": """
        body { font-family: sans-serif; font-size: 9.5pt; color: #222; }
        h1 { font-size: 19pt; margin: 0; }
        .headline { font-size: 10.5pt; color: #7a3e9d; margin: 1pt 0; }
        .contact { font-size: 8.8pt; color: #555; margin-bottom: 6pt; }
        h2 { font-size: 10pt; color: #7a3e9d; text-transform: uppercase; margin: 10pt 0 3pt; }
    """,
}
COMMON_CSS = """
    p { margin: 0 0 3pt; }
    .role { font-weight: bold; margin-top: 6pt; }
    .meta { color: #555; font-size: 0.92em; margin-bottom: 2pt; }
    ul { margin: 0 0 2pt 0; padding-left: 14pt; }
    li { margin-bottom: 1.5pt; }
"""


def resume_html(name: str, c: dict, info: dict) -> str:
    e = html.escape
    parts = [f"<h1>{e(name)}</h1>"]
    if c.get("headline"):
        parts.append(f"<p class='headline'>{e(c['headline'])}</p>")
    if contact := _contact_parts(info):
        parts.append(f"<p class='contact'>{' &#183; '.join(e(p) for p in contact)}</p>")
    if c.get("summary"):
        parts += ["<h2>Summary</h2>", f"<p>{e(c['summary'])}</p>"]
    if c.get("experience"):
        parts.append("<h2>Experience</h2>")
        for job in c["experience"]:
            parts.append(f"<p class='role'>{e(job['title'])}, {e(job['company'])}</p>")
            if meta := _job_meta(job):
                parts.append(f"<p class='meta'>{e(meta)}</p>")
            parts.append("<ul>" + "".join(f"<li>{e(b)}</li>" for b in job["bullets"]) + "</ul>")
    if c.get("projects"):
        parts.append("<h2>Projects</h2>")
        for p in c["projects"]:
            parts.append(f"<p><b>{e(p['name'])}</b>: {e(p['description'])}</p>")
    if c.get("education"):
        parts.append("<h2>Education</h2>")
        for ed in c["education"]:
            parts.append(f"<p><b>{e(ed['degree'])}</b>{e(_education_tail(ed))}</p>")
    if c.get("skills"):
        parts.append("<h2>Skills</h2>")
        for s in c["skills"]:
            parts.append(f"<p><b>{e(s['category'])}:</b> {e(', '.join(s['items']))}</p>")
    if c.get("certifications"):
        parts.append("<h2>Certifications</h2>")
        parts.append("<ul>" + "".join(f"<li>{e(x)}</li>" for x in c["certifications"]) + "</ul>")
    if c.get("work_authorization"):
        parts.append(f"<p class='meta' style='margin-top:8pt'>{e(c['work_authorization'])}</p>")
    return "".join(parts)



def pdf_bytes(name: str, c: dict, info: dict, style: str) -> bytes:
    import fitz  # PyMuPDF

    buffer = io.BytesIO()
    story = fitz.Story(html=resume_html(name, c, info), user_css=STYLES[style] + COMMON_CSS)
    writer = fitz.DocumentWriter(buffer)
    page, margin = fitz.paper_rect("letter"), 48
    more = True
    while more:
        device = writer.begin_page(page)
        more, _ = story.place(page + (margin, margin - 6, -margin, -margin))
        story.draw(device)
        writer.end_page()
    writer.close()
    # Embed only the glyphs used: about 10x smaller files
    doc = fitz.open("pdf", buffer.getvalue())
    doc.subset_fonts()
    data = doc.tobytes(garbage=4, deflate=True)
    doc.close()
    return data


def render(contents: dict) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for old in OUT_DIR.glob("*"):
        if old.suffix.lower() in (".pdf", ".docx"):
            old.unlink()
    styles = list(STYLES)
    for i, (name, _level, _role, _years, location, _traits) in enumerate(PEOPLE):
        c = contents[name]
        info = contact(i, name, location)
        if i % 5 in (1, 3):  # 40% DOCX, 60% PDF
            (OUT_DIR / resume_filename(name, ".docx")).write_bytes(docx_bytes(name, c, info))
        else:
            (OUT_DIR / resume_filename(name, ".pdf")).write_bytes(pdf_bytes(name, c, info, styles[i % 3]))
    print(f"Rendered {len(PEOPLE)} resumes to {OUT_DIR.relative_to(ROOT)}/")
    write_pdf_copies(contents)


def write_pdf_copies(contents: dict) -> None:
    """sample_data/pdf/<name>.pdf for every resume: the original PDF, or the
    Word resume's content in the same PDF layouts."""
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    for old in PDF_DIR.glob("*.pdf"):
        old.unlink()
    styles = list(STYLES)
    for i, (name, _level, _role, _years, location, _traits) in enumerate(PEOPLE):
        target = PDF_DIR / resume_filename(name, ".pdf")
        original = OUT_DIR / resume_filename(name, ".pdf")
        if original.exists():
            target.write_bytes(original.read_bytes())
        else:
            target.write_bytes(pdf_bytes(name, contents[name], contact(i, name, location), styles[i % 3]))
    print(f"Wrote {len(PEOPLE)} PDFs to {PDF_DIR.relative_to(ROOT)}/")


if __name__ == "__main__":
    args = set(sys.argv[1:])
    if "--pdf-copies" in args:
        write_pdf_copies(json.loads(CONTENT_FILE.read_text()))
    elif "--render" in args:
        render(json.loads(CONTENT_FILE.read_text()))
    else:
        render(generate(force="--force" in args))
