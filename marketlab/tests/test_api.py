"""The HTTP API against a disposable database: import, export, explorer, SQL Lab, sync and failure behaviour."""
from __future__ import annotations

import csv
import io
import json
import time

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook

from conftest import SESSIONS, admin, scalar
from marketlab import importing
from marketlab.api import create_app
from marketlab.config import Settings


@pytest.fixture(scope="module")
def client(seeded):
    return TestClient(create_app(seeded))


def csv_bytes(rows) -> bytes:
    return ("\n".join([",".join(importing.COLUMNS), *(",".join(map(str, r)) for r in rows)]) + "\n").encode()


def upload(client, data: bytes, name="upload.csv", dataset=2):
    return client.post("/api/data/import/preview", data={"dataset_id": str(dataset)}, files={"file": (name, data)})


def confirm(client, token, on_reject="ABORT"):
    return client.post("/api/data/import/confirm", json={"token": token, "on_reject": on_reject})


def csv_rows(response) -> list[dict]:
    return list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))


def day(i: int) -> str:
    return SESSIONS[i].isoformat()


GOOD = [("ZZA", day(0), 20, 21, 19, 20.5, 1000), ("ZZB", day(0), 45, 46, 44, 45.5, 2000)]
BAD = [("NOPE", day(1), 1, 2, 0.5, 1.5, 1), ("ZZA", "05/01/2026", 1, 2, 0.5, 1.5, 1), ("ZZA", day(1), "abc", 2, 0.5, 1.5, 1),
       ("ZZA", day(2), 1, 2, 0.5, 1.5, -5), ("ZZA", day(3), 5, 2, 1, 1.5, 1), ("ZZA", "2026-01-10", 1, 2, 0.5, 1.5, 1),
       ("ZZC", day(4), 80, 81, 79, 80, 1), ("ZZC", day(4), 80, 82, 79, 81, 1)]


# ------------------------------------------------------------------ status, errors, validation
def test_health_overview_and_reference(client, seeded):
    assert client.get("/api/health").json()["database"] == seeded.database
    overview = client.get("/api/overview").json()
    assert overview["counts"]["Observations"] == scalar(seeded, "SELECT COUNT(*) FROM dbo.DailyPrice")
    assert overview["counts"]["Instruments"] == 4 and len(overview["indexes"]) == 4
    reference = client.get("/api/reference").json()
    assert [d["DatasetCode"] for d in reference["datasets"]] == ["DNSE_EOD", "USER_UPLOADS"]


@pytest.mark.parametrize("url,status", [
    ("/api/market/instruments?sort=drop", 422), ("/api/market/history?ticker=%27%3B--", 422), ("/api/market/instrument/NOPE", 404),
    ("/api/market/compare?tickers=ZZA", 422), ("/api/market/calendar?year=2026&month=13", 422),
    ("/api/market/history?ticker=ZZA&start=2026-02-01&end=2026-01-01", 422), ("/api/db/tables/sys.objects", 404),
    ("/api/lab/views/sysobjects", 404), ("/api/db/tables/dbo.DailyPrice/rows?sort=1%3BDROP", 422), ("/api/nothing", 404),
])
def test_bad_requests_get_readable_errors(client, url, status):
    response = client.get(url)
    assert response.status_code == status, response.text
    body = response.json()
    assert body["detail"] and body["code"] and body["request_id"]


def test_requests_from_other_sites_are_refused(client):
    response = client.post("/api/sync/schedule", json={"enabled": False, "interval_minutes": 60}, headers={"Origin": "https://evil.example"})
    assert response.status_code == 403


def test_every_catalogue_sort_and_filter_works(client):
    for sort in ("ticker", "exchange", "sector", "close", "change", "volume", "date"):
        for desc in ("true", "false"):
            response = client.get(f"/api/market/instruments?sort={sort}&desc={desc}")
            assert response.status_code == 200 and response.json()["total"] == 4, response.text
    only = lambda query: [r["Ticker"] for r in client.get(f"/api/market/instruments?{query}").json()["rows"]]
    assert only("exchange=HNX") == ["ZZH"] and only("index=VN30") == ["ZZA", "ZZC"] and only("search=company+ZZB") == ["ZZB"]
    assert only("search=%25") == []                       # a wildcard typed by the user is literal
    assert only("sector=Ng%C3%A0nh+m%E1%BB%99t") == ["ZZA", "ZZB", "ZZC"]


