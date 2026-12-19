"""CSV, XLSX and JSON export. Text that a spreadsheet would treat as a formula is neutralised."""
from __future__ import annotations

import csv
import io
import json
import re
from datetime import datetime

from fastapi.responses import Response

from .errors import ApiError

FORMATS = ("csv", "xlsx", "json")
MAX_ROWS = 200_000
_DANGEROUS = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(value):
    """Prefix an apostrophe to text that starts like a formula. Numbers are never changed."""
    if isinstance(value, str) and value.startswith(_DANGEROUS):
        return "'" + value
    return value


def to_csv(rows: list[dict], columns: list[str]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(columns)
    for row in rows:
        writer.writerow(["" if row.get(c) is None else safe_cell(row.get(c)) for c in columns])
    return b"\xef\xbb\xbf" + buffer.getvalue().encode("utf-8")      # BOM so Excel reads Vietnamese text


def to_xlsx(rows: list[dict], columns: list[str], sheet: str = "export") -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter

    book = Workbook()
    ws = book.active
    ws.title = re.sub(r"[\[\]:*?/\\]", "_", sheet)[:31] or "export"
    ws.append(columns)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for row in rows:
        ws.append([safe_cell(row.get(c)) for c in columns])
    ws.freeze_panes = "A2"
    for i, name in enumerate(columns, 1):
        longest = max([len(name), *(len(str(r.get(name) or "")) for r in rows[:200])])
        ws.column_dimensions[get_column_letter(i)].width = min(max(longest + 2, 10), 60)
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def download(rows: list[dict], fmt: str, name: str, columns: list[str] | None = None) -> Response:
    if fmt not in FORMATS:
        raise ApiError(422, "VALIDATION_ERROR", "Định dạng phải là csv, xlsx hoặc json.")
    if len(rows) > MAX_ROWS:
        raise ApiError(413, "EXPORT_TOO_LARGE", f"Vượt quá {MAX_ROWS:,} dòng. Hãy thu hẹp bộ lọc rồi xuất lại.")
    columns = columns or (list(rows[0]) if rows else [])
    stem = re.sub(r"[^A-Za-z0-9_.-]+", "_", name)[:80] or "export"
    filename = f"marketlab_{stem}_{datetime.now():%Y%m%d_%H%M%S}.{fmt}"
    headers = {"Content-Disposition": f'attachment; filename="{filename}"', "X-Row-Count": str(len(rows))}
    if fmt == "csv":
        return Response(to_csv(rows, columns), media_type="text/csv; charset=utf-8", headers=headers)
    if fmt == "xlsx":
        return Response(to_xlsx(rows, columns, stem),
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers=headers)
    body = json.dumps({"exported_at": datetime.now().isoformat(timespec="seconds"), "row_count": len(rows), "rows": rows},
                      ensure_ascii=False, indent=1, default=str)
    return Response(body, media_type="application/json", headers=headers)
