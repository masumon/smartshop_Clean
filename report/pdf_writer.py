"""Minimal stdlib-only PDF writer (PDF 1.4, no third-party dependency).

SmartShop has no PDF library in requirements and reportlab is not
installed, so exports are produced by writing the PDF file format
directly: a catalog, a page tree, one Type1 Helvetica font and one
content stream per page, with a correct cross-reference table. The
result is a genuine, parseable PDF (verify with ``pdfinfo``) — not an
HTML/CSV file renamed to .pdf.

Limitation: Type1 Helvetica only covers Latin-1, so Bangla text and
the ৳ sign cannot be embedded without a font file. Text is therefore
sanitised to Latin-1 before writing (৳ -> "Tk", other non-Latin-1
characters -> "?"). Report titles/labels in the PDF are English;
the on-screen Bangla UI is unaffected.
"""
import re
from datetime import datetime
from pathlib import Path

_PAGE_WIDTH = 595.0    # A4
_PAGE_HEIGHT = 842.0   # A4
_MARGIN = 48.0
_TITLE_SIZE = 16.0
_HEADING_SIZE = 12.0
_BODY_SIZE = 10.0
_LEADING = 15.0        # line spacing (points)
_MAX_CHARS = 105       # approx. chars per line at 10pt Helvetica on A4


def sanitize_text(text):
    """Make ``text`` safe for a Latin-1 Type1 font.

    ৳ becomes "Tk"; anything else outside Latin-1 becomes "?".
    Control characters are dropped. Returns a plain ``str``.
    """
    if text is None:
        return ""
    text = str(text).replace("৳", "Tk ")
    text = "".join(ch for ch in text if ch == "\n" or ch == "\t" or ord(ch) >= 32)
    return text.encode("latin-1", errors="replace").decode("latin-1")


def _pdf_escape(text):
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _wrap_line(text, width=_MAX_CHARS):
    """Word-wrap one logical line to ``width`` characters."""
    text = sanitize_text(text)
    if len(text) <= width:
        return [text] if text else [""]
    words, lines, current = text.split(), [], ""
    for word in words:
        if len(word) > width:  # hard-split over-long tokens
            if current:
                lines.append(current)
                current = ""
            while len(word) > width:
                lines.append(word[:width])
                word = word[width:]
            current = word
            continue
        candidate = f"{current} {word}".strip() if current else word
        if len(candidate) <= width:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines or [""]


def _lines_for_sections(title, sections, generated_at):
    """Flatten title + sections into display lines.

    Each line is (text, size, bold). ``sections`` is a list of dicts
    with ``heading`` (optional), ``headers`` (optional list) and
    ``rows`` (list of lists) — or plain ``lines`` (list of strings).
    """
    out = [(sanitize_text(title), _TITLE_SIZE, True)]
    out.append((f"Generated: {generated_at}", _BODY_SIZE, False))
    out.append(("", _BODY_SIZE, False))
    for section in sections or []:
        heading = section.get("heading")
        if heading:
            out.append((sanitize_text(heading), _HEADING_SIZE, True))
        headers = section.get("headers") or []
        rows = section.get("rows") or []
        if headers:
            out.append((" | ".join(sanitize_text(h) for h in headers),
                        _BODY_SIZE, True))
            out.append(("-" * min(_MAX_CHARS, len(out[-1][0])), _BODY_SIZE, False))
        for row in rows:
            text = " | ".join(sanitize_text(cell) for cell in row)
            for wrapped in _wrap_line(text):
                out.append((wrapped, _BODY_SIZE, False))
        if not headers and not rows:
            for line in section.get("lines") or []:
                for wrapped in _wrap_line(line):
                    out.append((wrapped, _BODY_SIZE, False))
            if not section.get("lines"):
                out.append(("(no rows)", _BODY_SIZE, False))
        out.append(("", _BODY_SIZE, False))
    return out


def _page_content(lines):
    """Build one page content stream for ``lines``: [(text, size, bold)]."""
    parts = []
    y = _PAGE_HEIGHT - _MARGIN
    for text, size, _bold in lines:
        if not text:
            y -= _LEADING
            continue
        parts.append(
            f"BT /F1 {size:.1f} Tf 1 0 0 1 {_MARGIN:.1f} {y:.1f} Tm "
            f"({_pdf_escape(text)}) Tj ET"
        )
        y -= _LEADING
    stream = "\n".join(parts).encode("latin-1")
    return stream


def write_pdf(path, title, sections):
    """Write a real multi-page PDF.

    Args:
        path: destination file path (parent dirs are created).
        title: report title string.
        sections: list of section dicts (see :func:`_lines_for_sections`).

    Returns:
        dict with ``pages`` and ``bytes`` written.
    Raises:
        OSError on write failure.
    """
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = _lines_for_sections(title, sections, generated_at)

    lines_per_page = int((_PAGE_HEIGHT - 2 * _MARGIN) // _LEADING)
    pages = [lines[i:i + lines_per_page]
             for i in range(0, len(lines), lines_per_page)] or [[]]

    objects = []  # (obj_number, bytes) in file order

    # Object 1: catalog; 2: pages; 3: font. Page objects start at 4.
    font_obj = 3
    first_page_obj = 4
    page_obj_numbers = [first_page_obj + 2 * i for i in range(len(pages))]
    content_obj_numbers = [first_page_obj + 2 * i + 1 for i in range(len(pages))]

    kids = " ".join(f"{n} 0 R" for n in page_obj_numbers)
    objects.append((1, b"<< /Type /Catalog /Pages 2 0 R >>"))
    objects.append((2, f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>"
                    .encode("latin-1")))
    objects.append((font_obj,
                    b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
                    b"/Encoding /WinAnsiEncoding >>"))

    for page_no, (page_obj, content_obj, page_lines) in enumerate(
            zip(page_obj_numbers, content_obj_numbers, pages)):
        stream = _page_content(page_lines)
        objects.append((page_obj,
                        f"<< /Type /Page /Parent 2 0 R "
                        f"/MediaBox [0 0 {_PAGE_WIDTH:.0f} {_PAGE_HEIGHT:.0f}] "
                        f"/Resources << /Font << /F1 {font_obj} 0 R >> >> "
                        f"/Contents {content_obj} 0 R >>".encode("latin-1")))
        objects.append((content_obj,
                        b"<< /Length " + str(len(stream)).encode("ascii") +
                        b" >>\nstream\n" + stream + b"\nendstream"))

    objects.sort(key=lambda item: item[0])

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = {}
    for number, body in objects:
        offsets[number] = len(out)
        out += f"{number} 0 obj\n".encode("ascii") + body + b"\nendobj\n"

    xref_pos = len(out)
    max_obj = max(offsets)
    out += f"xref\n0 {max_obj + 1}\n".encode("ascii")
    out += b"0000000000 65535 f \n"
    for number in range(1, max_obj + 1):
        out += f"{offsets[number]:010d} 00000 n \n".encode("ascii")
    out += (f"trailer\n<< /Size {max_obj + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n").encode("ascii")

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(out))
    return {"pages": len(pages), "bytes": len(out)}