def test_market_views(client):
    detail = client.get("/api/market/instrument/ZZA").json()
    assert detail["coverage"]["Observations"] == len(SESSIONS) and len(detail["periods"]) == 4
    assert len(client.get("/api/market/history?ticker=ZZA").json()["rows"]) == len(SESSIONS)
    compare = client.get("/api/market/compare?tickers=ZZA,ZZB,ZZH").json()
    assert len(compare["summary"]) == 3
    calendar = client.get("/api/market/calendar?year=2026&month=2&exchange=HOSE").json()
    assert len(calendar["sessions"]) == 20 and all(s["Instruments"] == 3 for s in calendar["sessions"])
    assert len(client.get("/api/market/statistics").json()["rows"]) == 4
    assert len(client.get("/api/market/index-history?code=VN30").json()["rows"]) == len(SESSIONS)


# ------------------------------------------------------------------ import
def test_template_has_headers_only(client):
    text = client.get("/api/data/template?format=csv").content.decode("utf-8-sig")
    assert text.strip() == ",".join(importing.COLUMNS)
    sheet = load_workbook(io.BytesIO(client.get("/api/data/template?format=xlsx").content)).active
    assert [c.value for c in sheet[1]] == importing.COLUMNS and sheet.max_row == 1


def test_provider_dataset_refuses_uploads(client):
    response = upload(client, csv_bytes(GOOD), dataset=1)
    assert response.status_code == 422 and response.json()["code"] == "DATASET_READ_ONLY"


def test_preview_writes_nothing_and_explains_every_rejection(client, seeded):
    before = scalar(seeded, "SELECT COUNT(*) FROM dbo.DailyPrice")
    preview = upload(client, csv_bytes(GOOD + BAD)).json()
    assert preview["counts"] == {"INSERT": 2, "DUPLICATE": 0, "FLAG": 0, "REJECT": 8}
    reasons = sorted(r["ReasonCode"] for r in preview["rows"] if r["Disposition"] == "REJECT")
    assert reasons == sorted(["UNKNOWN_TICKER", "BAD_DATE", "BAD_NUMBER", "NEGATIVE_VOLUME", "OHLC_INVALID",
                              "NOT_TRADING_DAY", "CONFLICT_IN_FILE", "CONFLICT_IN_FILE"])
    assert scalar(seeded, "SELECT COUNT(*) FROM dbo.DailyPrice") == before


def test_abort_loads_nothing_and_records_the_failure(client, seeded):
    before = scalar(seeded, "SELECT COUNT(*) FROM dbo.DailyPrice")
    preview = upload(client, csv_bytes(GOOD + BAD)).json()
    batch = confirm(client, preview["token"], "ABORT").json()
    assert batch["Status"] == "FAILED" and batch["RowsAccepted"] == 0 and batch["RowsRejected"] == 8
    assert scalar(seeded, "SELECT COUNT(*) FROM dbo.DailyPrice") == before
    rejects = client.get(f"/api/data/imports/{batch['BatchId']}/rejects").json()["rows"]
    exported = csv_rows(client.get(f"/api/data/imports/{batch['BatchId']}/rejects/export?format=csv"))
    assert len(rejects) == len(exported) == 8 and exported[0]["ReasonCode"] == rejects[0]["ReasonCode"]
    assert confirm(client, preview["token"]).status_code == 404          # a preview can be confirmed once
    assert scalar(seeded, "SELECT COUNT(*) FROM stg.PriceImport WHERE StageKey = ?", preview["token"]) == 0   # its staged rows are gone


def test_skip_loads_valid_rows_then_refuses_the_same_file(client, seeded):
    data = csv_bytes(GOOD + BAD[:1])
    batch = confirm(client, upload(client, data).json()["token"], "SKIP").json()
    assert (batch["Status"], batch["RowsAccepted"], batch["RowsRejected"]) == ("LOADED", 2, 1)
    again = upload(client, data).json()
    assert again["already_imported_batch"] == batch["BatchId"] and again["counts"]["DUPLICATE"] == 2
    refused = confirm(client, again["token"], "SKIP")
    assert refused.status_code == 409 and refused.json()["code"] == "SQL_51005"


