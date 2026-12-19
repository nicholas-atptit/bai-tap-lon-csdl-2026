"""One synchronization run: provider -> staging -> stored procedures, with a durable job record.

Incremental by design: each instrument is requested from a few sessions before its last stored date, so a
repeated run inserts nothing twice (the database classifies identical rows as duplicates) and a restated
price is queued for review instead of overwriting history.
"""
from __future__ import annotations

import hashlib
import json
import logging
import time
import uuid
from datetime import date, timedelta

from . import providers
from .db import Db, result_sets
from .errors import ApiError
from .providers import INDEX_SYMBOLS, ProviderError

log = logging.getLogger("marketlab.sync")
OVERLAP_DAYS = 7
PAUSE_S = 0.15          # politeness delay between provider requests
MODES = ("MANUAL", "SCHEDULED", "BACKFILL")


def sync_window(last_stored: date | None, history_start: date, final: date, full: bool) -> tuple[date, date] | None:
    """The date range to request for one series, or None when there is nothing to ask for."""
    start = history_start if full or last_stored is None else max(history_start, last_stored - timedelta(days=OVERLAP_DAYS))
    return (start, final) if start <= final else None


def _dataset(db: Db) -> dict:
    row = db.one("SELECT d.DatasetId, s.HistoryStartDate FROM dbo.Dataset d "
                 "JOIN ops.SyncSchedule s ON s.DatasetId = d.DatasetId WHERE d.DatasetCode = 'DNSE_EOD'")
    if row is None:
        raise ApiError(503, "DATABASE_NOT_DEPLOYED", "Tập dữ liệu nhà cung cấp chưa được cấu hình.")
    return row


def _as_date(value) -> date | None:
    return date.fromisoformat(str(value)[:10]) if value else None


def run_sync(db: Db, mode: str = "MANUAL", progress=None, stale_minutes: int = 30) -> dict:
    """Synchronise indexes, calendar and prices. Always leaves the job in a final state."""
    if mode not in MODES:
        raise ApiError(422, "VALIDATION_ERROR", "Chế độ đồng bộ không hợp lệ.")
    ds = _dataset(db)
    dataset_id, history_start = ds["DatasetId"], _as_date(ds["HistoryStartDate"])
    final = providers.last_final_date()
    instruments = db.query("reader",
        "SELECT i.InstrumentId, i.Ticker, e.ExchangeCode, MAX(p.TradeDate) AS LastDate FROM dbo.Instrument i "
        "JOIN dbo.Exchange e ON e.ExchangeId = i.ExchangeId "
        "LEFT JOIN dbo.DailyPrice p ON p.InstrumentId = i.InstrumentId AND p.DatasetId = ? "
        "WHERE i.IsTracked = 1 GROUP BY i.InstrumentId, i.Ticker, e.ExchangeCode ORDER BY i.Ticker", (dataset_id,))
    if not instruments:
        raise ApiError(409, "NO_INSTRUMENTS", "Chưa có mã nào được nạp. Hãy nạp dữ liệu danh mục trước.")
    full = mode == "BACKFILL"
    job_id = db.query("operator", "EXEC ops.usp_StartSyncJob @DatasetId=?, @Mode=?, @RequestedFrom=?, @RequestedTo=?, @StaleMinutes=?",
                      (dataset_id, mode, history_start, final, stale_minutes))[0]["JobId"]
    batch_id, error = None, None
    try:
        batch_id = _execute(db, job_id, dataset_id, instruments, history_start, final, full, progress)
    except Exception as exc:  # noqa: BLE001 - every failure must close the job
        error = str(exc.detail if isinstance(exc, ApiError) else exc)[:1000] or type(exc).__name__
        log.exception("synchronization job %s failed", job_id)
    summary = db.query("operator", "EXEC ops.usp_FinishSyncJob @JobId=?, @BatchId=?, @ErrorMessage=?", (job_id, batch_id, error))[0]
    log.info("job %s finished: %s, %s inserted", job_id, summary["Status"], summary["RowsInserted"])
    return summary


