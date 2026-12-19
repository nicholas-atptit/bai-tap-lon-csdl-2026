"""The HTTP API under /api and the built web page. One FastAPI application, bound to 127.0.0.1."""
from __future__ import annotations

import datetime as dt
import logging
import threading
import uuid
from typing import Annotated

from fastapi import FastAPI, File, Form, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException

from . import __version__, explorer, exporting, importing, lab
from .config import Settings
from .db import Db
from .errors import ApiError
from .reference import add_instrument
from .sync import cross_check, run_sync

log = logging.getLogger("marketlab.api")

Ticker = Annotated[str, Query(pattern=r"^[A-Za-z0-9]{3,10}$")]
Page = Annotated[int, Query(ge=1, le=100_000)]
PageSize = Annotated[int, Query(ge=1, le=500)]
Fmt = Annotated[str, Query(pattern="^(csv|xlsx|json)$")]

INSTRUMENT_SORTS = {"ticker": "p.Ticker", "exchange": "p.ExchangeCode", "sector": "p.Sector", "close": "l.ClosePrice",
                    "change": "l.ReturnPct", "volume": "l.Volume", "date": "l.TradeDate"}


class Params(BaseModel):
    params: dict[str, str] = Field(default_factory=dict)


class Confirm(BaseModel):
    token: str
    on_reject: str = "ABORT"


class NewInstrument(BaseModel):
    ticker: str = Field(min_length=3, max_length=10)


class Tracking(BaseModel):
    tracked: bool


class RunSync(BaseModel):
    mode: str = Field("MANUAL", pattern="^(MANUAL|BACKFILL)$")


class Schedule(BaseModel):
    enabled: bool
    interval_minutes: int = Field(ge=15, le=1440)


class Resolve(BaseModel):
    action: str = Field(pattern="^(APPLIED|DISMISSED)$")


def _like(text: str) -> str:
    return "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_").replace("[", "\\[") + "%"


class SyncRunner:
    """At most one manual run in this process; the database refuses a second job in any case."""

    def __init__(self, db: Db):
        self.db, self.thread, self.progress = db, None, None
        self.lock = threading.Lock()

    def start(self, mode: str) -> None:
        with self.lock:
            running = self.db.query("reader", "SELECT JobId FROM ops.SyncJob WHERE Status = 'RUNNING' "
                                    "AND StartedAt > DATEADD(minute, -30, SYSUTCDATETIME())")
            if (self.thread and self.thread.is_alive()) or running:
                raise ApiError(409, "SYNC_RUNNING", "Đang có một lượt đồng bộ chạy. Vui lòng đợi hoàn tất.")

            def work():
                try:
                    run_sync(self.db, mode, progress=lambda n, total, ticker: setattr(self, "progress", {"done": n, "total": total, "ticker": ticker}))
                except Exception:  # noqa: BLE001 - recorded on the job row and in the log
                    log.exception("manual synchronization failed")
                finally:
                    self.progress = None

            self.thread = threading.Thread(target=work, name="manual-sync", daemon=True)
            self.thread.start()


