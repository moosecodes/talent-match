"""Generate tiny, deterministic PDF and DOCX files for tests.

The real sample data (job descriptions and resumes) is not committed, so the
tests build their own minimal documents. Both formats are written by hand so
no extra dependencies are needed.
"""

from __future__ import annotations

import zipfile
from pathlib import Path
from xml.sax.saxutils import escape


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def make_pdf(path: Path, pages: list[list[str]]) -> Path:
    """Write a PDF where each page is a list of text lines."""
    objects: list[bytes] = []
    n_pages = len(pages)
    font_id = 3 + 2 * n_pages
    page_ids = [3 + 2 * i for i in range(n_pages)]

    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {n_pages} >>".encode())
    for i, lines in enumerate(pages):
        content_id = page_ids[i] + 1
        objects.append(
            (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                f"/Resources << /Font << /F1 {font_id} 0 R >> >> "
                f"/Contents {content_id} 0 R >>"
            ).encode()
        )
        ops = ["BT", "/F1 11 Tf", "14 TL", "72 740 Td"]
        for line in lines:
            ops.append(f"({_pdf_escape(line)}) Tj T*")
        ops.append("ET")
        stream = "\n".join(ops).encode("latin-1")
        objects.append(
            b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream"
        )
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for num, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{num} 0 obj\n".encode() + body + b"\nendobj\n"
    xref_at = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_at}\n%%EOF\n"
    ).encode()
    path.write_bytes(bytes(out))
    return path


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


def make_docx(path: Path, paragraphs: list[str]) -> Path:
    """Write a minimal DOCX with one paragraph per string."""
    body = "".join(
        f"<w:p><w:r><w:t xml:space=\"preserve\">{escape(p)}</w:t></w:r></w:p>" for p in paragraphs
    )
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body}</w:body></w:document>"
    )
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", _CONTENT_TYPES)
        zf.writestr("_rels/.rels", _RELS)
        zf.writestr("word/document.xml", document)
    return path


# ---------------------------------------------------------------------------
# The shared synthetic data set used by the characterization fixtures
# ---------------------------------------------------------------------------

JOB_PAGES = [
    [
        "Artificial Intelligence Engineer",
        "We are hiring a senior AI engineer to build LLM applications.",
        "Requirements: Python, LangChain, prompt engineering, REST APIs.",
    ],
    [
        "Must be authorized to work in the US.",
        "Nice to have: vector databases, Docker.",
    ],
]

RESUMES = {
    "alice_smith.pdf": ("pdf", [[
        "Alice Smith - Senior ML Engineer",
        "8 years Python, LangChain agents, FastAPI services.",
        "US citizen.",
    ]]),
    "bob_jones.docx": ("docx", [
        "Bob Jones",
        "Backend developer: Python, Django, REST APIs.",
        "Some prompt engineering side projects.",
    ]),
    "carol_lee.docx": ("docx", [
        "Carol Lee",
        "Data analyst: SQL, Excel, Tableau.",
    ]),
}

# Files that must be ignored by resume discovery
IGNORED_FILES = {".DS_Store": b"\x00\x01", "notes.txt": b"not a resume"}


def build_dataset(root: Path) -> tuple[Path, Path]:
    """Create job_description.pdf and a resumes/ folder under root."""
    root.mkdir(parents=True, exist_ok=True)
    job = make_pdf(root / "job_description.pdf", JOB_PAGES)
    resumes = root / "resumes"
    resumes.mkdir(exist_ok=True)
    for name, (kind, content) in RESUMES.items():
        if kind == "pdf":
            make_pdf(resumes / name, content)
        else:
            make_docx(resumes / name, content)
    for name, data in IGNORED_FILES.items():
        (resumes / name).write_bytes(data)
    return job, resumes
