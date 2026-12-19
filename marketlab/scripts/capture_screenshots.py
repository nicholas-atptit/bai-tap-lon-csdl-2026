"""Screenshots of the running application for the report and slides, and the import demonstration file.

Usage (from marketlab/backend, application running on --url):
    uv run python ../scripts/capture_screenshots.py

Read-only pages come from the live application. The import screens are taken on a disposable copy of the
operational database (built from the generated SQL scripts), so nothing is written to the operational one.
The demonstration file holds genuine rows; four of them are deliberately damaged to show rejection."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import socket
import sys
import threading
import time
from pathlib import Path

import pyodbc
import uvicorn
from playwright.sync_api import Page, expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))
from export_sql import OUT, build, sqlcmd  # noqa: E402
from marketlab.api import create_app  # noqa: E402
from marketlab.config import Settings  # noqa: E402

SHOTS = ROOT / "deliverables" / "screenshots"
DEMO_FILE = ROOT / "deliverables" / "demo" / "import_demo.csv"


def demo_file(cfg: Settings) -> None:
    conn = pyodbc.connect(cfg.connection_string(), autocommit=True)
    rows = conn.execute("SELECT i.Ticker, p.TradeDate, p.OpenPrice, p.HighPrice, p.LowPrice, p.ClosePrice, p.Volume FROM dbo.DailyPrice p "
                        "JOIN dbo.Instrument i ON i.InstrumentId = p.InstrumentId WHERE i.Ticker IN ('FPT','VNM','HPG') AND p.DatasetId = 1 "
                        "AND p.TradeDate IN (SELECT TOP (3) TradeDate FROM dbo.TradingSession WHERE ExchangeId = 1 ORDER BY TradeDate DESC) "
                        "ORDER BY i.Ticker, p.TradeDate").fetchall()
    conn.close()
    plain = lambda v: format(v.normalize(), "f") if hasattr(v, "normalize") else str(v)
    good = [[r[0], r[1].isoformat(), *map(plain, r[2:6]), str(r[6])] for r in rows]
    first = good[0]
    saturday = dt.date.fromisoformat(first[1])
    saturday += dt.timedelta(days=(5 - saturday.weekday()) % 7)
    damaged = [
        [first[0] + "X", *first[1:]],                                             # unknown ticker
        [first[0], dt.date.fromisoformat(first[1]).strftime("%d/%m/%Y"), *first[2:]],  # wrong date format
        [first[0], saturday.isoformat(), *first[2:]],                             # not a trading day
        [good[1][0], good[1][1], good[1][2], good[1][4], good[1][3], good[1][5], good[1][6]],  # high and low swapped
    ]
    DEMO_FILE.parent.mkdir(parents=True, exist_ok=True)
    DEMO_FILE.write_text("Ticker,TradeDate,Open,High,Low,Close,Volume\n" + "".join(",".join(r) + "\n" for r in good + damaged), encoding="utf-8")
    print(f"demo file: {len(good)} genuine rows + {len(damaged)} damaged copies")


def settle(page: Page) -> None:
    page.wait_for_load_state("networkidle")
    page.wait_for_function("!document.querySelector('[aria-busy=true]')", timeout=60000)
    page.wait_for_timeout(250)


MARKS: dict[str, dict] = {}
WIDTH, HEIGHT = 1280, 800


def shot(page: Page, name: str, locator=None, marks: dict | None = None) -> None:
    """Save the window and, for the slides and handovers, where each marked element sits (fractions of the image)."""
    settle(page)
    if locator is not None:                      # bring a section to the top of the window
        locator.evaluate("e => window.scrollTo(0, e.getBoundingClientRect().top + window.scrollY - 70)")
        page.wait_for_timeout(200)
    else:
        page.evaluate("window.scrollTo(0, 0)")
    alerts = page.locator("[role=alert]").all_inner_texts()
    assert not alerts, f"{name}: {alerts}"
    boxes = {}
    for key, mark in (marks or {}).items():
        box = mark.first.bounding_box()
        assert box, f"{name}: no element for mark {key}"
        x0, y0 = max(box["x"], 0), max(box["y"], 0)
        x1, y1 = min(box["x"] + box["width"], WIDTH), min(box["y"] + box["height"], HEIGHT)
        assert x1 > x0 and y1 > y0, f"{name}: mark {key} is outside the window"
        boxes[key] = [round(x0 / WIDTH, 4), round(y0 / HEIGHT, 4), round((x1 - x0) / WIDTH, 4), round((y1 - y0) / HEIGHT, 4)]
    MARKS[name] = boxes
    page.screenshot(path=SHOTS / f"{name}.png")
    print("shot", name)


def go(page: Page, base: str, route: str) -> None:
    page.goto(f"{base}/#/{route}")
    settle(page)


def panel(page: Page, title: str):
    return page.locator("section.panel").filter(has=page.get_by_role("heading", name=title, exact=False)).first


def button(page: Page, name: str):
    return page.get_by_role("button", name=name, exact=True)


def live(page: Page, base: str) -> None:
    t = page.get_by_test_id
    go(page, base, "overview")
    shot(page, "overview", marks={"kpis": page.locator(".stats"), "chart": panel(page, "Chỉ số thị trường"), "header": page.locator("header").first})
    go(page, base, "market/instruments")
    shot(page, "market-instruments", marks={"search": page.get_by_label("Tìm mã hoặc tên doanh nghiệp"), "export": t("export-instruments"), "table": t("instruments")})
    go(page, base, "market/instrument/FPT")
    shot(page, "instrument-fpt", marks={"profile": t("profile"), "periods": t("periods")})
    shot(page, "instrument-fpt-chart", page.get_by_role("heading", name="Giá và khối lượng"),
         marks={"chart": panel(page, "Giá và khối lượng"), "history": panel(page, "Lịch sử giá theo ngày")})
    go(page, base, "market/compare")
    if not t("comparison").count():
        button(page, "So sánh").click()
    shot(page, "market-compare", marks={"form": page.get_by_label("Các mã"), "chart": page.locator("figure.chart"), "table": t("comparison")})
    go(page, base, "market/statistics")
    shot(page, "market-statistics", marks={"table": t("statistics")})
    go(page, base, "market/calendar")
    shot(page, "market-calendar", marks={"calendar": t("calendar"), "month": t("calendar-month")})
    go(page, base, "data/datasets")
    shot(page, "data-datasets", marks={"table": t("datasets")})
    go(page, base, "data/history")
    shot(page, "data-history", marks={"ledger": t("ledger")})
    go(page, base, "data/export")
    shot(page, "data-export", marks={"buttons": t("export-prices"), "form": panel(page, "Xuất dữ liệu giá")})
    go(page, base, "data/sync")
    shot(page, "data-sync", marks={"stats": page.locator(".stats"), "run": button(page, "Đồng bộ ngay"), "jobs": t("sync-jobs")})
    go(page, base, "data/quality")
    shot(page, "data-quality", marks={"checks": t("quality-checks")})
    go(page, base, "explorer/tables")
    shot(page, "explorer-tables", marks={"list": panel(page, "Danh sách bảng"), "columns": t("columns")})
    go(page, base, "explorer/tables/dbo.DailyPrice")
    shot(page, "explorer-dailyprice", marks={"columns": t("columns"), "keys": panel(page, "Khóa và chuẩn hóa")})
    shot(page, "explorer-constraints", page.get_by_role("heading", name="Ràng buộc"),
         marks={"constraints": t("constraints"), "indexes": t("indexes")})
    go(page, base, "explorer/tables/dbo.Instrument")
    shot(page, "explorer-records", page.get_by_role("heading", name="Nội dung bảng"), marks={"rows": t("table-rows")})
    go(page, base, "explorer/erd")
    shot(page, "explorer-erd", marks={"erd": t("erd")})

    go(page, base, "lab/queries/W04")
    button(page, "Chạy").click()
    settle(page)
    shot(page, "lab-query", marks={"library": panel(page, "Thư viện truy vấn"), "run": button(page, "Chạy"), "result": t("query-result")})
    go(page, base, "lab/queries/W05")
    button(page, "Chạy").click()
    settle(page)
    shot(page, "lab-query-having", marks={"run": button(page, "Chạy"), "result": t("query-result")})
    go(page, base, "lab/views/vw_LatestPrice")
    shot(page, "lab-view", marks={"rows": t("view-rows")})
    go(page, base, "lab/procedures/dbo.usp_GetInstrumentSummary")
    button(page, "Thực thi").click()
    settle(page)
    shot(page, "lab-procedure", marks={"run": button(page, "Thực thi"), "result": t("module-result")})
    go(page, base, "lab/functions/dbo.fn_PriceHistory")
    button(page, "Gọi hàm").click()
    settle(page)
    shot(page, "lab-function", marks={"run": button(page, "Gọi hàm"), "result": t("module-result")})
    go(page, base, "lab/transactions")
    button(page, "ROLLBACK hai dòng").click()
    settle(page)
    button(page, "CHECK").click()
    settle(page)
    shot(page, "lab-transactions", marks={"transaction": t("transaction-result"), "integrity": t("integrity-result")})
    go(page, base, "lab/performance")
    for measure in button(page, "Đo").all():
        measure.click()
        settle(page)
    t("measurements").first.wait_for()
    shot(page, "lab-performance", marks={"first": t("measurements")})


def imports(page: Page, base: str) -> None:
    """Invalid rows: preview, then ABORT (nothing written), then SKIP (valid rows written). Disposable copy only."""
    t = page.get_by_test_id
    for mode, result_name in (("ABORT", "import-abort"), ("SKIP", "import-result")):
        go(page, base, "data/history")
        go(page, base, "data/import")
        t("file").set_input_files(str(DEMO_FILE))
        button(page, "Xem trước").click()
        t("preview").wait_for()
        if mode == "ABORT":
            shot(page, "import-preview", t("preview"), marks={"counts": page.locator(".stats"), "rows": t("preview-rows"),
                                                              "confirm": button(page, "Xác nhận nạp")})
        page.get_by_label("Nếu có dòng bị từ chối").select_option(mode)
        button(page, "Xác nhận nạp").click()
        t("import-result").wait_for()
        t("import-result").scroll_into_view_if_needed()
        shot(page, result_name, t("preview"), marks={"result": t("import-result")})
    go(page, base, "data/history")
    t("ledger").get_by_role("button", name="4", exact=True).first.click()
    t("rejects").wait_for()
    shot(page, "import-rejects", marks={"ledger": t("ledger"), "rejects": t("rejects")})


def synchronisation(page: Page, base: str, cfg: Settings, database: str) -> None:
    """Remove the latest session from the DISPOSABLE copy, then let a real DNSE synchronisation bring it back."""
    assert database.startswith("MarketLab_t_")
    conn = pyodbc.connect(cfg.connection_string(database), autocommit=True)
    removed = conn.execute("DELETE FROM dbo.DailyPrice WHERE DatasetId = 1 AND TradeDate = "
                           "(SELECT MAX(TradeDate) FROM dbo.DailyPrice WHERE DatasetId = 1)").rowcount
    conn.close()
    t = page.get_by_test_id
    go(page, base, "data/sync")
    page.reload()
    settle(page)
    shot(page, "sync-before", marks={"last": t("kpi-last-session"), "run": button(page, "Đồng bộ ngay")})
    button(page, "Đồng bộ ngay").click()
    expect(t("kpi-job-status")).to_have_text("Thành công", timeout=180000)
    page.reload()
    settle(page)
    shot(page, "sync-after", marks={"last": t("kpi-last-session"), "status": t("kpi-job-status"), "jobs": t("sync-jobs")})
    print(f"sync demo: removed {removed} rows of the latest session, then synchronised from DNSE")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8010")
    args = parser.parse_args()
    cfg = Settings.from_env()
    SHOTS.mkdir(parents=True, exist_ok=True)
    demo_file(cfg)

    name = f"MarketLab_t_{dt.datetime.now():%y%m%d%H%M%S}_{os.getpid()}_shots"
    work = OUT / "_shots"
    work.mkdir(parents=True, exist_ok=True)
    server = thread = None
    try:
        scripts = build(cfg, name)
        for file in ("01_deploy_all.sql", "02_populate_genuine_data.sql"):
            (work / file).write_text(scripts[file], encoding="utf-8-sig")
            code, output = sqlcmd(cfg.server, work / file)
            assert code == 0, output[-1500:]
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(create_app(Settings(server=cfg.server, database=name)), host="127.0.0.1", port=port, log_level="warning"))
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        while not server.started:
            time.sleep(0.05)
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="msedge", args=["--lang=vi-VN"])
            page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=1.75, locale="vi-VN")
            live(page, args.url)
            imports(page, f"http://127.0.0.1:{port}")
            synchronisation(page, f"http://127.0.0.1:{port}", cfg, name)
            (SHOTS / "marks.json").write_text(json.dumps(MARKS, indent=1), encoding="utf-8")
            browser.close()
    finally:
        if server:
            server.should_exit = True
            thread.join(10)
        master = pyodbc.connect(cfg.connection_string("master"), autocommit=True)
        assert name.startswith("MarketLab_t_")
        if master.execute("SELECT DB_ID(?)", name).fetchval() is not None:
            master.execute(f"ALTER DATABASE [{name}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE")
            master.execute(f"DROP DATABASE [{name}]")
        master.close()
        for file in work.glob("*.sql"):
            file.unlink()
        work.rmdir()
    return 0


if __name__ == "__main__":
    sys.exit(main())