def create_app(cfg: Settings | None = None) -> FastAPI:
    cfg = cfg or Settings.from_env()
    db = Db(cfg)
    imports = importing.Imports(db)
    runner = SyncRunner(db)
    app = FastAPI(title="MarketLab API", version=__version__, docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)

    def error(request: Request, status: int, code: str, detail: str, extra: dict | None = None) -> JSONResponse:
        return JSONResponse({"detail": detail, "code": code, "request_id": getattr(request.state, "request_id", ""), **(extra or {})},
                            status_code=status)

    @app.middleware("http")
    async def request_log(request: Request, call_next):
        request.state.request_id = uuid.uuid4().hex[:12]
        # A page from another origin must not be able to change data through the user's browser.
        origin = request.headers.get("origin")
        if request.method not in ("GET", "HEAD", "OPTIONS") and origin and origin.split("//", 1)[-1] != request.headers.get("host"):
            return error(request, 403, "ORIGIN_REFUSED", "Không chấp nhận yêu cầu từ trang web khác.")
        started = dt.datetime.now()
        response = await call_next(request)
        if request.url.path.startswith("/api/"):
            log.info("%s %s %s %d %.0fms", request.state.request_id, request.method, request.url.path, response.status_code,
                     (dt.datetime.now() - started).total_seconds() * 1000)
            response.headers["Cache-Control"] = "no-store"
        response.headers["X-Request-Id"] = request.state.request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    @app.exception_handler(ApiError)
    async def api_error(request: Request, exc: ApiError):
        return error(request, exc.status, exc.code, exc.detail, exc.extra)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError):
        fields = ", ".join(sorted({str(e["loc"][-1]) for e in exc.errors()}))
        return error(request, 422, "VALIDATION_ERROR", f"Kiểm tra giá trị của: {fields}.")

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        return error(request, exc.status_code, "NOT_FOUND" if exc.status_code == 404 else "HTTP_ERROR", str(exc.detail))

    @app.exception_handler(Exception)
    async def unexpected(request: Request, exc: Exception):
        log.exception("unhandled error %s", getattr(request.state, "request_id", ""))
        return error(request, 500, "INTERNAL_ERROR", "Đã xảy ra lỗi ngoài dự kiến. Chi tiết được ghi trong nhật ký máy chủ.")

    def freshness() -> dict:
        row = db.one(
            "SELECT (SELECT MAX(TradeDate) FROM dbo.DailyPrice p JOIN dbo.Dataset d ON d.DatasetId = p.DatasetId WHERE d.DatasetCode = 'DNSE_EOD') AS LastSession, "
            "(SELECT MAX(FinishedAt) FROM ops.SyncJob WHERE Status IN ('SUCCEEDED','PARTIAL')) AS LastSuccessAt, "
            "(SELECT TOP (1) Status FROM ops.SyncJob ORDER BY JobId DESC) AS LastStatus") or {}
        return row

    # ------------------------------------------------------------ status and overview
    @app.get("/api/health")
    def health():
        worker = db.one("SELECT Status, LastSeenAt, Note, DATEDIFF(second, LastSeenAt, SYSUTCDATETIME()) AS AgeSeconds FROM ops.WorkerHeartbeat")
        if worker and worker["Status"] != "STOPPED" and worker["AgeSeconds"] > 180:
            worker["Status"] = "STOPPED"
        return {"status": "ok", "version": __version__, "database": cfg.database, "worker": worker, "freshness": freshness()}

    @app.get("/api/overview")
    def overview():
        counts = db.one(
            "SELECT (SELECT COUNT(*) FROM dbo.Instrument) AS Instruments, (SELECT COUNT_BIG(*) FROM dbo.DailyPrice) AS Observations, "
            "(SELECT COUNT(DISTINCT TradeDate) FROM dbo.TradingSession) AS TradingDays, "
            "(SELECT MIN(TradeDate) FROM dbo.DailyPrice) AS FirstDate, (SELECT MAX(TradeDate) FROM dbo.DailyPrice) AS LastDate, "
            "(SELECT COUNT(DISTINCT InstrumentId) FROM dbo.DailyPrice) AS InstrumentsWithData")
        coverage = db.one("SELECT SUM(Observations) AS Observed, SUM(ExpectedSessions) AS Expected FROM dbo.vw_InstrumentCoverage c "
                          "JOIN dbo.Dataset d ON d.DatasetId = c.DatasetId WHERE d.DatasetCode = 'DNSE_EOD'")
        indexes = db.query("reader",
            "WITH r AS (SELECT x.IndexCode, x.IndexName, p.TradeDate, p.CloseValue, "
            "LEAD(p.CloseValue) OVER (PARTITION BY x.IndexId ORDER BY p.TradeDate DESC) AS PreviousClose, "
            "ROW_NUMBER() OVER (PARTITION BY x.IndexId ORDER BY p.TradeDate DESC) AS n "
            "FROM dbo.IndexPrice p JOIN dbo.MarketIndex x ON x.IndexId = p.IndexId) "
            "SELECT IndexCode, IndexName, TradeDate, CloseValue, dbo.fn_ReturnPct(PreviousClose, CloseValue) AS ReturnPct FROM r WHERE n = 1 ORDER BY IndexCode")
        sectors = db.query("reader", "SELECT s.Sector, s.Instruments, s.LastDate, s.AverageDailyReturnPct, s.Advancers, s.Decliners, s.TotalVolume "
                           "FROM dbo.vw_IndustryPerformance s JOIN dbo.Dataset d ON d.DatasetId = s.DatasetId WHERE d.DatasetCode = 'DNSE_EOD' ORDER BY s.AverageDailyReturnPct DESC")
        movers = db.query("reader", "SELECT l.Ticker, l.ExchangeCode, l.ClosePrice, l.ReturnPct, l.Volume, l.TradeDate FROM dbo.vw_LatestPrice l "
                          "JOIN dbo.Dataset d ON d.DatasetId = l.DatasetId WHERE d.DatasetCode = 'DNSE_EOD' "
                          "AND l.TradeDate = (SELECT MAX(TradeDate) FROM dbo.TradingSession) ORDER BY l.ReturnPct DESC, l.Ticker")
        imports_ = db.query("reader", "SELECT TOP (5) BatchId, DatasetCode, Channel, SourceLabel, Status, RowsAccepted, RowsRejected, CreatedAt FROM dbo.vw_ImportLedger ORDER BY BatchId DESC")
        job = db.one("SELECT TOP (1) * FROM dbo.vw_SyncJobSummary ORDER BY JobId DESC")
        return {"counts": counts, "coverage": coverage, "indexes": indexes, "sectors": sectors,
                "gainers": movers[:5], "losers": list(reversed(movers[-5:])), "recent_imports": imports_, "latest_sync": job,
                "freshness": freshness()}

    @app.get("/api/reference")
    def reference():
        return {
            "datasets": db.query("reader", "SELECT * FROM dbo.vw_DatasetSummary ORDER BY DatasetId"),
            "exchanges": db.query("reader", "SELECT ExchangeCode, ExchangeName, CurrencyCode, DailyPriceLimitPct FROM dbo.Exchange ORDER BY ExchangeCode"),
            "sectors": [r["Sector"] for r in db.query("reader", "SELECT DISTINCT Sector FROM dbo.vw_InstrumentProfile WHERE Sector IS NOT NULL ORDER BY Sector")],
            "indexes": db.query("reader", "SELECT IndexCode, IndexName FROM dbo.MarketIndex ORDER BY IndexCode"),
            "tickers": db.query("reader", "SELECT DISTINCT Ticker, CompanyNameVi, CompanyNameEn FROM dbo.Instrument ORDER BY Ticker"),
        }

    # ------------------------------------------------------------ market data
    def instrument_rows(dataset_id: int, search: str, exchange: str, sector: str, index: str, sort: str, desc: bool,
                        offset: int, limit: int) -> tuple[list[dict], int]:
        where, params = ["1 = 1"], [dataset_id]
        if search:
            where.append("(p.Ticker LIKE ? ESCAPE '\\' OR p.CompanyNameEn LIKE ? ESCAPE '\\' OR p.CompanyNameVi LIKE ? ESCAPE '\\')")
            params += [_like(search)] * 3
        if exchange:
            where.append("p.ExchangeCode = ?")
            params.append(exchange)
        if sector:
            where.append("p.Sector = ?")
            params.append(sector)
        if index:
            where.append("p.Ticker IN (SELECT Ticker FROM dbo.fn_IndexMembers(?, '99991231'))")
            params.append(index)
        source = ("FROM dbo.vw_InstrumentProfile p LEFT JOIN dbo.vw_LatestPrice l ON l.InstrumentId = p.InstrumentId AND l.DatasetId = ? "
                  "WHERE " + " AND ".join(where))
        total = db.query("reader", f"SELECT COUNT(*) AS n {source}", params)[0]["n"]
        order = f"{INSTRUMENT_SORTS[sort]} {'DESC' if desc else 'ASC'}"
        if sort != "ticker":                  # tiebreaker; SQL Server refuses the same column twice
            order += ", p.Ticker"
        rows = db.query("reader", "SELECT p.Ticker, p.ExchangeCode, p.CompanyNameVi, p.CompanyNameEn, p.Sector, p.Industry, l.TradeDate, l.ClosePrice, "
                        f"l.PriceChange, l.ReturnPct, l.Volume {source} ORDER BY {order} OFFSET ? ROWS FETCH NEXT ? ROWS ONLY",
                        [*params, offset, limit])
        return rows, total

    @app.get("/api/market/instruments")
    def instruments(dataset_id: int = 1, search: Annotated[str, Query(max_length=60)] = "",
                    exchange: Annotated[str, Query(max_length=10)] = "", sector: Annotated[str, Query(max_length=100)] = "",
                    index: Annotated[str, Query(max_length=10)] = "",
                    sort: Annotated[str, Query(pattern="^(ticker|exchange|sector|close|change|volume|date)$")] = "ticker",
                    desc: bool = False, page: Page = 1, page_size: PageSize = 25):
        rows, total = instrument_rows(dataset_id, search.strip(), exchange, sector, index, sort, desc, (page - 1) * page_size, page_size)
        return {"rows": rows, "total": total, "page": page, "page_size": page_size}

    @app.post("/api/market/instruments", status_code=201)
    def instrument_add(body: NewInstrument):
        return add_instrument(db, body.ticker)

    @app.post("/api/market/instrument/{ticker}/tracking")
    def instrument_tracking(ticker: str, body: Tracking):
        return db.query("operator", "EXEC ops.usp_SetInstrumentTracking @Ticker = ?, @IsTracked = ?", (ticker.upper()[:10], body.tracked))[0]

    @app.get("/api/market/instruments/export")
    def instruments_export(format: Fmt = "csv", dataset_id: int = 1, search: Annotated[str, Query(max_length=60)] = "",
                           exchange: Annotated[str, Query(max_length=10)] = "", sector: Annotated[str, Query(max_length=100)] = "",
                           index: Annotated[str, Query(max_length=10)] = "",
                           sort: Annotated[str, Query(pattern="^(ticker|exchange|sector|close|change|volume|date)$")] = "ticker",
                           desc: bool = False):
        rows, _ = instrument_rows(dataset_id, search.strip(), exchange, sector, index, sort, desc, 0, 10_000)
        return exporting.download(rows, format, "instruments")

    @app.get("/api/market/instrument/{ticker}")
    def instrument(ticker: str, dataset_id: int = 1):
        sets = db.sets("reader", "EXEC dbo.usp_GetInstrumentSummary @DatasetId = ?, @Ticker = ?", (dataset_id, ticker.upper()[:10]))
        profile, periods, memberships = (sets + [[], [], []])[:3]
        coverage = db.one("SELECT Observations, FirstDate, LastDate, ExpectedSessions, MissingSessions FROM dbo.vw_InstrumentCoverage "
                          "WHERE DatasetId = ? AND Ticker = ?", (dataset_id, ticker.upper()[:10]))
        return {"profile": profile[0], "periods": periods, "memberships": memberships, "coverage": coverage}

    def history_rows(dataset_id: int, ticker: str, start: dt.date | None, end: dt.date | None) -> list[dict]:
        if start and end and start > end:
            raise ApiError(422, "VALIDATION_ERROR", "Ngày bắt đầu lớn hơn ngày kết thúc.")
        return db.query("reader",
            "SELECT h.* FROM dbo.Instrument i CROSS APPLY dbo.fn_PriceHistory(?, i.InstrumentId, ?, ?) h WHERE i.Ticker = ? ORDER BY h.TradeDate",
            (dataset_id, start, end, ticker.upper()))

    @app.get("/api/market/history")
    def history(ticker: Ticker, dataset_id: int = 1, start: dt.date | None = None, end: dt.date | None = None):
        return {"ticker": ticker.upper(), "rows": history_rows(dataset_id, ticker, start, end)}

    @app.get("/api/market/history/export")
    def history_export(ticker: Ticker, format: Fmt = "csv", dataset_id: int = 1, start: dt.date | None = None, end: dt.date | None = None):
        rows = [{"Ticker": ticker.upper(), **r} for r in history_rows(dataset_id, ticker, start, end)]
        return exporting.download(rows, format, f"history_{ticker.upper()}")

    @app.get("/api/market/compare")
    def compare(tickers: Annotated[str, Query(pattern=r"^[A-Za-z0-9]{3,10}(,[A-Za-z0-9]{3,10}){1,4}$")],
                dataset_id: int = 1, start: dt.date | None = None, end: dt.date | None = None):
        sets = db.sets("reader", "EXEC dbo.usp_CompareInstruments @DatasetId=?, @Tickers=?, @FromDate=?, @ToDate=?",
                       (dataset_id, tickers.upper(), start, end))
        return {"summary": sets[0], "series": sets[1]}

    @app.get("/api/market/calendar")
    def calendar(year: Annotated[int, Query(ge=2000, le=2100)], month: Annotated[int, Query(ge=1, le=12)],
                 exchange: Annotated[str, Query(pattern="^(HOSE|HNX)$")] = "HOSE", dataset_id: int = 1):
        first = dt.date(year, month, 1)
        rows = db.query("reader",
            "SELECT t.TradeDate, (SELECT COUNT(*) FROM dbo.DailyPrice p JOIN dbo.Instrument i ON i.InstrumentId = p.InstrumentId "
            "WHERE p.DatasetId = ? AND p.TradeDate = t.TradeDate AND i.ExchangeId = t.ExchangeId) AS Instruments "
            "FROM dbo.TradingSession t JOIN dbo.Exchange e ON e.ExchangeId = t.ExchangeId "
            "WHERE e.ExchangeCode = ? AND t.TradeDate >= ? AND t.TradeDate < DATEADD(month, 1, ?) ORDER BY t.TradeDate",
            (dataset_id, exchange, first, first))
        span = db.one("SELECT MIN(t.TradeDate) AS FirstDate, MAX(t.TradeDate) AS LastDate, COUNT(*) AS Sessions FROM dbo.TradingSession t "
                      "JOIN dbo.Exchange e ON e.ExchangeId = t.ExchangeId WHERE e.ExchangeCode = ?", (exchange,))
        return {"year": year, "month": month, "exchange": exchange, "sessions": rows, "span": span}

    @app.get("/api/market/index-history")
    def index_history(code: Annotated[str, Query(pattern="^[A-Z0-9]{3,10}$")] = "VNINDEX",
                      start: dt.date | None = None, end: dt.date | None = None):
        rows = db.query("reader",
            "SELECT p.TradeDate, p.OpenValue AS OpenPrice, p.HighValue AS HighPrice, p.LowValue AS LowPrice, p.CloseValue AS ClosePrice, p.Volume "
            "FROM dbo.IndexPrice p JOIN dbo.MarketIndex x ON x.IndexId = p.IndexId "
            "WHERE x.IndexCode = ? AND (? IS NULL OR p.TradeDate >= ?) AND (? IS NULL OR p.TradeDate <= ?) ORDER BY p.TradeDate",
            (code, start, start, end, end))
        return {"code": code, "rows": rows}

    @app.get("/api/market/statistics")
    def period_statistics(dataset_id: int = 1, start: dt.date | None = None, end: dt.date | None = None):
        rows = db.query("reader",
            "SELECT i.Ticker, e.ExchangeCode, s.Sessions, s.FirstDate, s.LastDate, s.FirstClose, s.LastClose, s.PeriodReturnPct, "
            "s.PeriodHigh, s.PeriodLow, s.AverageVolume, s.DailyVolatilityPct FROM dbo.fn_PeriodStatistics(?, ?, ?, NULL) s "
            "JOIN dbo.Instrument i ON i.InstrumentId = s.InstrumentId JOIN dbo.Exchange e ON e.ExchangeId = i.ExchangeId "
            "ORDER BY s.PeriodReturnPct DESC", (dataset_id, start, end))
        return {"rows": rows}

    # ------------------------------------------------------------ data management
    @app.get("/api/data/template")
    def template(format: Annotated[str, Query(pattern="^(csv|xlsx)$")] = "csv"):
        # Headers only: a template with example prices could be imported as if it were real data.
        return exporting.download([], format, "import_template", importing.COLUMNS)

    @app.post("/api/data/import/preview")
    def preview(file: UploadFile = File(...), dataset_id: int = Form(...)):
        data = file.file.read(cfg.max_upload_bytes + 1)
        rows = importing.parse_file(file.filename or "upload.csv", data, cfg.max_upload_bytes, cfg.max_upload_rows)
        kind = db.one("SELECT SourceKind FROM dbo.vw_DatasetSummary WHERE DatasetId = ?", (dataset_id,))
        if kind is None or kind["SourceKind"] != "USER_UPLOAD":
            raise ApiError(422, "DATASET_READ_ONLY", "Chỉ được nhập tệp vào tập dữ liệu tải lên của người dùng.")
        return imports.preview(dataset_id, file.filename or "upload.csv", data, rows)

    @app.post("/api/data/import/confirm")
    def confirm(body: Confirm):
        return imports.confirm(body.token, body.on_reject)

    @app.get("/api/data/imports")
    def import_history():
        return {"rows": db.query("reader", "SELECT TOP (200) * FROM dbo.vw_ImportLedger ORDER BY BatchId DESC")}

    def reject_rows(batch_id: int) -> list[dict]:
        return db.query("reader", "SELECT RowNumber, ReasonCode, ReasonDetail, RawRecord FROM ops.ImportReject WHERE BatchId = ? ORDER BY RowNumber", (batch_id,))

    @app.get("/api/data/imports/{batch_id}/rejects")
    def rejects(batch_id: int):
        return {"rows": reject_rows(batch_id)}

    @app.get("/api/data/imports/{batch_id}/rejects/export")
    def rejects_export(batch_id: int, format: Fmt = "csv"):
        return exporting.download(reject_rows(batch_id), format, f"rejects_batch_{batch_id}",
                                  ["RowNumber", "ReasonCode", "ReasonDetail", "RawRecord"])

    @app.get("/api/data/export")
    def data_export(dataset_id: int, format: Fmt = "csv", tickers: Annotated[str, Query(max_length=800)] = "",
                    start: dt.date | None = None, end: dt.date | None = None,
                    layout: Annotated[str, Query(pattern="^(full|import)$")] = "full"):
        names = [t.strip().upper() for t in tickers.split(",") if t.strip()]
        where, params = ["p.DatasetId = ?"], [dataset_id]
        if names:
            where.append("i.Ticker IN (" + ",".join("?" * len(names)) + ")")
            params += names
        if start:
            where.append("p.TradeDate >= ?")
            params.append(start)
        if end:
            where.append("p.TradeDate <= ?")
            params.append(end)
        columns = ("i.Ticker, p.TradeDate, p.OpenPrice AS [Open], p.HighPrice AS High, p.LowPrice AS Low, p.ClosePrice AS [Close], p.Volume"
                   if layout == "import" else
                   "d.DatasetCode, s.SourceCode, d.AdjustmentBasis, d.PriceUnit, e.ExchangeCode, i.Ticker, p.TradeDate, "
                   "p.OpenPrice, p.HighPrice, p.LowPrice, p.ClosePrice, p.Volume, p.BatchId")
        rows = db.query("reader",
            f"SELECT TOP ({exporting.MAX_ROWS + 1}) {columns} FROM dbo.DailyPrice p "
            "JOIN dbo.Instrument i ON i.InstrumentId = p.InstrumentId JOIN dbo.Exchange e ON e.ExchangeId = i.ExchangeId "
            "JOIN dbo.Dataset d ON d.DatasetId = p.DatasetId JOIN dbo.DataSource s ON s.SourceId = d.SourceId "
            f"WHERE {' AND '.join(where)} ORDER BY i.Ticker, p.TradeDate", params)
        header = importing.COLUMNS if layout == "import" else None
        return exporting.download(rows, format, f"prices_{'_'.join(names[:3]) or 'all'}", header)

    @app.get("/api/data/quality")
    def quality(dataset_id: int = 1):
        return {
            "checks": db.query("reader", "SELECT CheckName, Meaning, Findings FROM dbo.vw_DataQuality WHERE DatasetId = ?", (dataset_id,)),
            "coverage": db.query("reader", "SELECT Ticker, ExchangeCode, Observations, FirstDate, LastDate, ExpectedSessions, MissingSessions "
                                 "FROM dbo.vw_InstrumentCoverage WHERE DatasetId = ? ORDER BY MissingSessions DESC, Ticker", (dataset_id,)),
            "large_moves": db.query("reader",
                "SELECT i.Ticker, m.TradeDate, m.PreviousClose, m.ClosePrice, dbo.fn_ReturnPct(m.PreviousClose, m.ClosePrice) AS ReturnPct, e.DailyPriceLimitPct "
                "FROM (SELECT InstrumentId, TradeDate, ClosePrice, LAG(ClosePrice) OVER (PARTITION BY InstrumentId ORDER BY TradeDate) AS PreviousClose "
                "      FROM dbo.DailyPrice WHERE DatasetId = ?) m JOIN dbo.Instrument i ON i.InstrumentId = m.InstrumentId "
                "JOIN dbo.Exchange e ON e.ExchangeId = i.ExchangeId "
                "WHERE ABS(dbo.fn_ReturnPct(m.PreviousClose, m.ClosePrice)) > e.DailyPriceLimitPct + 0.5 ORDER BY m.TradeDate DESC, i.Ticker", (dataset_id,)),
            "revisions": db.query("reader",
                "SELECT r.RevisionId, i.Ticker, r.TradeDate, r.OldClose, r.NewClose, r.OldVolume, r.NewVolume, r.Status, r.DetectedAt "
                "FROM ops.PriceRevision r JOIN dbo.Instrument i ON i.InstrumentId = r.InstrumentId WHERE r.DatasetId = ? AND r.Status = 'PENDING' ORDER BY r.RevisionId DESC", (dataset_id,)),
        }

    @app.post("/api/data/revisions/{revision_id}")
    def resolve(revision_id: int, body: Resolve):
        return db.query("operator", "EXEC ops.usp_ResolvePriceRevision @RevisionId=?, @Action=?", (revision_id, body.action))[0]

    # ------------------------------------------------------------ synchronization
    @app.get("/api/sync")
    def sync_status():
        schedule = db.one("SELECT s.IsEnabled, s.IntervalMinutes, s.HistoryStartDate, s.UpdatedAt FROM ops.SyncSchedule s "
                          "JOIN dbo.Dataset d ON d.DatasetId = s.DatasetId WHERE d.DatasetCode = 'DNSE_EOD'")
        jobs = db.query("reader", "SELECT TOP (30) * FROM dbo.vw_SyncJobSummary ORDER BY JobId DESC")
        worker = db.one("SELECT Status, LastSeenAt, Note, DATEDIFF(second, LastSeenAt, SYSUTCDATETIME()) AS AgeSeconds FROM ops.WorkerHeartbeat")
        if worker and worker["Status"] != "STOPPED" and worker["AgeSeconds"] > 180:
            worker["Status"] = "STOPPED"
        running = bool(jobs and jobs[0]["Status"] == "RUNNING") or bool(runner.thread and runner.thread.is_alive())
        return {"schedule": schedule, "worker": worker, "running": running, "progress": runner.progress, "jobs": jobs, "freshness": freshness()}

    @app.get("/api/sync/jobs/{job_id}")
    def sync_job(job_id: int):
        return {"items": db.query("reader", "SELECT i.Ticker, x.Status, x.RowsFetched, x.RowsInserted, x.RowsFlagged, x.RowsRejected, x.LastBarDate, x.ErrorMessage "
                                  "FROM ops.SyncJobItem x JOIN dbo.Instrument i ON i.InstrumentId = x.InstrumentId WHERE x.JobId = ? "
                                  "ORDER BY CASE x.Status WHEN 'FAILED' THEN 0 WHEN 'NO_DATA' THEN 1 ELSE 2 END, i.Ticker", (job_id,))}

    @app.post("/api/sync/run", status_code=202)
    def sync_run(body: RunSync):
        runner.start(body.mode)
        return {"started": True}

    @app.post("/api/sync/schedule")
    def set_schedule(body: Schedule):
        with db.session("operator") as conn:
            conn.execute("UPDATE ops.SyncSchedule SET IsEnabled = ?, IntervalMinutes = ?, UpdatedAt = SYSUTCDATETIME()",
                         1 if body.enabled else 0, body.interval_minutes)
        return {"saved": True}

    @app.post("/api/sync/cross-check")
    def check_provider():
        return {"rows": cross_check(db)}

    # ------------------------------------------------------------ database explorer
    @app.get("/api/db/tables")
    def db_tables():
        return {"tables": explorer.table_list(db), "relationships": explorer.relationships(db)}

    @app.get("/api/db/tables/{name}")
    def db_table(name: str):
        return explorer.table_detail(db, name)

    @app.get("/api/db/tables/{name}/rows")
    def db_rows(name: str, search: Annotated[str, Query(max_length=100)] = "", column: str = "", sort: str = "",
                desc: bool = False, page: Page = 1, page_size: PageSize = 25):
        return explorer.table_rows(db, name, search, column or None, sort or None, desc, page, page_size)

    @app.get("/api/db/tables/{name}/export")
    def db_export(name: str, format: Fmt = "csv", search: Annotated[str, Query(max_length=100)] = "", column: str = ""):
        first = explorer.table_rows(db, name, search, column or None, None, False, 1, exporting.MAX_ROWS)
        if first["total"] > exporting.MAX_ROWS:
            raise ApiError(413, "EXPORT_TOO_LARGE", "Hãy lọc bảng trước khi xuất.")
        return exporting.download(first["rows"], format, lab.safe_name(name), first["columns"])

    # ------------------------------------------------------------ SQL lab
    @app.get("/api/lab/queries")
    def lab_queries():
        return {"queries": lab.queries(db)}

    @app.post("/api/lab/queries/{query_id}/run")
    def lab_run_query(query_id: str, body: Params):
        return lab.run_query(db, query_id, body.params)

    @app.post("/api/lab/queries/{query_id}/export")
    def lab_export_query(query_id: str, body: Params, format: Fmt = "csv"):
        result = lab.run_query(db, query_id, body.params, limit=exporting.MAX_ROWS)["result_sets"][0]
        return exporting.download(result["rows"], format, f"query_{lab.safe_name(query_id)}", result["columns"])

    @app.get("/api/lab/views")
    def lab_views():
        return {"views": lab.views(db)}

    @app.get("/api/lab/views/{name}")
    def lab_view(name: str, column: str = "", value: Annotated[str, Query(max_length=100)] = "", sort: str = "",
                 desc: bool = False, page: Page = 1, page_size: PageSize = 25):
        return lab.view_rows(db, name, column or None, value, sort or None, desc, page, page_size)

    @app.get("/api/lab/views/{name}/export")
    def lab_view_export(name: str, format: Fmt = "csv", column: str = "", value: Annotated[str, Query(max_length=100)] = ""):
        result = lab.view_rows(db, name, column or None, value, None, False, 1, exporting.MAX_ROWS)
        if result["total"] > exporting.MAX_ROWS:
            raise ApiError(413, "EXPORT_TOO_LARGE", "Hãy lọc view trước khi xuất.")
        return exporting.download(result["rows"], format, result["view"], result["columns"])

    @app.get("/api/lab/procedures")
    def lab_procedures():
        return {"procedures": lab.procedures(db)}

    @app.post("/api/lab/procedures/{name}/run")
    def lab_run_procedure(name: str, body: Params):
        return lab.run_procedure(db, name, body.params)

    @app.get("/api/lab/functions")
    def lab_functions():
        return {"functions": lab.functions(db)}

    @app.post("/api/lab/functions/{name}/run")
    def lab_run_function(name: str, body: Params):
        return lab.run_function(db, name, body.params)

    @app.get("/api/lab/performance")
    def lab_performance_cases():
        return {"cases": lab.performance_cases()}

    @app.post("/api/lab/performance/{case}")
    def lab_measure(case: str):
        return lab.measure(db, case)

    @app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"], include_in_schema=False)
    def unknown_api(path: str) -> Response:
        raise ApiError(404, "NOT_FOUND", "Không tìm thấy điểm cuối API.")

    if cfg.static_dir.is_dir():
        app.mount("/", StaticFiles(directory=cfg.static_dir, html=True), name="web")
    return app