def _execute(db: Db, job_id: int, dataset_id: int, instruments: list[dict], history_start: date,
             final: date, full: bool, progress) -> int | None:
    with providers.client() as http:
        # 1. index bars: they also extend the trading calendar
        index_bars, sessions = [], set()
        last_index = {r["IndexCode"]: _as_date(r["LastDate"]) for r in db.query("reader",
            "SELECT x.IndexCode, e.ExchangeCode, MAX(p.TradeDate) AS LastDate FROM dbo.MarketIndex x "
            "JOIN dbo.Exchange e ON e.ExchangeId = x.ExchangeId LEFT JOIN dbo.IndexPrice p ON p.IndexId = x.IndexId "
            "GROUP BY x.IndexCode, e.ExchangeCode")}
        exchange_of = {r["IndexCode"]: r["ExchangeCode"] for r in db.query("reader",
            "SELECT x.IndexCode, e.ExchangeCode FROM dbo.MarketIndex x JOIN dbo.Exchange e ON e.ExchangeId = x.ExchangeId")}
        for code, symbol in INDEX_SYMBOLS.items():
            window = sync_window(last_index.get(code), history_start, final, full)
            if window is None or code not in exchange_of:
                continue
            for d, o, h, low, c, v in providers.daily_bars(http, "index", symbol, *window):
                index_bars.append({"code": code, "d": d.isoformat(), "o": o, "h": h, "l": low, "c": c, "v": v})
                sessions.add((exchange_of[code], d.isoformat()))
            time.sleep(PAUSE_S)

        # 2. stock bars, one instrument at a time; a failure affects only that instrument
        fetched: dict[int, list[tuple]] = {}
        failures: dict[int, str] = {}
        for number, ins in enumerate(instruments, 1):
            window = sync_window(_as_date(ins["LastDate"]), history_start, final, full)
            try:
                bars = [] if window is None else providers.daily_bars(http, "stock", ins["Ticker"], *window)
                fetched[ins["InstrumentId"]] = bars
                sessions.update((ins["ExchangeCode"], b[0].isoformat()) for b in bars)
            except ProviderError as exc:
                failures[ins["InstrumentId"]] = str(exc)[:400]
                log.warning("%s: %s", ins["Ticker"], exc)
                if len(failures) >= 5 and not fetched:
                    raise ProviderError("the price provider is not responding; the run was stopped") from exc
            if progress:
                progress(number, len(instruments), ins["Ticker"])
            time.sleep(PAUSE_S)

    # 3. calendar and index values, then prices through the import procedure
    with db.session("operator") as conn:
        cur = conn.cursor()
        cur.execute("EXEC ops.usp_LoadMarketSeries @Json = ?", json.dumps(
            {"sessions": [{"exchange": e, "d": d} for e, d in sorted(sessions)], "indexBars": index_bars}))
        result_sets(cur)

    ticker_of = {i["InstrumentId"]: i["Ticker"] for i in instruments}
    rows = [(ticker_of[iid], b[0].isoformat(), *(str(x) for x in b[1:])) for iid, bars in fetched.items() for b in bars]
    batch = None
    rejected: dict[str, int] = {}
    inserted_before: dict[int, int] = {}
    if rows:
        key = str(uuid.uuid4())
        digest = hashlib.sha256("\n".join(",".join(r) for r in rows).encode()).hexdigest()
        with db.session("operator") as conn:
            cur = conn.cursor()
            cur.fast_executemany = True
            cur.executemany("INSERT stg.PriceImport(StageKey, RowNumber, Ticker, TradeDate, OpenPrice, HighPrice, LowPrice, ClosePrice, Volume) "
                            "VALUES (?,?,?,?,?,?,?,?,?)", [(key, n, *r) for n, r in enumerate(rows, 1)])
            conn.timeout = 600
            cur = conn.cursor()
            cur.execute("EXEC dbo.usp_ImportDailyPrices @DatasetId=?, @StageKey=?, @Channel='PROVIDER_SYNC', "
                        "@SourceLabel=?, @ContentSha256=?, @OnReject='SKIP'",
                        dataset_id, key, f"Đồng bộ DNSE lần {job_id}", digest)
            batch = result_sets(cur)[0][0]
        for r in db.query("reader", "SELECT i.InstrumentId, COUNT(*) AS n FROM dbo.DailyPrice p JOIN dbo.Instrument i "
                          "ON i.InstrumentId = p.InstrumentId WHERE p.DatasetId = ? AND p.BatchId = ? GROUP BY i.InstrumentId",
                          (dataset_id, batch["BatchId"])):
            inserted_before[r["InstrumentId"]] = r["n"]
        for r in db.query("reader", "SELECT LEFT(RawRecord, CHARINDEX(',', RawRecord) - 1) AS Ticker, COUNT(*) AS n "
                          "FROM ops.ImportReject WHERE BatchId = ? GROUP BY LEFT(RawRecord, CHARINDEX(',', RawRecord) - 1)",
                          (batch["BatchId"],)):
            rejected[r["Ticker"]] = r["n"]
    flagged = {r["InstrumentId"]: r["n"] for r in db.query("reader",
        "SELECT InstrumentId, COUNT(*) AS n FROM ops.PriceRevision WHERE DatasetId = ? AND Status = 'PENDING' GROUP BY InstrumentId", (dataset_id,))}

    items = []
    for ins in instruments:
        iid = ins["InstrumentId"]
        bars = fetched.get(iid, [])
        status = "FAILED" if iid in failures else ("OK" if bars else "NO_DATA")
        items.append((job_id, iid, status, len(bars), inserted_before.get(iid, 0), flagged.get(iid, 0),
                      rejected.get(ins["Ticker"], 0), bars[-1][0] if bars else None, failures.get(iid)))
    with db.session("operator") as conn:
        cur = conn.cursor()
        cur.executemany("INSERT ops.SyncJobItem(JobId, InstrumentId, Status, RowsFetched, RowsInserted, RowsFlagged, RowsRejected, LastBarDate, ErrorMessage) "
                        "VALUES (?,?,?,?,?,?,?,?,?)", items)
    return batch["BatchId"] if batch else None


def cross_check(db: Db, sample: int = 8) -> list[dict]:
    """Compare the latest stored closes with VNDIRECT's unadjusted closes for a sample of instruments.
    At the latest session no adjustment applies, so the two should agree; differences are reported, never patched."""
    rows = db.query("reader", "SELECT TOP (?) Ticker, TradeDate, ClosePrice FROM dbo.vw_LatestPrice l "
                    "JOIN dbo.Dataset d ON d.DatasetId = l.DatasetId WHERE d.DatasetCode = 'DNSE_EOD' ORDER BY Ticker", (sample,))
    out = []
    with providers.client() as http:
        for r in rows:
            ref = providers.latest_raw_close(http, r["Ticker"])
            if ref is None:
                out.append({"ticker": r["Ticker"], "status": "REFERENCE_UNAVAILABLE"})
                continue
            same = ref[0].isoformat() == r["TradeDate"]
            diff = abs(r["ClosePrice"] - ref[1]) / ref[1] if ref[1] else None
            out.append({"ticker": r["Ticker"], "stored_date": r["TradeDate"], "stored_close": r["ClosePrice"],
                        "vndirect_date": ref[0].isoformat(), "vndirect_close": ref[1],
                        "status": "SESSION_LAG" if not same else ("MATCH" if diff is not None and diff <= 0.01 else "MISMATCH")})
    return out
