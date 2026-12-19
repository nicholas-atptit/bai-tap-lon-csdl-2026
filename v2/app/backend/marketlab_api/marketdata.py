"""VNDirect public market-data client and synchronization orchestration.

Provider: VNDirect public API v4 (https://api-finfo.vndirect.com.vn/v4). Endpoints used:
  GET /stocks?q=indexCode:VN30&size=100          -> instrument list (code, companyNameEng, floor)
  GET /stock_prices?sort=date:asc&q=code:<CODE>~date:gte:<from>~date:lte:<to>&size=1000
                                                 -> end-of-day OHLCV (unadjusted, nmVolume)

Access requirements: public, unauthenticated, no API key. The provider's terms of use and redistribution
rights were NOT verified; observations are stored with DataKind='REAL_MARKET' and
RightsStatus='PUBLIC_ENDPOINT_RIGHTS_UNVERIFIED' and are for this course project's internal use.

Every number written to SQL Server comes from the provider's response. Nothing is synthesised or patched.
Rows SQL Server rejects (malformed OHLC, non-trading day, unknown ticker) are recorded by
dbo.usp_ImportDailyPrices in dbo.ImportReject and counted in app.SyncRun.
"""
from __future__ import annotations

import hashlib
import json
import logging
import time
import uuid
from datetime import date, datetime, timezone

import httpx

from .config import Settings
from .db import Db
from .errors import ApiError

log = logging.getLogger("marketlab.marketdata")

PROVIDER = "VNDIRECT"
BASE = "https://api-finfo.vndirect.com.vn/v4"
HEADERS = {"User-Agent": "MarketLab/3.0 (course project)", "Accept": "application/json"}
CSV_HEADER = "Ticker,TradeDate,Open,High,Low,Close,Volume"
MARKET_CODE = "HOSE"
MARKET_NAME = "Ho Chi Minh Stock Exchange (HOSE)"
CURRENCY = "VND"
DATASET_CODE = "REAL_MARKET_VN30_EOD"
PRICE_UNIT = "VND per share (unadjusted close)"
PROVENANCE = (
    "Public end-of-day observations retrieved from the VNDirect public API v4 "
    "(/stock_prices, /stocks). Prices are the unadjusted close/open/high/low and nmVolume; "
    "provider rights are not established beyond the public endpoint."
)


class ProviderError(RuntimeError):
    """The provider did not answer with usable data. Never silently replaced by sample values."""


def _get(client: httpx.Client, path: str, params: dict, attempts: int = 3) -> dict:
    last: Exception | None = None
    for n in range(attempts):
        try:
            r = client.get(BASE + path, params=params, headers=HEADERS, timeout=45.0)
            if r.status_code == 200:
                body = r.json()
                if isinstance(body, dict) and "data" in body:
                    return body
                raise ProviderError(f"unexpected payload shape from {path}")
            last = ProviderError(f"HTTP {r.status_code} from {path}")
        except (httpx.HTTPError, ValueError, ProviderError) as exc:  # noqa: PERF203 - retry loop
            last = exc
        time.sleep(1.5 * (n + 1))
    raise ProviderError(f"provider unavailable after {attempts} attempts: {last}")


def fetch_universe(client: httpx.Client) -> list[dict]:
    """VN30 as currently published by the provider (a watchlist, not a historical membership claim)."""
    body = _get(client, "/stocks", {"q": "indexCode:VN30", "size": 100})
    out = []
    for row in body.get("data") or []:
        code = str(row.get("code") or "").strip().upper()
        if not code:
            continue
        name = row.get("companyNameEng") or row.get("companyName") or code
        out.append({"code": code, "name": str(name)[:200], "floor": row.get("floor"), "listedDate": row.get("listedDate")})
    if not out:
        raise ProviderError("provider returned no VN30 instruments")
    return sorted(out, key=lambda r: r["code"])