def test_same_rows_in_another_file_are_duplicates_and_changes_are_not_overwritten(client, seeded):
    repeat = [GOOD[0], GOOD[0]]
    batch = confirm(client, upload(client, csv_bytes(repeat)).json()["token"]).json()
    assert (batch["Status"], batch["RowsAccepted"], batch["RowsDuplicate"]) == ("LOADED", 0, 2)
    changed = [("ZZA", day(0), 20, 25, 19, 24, 1000)]
    preview = upload(client, csv_bytes(changed)).json()
    assert preview["rows"][0]["ReasonCode"] == "CONFLICT_EXISTING"
    assert confirm(client, preview["token"]).json()["Status"] == "FAILED"
    close = scalar(seeded, "SELECT ClosePrice FROM dbo.DailyPrice p JOIN dbo.Instrument i ON i.InstrumentId = p.InstrumentId "
                           "WHERE p.DatasetId = 2 AND Ticker = 'ZZA' AND TradeDate = ?", SESSIONS[0])
    assert float(close) == 20.5


def test_xlsx_import(client, seeded):
    book = Workbook()
    book.active.append(importing.COLUMNS)
    book.active.append(["ZZH", SESSIONS[5], 12, 13, 11, 12.5, 500])
    data = io.BytesIO()
    book.save(data)
    preview = upload(client, data.getvalue(), "prices.xlsx").json()
    assert preview["counts"]["INSERT"] == 1
    assert confirm(client, preview["token"]).json()["RowsAccepted"] == 1
    ledger = client.get("/api/data/imports").json()["rows"]
    assert ledger[0]["SourceLabel"] == "prices.xlsx" and ledger[0]["StoredRows"] == 1


def test_oversized_and_wrong_files_are_refused(client):
    assert upload(client, b"x" * (5 * 1024 * 1024 + 1)).status_code == 413
    assert upload(client, b"hello", "notes.txt").status_code == 415


# ------------------------------------------------------------------ export
def test_exports_match_the_database_in_all_formats(client, seeded):
    where = f"dataset_id=1&tickers=ZZA,ZZB&start={day(0)}&end={day(9)}"
    expected = scalar(seeded, "SELECT COUNT(*) FROM dbo.DailyPrice p JOIN dbo.Instrument i ON i.InstrumentId = p.InstrumentId "
                              "WHERE p.DatasetId = 1 AND Ticker IN ('ZZA','ZZB') AND TradeDate BETWEEN ? AND ?", SESSIONS[0], SESSIONS[9])
    response = client.get(f"/api/data/export?{where}&format=csv")
    table = csv_rows(response)
    assert len(table) == expected == 20 and response.headers["x-row-count"] == "20"
    as_json = json.loads(client.get(f"/api/data/export?{where}&format=json").content)
    assert as_json["row_count"] == 20 and float(table[0]["ClosePrice"]) == as_json["rows"][0]["ClosePrice"]
    sheet = load_workbook(io.BytesIO(client.get(f"/api/data/export?{where}&format=xlsx").content)).active
    assert sheet.max_row == 21 and table[0]["SourceCode"] == "DNSE"


def test_import_layout_round_trips_as_duplicates(client):
    data = client.get(f"/api/data/export?dataset_id=2&layout=import&format=csv").content
    preview = upload(client, data).json()
    assert preview["counts"]["REJECT"] == 0 and preview["counts"]["INSERT"] == 0 and preview["counts"]["DUPLICATE"] == preview["total"] > 0


def test_page_exports(client, seeded):
    assert len(csv_rows(client.get("/api/market/instruments/export?format=csv&exchange=HOSE"))) == 3
    assert len(csv_rows(client.get("/api/market/history/export?ticker=ZZA&format=csv"))) == len(SESSIONS)
    assert len(csv_rows(client.get("/api/db/tables/dbo.Instrument/export?format=csv&search=ZZA&column=Ticker"))) == 1
    assert len(csv_rows(client.get("/api/lab/views/vw_LatestPrice/export?format=csv&column=Ticker&value=ZZB"))) >= 1
    assert len(csv_rows(client.post("/api/lab/queries/W01/export?format=csv", json={"params": {"Pattern": "ZZ%"}}))) == 4


def test_stored_text_starting_like_a_formula_is_neutralised_on_export(client, seeded):
    conn = admin(seeded)
    conn.execute("UPDATE dbo.Instrument SET CompanyNameEn = N'=1+1' WHERE Ticker = 'ZZH'")
    try:
        row = next(r for r in csv_rows(client.get("/api/market/instruments/export?format=csv")) if r["Ticker"] == "ZZH")
        assert row["CompanyNameEn"] == "'=1+1"
    finally:
        conn.execute("UPDATE dbo.Instrument SET CompanyNameEn = N'Test company ZZH' WHERE Ticker = 'ZZH'")
        conn.close()


