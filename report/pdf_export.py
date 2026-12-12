"""Real PDF export (Step 6) — stdlib-only, via :mod:`report.pdf_writer`.

Produces a genuine PDF file (PDF 1.4, parseable by any PDF reader;
verify with ``pdfinfo``). No third-party library is used because
reportlab is not in requirements and not installed.

Accepted ``data`` shapes:
  * list of dicts — one table, headers taken from the first row's keys.
  * list of lists — first row is the header row.
  * dict with ``title`` / ``headers`` / ``rows`` — a single table.
  * dict with ``title`` / ``sections`` — multiple titled tables, each
    a dict with ``heading`` / ``headers`` / ``rows``.

Returns ``{'success': True, 'status': 'ok', 'path', 'pages', 'bytes'}``
on success, or ``{'success': False, 'status': 'error', ...}`` on failure
— never a fake success.
"""
import logging
from pathlib import Path

from report.pdf_writer import sanitize_text, write_pdf

logger = logging.getLogger(__name__)


def _normalize(data, title):
    """Normalise the accepted shapes into (title, sections)."""
    sections = []
    if isinstance(data, dict) and "sections" in data:
        title = data.get("title") or title
        for section in data["sections"]:
            sections.append({
                "heading": section.get("heading"),
                "headers": section.get("headers") or [],
                "rows": [[cell for cell in row]
                         for row in section.get("rows") or []],
                "lines": section.get("lines") or [],
            })
        return title, sections
    if isinstance(data, dict) and ("headers" in data or "rows" in data):
        return data.get("title") or title, [{
            "heading": None,
            "headers": data.get("headers") or [],
            "rows": [[cell for cell in row] for row in data.get("rows") or []],
        }]
    rows = data or []
    if rows and isinstance(rows[0], dict):
        headers = list(rows[0].keys())
        table = [[row.get(h, "") for h in headers] for row in rows]
        return title, [{"heading": None, "headers": headers, "rows": table}]
    if rows and isinstance(rows[0], (list, tuple)):
        return title, [{"heading": None,
                        "headers": list(rows[0]),
                        "rows": [list(r) for r in rows[1:]]}]
    return title, [{"heading": None, "headers": [], "rows": [],
                    "lines": ["(no rows)"]}]


def _format_cell(value):
    if value is None:
        return ""
    if isinstance(value, float):
        return f"{value:,.2f}"
    return sanitize_text(value)


def export_to_pdf(data, filename, title="SmartShop Report"):
    """Export ``data`` to a real PDF file at ``filename``.

    The file extension is forced to ``.pdf``. On success returns
    ``{'success': True, 'status': 'ok', 'path': str, 'pages': int,
    'bytes': int}``; on failure ``{'success': False, 'status': 'error',
    'message': str}``.
    """
    try:
        path = Path(filename)
        if path.suffix.lower() != ".pdf":
            path = path.with_suffix(".pdf")
        report_title, sections = _normalize(data, title)
        for section in sections:
            section["headers"] = [_format_cell(h) for h in section.get("headers") or []]
            section["rows"] = [[_format_cell(c) for c in row]
                               for row in section.get("rows") or []]
        result = write_pdf(path, report_title, sections)
        logger.info("PDF exported: %s (%d pages, %d bytes)",
                    path, result["pages"], result["bytes"])
        return {"success": True, "status": "ok", "path": str(path),
                "pages": result["pages"], "bytes": result["bytes"]}
    except Exception as exc:  # never claim success on failure
        logger.error("PDF export failed: %s", exc)
        return {"success": False, "status": "error",
                "message": f"PDF export failed: {exc}"}
