"""Give the course's template resumes real-looking (fictional) names.

Several sample PDFs are Resume Worded templates whose name is the placeholder
"First Last", which made every one of them show up as "First Last" in the
results. This swaps each placeholder for a dummy name in the same position,
size and color. The original files stay untouched in
candidates/Candidate_Resumes.zip.

    python scripts/replace_placeholder_names.py            # edits Candidate_Resumes/
    python scripts/replace_placeholder_names.py --dry-run  # just list what it would change

Safe to run again: files without the placeholder are skipped.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import fitz  # PyMuPDF

ROOT = Path(__file__).resolve().parents[1]
RESUMES_DIR = ROOT / "Candidate_Resumes"

NAMES = {
    "5. Software Developer.pdf": "Daniel Okafor",
    "Copy of New template 3 - Software developer (Alt color).pdf": "Priya Raman",
    "Node.js Developer.pdf": "Marcus Bell",
    "angularjs-developer - Template 12.pdf": "Elena Petrova",
    "backend-developer - Template 9.pdf": "James Whitfield",
    "backend-developer2 - Template 18.pdf": "Aisha Rahman",
    "entry-level-software-developer  - Template 17.pdf": "Tyler Nguyen",
    "junior-software-developer - Template 15.pdf": "Hannah Brooks",
    "node-js-developer - Template 11.pdf": "Diego Morales",
    "nodejs-developer2 - Template 18.pdf": "Grace Kim",
    "react-developer - Template 16 .pdf": "Omar Haddad",
    "senior-software-developer - Template 16.pdf": "Rachel Stein",
    "software-developer - Template 6.pdf": "Victor Lindqvist",
}


def find_placeholder(page: fitz.Page):
    """The text line reading "First Last" (in any case or spacing), as its spans."""
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            spans = [s for s in line["spans"] if s["text"].strip()]
            text = "".join(s["text"] for s in spans)
            if text.replace(" ", "").lower() == "firstlast":
                return spans, text
    return None, None


def write_name(page: fitz.Page, spans: list[dict], original: str, name: str) -> None:
    rect = fitz.Rect()
    for s in spans:
        rect |= fitz.Rect(s["bbox"])
    big = max(spans, key=lambda s: s["size"])
    serif = any(k in big["font"] for k in ("Times", "Garamond", "Georgia"))
    font = "tibo" if serif else "hebo"  # Times-Bold or Helvetica-Bold
    color = fitz.sRGB_to_pdf(big["color"])
    baseline = big["origin"][1]

    # Each piece is (text, size): small caps become a big initial + smaller capitals
    small_caps = len({round(s["size"]) for s in spans}) > 1 and original.isupper()
    if small_caps:
        small = min(s["size"] for s in spans)
        pieces = []
        for i, word in enumerate(name.upper().split()):
            pieces += [((" " if i else "") + word[0], big["size"]), (word[1:], small)]
    else:
        pieces = [(name.upper() if original.isupper() else name, big["size"])]

    width = sum(fitz.get_text_length(t, fontname=font, fontsize=sz) for t, sz in pieces)
    centered = abs(rect.x0 + rect.width / 2 - page.rect.width / 2) < 20
    x = page.rect.width / 2 - width / 2 if centered else rect.x0

    # Remove only the placeholder's text; keep the template's images and shapes
    page.add_redact_annot(rect, fill=False)
    page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_NONE)

    # One text object (so a small-caps name extracts in order), in PDF coordinates
    page.insert_font(fontname=font)
    r, g, b = color
    ops = [f"BT {r:.3f} {g:.3f} {b:.3f} rg 1 0 0 1 {x:.2f} {page.rect.height - baseline:.2f} Tm"]
    for text, size in pieces:
        ops.append(f"/{font} {size:g} Tf ({text}) Tj")
    ops.append("ET")
    splice_after_background(page, "\n".join(ops).encode())


def splice_after_background(page: fitz.Page, text_ops: bytes) -> None:
    """Draw the name right after the template's white page background.

    These Google Docs exports start by painting the whole page white. Text
    added before that would be hidden; text added at the end would be read
    last. Here it's visible and read first, like the name on a real resume.

    After apply_redactions() the page is one outer `q ... Q` group in which
    every block sets its own coordinates, so once the background's group
    closes, the default PDF coordinate system applies again.
    """
    doc = page.parent
    xrefs = page.get_contents()
    raw = doc.xref_stream(xrefs[0])
    background = raw.find(b" re f")
    first_text = raw.find(b"BT")
    if len(xrefs) != 1 or not raw.startswith(b"q ") or not 0 < background < first_text:
        sys.exit(f"Unexpected layout in {doc.name}; not changed.")

    # Find where the background's group closes (back to depth 1, inside the outer q)
    depth, at = 0, None
    for token in re.finditer(rb"\S+", raw[:first_text]):
        depth += {b"q": 1, b"Q": -1}.get(token.group(), 0)
        if token.start() > background and depth == 1:
            at = token.end()
            break
    if at is None:
        sys.exit(f"Unexpected layout in {doc.name}; not changed.")
    doc.update_stream(xrefs[0], raw[:at] + b"\nq " + text_ops + b" Q\n" + raw[at:])


def main(dry_run: bool) -> None:
    for filename, name in NAMES.items():
        path = RESUMES_DIR / filename
        if not path.exists():
            print(f"missing   {filename}")
            continue
        doc = fitz.open(path)
        page = doc[0]
        spans, original = find_placeholder(page)
        if not spans:
            print(f"skipped   {filename} (no placeholder)")
            continue
        print(f"{'would fix' if dry_run else 'fixed':9} {filename}: {original!r} -> {name!r}")
        if dry_run:
            continue
        write_name(page, spans, original, name)
        tmp = path.with_suffix(".tmp.pdf")
        doc.save(tmp, garbage=3, deflate=True)
        doc.close()
        tmp.replace(path)


if __name__ == "__main__":
    main("--dry-run" in sys.argv[1:])