# ------------------------------------------------------------------ explorer, lab, sync
def test_database_explorer(client, seeded):
    tables = client.get("/api/db/tables").json()
    assert len(tables["tables"]) == scalar(seeded, "SELECT COUNT(*) FROM sys.tables")
    assert len(tables["relationships"]) == scalar(seeded, "SELECT COUNT(*) FROM sys.foreign_keys")
    for table in tables["tables"]:
        name = table["TableName"]
        assert client.get(f"/api/db/tables/{name}").status_code == 200, name
        assert client.get(f"/api/db/tables/{name}/rows").status_code == 200, name
    page = client.get("/api/db/tables/dbo.DailyPrice/rows?sort=TradeDate&desc=true&page=2&page_size=10").json()
    assert page["total"] == scalar(seeded, "SELECT COUNT(*) FROM dbo.DailyPrice") and len(page["rows"]) == 10


def test_sql_lab_endpoints(client):
    assert len(client.get("/api/lab/queries").json()["queries"]) == 16
    views = client.get("/api/lab/views").json()["views"]
    for view in views:
        assert client.get(f"/api/lab/views/{view['ViewName']}").status_code == 200, view["ViewName"]
    assert len(views) >= 3
    procedures = client.get("/api/lab/procedures").json()["procedures"]
    for procedure in [p for p in procedures if p["Runnable"]]:
        response = client.post(f"/api/lab/procedures/{procedure['Name']}/run", json={"params": {}})
        if procedure["Name"] == "dbo.usp_GetInstrumentSummary":
            assert response.status_code == 404          # the default ticker FPT does not exist in the test database
            response = client.post(f"/api/lab/procedures/{procedure['Name']}/run", json={"params": {"Ticker": "ZZA"}})
        if procedure["Name"] == "dbo.usp_CompareInstruments":
            response = client.post(f"/api/lab/procedures/{procedure['Name']}/run", json={"params": {"Tickers": "ZZA,ZZB"}})
        assert response.status_code == 200, (procedure["Name"], response.text)
    functions = client.get("/api/lab/functions").json()["functions"]
    for function in [f for f in functions if f["Runnable"]]:
        params = {"Ticker": "ZZA"} if function["Name"] == "dbo.fn_PriceHistory" else {}
        response = client.post(f"/api/lab/functions/{function['Name']}/run", json={"params": params})
        assert response.status_code == 200, (function["Name"], response.text)
    assert client.post("/api/lab/procedures/dbo.usp_ImportDailyPrices/run", json={"params": {}}).status_code == 404
    assert client.post("/api/lab/queries/W01/run", json={"params": {"Extra": "1"}}).status_code == 422
    for case in ("cross_section", "history"):
        assert client.post(f"/api/lab/performance/{case}").json()["same_result"]


def test_manual_sync_through_the_api(client, seeded, fake_market):
    response = client.post("/api/sync/run", json={"mode": "MANUAL"})
    assert response.status_code == 202, response.text
    for _ in range(100):
        state = client.get("/api/sync").json()
        if not state["running"]:
            break
        time.sleep(0.1)
    job = state["jobs"][0]
    assert job["Status"] == "SUCCEEDED" and job["RowsInserted"] == 0
    assert len(client.get(f"/api/sync/jobs/{job['JobId']}").json()["items"]) == 4
    assert client.post("/api/sync/schedule", json={"enabled": True, "interval_minutes": 5}).status_code == 422
    assert client.post("/api/sync/schedule", json={"enabled": True, "interval_minutes": 120}).status_code == 200
    assert client.get("/api/sync").json()["schedule"]["IntervalMinutes"] == 120
    quality = client.get("/api/data/quality").json()
    assert {c["CheckName"] for c in quality["checks"]} >= {"MISSING_SESSIONS", "MOVE_BEYOND_LIMIT", "PENDING_REVISIONS"}


def test_database_unavailable_is_reported_not_crashed():
    cfg = Settings(server="localhost\\MARKETLAB_NO_SUCH_INSTANCE", database="MarketLab_t_unreachable")
    response = TestClient(create_app(cfg), raise_server_exceptions=False).get("/api/health")
    assert response.status_code == 503 and response.json()["code"] == "DATABASE_UNAVAILABLE"
    assert "Driver" not in response.text and "localhost" not in response.text


def test_missing_database_is_reported(make_settings):
    cfg = make_settings()                                   # never created
    response = TestClient(create_app(cfg), raise_server_exceptions=False).get("/api/overview")
    assert response.status_code == 503 and response.json()["code"].startswith("DATABASE_")
