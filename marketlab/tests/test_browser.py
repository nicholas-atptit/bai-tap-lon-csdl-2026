"""End to end in a real browser (Microsoft Edge): the built interface, the API and SQL Server together, on a
disposable database. Skipped when the interface has not been built or no browser is available."""
from __future__ import annotations

import csv
import socket
import tempfile
import threading
import time
from pathlib import Path

import pytest
import uvicorn

from conftest import SESSIONS, scalar
from marketlab import importing
from marketlab.api import create_app
from marketlab.config import ROOT

sync_api = pytest.importorskip("playwright.sync_api")
pytestmark = pytest.mark.skipif(not (ROOT / "frontend" / "dist" / "index.html").exists(), reason="run `npm run build` first")


@pytest.fixture(scope="module")
def base_url(seeded):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(seeded), host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(10)


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        try:
            instance = p.chromium.launch(channel="msedge")
        except sync_api.Error as exc:
            pytest.skip(f"no browser: {exc}")
        yield instance
        instance.close()


@pytest.fixture
def page(browser, base_url):
    context = browser.new_context(viewport={"width": 1440, "height": 900}, accept_downloads=True)
    page = context.new_page()
    problems: list[str] = []
    page.on("pageerror", lambda e: problems.append(str(e)))
    page.expected_status = []           # a test that provokes a refusal names the status it expects
    page.on("console", lambda m: m.type == "error" and not any(f"status of {s}" in m.text for s in page.expected_status)
            and problems.append(m.text))
    page.on("response", lambda r: r.status >= 500 and problems.append(f"{r.status} {r.url}"))
    page.goto(base_url)
    yield page
    context.close()
    assert problems == []


def go(page, base_url, route):
    page.goto(f"{base_url}/#/{route}")
    page.wait_for_load_state("networkidle")


def expect(locator):
    return sync_api.expect(locator)


def test_overview_numbers_match_the_database(page, base_url, seeded):
    go(page, base_url, "overview")
    expect(page.get_by_test_id("kpi-observations")).to_have_text(f"{scalar(seeded, 'SELECT COUNT(*) FROM dbo.DailyPrice'):,}")
    expect(page.get_by_test_id("kpi-instruments")).to_have_text("4")
    expect(page.get_by_test_id("kpi-latest")).to_have_text(SESSIONS[-1].strftime("%d/%m/%Y"))


@pytest.mark.parametrize("route", [
    "overview", "market/instruments", "market/instrument/ZZA", "market/statistics", "market/calendar", "data/datasets", "data/import",
    "data/history", "data/export", "data/sync", "data/quality", "explorer/tables/dbo.Instrument", "explorer/tables/stg.PriceImport",
    "explorer/erd", "lab/queries", "lab/views", "lab/procedures", "lab/functions", "lab/transactions", "lab/performance"])
def test_every_page_renders_without_errors(page, base_url, route):
    go(page, base_url, route)
    expect(page.locator("[aria-busy=true]")).to_have_count(0)
    expect(page.locator("[role=alert]")).to_have_count(0)
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    assert page.evaluate("[...document.images].every(i => i.complete && i.naturalWidth > 0)")


def test_search_and_open_an_instrument(page, base_url):
    go(page, base_url, "market/instruments")
    page.get_by_label("Tìm mã hoặc tên doanh nghiệp").fill("ZZB")
    table = page.get_by_test_id("instruments")
    expect(table.locator("tbody tr")).to_have_count(1)
    expect(table).to_contain_text("Công ty thử nghiệm ZZB")
    table.get_by_role("link", name="ZZB").click()
    expect(page.get_by_test_id("profile")).to_contain_text("Test company ZZB")
    expect(page.get_by_test_id("history").locator("tbody tr")).to_have_count(20)


def test_downloaded_export_matches_the_table(page, base_url):
    go(page, base_url, "market/instrument/ZZA")
    page.get_by_role("button", name="Tất cả", exact=True).click()
    with page.expect_download() as info:
        page.get_by_test_id("export-history").get_by_test_id("export-csv").click()
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / "out.csv"
        info.value.save_as(target)
        rows = list(csv.DictReader(target.read_text(encoding="utf-8-sig").splitlines()))
    assert len(rows) == len(SESSIONS) and rows[0]["Ticker"] == "ZZA"


