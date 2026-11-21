"""Lay out resume content as PDF (three styles), DOCX or plain text.

Content is a dict shaped like talent_match.builder.schemas.ResumeContent:
headline, summary, experience[], projects[], education[], skills[],
certifications[], work_authorization. Contact details are passed separately
as {"location", "phone", "email", "links"}; any of them may be missing.

Used by Build Resume and by scripts/generate_resumes.py (which renders its PDFs
with its own PyMuPDF layout; that script never runs in the web app).
"""

from __future__ import annotations

import io
import unicodedata
import zipfile
from xml.sax.saxutils import escape

def ascii_slug(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()


def resume_filename(name: str | None, ext: str) -> str:
    """e.g. Tomas_Herrera_Resume.pdf, Ryan_OConnell_Resume.docx"""
    clean = ascii_slug(name or "").replace("'", "")
    words = ["".join(ch for ch in w if ch.isalnum() or ch == "-") for w in clean.split()]
    stem = "_".join(w for w in words if w) or "Tailored"
    return f"{stem}_Resume{ext}"


# ------------------------------------------------------------------ pieces
def _contact_parts(info: dict) -> list[str]:
    return [p for p in (info.get("location"), info.get("phone"), info.get("email"), *info.get("links", [])) if p]


def _dates(job: dict) -> str:
    start, end = job.get("start"), job.get("end")
    return f"{start} – {end}" if start and end else (start or end or "")


def _job_meta(job: dict) -> str:
    return " | ".join(p for p in (job.get("location"), _dates(job)) if p)


def _education_tail(ed: dict) -> str:
    """', School, Year — details' (pieces that exist)."""
    tail = "".join(f", {p}" for p in (ed.get("school"), ed.get("year")) if p)
    return tail + (f" — {ed['details']}" if ed.get("details") else "")


# ---------------------------------------------------------------------- PDF
# ReportLab (BSD) rather than PyMuPDF (AGPL), because this runs in the web app.
STYLES = {
    # name: (body font, bold font, accent color, centered header, ruled headings, uppercase headings, body size)
    "classic": ("Times-Roman", "Times-Bold", "#222222", True, True, True, 10),
    "modern": ("Helvetica", "Helvetica-Bold", "#1f5f8b", False, False, False, 9.8),
    "compact": ("Helvetica", "Helvetica-Bold", "#7a3e9d", False, False, True, 9.5),
}


def pdf_bytes(name: str, c: dict, info: dict, style: str = "modern") -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_LEFT
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer

    font, bold, accent, centered, ruled, upper, size = STYLES[style]
    align = TA_CENTER if centered else TA_LEFT
    ink, muted = colors.HexColor("#2b2b2b"), colors.HexColor("#555555")
    accent_color = colors.HexColor(accent)
    body = ParagraphStyle("body", fontName=font, fontSize=size, leading=size * 1.3, textColor=ink, spaceAfter=3)
    st = {
        "name": ParagraphStyle("name", parent=body, fontName=bold, fontSize=size * 2.3, leading=size * 2.7,
                               alignment=align, textColor=ink if style == "classic" else accent_color, spaceAfter=2),
        "headline": ParagraphStyle("headline", parent=body, fontSize=size * 1.2, leading=size * 1.5, alignment=align,
                                   textColor=muted if style != "compact" else accent_color),
        "contact": ParagraphStyle("contact", parent=body, fontSize=size * 0.92, alignment=align, textColor=muted,
                                  spaceAfter=6),
        "h2": ParagraphStyle("h2", parent=body, fontName=bold, fontSize=size * 1.1, leading=size * 1.4,
                             textColor=ink if style == "classic" else accent_color, spaceBefore=9, spaceAfter=3),
        "role": ParagraphStyle("role", parent=body, fontName=bold, spaceBefore=5, spaceAfter=0),
        "meta": ParagraphStyle("meta", parent=body, fontSize=size * 0.92, textColor=muted, spaceAfter=2),
        "bullet": ParagraphStyle("bullet", parent=body, leftIndent=12, bulletIndent=2, spaceAfter=1.5),
    }
    def x(text: str) -> str:
        # NFKC turns ligatures like "ﬁ" into plain letters the PDF fonts can draw;
        # ReportLab paragraphs use XML-style markup, so escape it too
        return escape(unicodedata.normalize("NFKC", text))

    story = [Paragraph(x(name), st["name"])]
    if c.get("headline"):
        story.append(Paragraph(x(c["headline"]), st["headline"]))
    if contact := _contact_parts(info):
        story.append(Paragraph(" &#183; ".join(x(p) for p in contact), st["contact"]))

    def heading(title: str) -> None:
        story.append(Paragraph(x(title.upper() if upper else title), st["h2"]))
        if ruled:
            story.append(HRFlowable(width="100%", thickness=0.8, color=ink, spaceBefore=0, spaceAfter=4))

    if c.get("summary"):
        heading("Summary")
        story.append(Paragraph(x(c["summary"]), body))
    if c.get("experience"):
        heading("Experience")
        for job in c["experience"]:
            story.append(Paragraph(f"{x(job['title'])}, {x(job['company'])}", st["role"]))
            if meta := _job_meta(job):
                story.append(Paragraph(x(meta), st["meta"]))
            story += [Paragraph(x(b), st["bullet"], bulletText="•") for b in job["bullets"]]
    if c.get("projects"):
        heading("Projects")
        story += [Paragraph(f"<b>{x(p['name'])}</b>: {x(p['description'])}", body) for p in c["projects"]]
    if c.get("education"):
        heading("Education")
        story += [Paragraph(f"<b>{x(ed['degree'])}</b>{x(_education_tail(ed))}", body) for ed in c["education"]]
    if c.get("skills"):
        heading("Skills")
        story += [Paragraph(f"<b>{x(s['category'])}:</b> {x(', '.join(s['items']))}", body) for s in c["skills"]]
    if c.get("certifications"):
        heading("Certifications")
        story += [Paragraph(x(cert), st["bullet"], bulletText="•") for cert in c["certifications"]]
    if c.get("work_authorization"):
        story += [Spacer(1, 6), Paragraph(x(c["work_authorization"]), st["meta"])]

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter, leftMargin=48, rightMargin=48, topMargin=42, bottomMargin=48,
                            title=f"{name} - Resume", author=name)
    doc.build(story)
    return buffer.getvalue()


