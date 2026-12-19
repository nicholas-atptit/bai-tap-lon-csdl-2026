"""Synchronization, idempotency, restatements, failures, interrupted jobs, concurrency and the worker.
The tests in this file run in order against one disposable database."""
from __future__ import annotations

import threading
import uuid

import pytest
from fastapi.testclient import TestClient

from conftest import FINAL_DATE, SESSIONS, admin, bar, scalar, seed_reference
from marketlab import providers, sync, worker
from marketlab.api import create_app
from marketlab.db import Db
from marketlab.deploy import deploy
from marketlab.errors import ApiError

TOTAL = 4 * len(SESSIONS)


@pytest.fixture(scope="module")
def cfg(make_settings):
    settings = make_settings()
    deploy(settings)
    seed_reference(settings)
    return settings


def prices(cfg) -> str:
    return scalar(cfg, "SELECT CONCAT(COUNT(*), ':', CHECKSUM_AGG(CHECKSUM(DatasetId, InstrumentId, TradeDate, ClosePrice, Volume))) FROM dbo.DailyPrice")


def test_initial_load(cfg, fake_market):
    summary = sync.run_sync(Db(cfg), "BACKFILL")
    assert (summary["Status"], summary["RowsInserted"], summary["Instruments"]) == ("SUCCEEDED", TOTAL, 4)
    assert scalar(cfg, "SELECT COUNT(*) FROM dbo.TradingSession WHERE ExchangeId = 1") == len(SESSIONS)
    assert scalar(cfg, "SELECT COUNT(*) FROM dbo.IndexPrice") == 4 * len(SESSIONS)
    assert scalar(cfg, "SELECT COUNT(*) FROM stg.PriceImport") == 0


def test_repeating_the_run_inserts_nothing(cfg, fake_market):
    before = prices(cfg)
    for mode in ("MANUAL", "BACKFILL"):
        summary = sync.run_sync(Db(cfg), mode)
        assert (summary["Status"], summary["RowsInserted"], summary["RowsFlagged"]) == ("SUCCEEDED", 0, 0)
    assert prices(cfg) == before
    assert scalar(cfg, "SELECT COUNT(*) FROM dbo.IndexPrice") == 4 * len(SESSIONS)


def test_incremental_run_asks_only_for_recent_sessions(cfg, fake_market):
    sync.run_sync(Db(cfg), "MANUAL")
    stock_calls = [c for c in fake_market.calls if c[0] == "stock"]
    assert len(stock_calls) == 4 and all((FINAL_DATE - c[2]).days == sync.OVERLAP_DAYS for c in stock_calls)


def test_restated_price_is_queued_not_overwritten(cfg, fake_market):
    day = SESSIONS[-2]
    old = fake_market.bars["ZZA"][day]
    fake_market.bars["ZZA"][day] = (old[0], old[1] + 1, old[2], old[3] + 0.5, old[4])
    summary = sync.run_sync(Db(cfg), "MANUAL")
    assert summary["RowsFlagged"] >= 1 and summary["RowsInserted"] == 0
    stored = "SELECT ClosePrice FROM dbo.DailyPrice p JOIN dbo.Instrument i ON i.InstrumentId = p.InstrumentId WHERE Ticker = 'ZZA' AND TradeDate = ?"
    assert float(scalar(cfg, stored, day)) == pytest.approx(old[3])
    assert scalar(cfg, "SELECT COUNT(*) FROM ops.PriceRevision WHERE Status = 'PENDING'") == 1
    sync.run_sync(Db(cfg), "MANUAL")                      # seen again: still one pending record
    assert scalar(cfg, "SELECT COUNT(*) FROM ops.PriceRevision") == 1

    revision = scalar(cfg, "SELECT RevisionId FROM ops.PriceRevision")
    Db(cfg).query("operator", "EXEC ops.usp_ResolvePriceRevision ?, 'APPLIED'", (revision,))
    assert float(scalar(cfg, stored, day)) == pytest.approx(old[3] + 0.5)
    with pytest.raises(ApiError) as again:
        Db(cfg).query("operator", "EXEC ops.usp_ResolvePriceRevision ?, 'DISMISSED'", (revision,))
    assert again.value.code == "SQL_51031"


