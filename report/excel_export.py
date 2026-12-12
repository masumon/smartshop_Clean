"""Real Excel export (Step 6) — via openpyxl (already installed).

Produces a genuine .xlsx workbook (a ZIP of XML parts, readable by
Excel/LibreOffice and by openpyxl's ``load_workbook``) — never a CSV
renamed to .xlsx.

Accepted ``data`` shapes:
  * list of dicts — one sheet ("Report"), headers from the first row.
  * list of lists — first row is the header row.
  * dict with ``title`` / ``headers`` / ``rows`` — a single sheet.
  * dict with ``title`` / ``sheets`` — ``{sheet_name: rows}`` where each
    value is a list of dicts or a list of lists (first row = headers).

If openpyxl is not importable, returns an honest
``{'success': False, 'status': 'library_missing', ...}`` — never a
fake file claiming success.
"""
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

try:
    from openpyxl import Workbook
    from openpyxl.styles import Font
    _OPENPYXL_AVAILABLE = True
except ImportError:  # pragma: no cover - environment dependent
    Workbook = None
    Font = None
    _OPENPYXL_AVAILABLE = False


def _table_to_rows(table):
    """list-of-dicts or list-of-lists -> (headers, rows)."""
    table = table or []
    if table and isinstance(table[0], dict):
        headers = list(table[0].keys())
        return headers, [[row.get(h) for h in headers] for row in table]
    if table and isinstance(table[0], (list, tuple)):
        return list(table[0]), [list(r) for r in table[1:]]
    return [], []


def _normalize(data, title):
    """Normalise the accepted shapes into (title, {sheet: (headers, rows)})."""
    if isinstance(data, dict) and "sheets" in data:
        sheets = {}
        for name, table in (data.get("sheets") or {}).items():
            sheets[str(name)] = _table_to_rows(table)
        return data.get("title") or title, sheets
    if isinstance(data, dict) and ("headers" in data or "rows" in data):
        headers = data.get("headers") or []
        rows = [list(r) for r in data.get("rows") or []]
        return data.get("title") or title, {"Report": (headers, rows)}
    headers, rows = _table_to_rows(data)
    return title, {"Report": (headers, rows)}


def _write_sheet(workbook, name, headers, rows):
    sheet = workbook.create_sheet(title=name[:31] or "Report")
    bold = Font(bold=True)
    if headers:
        sheet.append([str(h) for h in headers])
        for cell in sheet[1]:
            cell.font = bold
        sheet.freeze_panes = "A2"
    for row in rows:
        sheet.append(list(row))
    # Readable column widths (capped; content is real data, not truncated).
    for column in sheet.columns:
        width = 0
        for cell in column:
            value = "" if cell.value is None else str(cell.value)
            width = max(width, len(value))
        sheet.column_dimensions[column[0].column_letter].width = min(max(width + 2, 10), 50)
    return sheet


def export_to_excel(data, filename, title="SmartShop Report"):
    """Export ``data`` to a real .xlsx file at ``filename``.

    Returns ``{'success': True, 'status': 'ok', 'path': str,
    'sheets': [names], 'rows': int}`` on success. If openpyxl is
    unavailable returns ``{'success': False, 'status':
    'library_missing', ...}`` and writes nothing. On any other failure
    returns ``{'success': False, 'status': 'error', ...}``.
    """
    if not _OPENPYXL_AVAILABLE:
        return {"success": False, "status": "library_missing",
                "message": "Excel export unavailable: openpyxl is not "
                           "installed (connection pending / library missing)"}
    try:
        path = Path(filename)
        if path.suffix.lower() != ".xlsx":
            path = path.with_suffix(".xlsx")
        path.parent.mkdir(parents=True, exist_ok=True)
        report_title, sheets = _normalize(data, title)
        workbook = Workbook()
        workbook.remove(workbook.active)  # drop the default blank sheet
        total_rows = 0
        for name, (headers, rows) in sheets.items():
            _write_sheet(workbook, name, headers, rows)
            total_rows += len(rows)
        if not sheets:  # empty input still yields a real, empty workbook
            _write_sheet(workbook, "Report", [], [])
        workbook.properties.title = report_title
        workbook.save(path)
        logger.info("Excel exported: %s (%d sheets, %d rows)",
                    path, len(sheets) or 1, total_rows)
        return {"success": True, "status": "ok", "path": str(path),
                "sheets": list(sheets) or ["Report"], "rows": total_rows}
    except Exception as exc:  # never claim success on failure
        logger.error("Excel export failed: %s", exc)
        return {"success": False, "status": "error",
                "message": f"Excel export failed: {exc}"}
