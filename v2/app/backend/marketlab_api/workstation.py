"""Workstation API: database explorer, query library, procedures, functions, views, synchronization,
integrity demonstrations, two-step import and export.

Every number comes from a SQL object in schema [app] (or the verified [api]/[dbo] layer). This module
validates input, picks the least-privilege database role and shapes JSON. It never accepts SQL text from
a client and never recomputes a database calculation in Python.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import time
import uuid
from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, File, Form, Query, Response, UploadFile
from starlette.concurrency import run_in_threadpool

from .config import Settings
from .db import Db
from .errors import ApiError
from .importer import parse_csv
from .marketdata import sync_market

EXPORT_FORMATS = ("csv", "xlsx", "json")
IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")
FUNC_ALLOWED = {"dbo.fn_CalculateReturn", "dbo.fn_CheckPredictionDirection", "dbo.fn_IndexMembersAsOf",
                "dbo.fn_PredictionEvaluation", "dbo.fn_ModelPerformance", "app.fn_MarketInstruments",
                "app.fn_PriceHistory", "app.fn_MarketBreadth"}
INTEGRITY_CASES = ("PK", "FK", "UNIQUE", "NOTNULL", "CHECK", "DEFAULT", "COMMIT", "ROLLBACK")
SORTS = {"ticker": "Ticker", "rows": "PriceRows", "last": "LastSessionDate", "change": "ChangePct"}


def _lift(sets: list[list[dict]], idx: int) -> list[dict]:
    return sets[idx] if len(sets) > idx else []


def _xlsx_safe(v):
    """Neutralise spreadsheet formula injection: a text cell starting with = + - @ is written as text."""
    if v is None:
        return None
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@") and len(v) > 1:
        return "'" + v
    return v


def xlsx_to_csv_bytes(data: bytes) -> bytes:
    """Convert the first worksheet of an .xlsx file to CSV text so the CSV validator can inspect it."""
    from openpyxl import load_workbook
    try:
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001 - malformed workbook
        raise ApiError(422, "XLSX_INVALID", "The workbook could not be read.") from exc
    ws = wb.worksheets[0]
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    for row in ws.iter_rows(values_only=True):
        writer.writerow(["" if c is None else c for c in row])
    wb.close()
    return out.getvalue().encode("utf-8")


def build_router(db: Db, cfg: Settings) -> APIRouter:
    api = APIRouter(prefix="/v1/workstation", tags=["workstation"])

    def ident(name: str) -> str:
        if not IDENT.match(name):
            raise ApiError(422, "VALIDATION_ERROR", "Invalid identifier.")
        return name

    # ------------------------------------------------------------------ dashboard / worker
    @api.get("/dashboard")
    def dashboard():
        return db.one("reader", "SELECT * FROM app.vw_Dashboard") or {}

    @api.get("/worker")
    def worker():
        return {"items": db.query("reader", "SELECT * FROM app.vw_WorkerStatus ORDER BY WorkerName")}

    # ------------------------------------------------------------------ market data explorer
    @api.get("/market/instruments")
    def instruments(dataset_id: Annotated[int, Query(ge=1)],
                    q: Annotated[str | None, Query(max_length=40)] = None,
                    sort: Annotated[str, Query(pattern="^(ticker|rows|last|change)$")] = "ticker",
                    desc: bool = False,
                    limit: Annotated[int, Query(ge=1, le=200)] = 50,
                    offset: Annotated[int, Query(ge=0, le=2147483647)] = 0):
        col = SORTS[sort]
        order = f"{col} {'DESC' if desc else 'ASC'}" + ("" if col == "Ticker" else ", Ticker ASC")
        where, params = "", [dataset_id]
        if q:
            where = "WHERE (Ticker LIKE ? ESCAPE '\\' OR CompanyName LIKE ? ESCAPE '\\')"
            like = "%" + re.sub(r"([\\%_\[\]])", r"\\\1", q) + "%"
            params += [like, like]
        total = db.one("reader", f"SELECT COUNT(*) AS n FROM app.fn_MarketInstruments(?) {where}",
                       tuple(params))["n"]
        items = db.query("reader", f"SELECT * FROM app.fn_MarketInstruments(?) {where} ORDER BY {order} "
                                   "OFFSET ? ROWS FETCH NEXT ? ROWS ONLY", tuple(params + [offset, limit]))
        return {"total": total, "limit": limit, "offset": offset, "items": items}

    @api.get("/market/history")
    def history(dataset_id: Annotated[int, Query(ge=1)],
                ticker: Annotated[str, Query(min_length=1, max_length=20)],
                frm: Annotated[date | None, Query(alias="from")] = None,
                to: date | None = None):
        if frm and to and frm > to:
            raise ApiError(422, "VALIDATION_ERROR", "'from' must not be after 'to'.")
        rows = db.query("reader",
                        "SELECT * FROM app.fn_PriceHistory(?,?) WHERE (? IS NULL OR TradeDate>=?) "
                        "AND (? IS NULL OR TradeDate<=?) ORDER BY TradeDate",
                        (dataset_id, ticker.upper(), frm, frm, to, to))
        return {"dataset_id": dataset_id, "ticker": ticker.upper(), "items": rows, "count": len(rows)}

    @api.get("/market/breadth")
    def breadth(dataset_id: Annotated[int, Query(ge=1)],
                days: Annotated[int, Query(ge=1, le=2000)] = 400):
        return {"items": db.query("reader", "SELECT TOP(?) * FROM app.fn_MarketBreadth(?) ORDER BY TradeDate DESC",
                                  (days, dataset_id))}

    # ------------------------------------------------------------------ database explorer
    @api.get("/db/tables")
    def tables():
        return {"items": db.query("reader", "SELECT * FROM app.vw_TableCatalog WHERE SchemaName IN('dbo','app') "
                                            "ORDER BY SchemaName,TableName")}

    @api.get("/db/tables/{schema}/{table}/columns")
    def columns(schema: str, table: str):
        s, t = ident(schema), ident(table)
        rows = db.query("reader", "SELECT * FROM app.vw_ColumnCatalog WHERE SchemaName=? AND TableName=? "
                                   "ORDER BY OrdinalPosition", (s, t))
        if not rows:
            raise ApiError(404, "TABLE_NOT_FOUND", "Table not found in the catalogue.")
        return {"schema": s, "table": t, "items": rows}

    @api.get("/db/tables/{schema}/{table}/rows")
    def rows(schema: str, table: str,
             offset: Annotated[int, Query(ge=0, le=2147483647)] = 0,
             limit: Annotated[int, Query(ge=1, le=200)] = 50,
             search: Annotated[str | None, Query(max_length=200)] = None,
             sort: Annotated[str | None, Query(max_length=128)] = None,
             sort_desc: bool = False):
        s, t = ident(schema), ident(table)
        if sort is not None:
            ident(sort)
        sets = db.query_sets("reader",
                             "EXEC app.usp_BrowseTable @SchemaName=?,@TableName=?,@Offset=?,@Limit=?,"
                             "@Search=?,@SortColumn=?,@SortDesc=?",
                             (s, t, offset, limit, search or None, sort or None, 1 if sort_desc else 0))
        data = _lift(sets, 0)
        total = sets[1][0]["TotalRows"] if len(sets) > 1 and sets[1] else len(data)
        return {"schema": s, "table": t, "total": total, "limit": limit, "offset": offset, "items": data}

    @api.get("/db/constraints")
    def constraints(schema: str | None = None, table: str | None = None):
        return {"items": db.query("reader",
                                  "SELECT * FROM app.vw_ConstraintCatalog WHERE (? IS NULL OR SchemaName=?) "
                                  "AND (? IS NULL OR TableName=?) ORDER BY TableName,ConstraintType,ConstraintName",
                                  (schema, schema, table, table))}

    @api.get("/db/indexes")
    def indexes(table: str | None = None):
        return {"items": db.query("reader", "SELECT * FROM app.vw_IndexCatalog WHERE (? IS NULL OR TableName=?) "
                                            "ORDER BY TableName,IndexName", (table, table))}

    @api.get("/db/relationships")
    def relationships():
        return {"items": db.query("reader", "SELECT * FROM app.vw_RelationshipCatalog ORDER BY ParentTable,ForeignKeyName")}

    @api.get("/db/objects")
    def objects(kind: Annotated[str, Query(pattern="^(view|procedure|function)$")] = "view"):
        col = {"view": "IsView", "procedure": "IsProcedure", "function": "IsFunction"}[kind]
        return {"items": db.query("reader",
                                  "SELECT SchemaName,ObjectName,ObjectType,CreatedAt,ModifiedAt FROM app.vw_ObjectCatalog "
                                  f"WHERE {col}=1 ORDER BY SchemaName,ObjectName")}

    @api.get("/db/objects/{schema}/{name}/definition")
    def definition(schema: str, name: str):
        s, n = ident(schema), ident(name)
        row = db.one("reader", "SELECT SchemaName,ObjectName,ObjectType,Definition FROM app.vw_ObjectCatalog "
                               "WHERE SchemaName=? AND ObjectName=?", (s, n))
        if row is None:
            raise ApiError(404, "OBJECT_NOT_FOUND", "Object not found in the catalogue.")
        return row

    # ------------------------------------------------------------------ SQL query library
    @api.get("/query-library")
    def library():
        return {"items": db.query("reader", "SELECT QueryId,Category,Title,Objective,Concepts,SqlText,ParamsJson,"
                                            "SourceRef,SortOrder FROM app.vw_QueryLibrary ORDER BY SortOrder")}

    @api.post("/query-library/{query_id}/run")
    def run_library(query_id: str, payload: dict):
        qid = query_id.strip().upper()[:10]
        if not re.match(r"^W[0-9]{2}$", qid):
            raise ApiError(422, "VALIDATION_ERROR", "Invalid query id.")
        params = payload.get("params") or {}
        if not isinstance(params, dict):
            raise ApiError(422, "VALIDATION_ERROR", "params must be an object.")
        clean = {str(k): str(v) for k, v in params.items() if v not in (None, "")}
        max_rows = min(int(payload.get("max_rows") or 500), 20000)
        t0 = time.perf_counter()
        sets = db.query_sets("reader", "EXEC app.usp_RunLibraryQuery @QueryId=?,@ParamsJson=?,@MaxRows=?",
                             (qid, json.dumps(clean), max_rows))
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
        rows = _lift(sets, 0)
        return {"query_id": qid, "row_count": len(rows), "columns": list(rows[0].keys()) if rows else [],
                "items": rows, "elapsed_ms": elapsed_ms, "params": clean, "max_rows": max_rows}

    # ------------------------------------------------------------------ stored procedures
    @api.get("/procedures")
    def procedures():
        return {"items": db.query("reader", "SELECT * FROM app.vw_ProcedureCatalog ORDER BY SortOrder")}

    @api.post("/procedures/compare-stocks")
    def compare_stocks(payload: dict):
        dataset_id = int(payload.get("dataset_id") or 0)
        tickers = str(payload.get("tickers") or "").strip().upper()
        if dataset_id < 1 or not tickers:
            raise ApiError(422, "VALIDATION_ERROR", "dataset_id and tickers are required.")
        parts = [t.strip() for t in tickers.split(",")]
        if len(tickers) > 100 or any(not re.match(r"^[A-Z0-9._-]{1,20}$", t) for t in parts):
            raise ApiError(422, "VALIDATION_ERROR", "tickers must be a comma-separated list of tickers.")
        t0 = time.perf_counter()
        sets = db.query_sets("reader", "EXEC api.usp_CompareStocks @DatasetId=?,@Tickers=?,@FromDate=?,@ToDate=?",
                             (dataset_id, tickers, payload.get("from") or None, payload.get("to") or None))
        return {"summary": _lift(sets, 0), "items": _lift(sets, 1),
                "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2)}

    # ------------------------------------------------------------------ user-defined functions
    @api.get("/functions")
    def functions():
        return {"items": db.query("reader", "SELECT * FROM app.vw_FunctionCatalog ORDER BY SortOrder")}

    @api.post("/functions/{name}/evaluate")
    def evaluate(name: str, payload: dict):
        if name not in FUNC_ALLOWED:
            raise ApiError(404, "FUNCTION_NOT_FOUND", "Function is not exposed by the workstation.")
        args = payload.get("args") or {}
        if not isinstance(args, dict):
            raise ApiError(422, "VALIDATION_ERROR", "args must be an object.")
        payload_json = json.dumps({str(k): str(v) for k, v in args.items() if v not in (None, "")})
        t0 = time.perf_counter()
        row = db.one("reader", "EXEC app.usp_EvaluateFunction @FunctionName=?,@ArgsJson=?", (name, payload_json))
        return {"function": name, "args": args, "result": (row or {}).get("ScalarResult"),
                "note": (row or {}).get("Note"), "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2)}

    # ------------------------------------------------------------------ views and reports
    @api.get("/views")
    def views():
        return {"items": db.query("reader", "SELECT ViewName,Title,Purpose,SupportsDatasetFilter,SortOrder "
                                            "FROM app.vw_ViewCatalog ORDER BY SortOrder")}

    @api.get("/views/{name}/definition")
    def view_definition(name: str):
        row = db.one("reader", "SELECT ViewName,Definition FROM app.vw_ViewCatalog WHERE ViewName=?", (name,))
        if row is None:
            raise ApiError(404, "VIEW_NOT_FOUND", "View is not exposed by the workstation.")
        return row

    @api.get("/views/{name}/preview")
    def view_preview(name: str,
                     offset: Annotated[int, Query(ge=0, le=2147483647)] = 0,
                     limit: Annotated[int, Query(ge=1, le=200)] = 50,
                     dataset_id: Annotated[int | None, Query(ge=1)] = None):
        sets = db.query_sets("reader", "EXEC app.usp_PreviewView @ViewName=?,@Offset=?,@Limit=?,@DatasetId=?",
                             (name, offset, limit, dataset_id))
        data = _lift(sets, 0)
        total = sets[1][0]["TotalRows"] if len(sets) > 1 and sets[1] else len(data)
        return {"view": name, "total": total, "limit": limit, "offset": offset, "items": data,
                "columns": list(data[0].keys()) if data else []}

    # ------------------------------------------------------------------ data synchronization
    @api.get("/sync/status")
    def sync_status():
        return {"items": db.query("reader", "SELECT * FROM app.vw_SyncStatus ORDER BY DatasetId")}

    @api.get("/sync/runs")
    def sync_runs(limit: Annotated[int, Query(ge=1, le=200)] = 25):
        return {"items": db.query("reader", "SELECT TOP(?) * FROM app.vw_SyncRun ORDER BY SyncRunId DESC", (limit,))}

    @api.post("/sync/now")
    async def sync_now(payload: dict | None = None):
        mode = (payload or {}).get("mode") or "MANUAL"
        if mode not in ("MANUAL", "BACKFILL"):
            raise ApiError(422, "VALIDATION_ERROR", "mode must be MANUAL or BACKFILL.")
        return await run_in_threadpool(sync_market, db, cfg, mode)

    @api.post("/sync/settings")
    def sync_settings(payload: dict):
        dataset_id = int(payload.get("dataset_id") or 0)
        interval = int(payload.get("interval_minutes") or 60)
        auto = 1 if payload.get("auto_enabled", True) else 0
        backfill = payload.get("backfill_start_date") or "2024-01-01"
        rows = db.query("operator",
                        "EXEC app.usp_SetSyncSettings @DatasetId=?,@AutoEnabled=?,@IntervalMinutes=?,@BackfillStartDate=?",
                        (dataset_id, auto, interval, backfill))
        return {"settings": rows[0] if rows else None}

    # ------------------------------------------------------------------ integrity and transactions
    @api.post("/integrity/{case}")
    def integrity(case: str):
        c = case.strip().upper()
        if c not in INTEGRITY_CASES:
            raise ApiError(422, "VALIDATION_ERROR", "Unknown integrity demonstration.")
        return db.one("operator", "EXEC app.usp_IntegrityDemo @Case=?", (c,)) or {}

    @api.get("/performance/index-demo")
    def index_demo(mode: Annotated[str, Query(pattern="^(INDEXED|SCAN)$")],
                   dataset_id: Annotated[int, Query(ge=1)]):
        """Run the same aggregate through the index and through a table scan, capturing STATISTICS IO."""
        out: dict = {"mode": mode, "dataset_id": dataset_id, "row": None, "logical_reads": None}
        with db.session("operator") as c:
            cur = c.cursor()
            cur.execute("SET STATISTICS IO ON; SET NOCOUNT ON;")
            cur.execute("EXEC app.usp_IndexDemo @Mode=?,@DatasetId=?", (mode, dataset_id))
            if cur.description is not None:
                names = [d[0] for d in cur.description]
                first = cur.fetchone()
                out["row"] = dict(zip(names, first)) if first else None
            while cur.nextset():
                pass
            messages = [str(m[1]) for m in (getattr(cur, "messages", None) or []) if isinstance(m, tuple)]
            out["messages"] = messages[-8:]
        for m in out["messages"]:
            mm = re.search(r"logical reads (\d+)", m)
            if mm:
                out["logical_reads"] = int(mm.group(1))
        return out

    # ------------------------------------------------------------------ two-step import
    @api.post("/imports/preview", status_code=201)
    async def import_preview(dataset_id: Annotated[int, Form(ge=1)],
                             on_reject: Annotated[str, Form(pattern="^(ABORT|SKIP)$")] = "SKIP",
                             file: UploadFile = File(...)):
        data = await file.read(cfg.max_upload_bytes + 1)
        if len(data) > cfg.max_upload_bytes:
            raise ApiError(413, "FILE_TOO_LARGE",
                           f"File is larger than {cfg.max_upload_bytes // (1024 * 1024)} MiB.")
        name = (file.filename or "upload").replace("\\", "/").split("/")[-1] or "upload.csv"
        if name.lower().endswith(".xlsx"):
            data = xlsx_to_csv_bytes(data)
        rows = parse_csv(data, cfg.max_upload_bytes, cfg.max_upload_rows)
        token = str(uuid.uuid4())
        sha = hashlib.sha256(data).hexdigest()

        def stage_and_preview():
            with db.session("operator") as c:
                cur = c.cursor()
                try:
                    # Sweep staging rows whose preview has expired: staging must never accumulate abandoned uploads.
                    cur.execute("DELETE g FROM stg.DailyPriceImport g JOIN app.ImportPreview p ON p.Token=g.StageKey "
                                "WHERE p.ExpiresAt < SYSUTCDATETIME(); "
                                "DELETE app.ImportPreview WHERE ExpiresAt < SYSUTCDATETIME();")
                    while cur.nextset():
                        pass
                    cur.fast_executemany = True
                    cur.executemany(
                        "INSERT stg.DailyPriceImport(StageKey,RowNumber,Ticker,TradeDate,OpenPrice,HighPrice,"
                        "LowPrice,ClosePrice,Volume) VALUES(?,?,?,?,?,?,?,?,?)",
                        [(token, ln, *v) for ln, v in rows])
                    cur.fast_executemany = False
                    sets = []
                    cur.execute("EXEC app.usp_PreviewImport @DatasetId=?,@StageKey=?", (dataset_id, token))
                    while True:
                        if cur.description is not None:
                            names = [d[0] for d in cur.description]
                            sets.append([dict(zip(names, r)) for r in cur.fetchall()])
                        if not cur.nextset():
                            break
                    summary = sets[-1][0] if sets and len(sets) > 1 else {}
                    cur.execute("INSERT app.ImportPreview(Token,DatasetId,FileName,FileSha256,RowCnt,OnReject,ExpiresAt) "
                                "VALUES(?,?,?,?,?,?,DATEADD(hour,2,SYSUTCDATETIME()))",
                                (token, dataset_id, name[:200], sha, summary.get("TotalRows", len(rows)), on_reject))
                    while cur.nextset():
                        pass
                    return sets[0] if sets else [], summary
                except Exception:
                    try:
                        conn2 = db.session("operator")
                        c2 = conn2.__enter__()
                        c2.cursor().execute("DELETE stg.DailyPriceImport WHERE StageKey=?", (token,))
                        conn2.__exit__(None, None, None)
                    except Exception:  # noqa: BLE001
                        pass
                    raise
        preview, summary = await run_in_threadpool(stage_and_preview)
        return {"token": token, "file_name": name, "sha256": sha, "dataset_id": dataset_id,
                "on_reject": on_reject, "summary": summary, "rows": preview[:500]}

    @api.post("/imports/confirm")
    def import_confirm(payload: dict):
        token = str(payload.get("token") or "")
        try:
            uuid.UUID(token)
        except ValueError as exc:
            raise ApiError(422, "VALIDATION_ERROR", "Invalid preview token.") from exc
        preview = db.one("operator", "SELECT * FROM app.ImportPreview WHERE Token=?", (token,))
        if preview is None:
            raise ApiError(404, "PREVIEW_NOT_FOUND", "This import preview has expired or was already committed.")
        label = f"{preview['FileName'][:75]} [{token[:8]}]"
        db.query_sets("operator",
                      "EXEC dbo.usp_ImportDailyPrices @DatasetId=?,@StageKey=?,@SourceLabel=?,@SourceSha256=?,@OnReject=?",
                      (preview["DatasetId"], token, label, preview["FileSha256"], preview["OnReject"]))
        batch = db.one("operator",
                       "SELECT TOP(1) BatchId,Status,RowsReceived,RowsAccepted,RowsAlreadyPresent,RowsRejected,"
                       "SourceSha256,FailureReason FROM api.vw_ImportBatch WHERE DatasetId=? AND SourceSha256=? "
                       "ORDER BY BatchId DESC", (preview["DatasetId"], preview["FileSha256"]))
        try:
            with db.session("operator") as c:
                c.cursor().execute("DELETE app.ImportPreview WHERE Token=?", (token,))
                while c.cursor().nextset():
                    pass
        except Exception:  # noqa: BLE001 - the batch already committed; a stale preview row expires on its own
            pass
        return {"batch": batch, "label": label, "preview_token": token}

    # ------------------------------------------------------------------ export
    @api.post("/export")
    def export(payload: dict):
        fmt = str(payload.get("format") or "csv").lower()
        if fmt not in EXPORT_FORMATS:
            raise ApiError(422, "VALIDATION_ERROR", "format must be csv, xlsx or json.")
        source = str(payload.get("source") or "query")
        params = payload.get("params") or {}
        max_rows = min(int(payload.get("max_rows") or 5000), 20000)
        if source == "query":
            qid = str(payload.get("id") or "").strip().upper()
            clean = ({str(k): str(v) for k, v in params.items() if v not in (None, "")}
                     if isinstance(params, dict) else {})
            sets = db.query_sets("reader", "EXEC app.usp_RunLibraryQuery @QueryId=?,@ParamsJson=?,@MaxRows=?",
                                 (qid, json.dumps(clean), max_rows))
            filename = f"query_{qid}"
        elif source == "view":
            name = str(payload.get("id") or "")
            sets = db.query_sets("reader", "EXEC app.usp_PreviewView @ViewName=?,@Offset=?,@Limit=?,@DatasetId=?",
                                 (name, 0, min(max_rows, 200), payload.get("dataset_id")))
            filename = "view_" + name.replace(".", "_")
        elif source == "table":
            s, t = ident(str(payload.get("schema") or "")), ident(str(payload.get("table") or ""))
            sets = db.query_sets("reader", "EXEC app.usp_BrowseTable @SchemaName=?,@TableName=?,@Offset=0,@Limit=?,"
                                           "@Search=?,@SortColumn=NULL,@SortDesc=0",
                                 (s, t, min(max_rows, 200), (params or {}).get("search") or None))
            filename = f"{s}_{t}"
        else:
            raise ApiError(422, "VALIDATION_ERROR", "source must be query, view or table.")
        data = _lift(sets, 0)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        fname = f"marketlab_{filename}_{stamp}.{fmt}"
        if fmt == "json":
            return Response(content=json.dumps({"exported_at": datetime.now().isoformat(timespec="seconds"),
                                                "source": source, "rows": len(data), "items": data},
                                               default=str, ensure_ascii=False, indent=1),
                            media_type="application/json",
                            headers={"Content-Disposition": f'attachment; filename="{fname}"'})
        if fmt == "csv":
            buf = io.StringIO()
            if data:
                w = csv.DictWriter(buf, fieldnames=list(data[0].keys()), lineterminator="\n")
                w.writeheader()
                for row in data:
                    w.writerow({k: ("" if v is None else v) for k, v in row.items()})
            # utf-8 BOM so Excel opens non-ASCII text correctly
            return Response(content=b"\xef\xbb\xbf" + buf.getvalue().encode("utf-8"),
                            media_type="text/csv; charset=utf-8",
                            headers={"Content-Disposition": f'attachment; filename="{fname}"'})
        from openpyxl import Workbook
        from openpyxl.styles import Font
        wb = Workbook()
        ws = wb.active
        if ws is None:  # pragma: no cover - a new workbook always has one sheet
            raise ApiError(500, "EXPORT_FAILED", "The workbook could not be created.")
        ws.title = "export"
        if data:
            ws.append(list(data[0].keys()))
            for cell in ws[1]:
                cell.font = Font(bold=True)
            for row in data:
                ws.append([_xlsx_safe(v) for v in row.values()])
            ws.freeze_panes = "A2"
        buf = io.BytesIO()
        wb.save(buf)
        return Response(content=buf.getvalue(),
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": f'attachment; filename="{fname}"'})

    return api
