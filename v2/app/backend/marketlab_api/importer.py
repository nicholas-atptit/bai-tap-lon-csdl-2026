"""CSV upload -> staging -> dbo.usp_ImportDailyPrices.
Only STRUCTURAL checks happen here (size, encoding, header, column count, field length). Every business rule (ticker/date/number/OHLC/trading-day/
conflict/duplicate/SHA-256) is enforced by the SQL procedure so the same rules apply when the procedure is run directly in SSMS."""
from __future__ import annotations
import csv
import hashlib
import io
import re
import uuid

import pyodbc

from .db import Db
from .errors import ApiError, translate

REQUIRED = ("ticker", "tradedate", "open", "high", "low", "close", "volume")
ALIASES = {"symbol": "ticker", "date": "tradedate", "openprice": "open", "highprice": "high", "lowprice": "low", "closeprice": "close"}
MAXLEN = {"ticker": 40, "tradedate": 30, "open": 40, "high": 40, "low": 40, "close": 40, "volume": 40}   # = stg.DailyPriceImport column widths

def _norm(h: str) -> str:
    k = re.sub(r"[\s_\-]+", "", (h or "").lower().lstrip("\ufeff"))
    return ALIASES.get(k, k)

def parse_csv(data: bytes, max_bytes: int, max_rows: int) -> list[tuple[int, list[str]]]:
    """Return [(file_line_number, [ticker,tradedate,open,high,low,close,volume])]. Raises ApiError(422) with the first structural problem."""
    if len(data) == 0:
        raise ApiError(422, "CSV_EMPTY", "File rong.")
    if len(data) > max_bytes:
        raise ApiError(413, "CSV_TOO_LARGE", f"File lon hon {max_bytes // (1024 * 1024)} MiB.")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        raise ApiError(422, "CSV_ENCODING", "File phai ma hoa UTF-8.") from e
    if "\x00" in text:
        raise ApiError(422, "CSV_BINARY", "File co byte NUL, khong phai CSV van ban.")
    try:
        return _records(csv.reader(io.StringIO(text, newline=""), strict=True), max_rows)
    except csv.Error as e:
        raise ApiError(422, "CSV_SYNTAX", "CSV khong hop le.") from e

def _records(rd, max_rows):
    try:
        header = next(rd)
    except StopIteration:
        raise ApiError(422, "CSV_EMPTY", "File rong.")
    cols = [_norm(h) for h in header]
    missing = [c for c in REQUIRED if c not in cols]
    if missing or len(set(cols)) != len(cols) or len(cols) != len(REQUIRED):
        raise ApiError(422, "CSV_HEADER", f"Thieu, thua hoac trung cot: {', '.join(missing) or 'trung ten cot'}. Can: Ticker,TradeDate,Open,High,Low,Close,Volume.")
    idx = [cols.index(c) for c in REQUIRED]
    out: list[tuple[int, list[str]]] = []
    for rec in rd:
        line = rd.line_num
        if not rec or all(not x.strip() for x in rec):
            continue
        if len(rec) != len(cols):
            raise ApiError(422, "CSV_COLUMNS", f"Dong {line}: {len(rec)} cot, can {len(cols)}.")
        vals = [rec[i] for i in idx]
        for name, v in zip(REQUIRED, vals):
            if len(v.encode("utf-16-le")) > 2 * MAXLEN[name]:
                raise ApiError(422, "CSV_FIELD_TOO_LONG", f"Dong {line}: cot {name} dai hon {MAXLEN[name]} ky tu.")
        out.append((line, vals))
        if len(out) > max_rows:
            raise ApiError(413, "CSV_TOO_MANY_ROWS", f"Qua {max_rows} dong du lieu.")
    if not out:
        raise ApiError(422, "CSV_EMPTY", "File khong co dong du lieu.")
    return out

def import_csv(db: Db, dataset_id: int, filename: str, data: bytes, on_reject: str, max_bytes: int, max_rows: int) -> dict:
    if on_reject not in ("ABORT", "SKIP"):
        raise ApiError(422, "VALIDATION_ERROR", "on_reject phai la ABORT hoac SKIP.")
    rows = parse_csv(data, max_bytes, max_rows)
    sha = hashlib.sha256(data).hexdigest()                       # computed HERE from the received bytes; the client cannot declare it
    label = re.sub(r"[^\w.\- ]", "_", filename.replace("\\", "/").split("/")[-1])[:180] or "upload.csv"
    key = str(uuid.uuid4())
    # A concurrent retry can have identical bytes but a different ledger outcome.
    label = f"{label[:75]} [{key}]"
    with db.session("operator") as c:
        cur = c.cursor()
        try:
            cur.fast_executemany = True
            cur.executemany("INSERT stg.DailyPriceImport(StageKey,RowNumber,Ticker,TradeDate,OpenPrice,HighPrice,LowPrice,ClosePrice,Volume) VALUES(?,?,?,?,?,?,?,?,?)",
                            [(key, ln, *v) for ln, v in rows])
            err = None
            try:
                cur.execute("EXEC dbo.usp_ImportDailyPrices @DatasetId=?,@StageKey=?,@SourceLabel=?,@SourceSha256=?,@OnReject=?", dataset_id, key, label, sha, on_reject)
                while cur.nextset():
                    pass
            except pyodbc.Error as e:
                err = translate(e)
            batch = c.cursor().execute("SELECT TOP(1) BatchId,Status,RowsReceived,RowsAccepted,RowsAlreadyPresent,RowsRejected,SourceSha256,FailureReason FROM api.vw_ImportBatch "
                                       "WHERE DatasetId=? AND SourceSha256=? AND SourceLabel=? ORDER BY BatchId DESC", dataset_id, sha, label).fetchone()
            info = None if batch is None else {"batch_id": batch[0], "status": batch[1], "rows_received": batch[2], "rows_accepted": batch[3],
                                               "rows_already_present": batch[4], "rows_rejected": batch[5], "sha256": batch[6], "failure_reason": batch[7]}
            if err is not None:
                if err.code in ("SQL_51053", "SQL_51052") and info is not None:
                    err.extra = {"batch": info}
                raise err
            if info is None or info["status"] != "CLOSED":
                raise ApiError(500, "LEDGER_MISMATCH", "Khong xac minh duoc so cai.")
            return {"batch": info, "label": label}
        except pyodbc.Error as e:
            raise translate(e) from e
        finally:
            try:                                                  # failed loads leave their staged rows behind by design: always clean up
                c.cursor().execute("IF XACT_STATE() <> 0 ROLLBACK TRANSACTION; DELETE stg.DailyPriceImport WHERE StageKey=?", key)
            except pyodbc.Error as e:
                raise translate(e) from e
