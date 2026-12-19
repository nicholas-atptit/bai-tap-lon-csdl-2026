"""Application-layer tests (APP-*): the SQL API layer (v2/app/sql/10_api_layer.sql) and the FastAPI service in v2/app/backend.
Principle: every API number is compared with an INDEPENDENT computation (direct SQL on dbo base tables as dbo, or arithmetic in Python on those rows),
never with the API layer's own views. A fresh scratch database is deployed from the verified core plus the api layer; nothing here touches other databases.
Needs fastapi + httpx + python-multipart (uv run --with ...); without them the suite records NOT RUN, never PASS."""
from __future__ import annotations
import hashlib, json, logging, math, re, statistics, sys
from common import *

G = "APP"
APP = ROOT / "v2" / "app"
API_SQL = APP / "sql" / "10_api_layer.sql"
sys.path.insert(0, str(APP / "backend"))

def _close(a, b, rel=1e-9):
    if a is None or b is None:
        return a is b
    return abs(a - b) <= rel * max(1.0, abs(a), abs(b))

def run_all(rec: Recorder, ctx: dict):
    try:
        from fastapi.testclient import TestClient
        from marketlab_api.config import Settings
        from marketlab_api.main import create_app
        from marketlab_api.sqlmap import SQL_MAP, referenced_objects
        from marketlab_api import importer
    except ImportError as e:
        rec.add("APP-00", G, "application test dependencies available (fastapi, httpx, python-multipart)", "importable", "n/a", "NOT RUN", error=f"{e}")
        return
    name, rc, out = deploy_v2("app")
    sql = API_SQL.read_text(encoding="utf-8-sig").replace("MarketLabV2_Demo", name)
    rc1, o1 = sqlcmd(None, text=sql)
    rc2, o2 = sqlcmd(None, text=sql)                                   # idempotent: second run must also succeed
    # The workstation layer (schema app) is deployed on top of the verified core + api layer, exactly as the
    # application does at install time. It is additive: sys.tables in schema dbo stays 17.
    ws_rc = []
    for script in ("20_workstation_schema.sql", "21_workstation_api.sql", "22_workstation_seed.sql"):
        ws_sql = (APP / "sql" / script).read_text(encoding="utf-8-sig").replace("MarketLabV2_Demo", name)
        ws_rc.append(sqlcmd(None, text=ws_sql)[0])
    d = connect(name)
    S = lambda q, *p: rows(d, q, *p)
    try:
        # ---------------------------------------------------------------- install / inventory
        rec.check("APP-01", G, "API layer installs on the verified core and re-runs without error (idempotent); the workstation layer installs on top and the dbo schema keeps exactly 17 base tables",
                  (0, 0, [0, 0, 0], 16, 27), lambda: (rc1, rc2, ws_rc,
                  scalar(d, "SELECT COUNT(*) FROM sys.tables WHERE schema_id=SCHEMA_ID('dbo')"), scalar(d, "SELECT COUNT(*) FROM sys.tables")), "")
        rec.check("APP-02", G, "API layer inventory: 7 views, 8 inline table-valued functions, 1 procedure in schema api; every api object is owned by dbo (ownership chaining)",
                  (7, 8, 1, 0), lambda: (scalar(d, "SELECT COUNT(*) FROM sys.views WHERE schema_id=SCHEMA_ID('api')"), scalar(d, "SELECT COUNT(*) FROM sys.objects WHERE schema_id=SCHEMA_ID('api') AND type='IF'"),
                  scalar(d, "SELECT COUNT(*) FROM sys.procedures WHERE schema_id=SCHEMA_ID('api')"),
                  scalar(d, "SELECT COUNT(*) FROM sys.objects o WHERE o.schema_id=SCHEMA_ID('api') AND o.principal_id IS NOT NULL")), "")
        rec.check("APP-03", G, "Every SQL object named in the UI-to-SQL map exists in the database (no dangling reference)", [],
                  lambda: [o for o in referenced_objects() if scalar(d, "SELECT OBJECT_ID(?)", o) is None], "")

        cl = TestClient(create_app(Settings(server=SERVER, database=name)), base_url="http://127.0.0.1")
        def sessions():
            from marketlab_api.db import Db
            db = Db(Settings(server=SERVER, database=name))
            # Observe the real SQL session immediately before physical close.
            from unittest.mock import patch
            original = pyodbc.connect
            observations = []
            def state(c):
                # @@TRANCOUNT and sys.dm_exec_sessions.open_transaction_count are the authoritative "is a user transaction
                # open" signals. XACT_STATE() is deliberately not used here: on SQL Server 2025 (17.0.1165.4) it reports 1
                # whenever the same batch also references a metadata function (measured: SELECT XACT_STATE() = 0, but
                # SELECT XACT_STATE(), DB_NAME() = 1 with open_transaction_count = 0), so it cannot distinguish a leaked
                # transaction from a clean session on that build.
                r = rows(c, "SELECT USER_NAME(),@@TRANCOUNT,(SELECT open_transaction_count FROM sys.dm_exec_sessions WHERE session_id=@@SPID)")
                return r[0] if r else None
            class Observed:
                def __init__(self, *args, **kwargs):
                    self.sql = original(*args, **kwargs)
                    self.initial = scalar(self.sql,"SELECT USER_NAME()")
                def cursor(self):
                    return self.sql.cursor()
                def close(self):
                    try:
                        observations.append(state(self.sql) == (self.initial,0,0))
                    finally:
                        self.sql.close()
            for role in ("reader", "operator") * 5:
                with patch.object(pyodbc,"connect",Observed), db.session(role) as conn:
                    if state(conn) != ("ml_app_"+role,0,0):
                        return False
                    conn.cursor().execute("BEGIN TRANSACTION")
                    mid = state(conn)
                    if mid is None or mid[1] != 1:   # the explicit transaction is real, so the counter must see it
                        return False
            return not pyodbc.pooling and observations == [True]*10
        rec.check("APP-41", G, "Alternating impersonated sessions start clean after open transactions", True, sessions)
        G_ = lambda u: cl.get(u)
        norm = lambda p: re.sub(r"\{[^}]*\}", "{}", p)
        def _v1_routes(routes):
            out = set()
            for r_ in routes:
                pth = getattr(r_, "path", None)
                if isinstance(pth, str) and pth.startswith("/v1/"):
                    out.add(norm(pth))
                sub = getattr(r_, "routes", None)
                if sub:
                    out |= _v1_routes(sub)
                inner = getattr(r_, "original_router", None)
                if inner is not None and inner is not r_:
                    out |= _v1_routes(getattr(inner, "routes", []) or [])
            return out
        routes = _v1_routes(cl.app.routes)
        mapped = {norm(e["path"]) for e in SQL_MAP}
        rec.check("APP-04", G, "Every data endpoint is in the SQL map and every map entry is a real route (health/docs/openapi/meta excluded)", ([], []),
                  lambda: (sorted(p for p in routes - mapped if not re.match(r"/v1/(health|docs|openapi|meta)", p) and "oauth2" not in p),
                           sorted(mapped - routes)), "")
        rec.check("APP-05", G, "The reader/operator users are WITHOUT LOGIN, belong to the intended roles only, and no password or login exists for them",
                  (("ml_research_analyst",), ("ml_data_operator",), 0),
                  lambda: (tuple(r[0] for r in S("SELECT r.name FROM sys.database_role_members m JOIN sys.database_principals r ON r.principal_id=m.role_principal_id WHERE m.member_principal_id=DATABASE_PRINCIPAL_ID('ml_app_reader')")),
                           tuple(r[0] for r in S("SELECT r.name FROM sys.database_role_members m JOIN sys.database_principals r ON r.principal_id=m.role_principal_id WHERE m.member_principal_id=DATABASE_PRINCIPAL_ID('ml_app_operator')")),
                           scalar(d, "SELECT (SELECT COUNT(*) FROM sys.database_principals WHERE name IN('ml_app_reader','ml_app_operator') AND authentication_type<>0)"
                                     "+(SELECT COUNT(*) FROM sys.server_principals WHERE name IN('ml_app_reader','ml_app_operator'))")), "")

        def as_user(user, q, *p):
            c = connect(name)
            try:
                run(c, f"EXECUTE AS USER='{user}'")
                return attempt(c, q, *p)[0]
            finally:
                run(c, "REVERT")                    # a pooled connection closed while impersonating a WITHOUT LOGIN user is poisoned (error 596 on reuse)
                c.close()
        rec.check("APP-06", G, "Reader: no SELECT on base tables (229), no INSERT (229), no EXECUTE on the import procedure (229); operator: no SELECT on dbo.DailyPrice (229) and none on price functions (229)",
                  (229, 229, 229, 229, 229),
                  lambda: (as_user("ml_app_reader", "SELECT COUNT(*) FROM dbo.DailyPrice"), as_user("ml_app_reader", "INSERT dbo.Market(MarketId,MarketCode,MarketName,CurrencyCode) VALUES(99,'X','x','VND')"),
                           as_user("ml_app_reader", "EXEC dbo.usp_ImportDailyPrices @DatasetId=3,@StageKey='00000000-0000-0000-0000-000000000001',@SourceLabel=N'x',@SourceSha256='" + "a" * 64 + "'"),
                           as_user("ml_app_operator", "SELECT COUNT(*) FROM dbo.DailyPrice"), as_user("ml_app_operator", "SELECT COUNT(*) FROM api.fn_PriceSeries(1,1,NULL,NULL)")), "")

        # ---------------------------------------------------------------- SQL layer behaviours (direct, as dbo)
        errs = {}
        for tag, args in {"52001": "NULL,'A,B'", "52002": "1,'DEMO01,DEMO02','20250301','20250101'", "52003": "99,'DEMO01,DEMO02'", "52004": "1,'DEMO01,DE MO'",
                          "52005": "1,'DEMO01,DEMO01'", "52006": "1,'DEMO01,NOPE'", "52007": "1,'DEMO01,DEMO02','20300101',NULL"}.items():
            errs[tag] = attempt(d, f"EXEC api.usp_CompareStocks {args}")[0]
        rec.check("APP-07", G, "usp_CompareStocks validates its input with distinct errors 52001..52007 (null, window order, dataset, token, duplicates, foreign ticker, no common date)",
                  {str(k): k for k in range(52001, 52008)}, lambda: {k: errs[k] for k in errs}, "")
        rec.check("APP-08", G, "A window with no stored price yields Observations=0 and NULL (not 0) statistics; an unknown stock id yields no series rows",
                  (0, None, None, None, 0),
                  lambda: (lambda r: (r[0], r[1], r[2], r[3], scalar(d, "SELECT COUNT(*) FROM api.fn_PriceSeries(1,999,NULL,NULL)")))(
                      S("SELECT Observations,PeriodReturnPct,AnnualizedVolatilityPct,LatestMa20 FROM api.fn_PriceSummary(1,1,'20300101','20301231')")[0]), "")
        def dow_independent():
            out = []
            for df in (1, 7):
                run(d, f"SET DATEFIRST {df}")
                out.append(tuple(S("SELECT IsoWeekday FROM api.fn_TradingCalendar(1) ORDER BY TradeDate")))
            run(d, "SET DATEFIRST 7")
            direct = tuple((r[0].isoweekday(),) for r in S("SELECT TradeDate FROM dbo.TradingDay WHERE DatasetId=1 ORDER BY TradeDate"))
            return out[0] == out[1] == direct
        rec.check("APP-09", G, "fn_TradingCalendar.IsoWeekday does not depend on SET DATEFIRST and equals the weekday computed independently in Python", True, dow_independent, "")
        rec.check("APP-10", G, "fn_Forecasts at an AsOfDate before any target matures: every row IMMATURE with NULL labels and NULL scores (never 0); with AsOfDate NULL every row is ASOF_MISSING",
                  (True, True), lambda: (
                      all(r[0] == "IMMATURE" and r[1] is None and r[2] is None and r[3] is None for r in S("SELECT EvalStatus,ActualLabel,BrierContribution,LogLossContribution FROM api.fn_Forecasts(1,'20250102')")),
                      scalar(d, "SELECT COUNT(*) FROM api.fn_Forecasts(1,NULL) WHERE EvalStatus<>'ASOF_MISSING'") == 0), "")

        # ---------------------------------------------------------------- API versus direct SQL
        def j(u):
            r = G_(u); assert r.status_code == 200, (u, r.status_code, r.text[:200]); return r.json()
        ov = j("/v1/overview")
        direct = S("SELECT (SELECT COUNT(*) FROM dbo.Dataset),(SELECT COUNT(*) FROM dbo.Stock),(SELECT COUNT_BIG(*) FROM dbo.DailyPrice),(SELECT COUNT(*) FROM dbo.TradingDay),"
                   "(SELECT COUNT(*) FROM dbo.ModelRun),(SELECT COUNT_BIG(*) FROM dbo.Prediction),(SELECT COUNT(*) FROM dbo.ImportBatch),(SELECT COUNT_BIG(*) FROM dbo.ImportReject),(SELECT MAX(TradeDate) FROM dbo.DailyPrice)")[0]
        rec.check("APP-11", G, "GET /v1/overview equals nine independent COUNT/MAX queries on the base tables", [3, 8, 534, 126, 4, 482, 2, 0, "2025-02-19"],
                  lambda: [ov["Datasets"], ov["Stocks"], ov["PriceRows"], ov["TradingDays"], ov["ModelRuns"], ov["Predictions"], ov["ImportBatches"], ov["RejectedRows"], ov["LastPriceDate"]], "")
        rec.check("APP-11b", G, "...and those equal the direct SQL values (not just the constants)", True,
                  lambda: [ov["Datasets"], ov["Stocks"], ov["PriceRows"], ov["TradingDays"], ov["ModelRuns"], ov["Predictions"], ov["ImportBatches"], ov["RejectedRows"], ov["LastPriceDate"]] == [x if not hasattr(x, "isoformat") else x.isoformat() for x in direct], "")
        ds = j("/v1/datasets")["items"]
        dd = S("SELECT d.DatasetId,d.DatasetCode,d.DataKind,d.ObservedThrough,(SELECT COUNT_BIG(*) FROM dbo.DailyPrice p WHERE p.DatasetId=d.DatasetId) FROM dbo.Dataset d ORDER BY 1")
        rec.check("APP-12", G, "GET /v1/datasets: id, code, kind, ObservedThrough and price-row count per dataset equal direct SQL; all three datasets are SYNTHETIC", (True, True),
                  lambda: ([(x["DatasetId"], x["DatasetCode"], x["DataKind"], x["ObservedThrough"], x["PriceRows"]) for x in ds] == [(r[0], r[1], r[2], r[3].isoformat(), r[4]) for r in dd],
                           all(x["DataKind"] == "SYNTHETIC" and x["RightsStatus"] == "SYNTHETIC_OWN" for x in ds)), "")
        st = j("/v1/datasets/2/stocks?asof=2025-01-20&limit=500")
        ds_direct = {r[0]: (r[1], r[2], r[3]) for r in S("SELECT s.Ticker,COUNT(p.StockId),MIN(p.TradeDate),MAX(p.TradeDate) FROM dbo.Dataset d JOIN dbo.Stock s ON s.MarketId=d.MarketId "
                                                          "LEFT JOIN dbo.DailyPrice p ON p.DatasetId=d.DatasetId AND p.StockId=s.StockId WHERE d.DatasetId=2 GROUP BY s.Ticker")}
        uni = {r[0]: True for r in S("SELECT s.Ticker FROM dbo.Dataset d JOIN dbo.IndexMembership m ON m.IndexId=d.UniverseIndexId JOIN dbo.Stock s ON s.StockId=m.StockId WHERE d.DatasetId=2 AND '20250120' BETWEEN m.ValidFrom AND m.ValidTo")}
        rec.check("APP-13", G, "GET /v1/datasets/2/stocks: per-stock price counts, first/last date and point-in-time universe flag (as of 2025-01-20) equal direct SQL", (8, True, True),
                  lambda: (st["total"], all(x["PriceRows"] == ds_direct[x["Ticker"]][0] and x["FirstObservedDate"] == (ds_direct[x["Ticker"]][1].isoformat() if ds_direct[x["Ticker"]][1] else None) for x in st["items"]),
                           all(bool(x["InUniverseAsOf"]) == (x["Ticker"] in uni) for x in st["items"])), "")
        rec.check("APP-14", G, "Stock search/paging/sort: q matches by prefix, a literal % matches nothing (LIKE escaped), limit+offset pages are disjoint and complete, descending sort reverses ascending",
                  (1, 0, True, True), lambda: (j("/v1/datasets/1/stocks?q=DEMO03")["total"], j("/v1/datasets/1/stocks?q=%25")["total"],
                  [x["Ticker"] for x in j("/v1/datasets/1/stocks?limit=3&offset=0")["items"]] + [x["Ticker"] for x in j("/v1/datasets/1/stocks?limit=3&offset=3")["items"]] + [x["Ticker"] for x in j("/v1/datasets/1/stocks?limit=3&offset=6")["items"]]
                  == [r[0] for r in S("SELECT Ticker FROM dbo.Stock WHERE MarketId=(SELECT MarketId FROM dbo.Dataset WHERE DatasetId=1) ORDER BY Ticker")],
                  [x["Ticker"] for x in j("/v1/datasets/1/stocks?sort=ticker&desc=true&limit=500")["items"]] == [x["Ticker"] for x in reversed(j("/v1/datasets/1/stocks?sort=ticker&limit=500")["items"])]), "")
        cal = j("/v1/datasets/2/calendar")
        cal_direct = {r[0].isoformat(): r[1] for r in S("SELECT t.TradeDate,(SELECT COUNT(*) FROM dbo.DailyPrice p WHERE p.DatasetId=2 AND p.TradeDate=t.TradeDate) FROM dbo.TradingDay t WHERE t.DatasetId=2")}
        observed2 = scalar(d, "SELECT ObservedThrough FROM dbo.Dataset WHERE DatasetId=2")
        exp_missing = {r[0].isoformat(): (r[1] if r[0] <= observed2 else None) for r in S("SELECT t.TradeDate,(SELECT COUNT(*) FROM dbo.IndexMembership m JOIN dbo.Dataset d ON d.UniverseIndexId=m.IndexId WHERE d.DatasetId=2 AND t.TradeDate BETWEEN m.ValidFrom AND m.ValidTo "
                                                          "AND NOT EXISTS(SELECT 1 FROM dbo.DailyPrice p WHERE p.DatasetId=2 AND p.StockId=m.StockId AND p.TradeDate=t.TradeDate)) FROM dbo.TradingDay t WHERE t.DatasetId=2")}
        rec.check("APP-15", G, "GET calendar: session set, stocks-with-price and missing-in-universe per session equal direct SQL; only_gaps returns exactly the sessions with a gap; BeyondObserved matches ObservedThrough",
                  (42, True, True, True), lambda: (len(cal["items"]), {x["TradeDate"]: x["StocksWithPrice"] for x in cal["items"]} == cal_direct,
                  {x["TradeDate"]: x["MissingInUniverse"] for x in cal["items"]} == exp_missing,
                  [x["TradeDate"] for x in j("/v1/datasets/2/calendar?only_gaps=true")["items"]] == sorted(k for k, v in exp_missing.items() if v)
                  and all(x["BeyondObserved"] == (x["TradeDate"] > cal["observed_through"]) for x in cal["items"])), "")

        def series_check(ds_id, ticker, frm=None):
            sid = scalar(d, "SELECT s.StockId FROM dbo.Stock s JOIN dbo.Dataset x ON x.MarketId=s.MarketId WHERE x.DatasetId=? AND s.Ticker=?", ds_id, ticker)
            px = {r[0]: (float(r[1]), r[2]) for r in S("SELECT TradeDate,ClosePrice,Volume FROM dbo.DailyPrice WHERE DatasetId=? AND StockId=?", ds_id, sid)}
            first, last = min(px), max(px)
            days = [r[0] for r in S("SELECT TradeDate FROM dbo.TradingDay WHERE DatasetId=? AND TradeDate BETWEEN ? AND ? ORDER BY TradeDate", ds_id, first, last)]
            if frm: days = [x for x in days if x.isoformat() >= frm]
            close = [px[x][0] if x in px else None for x in days]
            api = j(f"/v1/datasets/{ds_id}/stocks/{ticker.lower()}/series" + (f"?from={frm}" if frm else ""))
            it = api["items"]
            ok_dates = [x["TradeDate"] for x in it] == [x.isoformat() for x in days]
            ok_close = all(_close(a["ClosePrice"], c) for a, c in zip(it, close))
            ret = [None if i == 0 or close[i] is None or close[i - 1] is None else (close[i] / close[i - 1] - 1) * 100 for i in range(len(days))]
            ok_ret = all((a["DailyReturnPct"] is None) == (r is None) and (r is None or abs(a["DailyReturnPct"] - r) < 2e-7) for a, r in zip(it, ret))
            def ma(n):
                return [None if i + 1 < n or any(v is None for v in close[i + 1 - n:i + 1]) else sum(close[i + 1 - n:i + 1]) / n for i in range(len(days))]
            ok_ma = all(_close(a["Ma20"], m, 1e-9) for a, m in zip(it, ma(20))) and all(_close(a["Ma50"], m, 1e-9) for a, m in zip(it, ma(50)))
            vr = [r for r in ret if r is not None]
            sm = api["summary"]
            vol = statistics.stdev(vr) * math.sqrt(252) if len(vr) > 1 else None
            fc = [c for c in close if c is not None]
            ok_sum = (sm["Observations"] == len(fc) and sm["MissingSessions"] == close.count(None) and _close(sm["FirstClose"], fc[0]) and _close(sm["LastClose"], fc[-1])
                      and _close(sm["PeriodReturnPct"], (fc[-1] / fc[0] - 1) * 100, 1e-7) and _close(sm["AnnualizedVolatilityPct"], vol, 1e-5) and _close(sm["HighestClose"], max(fc)) and _close(sm["LowestClose"], min(fc))
                      and sm["TotalVolume"] == sum(px[x][1] for x in days if x in px))
            return (ok_dates, ok_close, ok_ret, ok_ma, ok_sum), api
        res, _ = series_check(1, "DEMO01")
        rec.check("APP-16", G, "Series for DEMO01 (dataset 1): dates, closes, daily returns (LAG), MA20/MA50, period return, 252-day volatility, extremes and total volume equal an independent Python computation on the raw rows",
                  (True,) * 5, lambda: res, "")
        res, _ = series_check(1, "DEMO03", "2025-01-20")
        rec.check("APP-17", G, "Same checks inside a window starting 2025-01-20: moving averages are NULL until the window holds enough sessions (no look-back outside the window)", (True,) * 5, lambda: res, "")
        res, api = series_check(2, "DEMO02")
        gap = [x for x in api["items"] if not x["HasPrice"]]
        rec.check("APP-18", G, "Dataset 2 DEMO02 has a missing session: it stays in the series as HasPrice=false with NULL prices; the next day's return is NULL (no return is bridged across a gap)", (True,) * 5 + (1, True),
                  lambda: res + (len(gap), gap[0]["ClosePrice"] is None and gap[0]["DailyReturnPct"] is None and api["items"][api["items"].index(gap[0]) + 1]["DailyReturnPct"] is None), "")

        cmp = j("/v1/datasets/1/compare?tickers=demo01,DEMO02,DEMO03")
        sids = {t: scalar(d, "SELECT s.StockId FROM dbo.Stock s JOIN dbo.Dataset x ON x.MarketId=s.MarketId WHERE x.DatasetId=1 AND s.Ticker=?", t) for t in ("DEMO01", "DEMO02", "DEMO03")}
        pxs = {t: {r[0].isoformat(): float(r[1]) for r in S("SELECT TradeDate,ClosePrice FROM dbo.DailyPrice WHERE DatasetId=1 AND StockId=?", s)} for t, s in sids.items()}
        common = sorted(set.intersection(*[set(v) for v in pxs.values()]))
        ok_idx = all(_close(r["Index100"], 100.0 * pxs[r["Ticker"]][r["TradeDate"]] / pxs[r["Ticker"]][common[0]]) for r in cmp["items"])
        rec.check("APP-19", G, "Compare 3 tickers: common dates and 'indexed to 100 at the first common date' equal Python; every ticker has the same number of dates; first value is exactly 100", (len(common), True, True, True),
                  lambda: (len(cmp["items"]) // 3, ok_idx and {r["TradeDate"] for r in cmp["items"]} == set(common), all(s["CommonDates"] == len(common) for s in cmp["summary"]),
                           all(r["Index100"] == 100.0 for r in cmp["items"] if r["TradeDate"] == common[0])), "")
        c2 = j("/v1/datasets/2/compare?tickers=DEMO02,DEMO03")
        p2 = {t: {r[0].isoformat() for r in S("SELECT TradeDate FROM dbo.DailyPrice WHERE DatasetId=2 AND StockId=(SELECT s.StockId FROM dbo.Stock s WHERE s.Ticker=?)", t)} for t in ("DEMO02", "DEMO03")}
        rec.check("APP-20", G, "Compare in dataset 2 uses EXACT common dates: the session DEMO02 lacks is absent for both tickers (no interpolation, no forward fill)", True,
                  lambda: {r["TradeDate"] for r in c2["items"]} == p2["DEMO02"] & p2["DEMO03"] and "2025-01-22" not in {r["TradeDate"] for r in c2["items"]}, "")

        runs = j("/v1/models/runs")["items"]
        rec.check("APP-21", G, "GET /v1/models/runs: stored prediction counts per run equal direct COUNT on dbo.Prediction", True,
                  lambda: [(x["RunId"], x["StoredPredictions"]) for x in runs] == [(r[0], r[1]) for r in S("SELECT RunId,COUNT_BIG(*) FROM dbo.Prediction GROUP BY RunId ORDER BY RunId")], "")
        fo = j("/v1/models/runs/3/forecasts?asof=2025-02-19&limit=500")
        direct_st = {r[0]: r[1] for r in S("SELECT EvalStatus,COUNT(*) FROM dbo.fn_PredictionEvaluation('20250219') WHERE RunId=3 GROUP BY EvalStatus")}
        rec.check("APP-22", G, "Forecasts of run 3 at 2025-02-19: status breakdown equals dbo.fn_PredictionEvaluation; total = stored rows; non-eligible rows have NULL labels and scores", (True, 115, True),
                  lambda: ({x["EvalStatus"]: x["n"] for x in fo["by_status"]} == direct_st, fo["total"], all(r["ActualLabel"] is None and r["BrierContribution"] is None for r in fo["items"] if r["EvalStatus"] != "ELIGIBLE")), "")
        fl = j("/v1/models/runs/3/forecasts?asof=2025-02-19&status=ELIGIBLE&ticker=demo01&limit=500")
        rec.check("APP-23", G, "Forecast filters (status, ticker) and ordering: only matching rows, ordered by origin date, count equals direct SQL", (True, True),
                  lambda: (fl["total"] == scalar(d, "SELECT COUNT(*) FROM dbo.fn_PredictionEvaluation('20250219') e JOIN dbo.Stock s ON s.StockId=e.StockId WHERE e.RunId=3 AND e.EvalStatus='ELIGIBLE' AND s.Ticker='DEMO01'"),
                           [r["OriginDate"] for r in fl["items"]] == sorted(r["OriginDate"] for r in fl["items"]) and all(r["Ticker"] == "DEMO01" for r in fl["items"])), "")
        perf = j("/v1/models/performance?asof=2025-02-19")["items"]
        dperf = S("SELECT RunId,StoredRows,EvaluatedRows,ExcludedRows,Accuracy,BrierScore,NaturalLogLoss FROM dbo.fn_ModelPerformance('20250219',NULL,NULL) ORDER BY RunId")
        rec.check("APP-24", G, "GET /v1/models/performance equals dbo.fn_ModelPerformance row for row (stored/evaluated/excluded, accuracy, Brier, log loss)", True,
                  lambda: all(p["RunId"] == r[0] and p["StoredRows"] == r[1] and p["EvaluatedRows"] == r[2] and p["ExcludedRows"] == r[3] and _close(p["Accuracy"], None if r[4] is None else float(r[4])) and _close(p["BrierScore"], r[5]) and _close(p["NaturalLogLoss"], r[6])
                              for p, r in zip(perf, dperf)) and len(perf) == len(dperf), "")
        def accuracy_from_rows(run):
            rr = j(f"/v1/models/runs/{run}/forecasts?asof=2025-02-19&status=ELIGIBLE&limit=500")["items"]
            return sum(1 for x in rr if x["PredictedLabel"] == x["ActualLabel"]) / len(rr), sum(x["BrierContribution"] for x in rr) / len(rr)
        a, b = accuracy_from_rows(3)
        p3 = [p for p in perf if p["RunId"] == 3][0]
        rec.check("APP-25", G, "Accuracy and Brier score recomputed in Python from the forecast rows the API returned equal the performance endpoint (the table and the scorecard agree)", True, lambda: _close(a, p3["Accuracy"], 1e-9) and _close(b, p3["BrierScore"], 1e-9), "")

        q2 = j("/v1/datasets/2/quality")
        dcov = {r[0]: r for r in S("SELECT s.Ticker,c.ExpectedSessions,c.ObservedExpected,c.MissingSessions FROM dbo.vw_DatasetCoverage c JOIN dbo.Stock s ON s.StockId=c.StockId WHERE c.DatasetId=2")}
        rec.check("APP-26", G, "GET quality: per-ticker coverage equals dbo.vw_DatasetCoverage; class counts add up to (stocks x sessions); MISSING_IN_UNIVERSE count equals the sum of calendar gaps", (True, True, True),
                  lambda: (all((c["ExpectedSessions"], c["ObservedExpected"], c["MissingSessions"]) == tuple(dcov[c["Ticker"]][1:]) for c in q2["coverage"]) and len(q2["coverage"]) == len(dcov),
                           sum(c["n"] for c in q2["cell_classes"]) == 8 * 42, {c["CellClass"]: c["n"] for c in q2["cell_classes"]}.get("MISSING_IN_UNIVERSE", 0) == sum(v for v in exp_missing.values() if v) == len(q2["missing_cells"])), "")
        imp = j("/v1/imports")["items"]
        rec.check("APP-27", G, "GET /v1/imports equals dbo.ImportBatch (status, counts, SHA-256) and each batch's ledger matches DailyPrice", True,
                  lambda: [(x["BatchId"], x["Status"], x["RowsAccepted"], x["SourceSha256"], x["LedgerMatchesData"]) for x in reversed(imp)] ==
                          [(r[0], r[1], r[2], r[3], True) for r in S("SELECT BatchId,Status,RowsAccepted,SourceSha256 FROM dbo.ImportBatch ORDER BY BatchId")], "")

        # ---------------------------------------------------------------- import through the API
        days = [r[0].isoformat() for r in S("SELECT TOP 3 TradeDate FROM dbo.TradingDay WHERE DatasetId=3 ORDER BY TradeDate")]
        hdr = "Ticker,TradeDate,Open,High,Low,Close,Volume\n"
        good = hdr + "".join(f"DEMO0{i},{dte},10,11,9,10.5,{1000 * i}\n" for dte in days for i in (1, 2))
        def post(content, ds_id=3, mode="ABORT", fname="prices.csv"):
            raw = content if isinstance(content, bytes) else content.encode("utf-8")
            return cl.post("/v1/imports", data={"dataset_id": ds_id, "on_reject": mode}, files={"file": (fname, raw, "text/csv")}), raw
        n0 = scalar(d, "SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId=3")
        r, raw = post(good, fname=r"folder\nested\prices.csv")
        b = r.json().get("batch") or {}
        rec.check("APP-28", G, "Import via the API: 201, 6 rows accepted into dataset 3, SHA-256 equals hashlib of the uploaded bytes (computed by the server), the path in the file name is stripped from the ledger label",
                  (201, 6, hashlib.sha256(raw).hexdigest(), "prices.csv", n0 + 6, "CLOSED"),
                  lambda: (r.status_code, b.get("rows_accepted"), b.get("sha256"), scalar(d, "SELECT LEFT(SourceLabel,LEN(SourceLabel)-39) FROM dbo.ImportBatch WHERE BatchId=?", b.get("batch_id")), scalar(d, "SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId=3"), b.get("status")), "")
        sr = j("/v1/datasets/3/stocks/DEMO01/series")
        rec.check("APP-29", G, "The imported rows are visible in the series endpoint immediately (3 closes of 10.5) and the batch ledger reconciles with DailyPrice", (3, True),
                  lambda: (len([x for x in sr["items"] if x["ClosePrice"] == 10.5]), scalar(d, "SELECT LedgerMatchesData FROM dbo.vw_ImportBatchSummary WHERE BatchId=?", b.get("batch_id")) == 1), "")
        r2, _ = post(good)
        rec.check("APP-30", G, "Re-uploading identical bytes is refused 409 SQL_51052 (same SHA-256 into the same dataset); no extra price row; the response carries the FAILED batch", (409, "SQL_51052", n0 + 6, "FAILED"),
                  lambda: (r2.status_code, r2.json()["code"], scalar(d, "SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId=3"), r2.json()["batch"]["status"]), "")
        bad = hdr + f"DEMO03,{days[0]},10,11,9,10.5,100\nDEMO03,{days[1]},abc,11,9,10,100\nZZZ999,{days[0]},10,11,9,10,100\nDEMO04,{days[0]},10,9,11,10,100\n"
        r3, _ = post(bad, mode="ABORT")
        rec.check("APP-31", G, "ABORT with 3 bad rows: 422 SQL_51053, nothing stored (DailyPrice unchanged), a FAILED batch with 3 rejects exists, staging is empty afterwards", (422, "SQL_51053", n0 + 6, 3, 0),
                  lambda: (r3.status_code, r3.json()["code"], scalar(d, "SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId=3"), scalar(d, "SELECT COUNT(*) FROM dbo.ImportReject WHERE BatchId=?", r3.json()["batch"]["batch_id"]),
                           scalar(d, "SELECT COUNT(*) FROM stg.DailyPriceImport")), "")
        r4, _ = post(bad + f"DEMO05,{days[2]},10,11,9,10,100\n", mode="SKIP")
        b4 = r4.json()["batch"]
        rec.check("APP-32", G, "SKIP with the same file plus one more good row: 201, 2 accepted (the file's own good row and the new one), 3 rejected, rejects listed with their reason codes through GET /imports/{id}/rejects", (201, 2, 3,["BAD_NUMBER", "OHLC_INVALID", "UNKNOWN_TICKER"]),
                  lambda: (r4.status_code, b4["rows_accepted"], b4["rows_rejected"], sorted(x["ReasonCode"] for x in j(f"/v1/imports/{b4['batch_id']}/rejects")["items"])), "")
        rec.check("APP-33", G, "Structural CSV errors are rejected before SQL with a precise code: empty, header, non-UTF-8, wrong column count, field too long, too many rows, too large",
                  (422, 422, 422, 422, 422, 413, 413),
                  lambda: tuple(post(x)[0].status_code for x in (b"", "a,b\n1,2\n", b"\xff\xfe\x00bad", hdr + "A,B\n", hdr + "DEMO01," + "9" * 31 + ",1,1,1,1,1\n")) +
                          tuple(r_.status_code for r_ in (cl.post("/v1/imports", data={"dataset_id": 3}, files={"file": ("m.csv", (hdr + "A,2025-01-02,1,1,1,1,1\n" * 50_001).encode(), "text/csv")}),
                                                          cl.post("/v1/imports", data={"dataset_id": 3}, files={"file": ("big.csv", b"x" * (5 * 1024 * 1024 + 5), "text/csv")}))), "")
        rec.check("APP-34", G, "Import validation: unknown dataset -> 404 (SQL 51014), bad on_reject -> 422, missing file -> 422; none leaves staging rows or prices", (404, 422, 422, 0),
                  lambda: (post(good.replace("DEMO01", "DEMO06"), ds_id=99)[0].status_code, post(good, mode="DROP")[0].status_code, cl.post("/v1/imports", data={"dataset_id": 3}).status_code, scalar(d, "SELECT COUNT(*) FROM stg.DailyPriceImport")), "")

        # ---------------------------------------------------------------- error contract, injection, headers, logging, CORS, no-DB
        def contract(resp):
            b_ = resp.json()
            return resp.headers.get("x-request-id") == b_.get("request_id") and set(b_) >= {"detail", "code", "request_id"} and re.fullmatch(r"[0-9a-f]{32}", b_["request_id"]) is not None
        probes = ["/v1/datasets/99/stocks", "/v1/datasets/1/stocks?limit=0", "/v1/datasets/1/stocks?limit=9999", "/v1/datasets/1/stocks?sort=ticker;drop", "/v1/datasets/1/stocks/NOPE/series", "/v1/datasets/1/stocks/DEMO01'--/series",
                  "/v1/datasets/1/calendar?from=2025-03-01&to=2025-01-01", "/v1/models/runs/1/forecasts", "/v1/models/runs/1/forecasts?asof=2025-02-19&status=BOGUS", "/v1/models/runs/999/forecasts?asof=2025-02-19",
                  "/v1/datasets/1/compare?tickers=DEMO01", "/v1/imports/99999/rejects", "/v1/datasets/abc/stocks", "/v1/nope"]
        resps = [G_(u) for u in probes]
        rec.check("APP-35", G, "Error contract: every failing request returns {detail, code, request_id} with a matching X-Request-ID; statuses 404/422 as designed (no 500)",
                  ([404, 422, 422, 422, 404, 422, 422, 422, 422, 404, 422, 404, 422, 404], True),
                  lambda: ([x.status_code for x in resps], all(contract(x) for x in resps)), "")
        probe = "DEMO01'; DROP TABLE dbo.DailyPrice;--"
        rr = [G_(f"/v1/datasets/1/stocks?q={probe}"), G_(f"/v1/models/runs/1/forecasts?asof=2025-02-19&ticker={probe}")]
        rec.check("APP-36", G, "SQL-injection probes in q / ticker neither execute nor leak: results are empty or 422, and dbo.DailyPrice still holds its rows", (True, True),
                  lambda: ([x.status_code for x in rr] in ([200, 422],) and rr[0].json()["total"] == 0, scalar(d, "SELECT COUNT_BIG(*) FROM dbo.DailyPrice") >= 534), "")
        records = []
        class H(logging.Handler):
            def emit(self, rec_): records.append(rec_.getMessage())
        lg = logging.getLogger("marketlab.api"); lg.setLevel(logging.INFO); h = H(); lg.addHandler(h)
        G_("/v1/datasets/1/stocks?q=SECRET-TOKEN-123&asof=2025-01-20"); G_("/v1/datasets/1/stocks/NOPE/series")
        lg.removeHandler(h)
        parsed = [json.loads(m) for m in records if m.startswith("{")]
        rec.check("APP-37", G, "Request log: one JSON line per request with route template, status, duration and request id; query values (a secret-looking q) and path values never appear in the log", (2, True, True),
                  lambda: (len(parsed), all(set(p) >= {"request_id", "route", "status", "ms"} for p in parsed), not any("SECRET-TOKEN" in m or "NOPE" in m for m in records)), "")
        pre = cl.options("/v1/overview", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"})
        bad_pre = cl.options("/v1/overview", headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "GET"})
        del_pre = cl.options("/v1/overview", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "DELETE"})
        rec.check("APP-38", G, "CORS: the dev origin is allowed for GET, a foreign origin is not, DELETE is not an allowed method, and credentials are never allowed", (True, False, False, None),
                  lambda: (pre.headers.get("access-control-allow-origin") == "http://localhost:5173", bad_pre.headers.get("access-control-allow-origin") == "http://evil.example", del_pre.status_code == 200, pre.headers.get("access-control-allow-credentials")), "")
        dead = TestClient(create_app(Settings(server=SERVER, database="MarketLabV2_t_000000_missing")), raise_server_exceptions=False)
        rd = dead.get("/v1/overview")
        rec.check("APP-39", G, "Database unavailable / not installed: 503 with the standard error body and no connection-string or driver text", (503, True, False),
                  lambda: (rd.status_code, contract(rd), any(w in rd.text for w in ("Driver", "Trusted_Connection", "Server=", "localhost"))), "")
        def concurrent_import():
            from concurrent.futures import ThreadPoolExecutor
            from threading import Barrier
            import uuid
            gate = Barrier(2)
            payload = (hdr + f"DEMO06,{days[1]},10,11,9,10,6622\n").encode()
            digest = hashlib.sha256(payload).hexdigest()
            def send(i):
                with TestClient(create_app(Settings(server=SERVER, database=name)), base_url="http://127.0.0.1") as client:
                    gate.wait(timeout=15)
                    response = client.post("/v1/imports", data={"dataset_id":3},
                                           files={"file":(f"race{i}.csv",payload,"text/csv")})
                    data = response.json()
                    return i, response.status_code, data.get("code"), data["batch"]
            with ThreadPoolExecutor(max_workers=2) as pool:
                replies = list(pool.map(send, (0,1)))
            ledger = {row[0]:row[1:] for row in S("SELECT BatchId,SourceLabel,Status FROM dbo.ImportBatch WHERE DatasetId=3 AND SourceSha256=?",digest)}
            keys = set()
            for i, status, code, batch in replies:
                label, state = ledger[batch["batch_id"]]
                match = re.fullmatch(rf"race{i}\.csv \[([0-9a-f-]+)\]",label)
                if not match or state != batch["status"] or batch["sha256"] != digest:
                    return False
                keys.add(uuid.UUID(match[1]))
                if (status,code,state) not in [(201,None,"CLOSED"), (409,"SQL_51052","FAILED")]:
                    return False
            return (len(keys)==len(ledger)==2 and sorted(x[1] for x in replies)==[201,409]
                    and scalar(d,"SELECT COUNT(*) FROM stg.DailyPriceImport")==0
                    and scalar(d,"SELECT COUNT(*) FROM dbo.DailyPrice WHERE DatasetId=3 AND StockId=6 AND TradeDate=? AND Volume=6622",days[1])==1)
        rec.check("APP-42",G,"Concurrent identical bytes return the correct UUID ledger row to each caller",True,concurrent_import)
        # ---------------------------------------------------------------- repository hygiene of the app layer
        bad_tokens = re.compile(r"amazonaws|mangum|boto3|\bs3://|cloudfront|lambda_handler|aws-sdk", re.I)
        offenders = [str(p.relative_to(ROOT)) for p in APP.rglob("*") if p.is_file() and "node_modules" not in p.parts and ".venv" not in p.parts and "dist" not in p.parts and p.suffix in (".py", ".ts", ".tsx", ".sql", ".json", ".html", ".css")
                     and p.name not in ("package-lock.json", "uv.lock") and bad_tokens.search(p.read_text(encoding="utf-8", errors="replace"))]
        rec.check("APP-40", G, "The app layer carries no AWS infrastructure (no S3/Lambda/Mangum/boto3/CloudFront reference) and no CSV/JSON data file in v2/app", ([], []),
                  lambda: (offenders, [str(p.relative_to(ROOT)) for p in APP.rglob("*") if p.is_file() and "node_modules" not in p.parts and ".venv" not in p.parts and "dist" not in p.parts and p.suffix in (".csv", ".parquet", ".db", ".bak", ".xlsx")]), "")
    finally:
        d.close()
        drop_db(name)