# --------------------------------------------------------------------- DOCX
_CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>"""
_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""


def _para(runs, size=21, after=60, align=None, bullet=False) -> str:
    """runs: list of (text, bold, color). size is in half-points."""
    ppr = f'<w:spacing w:after="{after}"/>'
    if align:
        ppr += f'<w:jc w:val="{align}"/>'
    if bullet:
        ppr += '<w:ind w:left="360" w:hanging="220"/>'
        runs = [("• ", False, None)] + runs
    out = []
    for text, bold, color in runs:
        rpr = '<w:rFonts w:ascii="Calibri" w:hAnsi="Calibri"/>' + f'<w:sz w:val="{size}"/>'
        if bold:
            rpr += "<w:b/>"
        if color:
            rpr += f'<w:color w:val="{color}"/>'
        out.append(f'<w:r><w:rPr>{rpr}</w:rPr><w:t xml:space="preserve">{escape(text)}</w:t></w:r>')
    return f"<w:p><w:pPr>{ppr}</w:pPr>{''.join(out)}</w:p>"


def docx_bytes(name: str, c: dict, info: dict) -> bytes:
    accent = "2E6B4F"
    heading = lambda t: _para([(t.upper(), True, accent)], size=22, after=60)  # noqa: E731
    body = [_para([(name, True, None)], size=40, after=20)]
    if c.get("headline"):
        body.append(_para([(c["headline"], False, accent)], size=24, after=20))
    if contact := _contact_parts(info):
        body.append(_para([(" | ".join(contact), False, "555555")], size=19, after=160))
    if c.get("summary"):
        body += [heading("Summary"), _para([(c["summary"], False, None)], after=120)]
    if c.get("experience"):
        body.append(heading("Experience"))
        for job in c["experience"]:
            body.append(_para([(f"{job['title']} — {job['company']}", True, None)], after=0))
            if meta := _job_meta(job):
                body.append(_para([(meta, False, "666666")], size=19, after=40))
            body += [_para([(b, False, None)], bullet=True, after=30) for b in job["bullets"]]
    if c.get("projects"):
        body.append(heading("Projects"))
        body += [_para([(p["name"] + ": ", True, None), (p["description"], False, None)]) for p in c["projects"]]
    if c.get("education"):
        body.append(heading("Education"))
        for ed in c["education"]:
            body.append(_para([(ed["degree"], True, None), (_education_tail(ed), False, None)]))
    if c.get("skills"):
        body.append(heading("Skills"))
        body += [_para([(s["category"] + ": ", True, None), (", ".join(s["items"]), False, None)]) for s in c["skills"]]
    if c.get("certifications"):
        body.append(heading("Certifications"))
        body += [_para([(x, False, None)], bullet=True) for x in c["certifications"]]
    if c.get("work_authorization"):
        body.append(_para([(c["work_authorization"], False, "666666")], size=19))
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
        + "".join(body)
        + '<w:sectPr><w:pgSz w:w="12240" w:h="15840"/>'
        '<w:pgMar w:top="900" w:right="1000" w:bottom="900" w:left="1000"/></w:sectPr></w:body></w:document>'
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", _CONTENT_TYPES)
        zf.writestr("_rels/.rels", _RELS)
        zf.writestr("word/document.xml", document)
    return buffer.getvalue()


# --------------------------------------------------------------- plain text
def plain_text(name: str, c: dict, info: dict) -> str:
    """The resume as text: what the scorer reads and what "Copy text" copies."""
    lines = [name]
    if c.get("headline"):
        lines.append(c["headline"])
    if contact := _contact_parts(info):
        lines.append(" | ".join(contact))
    if c.get("summary"):
        lines += ["", "SUMMARY", c["summary"]]
    if c.get("experience"):
        lines += ["", "EXPERIENCE"]
        for job in c["experience"]:
            lines.append(f"{job['title']}, {job['company']}" + (f" ({_job_meta(job)})" if _job_meta(job) else ""))
            lines += [f"- {b}" for b in job["bullets"]]
    if c.get("projects"):
        lines += ["", "PROJECTS"] + [f"{p['name']}: {p['description']}" for p in c["projects"]]
    if c.get("education"):
        lines += ["", "EDUCATION"] + [ed["degree"] + _education_tail(ed) for ed in c["education"]]
    if c.get("skills"):
        lines += ["", "SKILLS"] + [f"{s['category']}: {', '.join(s['items'])}" for s in c["skills"]]
    if c.get("certifications"):
        lines += ["", "CERTIFICATIONS"] + [f"- {x}" for x in c["certifications"]]
    if c.get("work_authorization"):
        lines += ["", c["work_authorization"]]
    return "\n".join(lines)