def test_one_failing_instrument_gives_a_partial_run(cfg, fake_market):
    fake_market.failing = {"ZZC"}
    summary = sync.run_sync(Db(cfg), "MANUAL")
    assert (summary["Status"], summary["FailedInstruments"]) == ("PARTIAL", 1)
    assert scalar(cfg, "SELECT COUNT(*) FROM ops.SyncJobItem WHERE JobId = ? AND Status = 'FAILED'", summary["JobId"]) == 1


def test_provider_outage_fails_the_job_and_keeps_stored_data(cfg, fake_market):
    before = prices(cfg)
    fake_market.failing = {"VNINDEX", "VN30", "HNX", "HNX30", "ZZA", "ZZB", "ZZC", "ZZH"}
    summary = sync.run_sync(Db(cfg), "MANUAL")
    assert summary["Status"] == "FAILED" and summary["ErrorMessage"]
    assert prices(cfg) == before
    assert scalar(cfg, "SELECT COUNT(*) FROM ops.SyncJob WHERE Status = 'RUNNING'") == 0


def test_interrupted_job_is_recovered(cfg, fake_market):
    conn = admin(cfg)
    conn.execute("INSERT ops.SyncJob(DatasetId, Mode, RequestedFrom, RequestedTo, StartedAt) "
                 "VALUES (1, 'SCHEDULED', '2026-01-01', '2026-03-31', DATEADD(hour, -2, SYSUTCDATETIME()))")
    conn.close()
    summary = sync.run_sync(Db(cfg), "MANUAL")
    assert summary["Status"] == "SUCCEEDED"
    message = scalar(cfg, "SELECT TOP 1 ErrorMessage FROM ops.SyncJob WHERE ErrorMessage LIKE N'Bị ngắt%'")
    assert message and scalar(cfg, "SELECT COUNT(*) FROM ops.SyncJob WHERE Status = 'RUNNING'") == 0


def test_a_recent_running_job_blocks_a_second_one(cfg, fake_market):
    conn = admin(cfg)
    conn.execute("INSERT ops.SyncJob(DatasetId, Mode, RequestedFrom, RequestedTo) VALUES (1, 'MANUAL', '2026-01-01', '2026-03-31')")
    try:
        with pytest.raises(ApiError) as caught:
            sync.run_sync(Db(cfg), "MANUAL")
        assert caught.value.code == "SQL_51020"
    finally:
        conn.execute("DELETE FROM ops.SyncJob WHERE Status = 'RUNNING'")
        conn.close()


