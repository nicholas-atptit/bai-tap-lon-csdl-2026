"""End-to-end UI tests (E2E-*): the REAL React bundle, served by the REAL FastAPI process, talking to a REAL scratch SQL Server database, driven in a real
browser (Microsoft Edge through Playwright). Every number read from the page is compared with an independent direct-SQL (or Python) computation on the base tables.
Records NOT RUN (never PASS) when node/npm, Playwright or an installed Edge/Chrome is unavailable."""
from __future__ import annotations
import re, shutil, socket, subprocess, sys, time, urllib.request
from pathlib import Path
from common import *

G = "E2E"
APP = ROOT / "v2" / "app"
FRONT = APP / "frontend"
sys.path.insert(0, str(APP / "backend"))

def _free_port() -> int:
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

def _n(text: str) -> float | None:
    t = text.replace(",", "").replace("%", "").strip()
    return None if t in ("—", "") else float(t)

def run_all(rec: Recorder, ctx: dict):
    try:
        from playwright.sync_api import sync_playwright, expect
    except ImportError as e:
        rec.add("E2E-00", G, "browser end-to-end tests available (playwright importable)", "importable", "n/a", "NOT RUN", error=str(e)); return
    npm = shutil.which("npm")
    if not npm:
        rec.add("E2E-00", G, "browser end-to-end tests available (npm on PATH)", "npm", "n/a", "NOT RUN", error="npm not found"); return
    if not (FRONT / "node_modules").is_dir():
        r = subprocess.run([npm, "ci", "--no-audit", "--no-fund"], cwd=FRONT, capture_output=True, text=True, timeout=600)
        if r.returncode != 0:
            rec.add("E2E-00", G, "frontend dependencies installed (npm ci)", "exit 0", r.returncode, "NOT RUN", error=(r.stdout + r.stderr)[-400:]); return
    b = subprocess.run([npm, "run", "build"], cwd=FRONT, capture_output=True, text=True, timeout=600)
    rec.add("E2E-00", G, "frontend type-checks and builds (tsc --noEmit; vite build)", 0, b.returncode, "PASS" if b.returncode == 0 else "FAIL", error="" if b.returncode == 0 else (b.stdout + b.stderr)[-600:])
    if b.returncode != 0:
        return
    name, rc, out = deploy_v2("e2e")
    rc1, o1 = sqlcmd(None, text=(APP / "sql" / "10_api_layer.sql").read_text(encoding="utf-8-sig").replace("MarketLabV2_Demo", name))
    for _script in ("20_workstation_schema.sql", "21_workstation_api.sql", "22_workstation_seed.sql"):
        sqlcmd(None, text=(APP / "sql" / _script).read_text(encoding="utf-8-sig").replace("MarketLabV2_Demo", name))
    d = connect(name)
    S = lambda q, *p: rows(d, q, *p)
    port = _free_port()
    env = dict(os.environ, MARKETLAB_DB=name, MARKETLAB_STATIC_DIR=str(FRONT / "dist"), PYTHONPATH=str(APP / "backend"))
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "marketlab_api.main:create_app", "--factory", "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
                            cwd=str(APP / "backend"), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    shots = ctx["outdir"] / "e2e_screens"; shots.mkdir(parents=True, exist_ok=True)
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(base + "/v1/health", timeout=2).read(); break
            except Exception:
                time.sleep(0.5)
        else:
            rec.add("E2E-01", G, "API process starts", "health 200", "timeout", "FAIL"); return
        with sync_playwright() as pw:
            try:
                br = pw.chromium.launch(channel="msedge", headless=True)
            except Exception as e:                                                 # noqa: BLE001
                try:
                    br = pw.chromium.launch(channel="chrome", headless=True)
                except Exception:
                    rec.add("E2E-01", G, "an installed Edge/Chrome can be launched by Playwright", "browser", "n/a", "NOT RUN", error=str(e)[:300]); return
            page = br.new_page(viewport={"width": 1280, "height": 900})
            bad: list[str] = []
            page.on("console", lambda m: bad.append("console:" + (re.sub(r".*status of (\d+).*", r"HTTP \1", m.text) if "status of" in m.text else m.text[:120])) if m.type == "error" else None)
            page.on("pageerror", lambda e: bad.append(f"pageerror:{str(e)[:120]}"))
            page.on("response", lambda r: bad.append(f"{r.status} {r.url.split('?')[0].replace(base, '')}") if r.status >= 400 else None)
            go = lambda route: (page.goto(f"{base}/#/{route}"), page.wait_for_load_state("networkidle"))
            sel = lambda ds: page.select_option("select[aria-label=Dataset]", str(ds))
            shot = lambda n: page.screenshot(path=str(shots / f"{n}.png"))
            T = lambda tid: page.locator(f"[data-testid='{tid}']")

            # ---- E2E-01 overview
            go("overview"); page.wait_for_selector("[data-testid=kpi-PriceRows]")
            direct = S("SELECT (SELECT COUNT(*) FROM dbo.Dataset),(SELECT COUNT(*) FROM dbo.Stock),(SELECT COUNT_BIG(*) FROM dbo.DailyPrice),(SELECT COUNT(*) FROM dbo.TradingDay),"
                       "(SELECT COUNT(*) FROM dbo.ModelRun),(SELECT COUNT_BIG(*) FROM dbo.Prediction),(SELECT COUNT(*) FROM dbo.ImportBatch),(SELECT COUNT_BIG(*) FROM dbo.ImportReject)")[0]
            ui = [int(_n(T(f"kpi-{k}").inner_text())) for k in ("Datasets", "Stocks", "PriceRows", "TradingDays", "ModelRuns", "Predictions", "ImportBatches", "RejectedRows")]
            last = T("kpi-LastPriceDate").inner_text()
            rec.check("E2E-01", G, "Overview screen: eight KPI numbers and the latest price date equal independent COUNT/MAX queries on the base tables (the page is not hard-coded)",
                      (list(direct), str(scalar(d, "SELECT MAX(TradeDate) FROM dbo.DailyPrice"))), lambda: (ui, last), "e2e_screens/overview.png")
            shot("overview")
            # ---- E2E-02 datasets
            dd = S("SELECT d.DatasetId,(SELECT COUNT_BIG(*) FROM dbo.DailyPrice p WHERE p.DatasetId=d.DatasetId),(SELECT COUNT(DISTINCT StockId) FROM dbo.DailyPrice p WHERE p.DatasetId=d.DatasetId),"
                   "(SELECT COUNT(*) FROM dbo.TradingDay t WHERE t.DatasetId=d.DatasetId) FROM dbo.Dataset d ORDER BY 1")
            go("data"); page.wait_for_selector("[data-testid=datasets-table] tbody tr")
            ui2 = [(r[0], *[int(_n(T(f"dataset-{r[0]}").locator(f"td[data-col={c}]").inner_text())) for c in ("PriceRows", "StocksWithPrices", "TradingDays")]) for r in dd]
            rec.check("E2E-02", G, "Data-management screen: dataset table (price rows, stocks with prices, sessions) equals direct SQL for all datasets", [tuple(r) for r in dd], lambda: ui2, "")
            shot("data")
            # ---- E2E-03 stocks
            go("stocks"); sel(2); page.wait_for_selector("[data-testid=stocks-table] tbody tr")
            page.fill("input[type=search]", "")
            exp = {r[0]: (r[1], r[2]) for r in S("SELECT s.Ticker,(SELECT COUNT(*) FROM dbo.DailyPrice p WHERE p.DatasetId=2 AND p.StockId=s.StockId),"
                                                  "CASE WHEN EXISTS(SELECT 1 FROM dbo.IndexMembership m WHERE m.IndexId=(SELECT UniverseIndexId FROM dbo.Dataset WHERE DatasetId=2) AND m.StockId=s.StockId AND (SELECT ObservedThrough FROM dbo.Dataset WHERE DatasetId=2) BETWEEN m.ValidFrom AND m.ValidTo) THEN 'Yes' ELSE 'No' END "
                                                  "FROM dbo.Stock s WHERE s.MarketId=(SELECT MarketId FROM dbo.Dataset WHERE DatasetId=2)")}
            page.wait_for_function("document.querySelectorAll('[data-testid=stocks-table] tbody tr').length>=8 || document.querySelector('[data-testid=pager-range]')")
            got = {}
            for tr in page.locator("[data-testid=stocks-table] tbody tr").all():          # 8 stocks fit on one page of 10
                got[tr.locator("td").first.inner_text()] = (int(_n(tr.locator("td[data-col=PriceRows]").inner_text())), tr.locator("td[data-col=InUniverse]").inner_text())
            rec.check("E2E-03", G, "Stock catalogue (dataset 2): price count per ticker and the point-in-time universe flag at ObservedThrough equal direct SQL; the pager reports 1–8 / 8", (exp, "1–8 / 8"),
                      lambda: (got, T("pager-range").inner_text()), "")
            page.fill("input[type=search]", "DEMO03"); page.wait_for_function("document.querySelectorAll('[data-testid=stocks-table] tbody tr').length===1")
            rec.check("E2E-03b", G, "Searching 'DEMO03' leaves exactly one row, DEMO03", ("DEMO03", "1–1 / 1"), lambda: (page.locator("[data-testid=stocks-table] tbody tr td").first.inner_text(), T("pager-range").inner_text()), "")
            shot("stocks")
            # ---- E2E-04 calendar
            go("calendar"); sel(2); page.wait_for_selector("[data-testid=calendar-table] tbody tr")
            obs = scalar(d, "SELECT ObservedThrough FROM dbo.Dataset WHERE DatasetId=2")
            cal_exp = {r[0].isoformat(): (r[1], r[2] if r[0] <= obs else None) for r in S(
                "SELECT t.TradeDate,(SELECT COUNT(*) FROM dbo.DailyPrice p WHERE p.DatasetId=2 AND p.TradeDate=t.TradeDate),"
                "(SELECT COUNT(*) FROM dbo.IndexMembership m WHERE m.IndexId=(SELECT UniverseIndexId FROM dbo.Dataset WHERE DatasetId=2) AND t.TradeDate BETWEEN m.ValidFrom AND m.ValidTo "
                "AND NOT EXISTS(SELECT 1 FROM dbo.DailyPrice p WHERE p.DatasetId=2 AND p.StockId=m.StockId AND p.TradeDate=t.TradeDate)) FROM dbo.TradingDay t WHERE t.DatasetId=2")}
            cal_ui = {}
            for tr in page.locator("[data-testid=calendar-table] tbody tr").all():
                cal_ui[tr.locator("td").first.inner_text()] = (int(_n(tr.locator("td[data-col=StocksWithPrice]").inner_text())), (lambda v: None if v is None else int(v))(_n(tr.locator("td[data-col=MissingInUniverse]").inner_text())))
            rec.check("E2E-04", G, "Trading-calendar screen (dataset 2): per-session price count and missing-in-universe count equal direct SQL for all 42 sessions; sessions beyond ObservedThrough show — (not 0)", (42, True),
                      lambda: (len(cal_ui), cal_ui == cal_exp), "")
            page.check("text=Only sessions with a missing instrument in the universe"); page.wait_for_timeout(400); page.wait_for_load_state("networkidle")
            gap_days = sorted(k for k, v in cal_exp.items() if v[1])
            rec.check("E2E-04b", G, "Gaps-only filter lists exactly the sessions with a missing-in-universe stock", gap_days,
                      lambda: sorted(tr.locator("td").first.inner_text() for tr in page.locator("[data-testid=calendar-table] tbody tr").all()), "")
            shot("calendar")
            # ---- E2E-05 market
            go("market"); sel(1); page.wait_for_selector("[data-testid=kpi-Observations]")
            sid = scalar(d, "SELECT StockId FROM dbo.Stock WHERE Ticker='DEMO01'")
            px = S("SELECT TradeDate,ClosePrice,Volume FROM dbo.DailyPrice WHERE DatasetId=1 AND StockId=? ORDER BY TradeDate", sid)
            closes = [float(r[1]) for r in px]
            page.select_option("select[aria-label='Ticker']", "DEMO01"); page.wait_for_selector("[data-testid=series-title]:has-text('DEMO01')")
            rec.check("E2E-05", G, "Market screen DEMO01: observations, last close, period return, highest/lowest close, total volume equal direct SQL; the price chart's text alternative names the same number of observations",
                      (len(px), closes[-1], round((closes[-1] / closes[0] - 1) * 100, 2), max(closes), min(closes), sum(r[2] for r in px), len(px)),
                      lambda: (int(_n(T("kpi-Observations").inner_text())), _n(T("kpi-LastClose").inner_text()), _n(T("kpi-PeriodReturnPct").inner_text()), _n(T("kpi-HighestClose").inner_text()), _n(T("kpi-LowestClose").inner_text()), int(_n(T("kpi-TotalVolume").inner_text())),
                               int(re.search(r"; (\d+) observations", page.locator("[data-testid='chart-Close price'] svg").get_attribute("aria-label")).group(1))), "")
            page.locator("[data-testid='chart-Close price'] input[type=range]").fill("0")
            rec.check("E2E-05b", G, "Chart inspector: at the first observation the tooltip shows that date and its exact close; MA20 is reported as unavailable (history shorter than 20 sessions)",
                      (px[0][0].isoformat(), f"{float(px[0][1]):.4f}", True),
                      lambda: (page.locator("[data-testid='tooltip-Close price']").inner_text().split("\n")[0].strip(), re.search(r"Close: ([\d.,]+)", page.locator("[data-testid='tooltip-Close price']").inner_text()).group(1),
                               "not available" in page.locator("[data-testid='tooltip-Close price']").inner_text()), "")
            shot("market")
            # ---- E2E-06 compare
            go("compare"); sel(1); page.wait_for_selector("fieldset.chips input[type=checkbox]")
            page.check("fieldset.chips label:has-text('DEMO01') input"); page.check("fieldset.chips label:has-text('DEMO02') input"); page.wait_for_selector("[data-testid=compare-DEMO01]")
            pxs = {t: {r[0]: float(r[1]) for r in S("SELECT TradeDate,ClosePrice FROM dbo.DailyPrice WHERE DatasetId=1 AND StockId=(SELECT StockId FROM dbo.Stock WHERE Ticker=?)", t)} for t in ("DEMO01", "DEMO02")}
            common = sorted(set(pxs["DEMO01"]) & set(pxs["DEMO02"]))
            rec.check("E2E-06", G, "Compare screen (DEMO01 vs DEMO02): common-date count and period return of each ticker on the common dates equal an independent computation",
                      (len(common), len(common), round((pxs["DEMO01"][common[-1]] / pxs["DEMO01"][common[0]] - 1) * 100, 2), round((pxs["DEMO02"][common[-1]] / pxs["DEMO02"][common[0]] - 1) * 100, 2)),
                      lambda: (int(_n(T("compare-DEMO01").locator("td[data-col=CommonDates]").inner_text())), int(_n(T("compare-DEMO02").locator("td[data-col=CommonDates]").inner_text())),
                               _n(T("compare-DEMO01").locator("td[data-col=PeriodReturnPct]").inner_text()), _n(T("compare-DEMO02").locator("td[data-col=PeriodReturnPct]").inner_text())), "")
            page.check("fieldset.chips label:has-text('DEMO03') input")
            rec.check("E2E-06b", G, "A fourth ticker cannot be selected: with 3 chosen, every unchecked box is disabled", True,
                      lambda: all(page.locator("fieldset.chips input:not(:checked)").nth(i).is_disabled() for i in range(page.locator("fieldset.chips input:not(:checked)").count())), "")
            page.wait_for_selector("[data-testid=compare-DEMO03]"); shot("compare")
            # ---- E2E-07 forecasts
            go("forecasts"); sel(2); page.wait_for_selector("[data-testid=forecast-status-counts] span")
            dst = {r[0]: r[1] for r in S("SELECT EvalStatus,COUNT(*) FROM dbo.fn_PredictionEvaluation(?) WHERE RunId=3 GROUP BY EvalStatus", obs)}
            page.wait_for_function("document.querySelector('[data-testid=pager-range]')")
            rec.check("E2E-07", G, "Forecast screen (dataset 2, first run, AsOf = ObservedThrough): status chips equal dbo.fn_PredictionEvaluation grouped by status; the pager total equals the stored rows (115)",
                      (dst, "1–15 / 115"), lambda: ({s.get_attribute("data-status"): int(_n(s.locator("b").inner_text())) for s in page.locator("[data-testid=forecast-status-counts] span").all()}, T("pager-range").inner_text()), "")
            page.select_option("select >> nth=2", "IMMATURE"); page.wait_for_timeout(500); page.wait_for_load_state("networkidle")
            rows_ = page.locator("[data-testid=forecast-table] tbody tr").all()
            rec.check("E2E-07b", G, "Filtering to IMMATURE shows only immature rows, and their predicted/actual/return/Brier cells are — (NULL), never 0", (True, True),
                      lambda: (len(rows_) > 0 and all("IMMATURE" in r.inner_text() for r in rows_), all(r.locator("td").nth(i).inner_text() == "—" for r in rows_ for i in (6, 7, 8, 9))), "")
            shot("forecasts")
            # ---- E2E-08 performance
            go("performance"); sel(2); page.wait_for_selector("[data-testid=performance-table] tbody tr")
            pf = S("SELECT RunId,StoredRows,EvaluatedRows,ExcludedRows,Accuracy,BrierScore,NaturalLogLoss FROM dbo.fn_ModelPerformance(?,NULL,NULL) WHERE DatasetId=2 ORDER BY RunId", obs)
            def perf_ui():
                out = []
                for r in pf:
                    t = T(f"perf-{r[0]}")
                    out.append((r[0], int(_n(t.locator("td[data-col=StoredRows]").inner_text())), int(_n(t.locator("td[data-col=EvaluatedRows]").inner_text())), int(_n(t.locator("td[data-col=ExcludedRows]").inner_text())),
                                _n(t.locator("td[data-col=Accuracy]").inner_text()), _n(t.locator("td[data-col=BrierScore]").inner_text()), _n(t.locator("td[data-col=NaturalLogLoss]").inner_text())))
                return out
            rec.check("E2E-08", G, "Model-performance screen (dataset 2): stored/evaluated/excluded counts and accuracy/Brier/log loss (4 decimals) equal dbo.fn_ModelPerformance for every run",
                      [(r[0], r[1], r[2], r[3], None if r[4] is None else round(float(r[4]), 4), None if r[5] is None else round(r[5], 4), None if r[6] is None else round(r[6], 4)) for r in pf], perf_ui, "")
            shot("performance")
            # ---- E2E-09 quality
            go("quality"); sel(2); page.wait_for_selector("[data-testid=cell-classes] tbody tr")
            cells = {r[0]: r[1] for r in S("""SELECT CellClass,COUNT(*) FROM (SELECT CASE WHEN t.TradeDate>d.ObservedThrough THEN 'NOT_YET_OBSERVED'
                 WHEN p.StockId IS NOT NULL AND mm.IsM=1 THEN 'OBSERVED_IN_UNIVERSE' WHEN p.StockId IS NOT NULL THEN 'OBSERVED_OUTSIDE_UNIVERSE' WHEN mm.IsM=1 THEN 'MISSING_IN_UNIVERSE' ELSE 'NOT_EXPECTED_NOT_MEMBER' END AS CellClass
               FROM dbo.Dataset d JOIN dbo.TradingDay t ON t.DatasetId=d.DatasetId JOIN dbo.Stock s ON s.MarketId=d.MarketId
               LEFT JOIN dbo.DailyPrice p ON p.DatasetId=d.DatasetId AND p.StockId=s.StockId AND p.TradeDate=t.TradeDate
               CROSS APPLY (SELECT CASE WHEN EXISTS(SELECT 1 FROM dbo.IndexMembership m WHERE m.IndexId=d.UniverseIndexId AND m.StockId=s.StockId AND t.TradeDate BETWEEN m.ValidFrom AND m.ValidTo) THEN 1 ELSE 0 END AS IsM) mm
               WHERE d.DatasetId=2) x GROUP BY CellClass""")}
            rec.check("E2E-09", G, "Data-quality screen (dataset 2): the five cell-class counts equal an independent classification written directly against the base tables", cells,
                      lambda: {tr.locator("td").first.inner_text(): int(_n(tr.locator("td[data-col=n]").inner_text())) for tr in page.locator("[data-testid=cell-classes] tbody tr").all()}, "")
            rec.check("E2E-09b", G, "Genuine gaps listed on the page equal the MISSING_IN_UNIVERSE count", cells.get("MISSING_IN_UNIVERSE", 0), lambda: page.locator("[data-testid=missing-cells] li").count(), "")
            shot("quality")
            # ---- E2E-10 import through the browser
            days = [r[0].isoformat() for r in S("SELECT TOP 3 TradeDate FROM dbo.TradingDay WHERE DatasetId=3 ORDER BY TradeDate")]
            hdr = "Ticker,TradeDate,Open,High,Low,Close,Volume\n"
            tmp = ctx["outdir"] / "e2e_tmp"; tmp.mkdir(exist_ok=True)
            good = tmp / "good.csv"; good.write_text(hdr + "".join(f"DEMO0{i},{x},10,11,9,10.5,{500 * i}\n" for x in days for i in (1, 2)), encoding="utf-8")
            bad_f = tmp / "bad.csv"; bad_f.write_text(hdr + f"DEMO03,{days[0]},10,11,9,10.5,100\nDEMO03,{days[1]},abc,11,9,10,100\nZZZ999,{days[0]},10,11,9,10,100\n", encoding="utf-8")
            n0 = scalar(d, "SELECT COUNT(*) FROM dbo.DailyPrice")
            go("data"); sel(3); page.wait_for_selector("form[aria-label='CSV import']")
            page.select_option("form[aria-label='CSV import'] select", "3")
            page.set_input_files("input[type=file]", str(good)); page.click("button:has-text('Import')"); page.wait_for_selector("[data-testid=import-result]")
            rec.check("E2E-10", G, "Import in the browser (dataset 3): the page reports 6 accepted; DailyPrice grew by exactly 6; the ledger batch is CLOSED and reconciles with the data", (6, n0 + 6, "CLOSED", 1),
                      lambda: (int(_n(T("import-accepted").inner_text())), scalar(d, "SELECT COUNT(*) FROM dbo.DailyPrice"), scalar(d, "SELECT TOP(1) Status FROM dbo.ImportBatch ORDER BY BatchId DESC"),
                               scalar(d, "SELECT TOP(1) LedgerMatchesData FROM dbo.vw_ImportBatchSummary ORDER BY BatchId DESC")), "")
            shot("import_ok")
            go("overview"); page.wait_for_selector("[data-testid=kpi-PriceRows]")
            rec.check("E2E-10b", G, "Reloading the overview shows the new totals (PriceRows and ImportBatches rose) — the page reads the live database", (n0 + 6, scalar(d, "SELECT COUNT(*) FROM dbo.ImportBatch")),
                      lambda: (int(_n(T("kpi-PriceRows").inner_text())), int(_n(T("kpi-ImportBatches").inner_text()))), "")
            go("data"); sel(3); page.set_input_files("input[type=file]", str(bad_f)); page.click("button:has-text('Import')"); page.wait_for_selector("[data-testid=import-error]")
            rec.check("E2E-10c", G, "A refused ABORT import shows the SQL error code 51053 and the FAILED batch; no price row was added", (True, True, n0 + 6),
                      lambda: ("SQL_51053" in T("import-error").inner_text(), "FAILED" in T("import-error").inner_text(), scalar(d, "SELECT COUNT(*) FROM dbo.DailyPrice")), "")
            shot("import_refused")
            go("imports"); page.wait_for_selector("[data-testid=imports-table] tbody tr")
            led = S("SELECT BatchId,RowsAccepted,RowsRejected FROM dbo.ImportBatch ORDER BY BatchId")
            rec.check("E2E-10d", G, "Import-history screen: accepted/rejected counts of every batch equal dbo.ImportBatch; opening the FAILED batch lists its 2 rejects with reason codes", ([tuple(r) for r in led], ["BAD_NUMBER", "UNKNOWN_TICKER"]),
                      lambda: ([(r[0], int(_n(T(f"batch-{r[0]}").locator("td[data-col=RowsAccepted]").inner_text())), int(_n(T(f"batch-{r[0]}").locator("td[data-col=RowsRejected]").inner_text()))) for r in led],
                               (lambda bid: (T(f"batch-{bid}").locator("button").click(), page.wait_for_selector("[data-testid=rejects-table] tbody tr"),
                                             sorted(tr.locator("td").nth(1).inner_text() for tr in page.locator("[data-testid=rejects-table] tbody tr").all()))[2])(led[-1][0])), "")
            shot("imports")
            # ---- E2E-11 SQL map
            from marketlab_api.sqlmap import SQL_MAP
            go("sqlmap"); page.wait_for_selector("[data-testid=sqlmap-table] tbody tr")
            rec.check("E2E-11", G, "SQL-map screen: one row per UI function, listing every SQL object; each object exists in the database", (len(SQL_MAP), []),
                      lambda: (page.locator("[data-testid=sqlmap-table] tbody tr").count(), [o for e in SQL_MAP for o in e["objects"] if scalar(d, "SELECT OBJECT_ID(?)", o) is None or o not in page.locator(f"[data-testid=map-{e['id']}]").inner_text()]), "")
            shot("sqlmap")
            rec.check("E2E-12", G, "During the whole tour the browser logged no JavaScript error and no HTTP 4xx/5xx except the one intentional refused import (422 on /v1/imports) and its console echo",
                      ["422 /v1/imports", "console:HTTP 422"], lambda: sorted(set(bad)), "")
            br.close()
    finally:
        d.close()
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()
        shutil.rmtree(ctx["outdir"] / "e2e_tmp", ignore_errors=True)
        drop_db(name)