def test_import_through_the_interface(page, base_url, seeded):
    go(page, base_url, "data/import")
    text = "\n".join([",".join(importing.COLUMNS), f"ZZA,{SESSIONS[0]},20,21,19,20.5,1000", f"NOPE,{SESSIONS[0]},1,2,0.5,1.5,1"]) + "\n"
    before = scalar(seeded, "SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId = 2")
    page.get_by_test_id("file").set_input_files({"name": "browser.csv", "mimeType": "text/csv", "buffer": text.encode()})
    page.get_by_role("button", name="Xem trước").click()
    expect(page.get_by_test_id("kpi-new")).to_have_text("1")
    expect(page.get_by_test_id("kpi-rejected")).to_have_text("1")
    page.get_by_label("Nếu có dòng bị từ chối").select_option("SKIP")
    page.get_by_role("button", name="Xác nhận nạp").click()
    expect(page.get_by_test_id("import-result")).to_contain_text("đã nạp 1 dòng")
    assert scalar(seeded, "SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId = 2") == before + 1
    go(page, base_url, "data/history")
    expect(page.get_by_test_id("ledger")).to_contain_text("browser.csv")


def test_invalid_file_shows_a_vietnamese_message(page, base_url):
    page.expected_status = [422]
    go(page, base_url, "data/import")
    page.get_by_test_id("file").set_input_files({"name": "wrong.csv", "mimeType": "text/csv", "buffer": b"a,b\n1,2\n"})
    page.get_by_role("button", name="Xem trước").click()
    expect(page.get_by_role("alert")).to_contain_text("Các cột phải đúng là")


def test_run_a_business_query(page, base_url):
    go(page, base_url, "lab/queries/W04")
    page.get_by_role("button", name="Chạy").click()
    result = page.get_by_test_id("query-result")
    expect(result.get_by_test_id("result-summary")).to_contain_text("3 dòng")
    expect(result).to_contain_text("Bị loại")


def test_integrity_and_transaction_buttons(page, base_url, seeded):
    go(page, base_url, "lab/transactions")
    page.get_by_role("button", name="Khóa chính").click()
    expect(page.get_by_test_id("integrity-result")).to_contain_text("Cơ sở dữ liệu đã chặn")
    page.get_by_role("button", name="ROLLBACK hai dòng").click()
    expect(page.get_by_test_id("transaction-result")).to_contain_text("Đã phát ROLLBACK")


def test_view_filter_and_procedure_execution(page, base_url):
    go(page, base_url, "lab/views/vw_LatestPrice")
    page.get_by_label("Cột cần lọc").select_option("Ticker")
    page.get_by_label("Giá trị lọc").fill("ZZH")
    expect(page.get_by_test_id("view-rows").locator("tbody tr")).to_have_count(1)
    go(page, base_url, "lab/procedures/dbo.usp_CompareInstruments")
    page.get_by_label("Các mã (phân tách bằng dấu phẩy)").fill("ZZA,ZZB")
    page.get_by_role("button", name="Thực thi").click()
    expect(page.get_by_test_id("module-result")).to_contain_text("Tập kết quả 2")


def test_explorer_shows_keys_and_normalization(page, base_url):
    go(page, base_url, "explorer/tables/dbo.DailyPrice")
    expect(page.get_by_test_id("candidate-keys")).to_have_text("(DatasetId, InstrumentId, TradeDate)")
    expect(page.get_by_test_id("constraints")).to_contain_text("CK_DailyPrice_OHLC")
    go(page, base_url, "explorer/erd")
    page.get_by_role("button", name="Vật lý: vận hành").click()
    expect(page.get_by_test_id("erd")).to_have_attribute("src", "/erd-physical-operations.svg")


def test_synchronize_button_without_a_provider_call(page, base_url, fake_market):
    go(page, base_url, "data/sync")
    before = page.get_by_test_id("sync-jobs").locator("tbody tr").count()
    page.get_by_role("button", name="Đồng bộ ngay").click()
    expect(page.get_by_test_id("sync-jobs").locator("tbody tr")).to_have_count(before + 1)
    expect(page.get_by_test_id("kpi-job-status")).to_have_text("Thành công")
