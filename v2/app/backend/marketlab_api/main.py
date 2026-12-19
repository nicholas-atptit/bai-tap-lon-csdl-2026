"""FastAPI application. Every number it returns is produced by a SQL object (see sqlmap.py); this file only validates parameters,
chooses the database role, and shapes JSON. Error contract: {"detail","code","request_id"}."""
from __future__ import annotations
import datetime as dt
import json
import logging
import os
import re
import time
import uuid
from pathlib import Path
from typing import Annotated

from fastapi import Path as PathParam, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import __version__
from .config import Settings
from .db import Db
from .errors import ApiError
from .importer import import_csv
from .sqlmap import SQL_MAP
from .workstation import build_router

log = logging.getLogger("marketlab.api")
TICKER = re.compile(r"^[A-Za-z0-9._-]{1,20}$")
EVAL_STATUS = ("ELIGIBLE", "IMMATURE", "BEYOND_OBSERVED", "MISSING_ORIGIN_PRICE", "MISSING_TARGET_PRICE", "NOT_OUT_OF_SAMPLE", "ASOF_MISSING")
SORTS = {"ticker": "Ticker", "rows": "PriceRows", "first": "FirstObservedDate", "last": "LastObservedDate"}      # whitelist: identifiers never come from the client
FSORTS = {"origin": "OriginDate", "ticker": "Ticker", "probability": "ProbabilityPositive", "status": "EvalStatus"}

Key = Annotated[int, PathParam(ge=1, le=2147483647)]

def _like(s: str) -> str:
    return "%" + re.sub(r"([\\%_\[])", r"\\\1", s) + "%"

def _order(col: str, desc: bool, tiebreak: tuple[str, ...]) -> str:
    """ORDER BY list from whitelisted identifiers only; the tie-break columns make paging deterministic (and never repeat a column: error 169)."""
    return ", ".join([f"{col} {'DESC' if desc else 'ASC'}"] + [f"{t} ASC" for t in tiebreak if t != col])

def _window(frm: dt.date | None, to: dt.date | None):
    if frm and to and frm > to:
        raise ApiError(422, "VALIDATION_ERROR", "from khong duoc sau to.")