def fetch_bars(client: httpx.Client, code: str, start: date, end: date, page_size: int = 1000) -> list[dict]:
    """All end-of-day bars for one ticker in [start, end], paging until the provider stops returning rows."""
    rows: list[dict] = []
    for page in range(1, 20):
        body = _get(client, "/stock_prices", {
            "sort": "date:asc",
            "q": f"code:{code}~date:gte:{start.isoformat()}~date:lte:{end.isoformat()}",
            "size": page_size,
            "page": page,
        })
        batch = body.get("data") or []
        rows.extend(batch)
        total = body.get("totalElements")
        if len(batch) < page_size or (total is not None and len(rows) >= int(total)):
            break
    return rows


def normalise(code: str, row: dict) -> tuple:
    """Map one provider bar onto (ticker, date, open, high, low, close, volume) as text for the staging table."""
    def num(v):
        if v is None:
            return ""
        if isinstance(v, float):
            return str(int(v)) if v.is_integer() else repr(v)
        return str(v)
    return (
        code,
        str(row.get("date") or ""),
        num(row.get("open")),
        num(row.get("high")),
        num(row.get("low")),
        num(row.get("close")),
        num(row.get("nmVolume") if row.get("nmVolume") is not None else row.get("volume")),
    )


def _csv_text(rows: list[tuple]) -> str:
    return CSV_HEADER + "\n" + "\n".join(",".join(r) for r in rows) + "\n"


def _call(cur, sql: str, params: tuple, fetch_first: bool = True):
    """Run one procedure call, drain every result set, and return the first row of the first result set."""
    cur.execute(sql, *params)
    first = cur.fetchone() if (fetch_first and cur.description is not None) else None
    while cur.nextset():
        pass
    return first


def _close_run(db: Db, run_id: int, status: str, error: str | None) -> None:
    """Best-effort closure of a sync run so a failed attempt can never block the next one."""
    try:
        with db.session("operator") as conn:
            cur = conn.cursor()
            cur.execute("UPDATE app.SyncRun SET Status=?,FinishedAt=SYSUTCDATETIME(),ErrorMessage=? "
                        "WHERE SyncRunId=? AND Status='RUNNING'", status, (error or "failed")[:1000], run_id)
            while cur.nextset():
                pass
    except Exception:  # noqa: BLE001 - the original error matters more than this bookkeeping
        log.exception("could not close sync run %s", run_id)


def sync_market(db: Db, cfg: Settings, mode: str = "MANUAL") -> dict:
    """Synchronise the VN30 end-of-day dataset from the provider into SQL Server.

    (1) read configuration and watchlist; (2) fetch from the provider (no database lock is held during
    the network call); (3) create/refresh the market, instruments, dataset and trading calendar;
    (4) stage only rows newer than the last stored session and load them through
    dbo.usp_ImportDailyPrices; (5) close the sync run with the real counts.
    """
    started = time.time()
    today = datetime.now(timezone.utc).date()
    run_id: int | None = None
    try:
        with db.session("operator") as conn:
            cur = conn.cursor()
            row = _call(cur, "SELECT TOP(1) DatasetId,BackfillStartDate,LastStoredSession FROM app.vw_SyncStatus ORDER BY DatasetId", ())
            dataset_id = int(row[0]) if row else None
            start = (row[1] or date(2024, 1, 1)) if row else date(2024, 1, 1)
            last_session = row[2] if row else None
            cur.execute("SELECT Ticker FROM app.ProviderInstrument WHERE IsEnabled=1 ORDER BY Ticker")
            watch = [r[0] for r in cur.fetchall()]
            while cur.nextset():
                pass
            if dataset_id is not None:
                r0 = _call(cur,
                           "EXEC app.usp_StartSyncRun @DatasetId=?,@Mode=?,@Provider=?,@RequestedFrom=?,"
                           "@RequestedTo=?,@TickersRequested=?",
                           (dataset_id, mode, PROVIDER, start, today, len(watch)))
                run_id = int(r0[0])
        if not watch:
            raise ApiError(409, "NO_WATCHLIST", "No enabled instrument in the provider watchlist.")

        with httpx.Client(follow_redirects=True) as client:
            universe = fetch_universe(client)
            names = {u["code"]: u["name"] for u in universe}
            codes = [c for c in watch if c in names] or watch
            fetched: list[tuple] = []
            dates: set[str] = set()
            failures: list[str] = []
            succeeded = 0
            for code in codes:
                try:
                    bars = fetch_bars(client, code, start, today)
                except ProviderError as exc:  # one ticker failing must not discard the others
                    failures.append(f"{code}: {exc}")
                    continue
                succeeded += 1
                for bar in bars:
                    r = normalise(code, bar)
                    if r[1]:
                        dates.add(r[1])
                    fetched.append(r)
        if not fetched:
            raise ProviderError("provider returned no price observations: " + "; ".join(failures[:3]))

        cutoff = last_session.isoformat() if last_session else ""
        new_rows = [r for r in fetched if r[1] > cutoff]
        present = len(fetched) - len(new_rows)
        tickers_json = json.dumps([{"code": c, "name": names.get(c, c)} for c in codes])
        dates_json = json.dumps(sorted(dates))
        observed_through = max(r[1] for r in new_rows) if new_rows else (cutoff or today.isoformat())
        return _persist(db, dataset_id, run_id, codes, tickers_json, dates_json, new_rows, present, start,
                        today, mode, observed_through, failures, succeeded, len(fetched), started)
    except ProviderError as exc:
        if run_id is not None:
            _close_run(db, run_id, "FAILED", str(exc)[:900])
        raise ApiError(502, "PROVIDER_UNAVAILABLE", f"Market data synchronization failed: {exc}") from exc
    except ApiError:
        if run_id is not None:
            _close_run(db, run_id, "FAILED", "synchronization aborted before completion")
        raise