def race(worker_fn, count: int = 2) -> list:
    barrier, out = threading.Barrier(count), [None] * count

    def run(i):
        barrier.wait()
        try:
            out[i] = worker_fn(i)
        except ApiError as exc:
            out[i] = exc

    threads = [threading.Thread(target=run, args=(i,)) for i in range(count)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(60)
    return out


def test_concurrent_job_starts_leave_exactly_one_running(cfg):
    out = race(lambda i: Db(cfg).query("operator", "EXEC ops.usp_StartSyncJob 1, 'MANUAL', '2026-01-01', '2026-03-31'"), 4)
    assert sum(1 for r in out if not isinstance(r, ApiError)) == 1
    assert scalar(cfg, "SELECT COUNT(*) FROM ops.SyncJob WHERE Status = 'RUNNING'") == 1
    conn = admin(cfg)
    conn.execute("UPDATE ops.SyncJob SET Status = 'FAILED', FinishedAt = SYSUTCDATETIME() WHERE Status = 'RUNNING'")
    conn.close()


def test_concurrent_imports_never_duplicate_a_row(cfg):
    """Two sessions load the same 40 new rows at the same moment: the application lock serialises them."""
    staged = [("ZZA", d.isoformat(), "20", "21", "19", "20.5", "1000") for d in SESSIONS[:40]]

    def load(i):
        key = str(uuid.uuid4())
        with Db(cfg).session("operator") as conn:
            cur = conn.cursor()
            cur.executemany("INSERT stg.PriceImport(StageKey, RowNumber, Ticker, TradeDate, OpenPrice, HighPrice, LowPrice, ClosePrice, Volume) "
                            "VALUES (?,?,?,?,?,?,?,?,?)", [(key, n, *r) for n, r in enumerate(staged, 1)])
        return Db(cfg).query("operator", "EXEC dbo.usp_ImportDailyPrices 2, ?, 'FILE_UPLOAD', N'race', ?, 'SKIP'", (key, str(i) * 64))[0]

    out = race(load)
    assert not any(isinstance(r, ApiError) for r in out), out
    assert sorted(r["RowsAccepted"] for r in out) == [0, 40]
    assert sorted(r["RowsDuplicate"] for r in out) == [0, 40]
    assert scalar(cfg, "SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId = 2") == 40


def test_worker_runs_only_when_due(cfg, fake_market):
    conn = admin(cfg)
    conn.execute("UPDATE ops.SyncJob SET StartedAt = DATEADD(hour, -3, StartedAt), FinishedAt = DATEADD(hour, -3, FinishedAt)")
    db = Db(cfg)
    assert worker.tick(db).startswith("SUCCEEDED")
    assert scalar(cfg, "SELECT TOP 1 Mode FROM ops.SyncJob ORDER BY JobId DESC") == "SCHEDULED"
    assert worker.tick(db) == "idle"                      # not due again
    conn.execute("UPDATE ops.SyncJob SET StartedAt = DATEADD(hour, -3, StartedAt); UPDATE ops.SyncSchedule SET IsEnabled = 0")
    assert worker.tick(db) == "idle"                      # disabled
    conn.execute("UPDATE ops.SyncSchedule SET IsEnabled = 1")
    conn.close()
    assert worker.run(cfg, once=True) == 0
    assert scalar(cfg, "SELECT Status FROM ops.WorkerHeartbeat") == "IDLE"


def test_reference_load_is_idempotent(cfg):
    counts = lambda: scalar(cfg, "SELECT CONCAT((SELECT COUNT(*) FROM dbo.Instrument), '/', (SELECT COUNT(*) FROM dbo.Industry), '/', "
                                 "(SELECT COUNT(*) FROM dbo.IndexSnapshot), '/', (SELECT COUNT(*) FROM dbo.IndexSnapshotMember))")
    before = counts()
    seed_reference(cfg)
    assert counts() == before == "4/3/3/5"


def test_instrument_management(cfg, fake_market, monkeypatch):
    client = TestClient(create_app(cfg))
    profile = {"code": "ZZN", "floor": "HOSE", "companyName": "Công ty mới", "companyNameEng": "New test company"}
    monkeypatch.setattr(providers, "company_profiles", lambda http, codes: [profile] if codes == ["ZZN"] else [])
    monkeypatch.setattr(providers, "industries", lambda http: [])
    assert client.post("/api/market/instruments", json={"ticker": "zzn"}).status_code == 201
    assert client.post("/api/market/instruments", json={"ticker": "ZZN"}).json()["code"] == "INSTRUMENT_EXISTS"
    assert client.post("/api/market/instruments", json={"ticker": "QQQ"}).json()["code"] == "TICKER_NOT_LISTED"
    assert client.post("/api/market/instruments", json={"ticker": "a;--"}).status_code == 422

    fake_market.bars["ZZN"] = {d: bar(30.0, i) for i, d in enumerate(SESSIONS)}
    summary = sync.run_sync(Db(cfg), "MANUAL")
    assert (summary["Instruments"], summary["RowsInserted"]) == (5, len(SESSIONS))   # full history for the new one only

    assert client.post("/api/market/instrument/ZZN/tracking", json={"tracked": False}).json() == {"Ticker": "ZZN", "IsTracked": False}
    assert client.get("/api/market/instrument/ZZN").json()["profile"]["IsTracked"] is False
    assert sync.run_sync(Db(cfg), "MANUAL")["Instruments"] == 4
    assert scalar(cfg, "SELECT COUNT(*) FROM dbo.DailyPrice p JOIN dbo.Instrument i ON i.InstrumentId = p.InstrumentId "
                       "WHERE Ticker = 'ZZN'") == len(SESSIONS)                    # history is kept
    assert client.post("/api/market/instrument/NOPE/tracking", json={"tracked": True}).status_code == 404