def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or Settings.from_env()
    db = Db(cfg)
    app = FastAPI(title="MarketLab V2 API", version=__version__, docs_url="/v1/docs", openapi_url="/v1/openapi.json")
    app.add_middleware(CORSMiddleware, allow_origins=list(cfg.cors_origins), allow_methods=["GET", "POST"], allow_headers=["Content-Type"], allow_credentials=False)

    def body(request: Request, status: int, code: str, detail: str, extra: dict | None = None) -> JSONResponse:
        rid = getattr(request.state, "request_id", "-")
        return JSONResponse({"detail": detail, "code": code, "request_id": rid, **(extra or {})}, status_code=status, headers={"X-Request-ID": rid})

    @app.middleware("http")
    async def audit(request: Request, call_next):
        request.state.request_id = rid = uuid.uuid4().hex
        if request.method == "POST":
            origin = request.headers.get("origin")
            if request.url.hostname not in ("127.0.0.1", "localhost") or (
                origin and origin not in (*cfg.cors_origins, str(request.base_url).rstrip("/"))
            ):
                return body(request, 403, "ORIGIN_DENIED", "Chi cho phep nhap cuc bo.")
        t0 = time.perf_counter()
        status = 500
        try:
            resp = await call_next(request)
            status = resp.status_code
            resp.headers["X-Request-ID"] = rid
            return resp
        finally:                                                   # route template + status + duration only: no query string, no body, no paths
            route = request.scope.get("route")
            log.info(json.dumps({"event": "request", "request_id": rid, "method": request.method, "route": getattr(route, "path", "unmatched"),
                                 "status": status, "ms": round((time.perf_counter() - t0) * 1000, 1)}))

    @app.exception_handler(ApiError)
    async def _api(request: Request, e: ApiError):
        return body(request, e.status, e.code, e.detail, e.extra)

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, e: StarletteHTTPException):
        return body(request, e.status_code, "NOT_FOUND" if e.status_code == 404 else "HTTP_ERROR", str(e.detail))

    @app.exception_handler(RequestValidationError)
    async def _val(request: Request, e: RequestValidationError):
        first = e.errors()[0] if e.errors() else {}
        loc = ".".join(str(x) for x in first.get("loc", ())[1:])
        return body(request, 422, "VALIDATION_ERROR", f"Tham so khong hop le: {loc} ({first.get('msg', '')})")

    @app.exception_handler(Exception)
    async def _any(request: Request, e: Exception):
        log.exception("unhandled")
        return body(request, 500, "INTERNAL_ERROR", "Loi noi bo.")

    # ------------------------------------------------------------------ helpers bound to this app
    def dataset_or_404(dataset_id: int) -> dict:
        d = db.one("reader", "SELECT * FROM api.vw_Dataset WHERE DatasetId=?", (dataset_id,))
        if d is None:
            raise ApiError(404, "DATASET_NOT_FOUND", "Dataset khong ton tai.")
        return d

    def stock_or_404(dataset_id: int, ticker: str) -> dict:
        if not TICKER.match(ticker):
            raise ApiError(422, "VALIDATION_ERROR", "Ma co phieu khong hop le.")
        dataset_or_404(dataset_id)
        s = db.one("reader", "SELECT StockId,Ticker,CompanyName,IndustryName,PriceRows FROM api.fn_DatasetStocks(?,NULL) WHERE Ticker=?", (dataset_id, ticker.upper()))
        if s is None:
            raise ApiError(404, "STOCK_NOT_FOUND", "Ma khong thuoc thi truong cua dataset.")
        return s

    # ------------------------------------------------------------------ endpoints
    @app.get("/v1/health")
    def health():
        r = db.one("reader", "SELECT DB_NAME() AS [database],CONVERT(varchar(20),SERVERPROPERTY('ProductMajorVersion')) AS sql_major,"
                             "(SELECT CONVERT(varchar(20),value) FROM sys.extended_properties WHERE class=0 AND name=N'MarketLabApiLayer') AS api_layer")
        return {"status": "ok", "api_version": __version__, **(r or {})}

    @app.get("/v1/overview")
    def overview():
        return db.one("reader", "SELECT * FROM api.vw_Overview")

    @app.get("/v1/datasets")
    def datasets():
        return {"items": db.query("reader", "SELECT * FROM api.vw_Dataset ORDER BY DatasetId")}

    @app.get("/v1/datasets/{dataset_id}/stocks")
    def stocks(dataset_id: Key, asof: dt.date | None = None, q: Annotated[str | None, Query(max_length=40)] = None,
               sort: Annotated[str, Query(pattern="^(ticker|rows|first|last)$")] = "ticker", desc: bool = False,
               limit: Annotated[int, Query(ge=1, le=500)] = 100, offset: Annotated[int, Query(ge=0, le=2147483647)] = 0):
        dataset_or_404(dataset_id)
        where, p = "", [dataset_id, asof]
        if q:
            where = "WHERE (Ticker LIKE ? ESCAPE '\\' OR CompanyName LIKE ? ESCAPE '\\')"; p += [_like(q), _like(q)]
        order = _order(SORTS[sort], desc, ("Ticker",))
        total = db.one("reader", f"SELECT COUNT(*) AS n FROM api.fn_DatasetStocks(?,?) {where}", p)["n"]
        items = db.query("reader", f"SELECT * FROM api.fn_DatasetStocks(?,?) {where} ORDER BY {order} OFFSET ? ROWS FETCH NEXT ? ROWS ONLY", p + [offset, limit])
        return {"total": total, "limit": limit, "offset": offset, "items": items}

    @app.get("/v1/datasets/{dataset_id}/calendar")
    def calendar(dataset_id: Key, frm: Annotated[dt.date | None, Query(alias="from")] = None, to: dt.date | None = None, only_gaps: bool = False):
        _window(frm, to)
        d = dataset_or_404(dataset_id)
        items = db.query("reader", "SELECT TradeDate,IsoWeekday,StocksWithPrice,ExpectedMembers,MissingInUniverse,BeyondObserved FROM api.fn_TradingCalendar(?) "
                                   "WHERE (? IS NULL OR TradeDate>=?) AND (? IS NULL OR TradeDate<=?) AND (?=0 OR MissingInUniverse>0) ORDER BY TradeDate",
                         (dataset_id, frm, frm, to, to, 1 if only_gaps else 0))
        return {"dataset_id": dataset_id, "observed_through": d["ObservedThrough"], "has_universe": d["UniverseIndexId"] is not None, "items": items}

    @app.get("/v1/datasets/{dataset_id}/stocks/{ticker}/series")
    def series(dataset_id: Key, ticker: str, frm: Annotated[dt.date | None, Query(alias="from")] = None, to: dt.date | None = None):
        _window(frm, to)
        s = stock_or_404(dataset_id, ticker)
        args = (dataset_id, s["StockId"], frm, to)
        items = db.query("reader", "SELECT TradeDate,OpenPrice,HighPrice,LowPrice,ClosePrice,Volume,HasPrice,DailyReturnPct,Ma20,Ma50 FROM api.fn_PriceAnalytics(?,?,?,?) ORDER BY TradeDate", args)
        summary = db.one("reader", "SELECT * FROM api.fn_PriceSummary(?,?,?,?)", args)
        return {"dataset_id": dataset_id, "ticker": s["Ticker"], "company": s["CompanyName"], "industry": s["IndustryName"], "summary": summary, "items": items,
                "method": {"return": "dbo.fn_CalculateReturn tren phien lien truoc (NULL neu phien do thieu gia)", "ma": "trung binh 20/50 phien, NULL neu thieu bat ky phien nao",
                           "volatility": "STDEV(loi suat ngay %) * SQRT(252)"}}

    @app.get("/v1/datasets/{dataset_id}/compare")
    def compare(dataset_id: Key, tickers: Annotated[str, Query(min_length=3, max_length=100)], frm: Annotated[dt.date | None, Query(alias="from")] = None, to: dt.date | None = None):
        _window(frm, to)
        parts = [t.strip().upper() for t in tickers.split(",")]
        if not 2 <= len(parts) <= 3 or len(set(parts)) != len(parts) or any(not TICKER.match(t) for t in parts):
            raise ApiError(422, "VALIDATION_ERROR", "Chon 2 hoac 3 ma khac nhau.")
        sets = db.query_sets("reader", "EXEC api.usp_CompareStocks @DatasetId=?,@Tickers=?,@FromDate=?,@ToDate=?", (dataset_id, ",".join(parts), frm, to))
        return {"dataset_id": dataset_id, "summary": sets[0] if sets else [], "items": sets[1] if len(sets) > 1 else []}

    @app.get("/v1/models/runs")
    def runs(dataset_id: int | None = Query(None, ge=1, le=2147483647)):
        return {"items": db.query("reader", "SELECT * FROM api.vw_ModelRun WHERE (? IS NULL OR DatasetId=?) ORDER BY RunId", (dataset_id, dataset_id))}

    @app.get("/v1/models/runs/{run_id}/forecasts")
    def forecasts(run_id: Key, asof: dt.date, status: Annotated[str | None, Query(max_length=24)] = None, ticker: Annotated[str | None, Query(max_length=20)] = None,
                  sort: Annotated[str, Query(pattern="^(origin|ticker|probability|status)$")] = "origin", desc: bool = False,
                  limit: Annotated[int, Query(ge=1, le=500)] = 100, offset: Annotated[int, Query(ge=0, le=2147483647)] = 0):
        if status is not None and status not in EVAL_STATUS:
            raise ApiError(422, "VALIDATION_ERROR", "status khong hop le.")
        if ticker is not None and not TICKER.match(ticker):
            raise ApiError(422, "VALIDATION_ERROR", "Ma co phieu khong hop le.")
        run = db.one("reader", "SELECT * FROM api.vw_ModelRun WHERE RunId=?", (run_id,))
        if run is None:
            raise ApiError(404, "RUN_NOT_FOUND", "Run khong ton tai.")
        p = [run_id, asof, status, status, ticker.upper() if ticker else None, ticker.upper() if ticker else None]
        flt = "WHERE (? IS NULL OR EvalStatus=?) AND (? IS NULL OR Ticker=?)"
        by_status = db.query("reader", "SELECT EvalStatus,COUNT(*) AS n FROM api.fn_Forecasts(?,?) GROUP BY EvalStatus ORDER BY EvalStatus", (run_id, asof))
        total = db.one("reader", f"SELECT COUNT(*) AS n FROM api.fn_Forecasts(?,?) {flt}", p)["n"]
        order = _order(FSORTS[sort], desc, ("Ticker", "OriginDate"))
        items = db.query("reader", f"SELECT * FROM api.fn_Forecasts(?,?) {flt} ORDER BY {order} OFFSET ? ROWS FETCH NEXT ? ROWS ONLY", p + [offset, limit])
        return {"run": run, "asof": asof.isoformat(), "by_status": by_status, "total": total, "limit": limit, "offset": offset, "items": items}

    @app.get("/v1/models/performance")
    def performance(asof: dt.date, dataset_id: int | None = Query(None, ge=1, le=2147483647), frm: Annotated[dt.date | None, Query(alias="from")] = None, to: dt.date | None = None):
        _window(frm, to)
        items = db.query("reader", "SELECT r.ModelCode,r.DatasetCode,r.EvaluationClass,p.* FROM dbo.fn_ModelPerformance(?,?,?) p JOIN api.vw_ModelRun r ON r.RunId=p.RunId "
                                   "WHERE (? IS NULL OR p.DatasetId=?) ORDER BY p.RunId", (asof, frm, to, dataset_id, dataset_id))
        return {"asof": asof.isoformat(), "items": items}

    @app.get("/v1/datasets/{dataset_id}/quality")
    def quality(dataset_id: Key):
        d = dataset_or_404(dataset_id)
        cov = db.query("reader", "SELECT Ticker,ExpectationBasis,ExpectedSessions,ObservedExpected,MissingSessions,ObservedOutsideWindow,CoverageRatio "
                                 "FROM api.vw_DatasetCoverage WHERE DatasetId=? ORDER BY Ticker", (dataset_id,))
        cells = db.query("reader", "SELECT CellClass,COUNT(*) AS n FROM api.fn_CellClass(?) GROUP BY CellClass ORDER BY CellClass", (dataset_id,))
        gaps = db.query("reader", "SELECT TOP(200) Ticker,TradeDate FROM api.fn_CellClass(?) WHERE CellClass='MISSING_IN_UNIVERSE' ORDER BY TradeDate,Ticker", (dataset_id,))
        return {"dataset": d, "coverage": cov, "cell_classes": cells, "missing_cells": gaps}

    @app.get("/v1/imports")
    def imports(dataset_id: int | None = Query(None, ge=1, le=2147483647), limit: Annotated[int, Query(ge=1, le=200)] = 50):
        items = db.query("reader", "SELECT TOP(?) * FROM api.vw_ImportBatch WHERE (? IS NULL OR DatasetId=?) ORDER BY BatchId DESC", (limit, dataset_id, dataset_id))
        return {"items": items}

    @app.get("/v1/imports/{batch_id}/rejects")
    def rejects(batch_id: Key):
        b = db.one("reader", "SELECT * FROM api.vw_ImportBatch WHERE BatchId=?", (batch_id,))
        if b is None:
            raise ApiError(404, "BATCH_NOT_FOUND", "Dot nhap khong ton tai.")
        return {"batch": b, "by_reason": db.query("reader", "SELECT ReasonCode,RejectedRows FROM api.vw_ImportRejectSummary WHERE BatchId=? ORDER BY ReasonCode", (batch_id,)),
                "items": db.query("reader", "SELECT TOP(500) RowNumber,ReasonCode,ReasonDetail,RawRecord FROM api.fn_ImportRejects(?) ORDER BY RowNumber", (batch_id,))}

    @app.post("/v1/imports", status_code=201)
    async def upload(dataset_id: Annotated[int, Form(ge=1, le=2147483647)], on_reject: Annotated[str, Form(pattern="^(ABORT|SKIP)$")] = "ABORT", file: UploadFile = File(...)):
        data = await file.read(cfg.max_upload_bytes + 1)          # one byte over the ceiling is enough to reject
        return await run_in_threadpool(import_csv, db, dataset_id, file.filename or "upload.csv", data, on_reject, cfg.max_upload_bytes, cfg.max_upload_rows)

    @app.get("/v1/meta/sql-map")
    def sql_map():
        return {"items": SQL_MAP}

    app.include_router(build_router(db, cfg))

    static = os.environ.get("MARKETLAB_STATIC_DIR")
    if static and Path(static).is_dir():
        app.mount("/", StaticFiles(directory=static, html=True), name="ui")
    return app