def _persist(db: Db, dataset_id: int | None, run_id: int | None, codes: list[str], tickers_json: str,
             dates_json: str, new_rows: list[tuple], present: int, start: date, today: date, mode: str,
             observed_through: str, failures: list[str], succeeded: int, fetched_count: int,
             started: float) -> dict:
    batch = None
    with db.session("operator") as conn:
        cur = conn.cursor()
        r = _call(cur,
                  "EXEC app.usp_EnsureMarket @MarketCode=?,@MarketName=?,@CurrencyCode=?,@DatasetCode=?,"
                  "@PriceUnit=?,@ProvenanceNote=?,@ObservedThrough=?,@TickersJson=?,@DatesJson=?,@BackfillStartDate=?",
                  (MARKET_CODE, MARKET_NAME, CURRENCY, DATASET_CODE, PRICE_UNIT, PROVENANCE,
                   observed_through, tickers_json, dates_json, start))
        if r is None:
            raise ApiError(500, "BOOTSTRAP_FAILED", "The market dataset could not be created.")
        dataset_id = int(r[0])
        if run_id is None:
            run_id = int(_call(cur,
                               "EXEC app.usp_StartSyncRun @DatasetId=?,@Mode=?,@Provider=?,@RequestedFrom=?,"
                               "@RequestedTo=?,@TickersRequested=?",
                               (dataset_id, mode, PROVIDER, start, today, len(codes)))[0])
        if not new_rows:
            _call(cur,
                  "EXEC app.usp_FinishSyncRun @SyncRunId=?,@Status=?,@TickersSucceeded=?,@RowsFetched=?,"
                  "@RowsInserted=?,@RowsAlreadyPresent=?,@RowsRejected=?,@BatchId=NULL,@ErrorMessage=NULL",
                  (run_id, "SUCCESS" if not failures else "PARTIAL", succeeded, present, 0, present, 0),
                  fetch_first=False)
            return {"sync_run_id": run_id, "dataset_id": dataset_id, "provider": PROVIDER, "mode": mode,
                    "status": "SUCCESS" if not failures else "PARTIAL", "tickers_requested": len(codes),
                    "tickers_succeeded": succeeded, "rows_fetched": fetched_count, "rows_new": 0,
                    "rows_already_present": present, "batch": None, "provider_failures": failures[:10],
                    "elapsed_s": round(time.time() - started, 2)}

        stage = str(uuid.uuid4())
        sha = hashlib.sha256(_csv_text(new_rows).encode("utf-8")).hexdigest()
        cur.fast_executemany = True
        cur.executemany(
            "INSERT stg.DailyPriceImport(StageKey,RowNumber,Ticker,TradeDate,OpenPrice,HighPrice,LowPrice,ClosePrice,Volume)"
            " VALUES(?,?,?,?,?,?,?,?,?)",
            [(stage, i, *r_) for i, r_ in enumerate(new_rows, start=1)])
        cur.fast_executemany = False
        label = f"VNDIRECT sync {start.isoformat()}..{today.isoformat()} [{stage[:8]}]"
        import_err = None
        try:
            _call(cur,
                  "EXEC dbo.usp_ImportDailyPrices @DatasetId=?,@StageKey=?,@SourceLabel=?,@SourceSha256=?,@OnReject=?",
                  (dataset_id, stage, label, sha, "SKIP"), fetch_first=False)
        except Exception as exc:  # noqa: BLE001 - the ledger row is inspected right after
            import_err = exc
        cur.execute("SELECT TOP(1) BatchId,Status,RowsReceived,RowsAccepted,RowsAlreadyPresent,RowsRejected,"
                    "FailureReason FROM api.vw_ImportBatch WHERE DatasetId=? AND SourceSha256=? ORDER BY BatchId DESC",
                    dataset_id, sha)
        b = cur.fetchone()
        while cur.nextset():
            pass
        batch = None if b is None else {
            "batch_id": int(b[0]), "status": b[1], "rows_received": int(b[2]), "rows_accepted": int(b[3]),
            "rows_already_present": int(b[4]), "rows_rejected": int(b[5]), "failure_reason": b[6], "sha256": sha,
        }
        if import_err is not None:
            # The identical payload was imported before: the SHA-256 guard is the correct answer, not a failure.
            if batch is not None and batch["status"] == "FAILED" and "51052" in str(import_err):
                _call(cur,
                      "EXEC app.usp_FinishSyncRun @SyncRunId=?,@Status=?,@TickersSucceeded=?,@RowsFetched=?,"
                      "@RowsInserted=?,@RowsAlreadyPresent=?,@RowsRejected=?,@BatchId=?,@ErrorMessage=NULL",
                      (run_id, "SUCCESS" if not failures else "PARTIAL", succeeded, fetched_count, 0,
                       present, 0, batch["batch_id"]), fetch_first=False)
            else:
                _close_run(db, run_id, "FAILED", str(import_err)[:900])
                raise ApiError(500, "SYNC_IMPORT_FAILED",
                               f"The synchronised rows were refused by SQL Server: {str(import_err)[:300]}") from import_err
        elif batch is None:
            _close_run(db, run_id, "FAILED", "import ledger row missing")
            raise ApiError(500, "SYNC_LEDGER_MISSING", "The import ledger row for this synchronization was not found.")
        else:
            status = "SUCCESS" if (not failures and batch["rows_rejected"] == 0) else "PARTIAL"
            _call(cur,
                  "EXEC app.usp_FinishSyncRun @SyncRunId=?,@Status=?,@TickersSucceeded=?,@RowsFetched=?,"
                  "@RowsInserted=?,@RowsAlreadyPresent=?,@RowsRejected=?,@BatchId=?,@ErrorMessage=?",
                  (run_id, status, succeeded, fetched_count, batch["rows_accepted"],
                   present + batch["rows_already_present"], batch["rows_rejected"], batch["batch_id"],
                   ("provider failures: " + "; ".join(failures[:3])) if failures else None),
                  fetch_first=False)
        return {"sync_run_id": run_id, "dataset_id": dataset_id, "provider": PROVIDER, "mode": mode,
                "status": "SUCCESS" if (not failures and (batch is None or batch["rows_rejected"] == 0)) else "PARTIAL",
                "tickers_requested": len(codes), "tickers_succeeded": succeeded, "rows_fetched": fetched_count,
                "rows_new": len(new_rows), "rows_already_present": present, "batch": batch,
                "provider_failures": failures[:10], "elapsed_s": round(time.time() - started, 2)}
