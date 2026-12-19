"""Two-step file import: preview, then confirm.

Python checks only the file itself (size, type, encoding, header, column count). Every business rule is applied
by dbo.fn_ClassifyImport and dbo.usp_ImportDailyPrices, so SSMS and the web page behave identically.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import re
import threading
import time
import uuid
import zipfile

from .db import Db, result_sets
from .errors import ApiError

COLUMNS = ["Ticker", "TradeDate", "Open", "High", "Low", "Close", "Volume"]
ALIASES = {"symbol": "ticker", "date": "tradedate", "openprice": "open", "highprice": "high",
           "lowprice": "low", "closeprice": "close"}
LIMITS = [40, 30, 40, 40, 40, 40, 40]          # column widths of stg.PriceImport
TTL_S = 7200


def _key(header: object) -> str:
    text = re.sub(r"[\s_\-]+", "", str(header or "").replace("\ufeff", "").lower())
    return ALIASES.get(text, text)


def _table(records, max_rows: int) -> list[tuple[int, list[str]]]:
    """records yields (line number, list of cells). Returns the data rows in canonical column order."""
    iterator = iter(records)
    first = next(iterator, None)
    if first is None:
        raise ApiError(422, "FILE_EMPTY", "Tệp rỗng.")
    header = [_key(c) for c in first[1]]
    while header and not header[-1]:
        header.pop()
    wanted = [c.lower() for c in COLUMNS]
    if sorted(header) != sorted(wanted):
        missing = [c for c in COLUMNS if c.lower() not in header]
        raise ApiError(422, "FILE_HEADER", "Các cột phải đúng là " + ", ".join(COLUMNS) + "."
                       + (f" Missing: {', '.join(missing)}." if missing else " Extra or repeated columns were found."))
    order = [header.index(c) for c in wanted]
    out: list[tuple[int, list[str]]] = []
    for line, cells in iterator:
        if all(not str(c).strip() for c in cells):
            continue
        if any(str(c).strip() for c in cells[len(header):]) or len(cells) < len(header):
            raise ApiError(422, "FILE_COLUMNS", f"Dòng {line} có sai số cột.")
        values = [str(cells[i]).strip() for i in order]
        for name, value, limit in zip(COLUMNS, values, LIMITS):
            if len(value) > limit:
                raise ApiError(422, "FILE_FIELD_TOO_LONG", f"Dòng {line}: {name} dài quá {limit} ký tự.")
        out.append((line, values))
        if len(out) > max_rows:
            raise ApiError(413, "FILE_TOO_MANY_ROWS", f"Nhiều hơn {max_rows:,} dòng dữ liệu.")
    if not out:
        raise ApiError(422, "FILE_EMPTY", "Tệp có dòng tiêu đề nhưng không có dòng dữ liệu.")
    return out


def parse_csv(data: bytes, max_rows: int) -> list[tuple[int, list[str]]]:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ApiError(422, "FILE_ENCODING", "Tệp CSV phải được mã hóa UTF-8.") from exc
    if "\x00" in text:
        raise ApiError(422, "FILE_BINARY", "Đây không phải tệp CSV văn bản.")
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    try:
        return _table(((reader.line_num, row) for row in reader), max_rows)
    except csv.Error as exc:
        raise ApiError(422, "FILE_SYNTAX", "Tệp CSV không đúng định dạng.") from exc


def _cell_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, dt.datetime):
        return value.date().isoformat() if value.time() == dt.time() else value.isoformat()
    if isinstance(value, dt.date):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def parse_xlsx(data: bytes, max_rows: int) -> list[tuple[int, list[str]]]:
    """First worksheet only, read-only. Formulas are not evaluated; their cached values are used."""
    from openpyxl import load_workbook
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(i.file_size for i in archive.infolist()) > 100 * 1024 * 1024:
                raise ApiError(413, "FILE_TOO_LARGE", "Tệp Excel giải nén vượt quá 100 MB.")
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except ApiError:
        raise
    except Exception as exc:  # noqa: BLE001 - any malformed workbook
        raise ApiError(422, "FILE_XLSX", "Không đọc được tệp Excel.") from exc
    try:
        sheet = book.worksheets[0]
        return _table(((n, [_cell_text(c) for c in row]) for n, row in enumerate(sheet.iter_rows(values_only=True), 1)), max_rows)
    finally:
        book.close()


def parse_file(name: str, data: bytes, max_bytes: int, max_rows: int) -> list[tuple[int, list[str]]]:
    if not data:
        raise ApiError(422, "FILE_EMPTY", "Tệp rỗng.")
    if len(data) > max_bytes:
        raise ApiError(413, "FILE_TOO_LARGE", f"Tệp lớn hơn {max_bytes // (1024 * 1024)} MB.")
    suffix = name.lower().rsplit(".", 1)[-1]
    if suffix == "csv":
        return parse_csv(data, max_rows)
    if suffix == "xlsx":
        return parse_xlsx(data, max_rows)
    raise ApiError(415, "FILE_TYPE", "Hãy chọn tệp .csv hoặc .xlsx.")


class Imports:
    """Previews waiting for confirmation. The staged rows live in SQL Server; this only remembers the file."""

    def __init__(self, db: Db):
        self.db = db
        self._pending: dict[str, dict] = {}
        self._lock = threading.Lock()

    def preview(self, dataset_id: int, name: str, data: bytes, rows: list[tuple[int, list[str]]]) -> dict:
        token = str(uuid.uuid4())
        clean = re.sub(r"[^\w.\- ]", "_", name.replace("\\", "/").split("/")[-1])[:180] or "upload"
        with self.db.session("operator") as conn:
            cur = conn.cursor()
            cur.execute("DELETE FROM stg.PriceImport WHERE StagedAt < DATEADD(hour, -2, SYSUTCDATETIME())")
            cur.fast_executemany = True
            cur.executemany("INSERT stg.PriceImport(StageKey, RowNumber, Ticker, TradeDate, OpenPrice, HighPrice, LowPrice, ClosePrice, Volume) "
                            "VALUES (?,?,?,?,?,?,?,?,?)", [(token, line, *values) for line, values in rows])
            cur = conn.cursor()
            cur.execute("SELECT RowNumber, TradeDate, OpenPrice, HighPrice, LowPrice, ClosePrice, Volume, ReasonCode, Disposition, RawRecord "
                        "FROM dbo.fn_ClassifyImport(?, ?) ORDER BY CASE Disposition WHEN 'REJECT' THEN 0 WHEN 'FLAG' THEN 1 ELSE 2 END, RowNumber",
                        dataset_id, token)
            classified = result_sets(cur)[0]
        counts = {k: 0 for k in ("INSERT", "DUPLICATE", "FLAG", "REJECT")}
        for row in classified:
            counts[row["Disposition"]] += 1
        sha = hashlib.sha256(data).hexdigest()
        already = self.db.one("SELECT BatchId FROM ops.ImportBatch WHERE DatasetId = ? AND ContentSha256 = ? "
                              "AND Status = 'LOADED' AND Channel = 'FILE_UPLOAD'", (dataset_id, sha))
        with self._lock:
            now = time.time()
            self._pending = {k: v for k, v in self._pending.items() if now - v["created"] < TTL_S}
            self._pending[token] = {"dataset_id": dataset_id, "name": clean, "sha": sha, "created": now}
        return {"token": token, "file_name": clean, "sha256": sha, "total": len(classified), "counts": counts,
                "already_imported_batch": already["BatchId"] if already else None, "rows": classified[:500]}

    def confirm(self, token: str, on_reject: str) -> dict:
        if on_reject not in ("ABORT", "SKIP"):
            raise ApiError(422, "VALIDATION_ERROR", "on_reject phải là ABORT hoặc SKIP.")
        with self._lock:
            pending = self._pending.pop(token, None)
        if pending is None:
            raise ApiError(404, "PREVIEW_NOT_FOUND", "Bản xem trước đã hết hạn hoặc đã được xác nhận. Hãy tải tệp lên lại.")
        try:
            batch = self.db.query("operator",
                "EXEC dbo.usp_ImportDailyPrices @DatasetId=?, @StageKey=?, @Channel='FILE_UPLOAD', @SourceLabel=?, @ContentSha256=?, @OnReject=?",
                (pending["dataset_id"], token, pending["name"], pending["sha"], on_reject))[0]
        finally:
            with self.db.session("operator") as conn:
                conn.execute("DELETE FROM stg.PriceImport WHERE StageKey = ?", token)
        return batch
